"""Check every page in the site's sitemaps against the machine-checkable points of the Bing Webmaster Guidelines and
Google Search Central (references: pon00050/site-search-reports REFERENCES.md). Stdlib only.

ERRORS (exit 1, so GitHub emails the owner):
  page not HTTP 200 | robots meta noindex/none | canonical missing or not the sitemap URL | <title> missing or used on
  another page | meta description missing | no <h1> | JSON-LD that does not parse | lastmod not an ISO date or in the
  future | a sitemap URL that no other page of its project links to (the project index is exempt) | no GoatCounter tag
  (site standard since 2026-12-14, not a search guideline)
WARNINGS (listed, never fail): title under 15 or description under 50 characters ("overly short", Bing guideline 13;
  the cut-offs are ours, the guideline gives none) | duplicate description (Bing 13) | <img> without alt (Bing 12) |
  nosnippet/noarchive/nocache (Bing 10: limit Bing/Copilot use). Long titles and several <h1> are not flagged: neither
  guideline forbids them (bilingual pages carry one <h1> per language).
Run from the repo root: python .github/indexing/audit.py [--json out.json] [--only-new previous.json]
--only-new: exit 1 only for errors not already in previous.json (a lasting defect is emailed once, not every hour;
the monthly report keeps listing it until it is fixed).
"""
import datetime, html, json, re, sys, urllib.error, urllib.request
from html.parser import HTMLParser

ROOT = "https://pon00050.github.io/"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "index-sync-audit"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title, self.in_title, self.h1, self.links, self.imgs_no_alt = "", False, 0, set(), 0
        self.meta, self.canonical, self.jsonld, self.in_jsonld = {}, [], [], False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
        elif tag == "h1":
            self.h1 += 1
        elif tag == "a" and a.get("href"):
            self.links.add(a["href"])
        elif tag == "img" and not (a.get("alt") or "").strip():
            self.imgs_no_alt += 1
        elif tag == "meta" and a.get("name"):
            self.meta[a["name"].lower()] = a.get("content") or ""
        elif tag == "link" and (a.get("rel") or "").lower() == "canonical":
            self.canonical.append(a.get("href") or "")
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self.in_jsonld = True
            self.jsonld.append("")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag == "script":
            self.in_jsonld = False

    def handle_data(self, d):
        if self.in_title:
            self.title += d
        if self.in_jsonld:
            self.jsonld[-1] += d


def resolve(base, href):
    return urllib.request.urljoin(base, href.split("#")[0])


def main():
    errors, warnings = [], []
    robots = open("robots.txt", encoding="utf-8").read()
    sitemaps = re.findall(r"(?im)^Sitemap:\s*(\S+)", robots)
    today = datetime.date.today()
    urls = {}                                            # url -> (project prefix, lastmod)
    for sm in sitemaps:
        prefix = sm.rsplit("/", 1)[0] + "/"
        status, body = get(sm)
        if status != 200:
            errors.append(f"{sm}: HTTP {status}")
            continue
        for loc, lm in re.findall(r"<loc>([^<]+)</loc>\s*(?:<lastmod>([^<]*)</lastmod>)?", body):
            urls[loc.strip()] = (prefix, (lm or "").strip())
            if lm:
                try:
                    if datetime.date.fromisoformat(lm.strip()[:10]) > today + datetime.timedelta(days=1):
                        errors.append(f"{loc}: lastmod {lm} is in the future")
                except ValueError:
                    errors.append(f"{loc}: lastmod {lm!r} is not an ISO date")
    pages, titles, descs = {}, {}, {}
    for url in sorted(urls):
        status, body = get(url)
        if status != 200:
            errors.append(f"{url}: HTTP {status}")
            continue
        p = Page()
        p.feed(body)
        pages[url] = p
        robots_meta = (p.meta.get("robots", "") + "," + p.meta.get("bingbot", "") + "," + p.meta.get("googlebot", "")).lower()
        if "noindex" in robots_meta or re.search(r"\bnone\b", robots_meta):
            errors.append(f"{url}: robots meta '{robots_meta.strip(',')}' keeps it out of search")
        for d in ("nosnippet", "noarchive", "nocache"):
            if d in robots_meta:
                warnings.append(f"{url}: robots meta has {d} (limits Bing/Copilot use)")
        if len(p.canonical) != 1 or p.canonical[0] != url:
            errors.append(f"{url}: canonical is {p.canonical or 'missing'}, expected the sitemap URL")
        t = " ".join(html.unescape(p.title).split())
        if not t:
            errors.append(f"{url}: <title> missing")
        else:
            titles.setdefault(t, []).append(url)
            if len(t) < 15:
                warnings.append(f"{url}: title is only {len(t)} characters")
        dsc = " ".join(p.meta.get("description", "").split())
        if not dsc:
            errors.append(f"{url}: meta description missing")
        else:
            descs.setdefault(dsc, []).append(url)
            if len(dsc) < 50:
                warnings.append(f"{url}: meta description is only {len(dsc)} characters")
        if p.h1 == 0:
            errors.append(f"{url}: no <h1>")
        if "pon00050.goatcounter.com/count" not in body:     # site standard (2026-12-14), not a search guideline
            errors.append(f"{url}: no GoatCounter visit-count tag (add it to the project's page template)")
        for block in p.jsonld:
            try:
                json.loads(block)
            except ValueError as e:
                errors.append(f"{url}: JSON-LD does not parse ({e})")
        if p.imgs_no_alt:
            warnings.append(f"{url}: {p.imgs_no_alt} <img> without alt text")
    for t, us in titles.items():
        if len(us) > 1:
            errors.append(f"title used on {len(us)} pages ({t!r}): {', '.join(us)}")
    for d, us in descs.items():
        if len(us) > 1:
            warnings.append(f"meta description shared by {len(us)} pages: {', '.join(us)}")
    # internal links: every sitemap URL except a project's index must be linked from another page of that project
    for url, (prefix, _) in urls.items():
        if url == prefix or url not in pages:
            continue
        linked = any(resolve(src, h) == url for src, p in pages.items() if src != url and src.startswith(prefix) for h in p.links)
        if not linked:
            errors.append(f"{url}: no other page of {prefix} links to it")
    print(f"audit: {len(urls)} sitemap URLs, {len(pages)} fetched, {len(errors)} errors, {len(warnings)} warnings")
    for e in errors:
        print("ERROR  ", e)
    for w in warnings:
        print("WARNING", w)
    if "--json" in sys.argv:
        json.dump({"urls": len(urls), "errors": errors, "warnings": warnings},
                  open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8"), indent=1)
    if "--only-new" in sys.argv:
        try:
            known = set(json.load(open(sys.argv[sys.argv.index("--only-new") + 1], encoding="utf-8"))["errors"])
        except (OSError, ValueError, KeyError):
            known = set()
        new = [e for e in errors if e not in known]
        print(f"new errors since the last committed audit: {len(new)}")
        sys.exit(1 if new else 0)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
