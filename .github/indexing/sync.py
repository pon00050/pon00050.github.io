"""Keep search engines told about every project listed on https://pon00050.github.io/.

A project is LISTED when its repo has GitHub Pages and the root index.html links to /<repo>/.
For listed projects this script:
  1. rewrites robots.txt so it names every listed project's sitemap (Google reads these);
  2. sends new or changed sitemap URLs to IndexNow (Bing, Naver, Yandex, Seznam, Yep);
  3. records what was sent in state.json.
It exits non-zero (GitHub then emails the repo owner) when:
  - a listed project has no valid sitemap.xml;
  - a Pages repo is neither listed nor in config.json "unlisted_on_purpose" (a forgotten card);
  - IndexNow rejects a submission.
Stdlib only. Run from the repo root: python .github/indexing/sync.py [--dry-run]
"""
import json, os, sys, time, urllib.error, urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
STATE_PATH = os.path.join(HERE, "state.json")
HOST = CONFIG["host"]
OWNER = HOST.split(".")[0]
ROOT = f"https://{HOST}/"
KEY = CONFIG["indexnow_key"]
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
DRY = "--dry-run" in sys.argv
problems = []


def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "index-sync", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, r.read()


def pages_repos():
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    _, body = get(f"https://api.github.com/users/{OWNER}/repos?per_page=100&type=owner", headers)
    return sorted(r["name"] for r in json.loads(body) if r.get("has_pages") and r["name"] != HOST)


def sitemap_urls(url, prefix):
    """Return {loc: lastmod} or None if the sitemap is missing or invalid."""
    try:
        status, body = get(url)
        tree = ET.fromstring(body)
    except (urllib.error.URLError, ET.ParseError) as e:
        problems.append(f"{url}: {e}")
        return None
    out = {}
    for u in tree.iter(NS + "url"):
        loc = (u.findtext(NS + "loc") or "").strip()
        if not loc.startswith(prefix):
            problems.append(f"{url}: <loc> {loc} is outside {prefix}")
            continue
        out[loc] = (u.findtext(NS + "lastmod") or "").strip()
    if not out:
        problems.append(f"{url}: no <url> entries")
        return None
    return out


def main():
    index_html = open("index.html", encoding="utf-8").read()
    unlisted = CONFIG.get("unlisted_on_purpose", {})
    listed = []
    for repo in pages_repos():
        if f"/{repo}/" in index_html:
            listed.append(repo)
        elif repo not in unlisted:
            problems.append(f"Pages repo '{repo}' has no card on index.html and is not in "
                            f"config.json unlisted_on_purpose. Add a card, or list it there.")
    print("listed:", ", ".join(listed))

    current = {}
    sitemaps = [ROOT + "sitemap.xml"]
    root_urls = sitemap_urls(ROOT + "sitemap.xml", ROOT)
    current.update(root_urls or {})
    for repo in listed:
        sm = f"{ROOT}{repo}/sitemap.xml"
        urls = sitemap_urls(sm, f"{ROOT}{repo}/")
        if urls:
            sitemaps.append(sm)
            current.update(urls)

    robots = "User-agent: *\nAllow: /\n" + "".join(f"Sitemap: {s}\n" for s in sitemaps)
    old_robots = open("robots.txt", encoding="utf-8", newline="").read() if os.path.exists("robots.txt") else ""
    if robots != old_robots:
        print("robots.txt updated")
        if not DRY:
            open("robots.txt", "w", encoding="utf-8", newline="\n").write(robots)

    state = json.load(open(STATE_PATH, encoding="utf-8"))
    changed = sorted(u for u, lm in current.items() if state.get(u) != lm)
    # Bing guideline 9: tell IndexNow about deleted pages too. A URL that left the sitemaps counts as deleted only when
    # it really answers 404/410, so a sitemap that failed to load can never make live pages look deleted.
    removed = []
    for u in sorted(set(state) - set(current)):
        try:
            get(u)
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                removed.append(u)
        except urllib.error.URLError:
            pass
    print(f"{len(current)} URLs in sitemaps, {len(changed)} new or changed, {len(removed)} deleted")
    if (changed or removed) and not DRY:
        submit(changed + removed)
        for u in changed:
            state[u] = current[u]
        for u in removed:
            del state[u]
        json.dump(dict(sorted(state.items())), open(STATE_PATH, "w", encoding="utf-8", newline="\n"), indent=1)
        print("IndexNow accepted:", *(changed + [u + " (deleted)" for u in removed]), sep="\n  ")

    if problems:
        print("\nPROBLEMS:", *problems, sep="\n  ")
        sys.exit(1)


def submit(urls):
    key_url = f"{ROOT}{KEY}.txt"
    # The key file ships in the same push that may trigger this run; wait for Pages to serve it.
    for attempt in range(12):
        try:
            if get(key_url)[1].decode().strip() == KEY:
                break
        except urllib.error.URLError:
            pass
        time.sleep(30)
    else:
        problems.append(f"IndexNow key file not live at {key_url}")
        return
    body = json.dumps({"host": HOST, "key": KEY, "keyLocation": key_url, "urlList": urls}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            print("IndexNow HTTP", r.status)
    except urllib.error.HTTPError as e:
        problems.append(f"IndexNow HTTP {e.code}: {e.read()[:300]!r}")
        raise SystemExit("\n".join(problems))


if __name__ == "__main__":
    main()
