# Before Mom Moves — project briefing for Claude Code

You're picking this project up from a claude.ai conversation with Wes, the owner. Everything decided so far is below. Read all of it before changing anything. Steps marked **(Wes)** need him personally (accounts, payments, approvals); do everything else yourself and tell him exactly what you need from him and when.

## What it is

A free public website that lets families look up any U.S. nursing home's Medicare inspection record (star ratings, inspection citations, staffing, fines) before a parent moves in. It's a for-profit side venture: it earns money from ads first, and later from referral partners. Wes also runs a sister site, Kitchen Snitches (TheKitchenSnitches.com, Delaware restaurant inspections), already live on GitHub Pages with a daily GitHub Actions rebuild and a Cloudflare Worker at `/where`. Reuse that setup where it fits.

- **Name:** Before Mom Moves. The site also speaks as **Before Dad Moves** and **Before My Move** depending on who's moving.
- **Domains (Wes):** beforemommoves.com and beforedadmoves.com. Both were unregistered and had no U.S. trademark filings when checked on Dec 1, 2026 (re-check before buying). BeforeMyMove.com was also open; BeforeIMove.com is taken.
- **Audience:** adult children (often 45 to 70) choosing a nursing home for a parent, and older adults choosing for themselves. Many are anxious and reading on phones.

## Voice and writing rules (Wes's standing preferences)

- **Never use the phrase "in plain English"** in anything on the site or in documents for Wes. He says it sounds like AI.
- Warm, calm, specific; never alarmist. This is a personal decision, not an exposé.
- Go light on em dashes in copy written for Wes.
- When writing his name on anything formal: Wesley T. Stefanick, with no ", CAE" after it.
- Be honest about money: never claim the site "takes no money from homes" or similar; it will carry ads and may earn referral fees. Disclose partnerships clearly (FTC rules).
- Never invent our own score or ranking. Ratings come from Medicare; we sort and explain, we don't grade.

## The design (chosen; keep it)

Wes reviewed five directions and chose the purple "sentence" design, refined. Screenshots are in `design/screenshots/`.

- **Hero:** the headline is a sentence the visitor finishes: "Before **Mom** moves, read the record." The name has a gold underline. "Who's moving? Mom / Dad / Me" sits below as three serif words (the chosen one gets the gold underline). Picking one swaps the word in place ("Before **I** move…" for Me) and changes the site name, the paragraph under the headline, and the tour-questions heading ("Questions to ask on Mom's tour"). On a first visit the word cycles once through Mom, Dad and I, then settles on Mom (skipped when the visitor has turned motion off).
- **A hand-drawn hydrangea** (inline SVG) on the right of the hero on desktop; hidden under 900px wide because it covers the headline on phones.
- **Colors:** lilac paper `#f6f5fb`, deep indigo ink `#1e2147`, periwinkle actions `#4b53c4`, gold underline `#f0a830`. Full dark mode via `light-dark()`.
- **Type:** Young Serif for headings, Lexend for reading (chosen for older readers; an earlier body font had slashed zeros that looked odd in phone numbers).
- **Rejected directions, so you don't drift back toward them** (files in `design/rejected/`): a bold teal "Read past the brochure" version (Wes hated it: "it just isn't warm and inviting for something so personal"); a pastel patchwork-quilt version (he said it "feels very much like Claude made it": avoid generic rounded-card grids, pastel tiles and three-feature-card rows); a letter-on-vintage-wallpaper version (he preferred the purple). Wes has also asked that his sites not look alike, so don't borrow Kitchen Snitches' look.

## The list behavior Wes asked for

- Lists show **8 homes at a time** with a "Show more" button (30 felt too long). He tried replacing the arrival list with an invitation panel and said it looked boring; keep a real list on arrival.
- **Opening list:**
  1. If the visitor already allows location for the site, show the closest homes first, sorted by distance.
  2. Otherwise, on the live site, use the visitor's approximate location from the Worker (no prompt) to open on **their own state**, nearest first: for example "44 nursing homes in Delaware (based on your approximate location)".
  3. Otherwise, show the national list.
- "Homes near me" (browser location, falling back to a ZIP code) and the state dropdown always work.
- For testing without the Worker, add `?geo=DE` (any state code) to the address.
- Which person is pre-selected comes from `?for=mom|dad|me`, then the visitor's saved choice, then the domain name.

## Files

```
site/index.html        The whole app (HTML, CSS and JS in one file). Prototype from claude.ai.
site/data/index.json   All homes, compact: [ccn,name,city,state,zip,overall,lat,lon,flags,citations,harm,fines,beds] + asOf + national medians
sources/               Verified facts with source URLs and check dates: ombudsman.json (every state's ombudsman contact), medicare.json (SNF coverage amounts; re-check each January), medicaid.json (each state's Medicaid program). README.md says how to re-verify.
content/tag_explanations.json  Everyday-words explanation of each citation tag (title, what, means, ask). New tags fall back to Medicare's wording until added.
content/inspection_guide.html  Wording of /how-to-read-an-inspection-report/; {{NUMBERS}} are filled in by build_pages.py from the current data.
content/staffing_guide.html  Same, for /nursing-home-staffing/.
content/star_guide.html  Same, for /star-ratings/.
content/choosing_guide.html, fines_guide.html, ownership_guide.html  Same, for /how-to-choose-a-nursing-home/, /nursing-home-fines/ and /nursing-home-ownership/.
make_icons.py          Draws the logo's icons into site/ (favicon.svg/.ico, apple-touch-icon.png, icon-192/512.png, site.webmanifest). Run by hand after a logo change; outputs are committed.
app_install.js         The /app ("Get the app") page's script: device detection + install steps. build_pages.py copies it to site/assets/app.js.
check_install_detect.mjs  `node check_install_detect.mjs` tests that detection against real user-agent strings (must say "All correct."). Re-check Apple's Add to Home Screen steps when iOS changes.
check_site.py          Daily health check of the live site (pages, sample home pages, data freshness vs CMS, redirects, certificate, Worker, last build, yearly source re-checks). Last line: WEBSITE IS WORKING / ERRORS WITH WEBSITE. Run it by hand; the morning email below covers the daily check.
site/data/tags.json    249 citation tags: [tag, categoryIndex, description]
site/data/states/XX.json  Per-state detail: homes, citations [date,tagIdx,severity,flags,status,corrected], penalties
site/data/zips.json    33,791 ZIP centroids (Census Gazetteer) for ZIP search
fetch_data.py          Downloads the newest CMS files + Census Gazetteer into raw/ (uses curl; CMS returns 403 to Python's urllib)
build_data.py          raw/ CSVs -> site/data/*.json (standard library only)
make_zips.py           Gazetteer -> site/data/zips.json
build_pages.py         site/data -> /<st>/, /<st>/<city>/, /<st>/<city>/<home>/ pages, site/assets/, sitemap, robots.txt, 404.html; adds each home's page address to index.json (14th field) and fills the state links in index.html. Generated files are git-ignored and rebuilt on every deploy (~409 MB, ~21,600 pages).
worker/where.js        Cloudflare Worker: returns {country, regionCode, region, city, latitude, longitude} from request.cf
worker/watchdog.js     Cloudflare Worker "bmm-watchdog": emails the address in .alert-to every day at 14:00 UTC (9 am Eastern in winter): "website is working" or "errors with website, requires your look", plus yesterday's visits and the last 7 days. Publish with ./deploy-watchdog.sh; test with TEST=1 ./deploy-watchdog.sh, open the TEST LINK it prints, then run ./deploy-watchdog.sh again to close the link. Private files, never committed: .alert-to (the address), .cloudflare-token (Before Mom Moves publishing key, saved with ./save-cloudflare-key.sh). Visit counts need the read-only traffic key, saved in Cloudflare with ./set-traffic-key.sh.
.github/workflows/refresh.yml  Weekly: fetch, build, safety check (>=10,000 homes), deploy to GitHub Pages
design/                Screenshots of the chosen design and the three rejected directions
```

Flags bitfield in index.json: 1 = abuse icon, 2 = Special Focus Facility, 4 = SFF candidate, 8 = changed owner in the last 12 months, 16 = Medicare's High Performing (trophy) icon. Severity letters B to L; G and up = actual harm; J to L = immediate jeopardy.

The full pipeline was tested from scratch on Dec 1, 2026 and reproduced the packaged data exactly: 14,686 homes, 418,682 citations, 15,007 penalties, data as of 2026-10-01.

**Data sources:**
- CMS Provider Data Catalog datasets `4pq5-n9py` (Provider Information), `r5ix-sfxw` (Health Deficiencies) and `g6vv-u9sr` (Penalties), found via `https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/<id>`. These are U.S. government works and free to reuse. The data dictionary is linked from the same metadata.
- U.S. Census Bureau Gazetteer ZCTA file.

## Priority 1: make it findable by Google (built Dec 1, 2026)

Done: `build_pages.py` generates every page below, wired into the workflow with a second safety check (>=10,000 home pages). The search page links each row to its home page, `#h-CCN` links redirect, compare stays at `/#compare` (shared via sessionStorage). Wording constants (SEV, SCOPE, STATUS, ASK, STATES) exist in both `site/index.html` and `build_pages.py`; change both. Still open: the beforedadmoves.com redirect rule (launch checklist step 5).


The prototype is a single page that opens homes at `#h-<CCN>` and compare at `#compare`. **Google ignores everything after `#`**, so today the 14,686 home records can't be found in search. Its URL guidance says not to use fragments to change page content and to use the History API instead. Build real pages, as we did for Kitchen Snitches:

- `/` home (the current design)
- `/<state>/` state page, e.g. `/de/`: all homes in the state, sorted by Medicare rating, state vs national averages
- `/<state>/<city-slug>/`: "Nursing homes in Dover, DE"
- `/<state>/<city-slug>/<home-slug>/`: one page per home with the full record. **Render the real content into the HTML** (name, address, ratings, staffing, fines, citations), not just a JavaScript shell.
- Keep old `#h-CCN` links working by redirecting them in JS to the new address.
- Unique `<title>` and meta description per page; canonical tags; JSON-LD (Organization/WebSite on home; BreadcrumbList on all; for homes, a `LocalBusiness`/`MedicalOrganization`-style entity with address only; no review markup, since we have no reviews); `sitemap.xml` (split into multiple files if over 50,000 URLs); `robots.txt`; `404.html`.
- Generate these pages in the workflow (add a `build_pages.py`, standard library only) after `build_data.py`. Keep the safety check.
- **Canonical domain:** beforemommoves.com. Redirect beforedadmoves.com → `https://beforemommoves.com/?for=dad` (path-preserving where sensible) with a Cloudflare redirect rule, so there's no duplicate content. GitHub Pages serves only one custom domain per repo anyway.

## Priority 2: features Wes approved in principle (built Dec 3, 2026 except alerts)

Built: `/paying-for-care/` (Medicare calculator + Medicaid by state), a printable tour checklist on every home page (button prints a one-page checklist; print CSS in build_pages.py), "Who owns this home" on every home page (CMS Ownership + Change of Ownership files), `/chains/` (one page per Medicare chain, CMS Chain Performance Measures), `/ombudsman/` (one page per state), `/citations/` (one page per tag), `/moving-guide/`, and a "Help in <state>" box on state pages. Added Dec 11, 2026 for AdSense "low value content" risk (Kitchen Snitches got that notice): `/this-month/` ("What changed this month": harm-level citations, fines, latest ownership changes, rebuilt with each data refresh), and town pages with fewer than 3 homes (`CITY_MIN`) are `noindex` and left out of the sitemap. Don't apply for AdSense until pages are indexed and real traffic is steady. Not built: email alerts (#7) and the email signup on the checklist, which need an email provider (Wes). On Dec 3, 2026 Wes chose to skip alerts for now; don't build them unless he asks.

Original list:

1. **"What will Medicare pay?" calculator.** 2026 figures (verify each January): Part A covers skilled nursing facility care in full for days 1 to 20 of a benefit period, $217.00/day coinsurance for days 21 to 100, nothing after day 100; requires skilled need (and usually a qualifying 3-day inpatient stay); long-term custodial care isn't covered. Link Medicare.gov. Pair with plain explainers on Medicaid by state.
2. **Printable tour checklist** per home: the home's name, ratings and its tailored questions with space for notes; print stylesheet, and optionally a PDF. Good place to offer email signup.
3. **City and state guides** (comes with Priority 1).
4. **Ownership:** CMS publishes SNF All Owners, SNF Change of Ownership, and Nursing Home Chain Performance Measures datasets. Add "Who owns this home" and "recently sold" notes on home pages, plus a page per chain.
5. **"Something's wrong, who do I call?"** One page per state for its Long-Term Care Ombudsman (every state, DC, Puerto Rico and Guam has one). Get contacts from official state sites or the National Long-Term Care Ombudsman Resource Center (ltcombudsman.org) and record the source and date.
6. **A page per citation tag** (249 tags) explaining it in everyday words, linking to homes cited for it.
7. **Alerts:** "Email me when this home gets a new inspection." Needs an email provider (Wes) and a privacy policy update.
8. **Moving guide** that fits the brand: what to pack and label, paperwork to sort first (power of attorney, Medicaid application), first-day questions.

## Money

- **Ads first:** apply to Google AdSense once the site has real pages and some traffic **(Wes)**; Journey by Mediavine and Raptive have traffic minimums, so check their current requirements before applying. Keep ads out of the hero and away from abuse/harm alerts. Never place an ad that looks like part of a home's record.
- **Later, referral partners** (senior living placement, home care, elder law, Medicare plan help) **(Wes)**: only with clear "We may be paid if…" disclosure near the link and in the About page.
- Add an About page (who runs it, where data comes from, how the site makes money), a Privacy page (ads/cookies; no location stored; the Worker is per-request) and a Terms/disclaimer page, adapted from Kitchen Snitches.
- **Built Dec 1, 2026:** `/about/`, `/privacy/`, `/terms/` (text lives in `build_pages.py`, `INFO`; bump `UPDATED` when wording changes). Contact is `hello@beforemommoves.com` (needs Cloudflare Email Routing, Wes). Ad spaces exist in four spots (after a home's whole record, after city and state lists, below the search results), all off until the repo variables `ADSENSE_CLIENT` and `ADSENSE_SLOT` are set; then `ads.txt` is generated too. Use manual units only, Auto ads off, and block the senior living / nursing home ad categories in AdSense. Preview the spots locally with `ADS_PREVIEW=1 python3 build_pages.py`. The privacy text switches from "we plan to show ads" to "this site shows ads" automatically.

## Launch checklist

1. **(Wes)** Buy beforemommoves.com and beforedadmoves.com at Cloudflare Registrar (optionally beforemymove.com).
2. Create a GitHub repo (Wes's account; same account as Kitchen Snitches). **(Wes)** approve/authorize as needed. Push this folder.
3. Settings → Pages → Source: GitHub Actions. Run the workflow manually once.
4. DNS for beforemommoves.com at Cloudflare: A records 185.199.108.153, .109, .110, .111 and `www` CNAME → `<user>.github.io` (DNS only, grey cloud, while GitHub issues the certificate). Add `site/CNAME` containing `beforemommoves.com`. Turn on Enforce HTTPS.
5. beforedadmoves.com: Cloudflare redirect rule → `https://beforemommoves.com/?for=dad` (proxied).
6. ~~Deploy the location Worker~~ Done (Dec 3, 2026): `worker/where.js` runs as Worker `bmm-where` at `https://geo.beforemommoves.com/` (a Worker custom domain, because the main site's DNS points straight at GitHub Pages, unproxied, so a `/where` route would never run). `GEO_URL` in `site/index.html` points there. Redeploy with `npx wrangler deploy` from `worker/`.
7. **(Wes)** Google Search Console: verify the domain, submit the sitemap.
8. Check the live site on a phone, in dark mode, and with each of Mom / Dad / Me before telling Wes it's done.

## Working agreements

- Verify facts against current sources (Medicare amounts, program rules, contact numbers) rather than memory, and keep a short source note in the repo for each.
- Accessibility is required: keyboard focus, 44px tap targets, color contrast, `prefers-reduced-motion`.
- After any visual change, take screenshots at desktop and phone widths, look at them, and fix what's off before reporting.
- Don't commit `raw/`. Keep the build standard library + curl only.
- Tell Wes what changed in a few plain sentences; he isn't a developer.
