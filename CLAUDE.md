# CLAUDE.md — pon00050.github.io (public site root)

This repository is the root of https://pon00050.github.io/. It is maintained by hand (the project cards in
`index.html`), except for `robots.txt`, `.github/indexing/state.json` and `.github/indexing/audit.json`, which the
`index-sync` workflow writes — never hand-edit those. The search-engine verification files at the root
(`google*.html`, `BingSiteAuth.xml`, the IndexNow key `.txt`) must never be deleted.

## NEVER commit to this repo

This repository is **public**. Before staging or writing any new file, check the list below. If the content matches any
item, it belongs in a private project folder, NOT in this repo.

**Hard NO list:**

1. **Any API key, token, or credential — even a truncated fingerprint** (Anthropic, GitHub, AWS, Google, data.go.kr,
   law.go.kr, and so on). The IndexNow key file is the one deliberate exception: it is meant to be public.
2. **Payment / billing data of any kind** — card digits, invoice or receipt IDs, account balances, spend caps.
3. **Vendor support correspondence** — subject lines, bodies, ticket IDs or summaries.
4. **Private working material behind any project** — drafts, review notes, job-search material, planning documents, or
   anything a project keeps out of its own public repo. A card links to a project; it never carries what the project
   withholds.
5. **Unpublished claims** — a card describes only what its project's live pages already say.
6. **Commercial-strategy memos** and any file matching the leak-prevention patterns in `.gitignore`.

**When in doubt:** leave it in the private project. It is always safe to add later; removing it after a push is
expensive, since orphaned commits stay resolvable on GitHub for weeks.

GitHub Push Protection is enabled on this repo and rejects well-known credential patterns. That is a backstop, not the
primary defense — write-time discipline is.
