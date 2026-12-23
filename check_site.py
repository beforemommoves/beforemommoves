"""Daily health check for the live site. Standard library + curl only.

Run: python3 check_site.py
Prints each problem found, then a last line: "WEBSITE IS WORKING" or "ERRORS WITH WEBSITE".
Exit code 0 when everything passes, 1 otherwise. Used by the morning scheduled task.
"""
import datetime as dt
import json
import pathlib
import random
import socket
import ssl
import subprocess

SITE = "https://beforemommoves.com"
REPO = "beforemommoves/beforemommoves"
HERE = pathlib.Path(__file__).resolve().parent
TODAY = dt.date.today()
problems = []


def curl(url, follow=True):
    """Return (status, final_url, body). Uses curl so CMS doesn't 403 us."""
    args = ["curl", "-s", "-m", "30", "-A", "BeforeMomMoves-healthcheck",
            "-o", "-", "-w", "\n%{http_code} %{url_effective}"]
    if follow:
        args.append("-L")
    try:
        out = subprocess.run(args + [url], capture_output=True, timeout=60).stdout.decode("utf-8", "replace")
    except Exception as ex:
        return 0, url, str(ex)
    body, _, tail = out.rpartition("\n")
    code, _, final = tail.partition(" ")
    return int(code or 0), final, body


def head_location(url):
    out = subprocess.run(["curl", "-s", "-m", "30", "-o", "/dev/null", "-w", "%{http_code} %{redirect_url}", url],
                         capture_output=True, timeout=60).stdout.decode()
    code, _, loc = out.partition(" ")
    return int(code or 0), loc


def check(cond, msg):
    if not cond:
        problems.append(msg)
    return cond


def days_since(iso):
    return (TODAY - dt.date.fromisoformat(iso[:10])).days


# 1. Main pages load and have real content
PAGES = {"/": "Before", "/de/": "Delaware", "/paying-for-care/": "Medicare", "/moving-guide/": "pack", "/how-to-read-an-inspection-report/": "Immediate jeopardy", "/nursing-home-staffing/": "turnover", "/star-ratings/": "abuse icon", "/how-to-choose-a-nursing-home/": "Step 7", "/nursing-home-fines/": "payment denial", "/nursing-home-ownership/": "right to stay",
         "/ombudsman/": "ombudsman", "/chains/": "chain", "/citations/": "F", "/app/": "Moving Mom",
         "/about/": "Before Mom Moves", "/privacy/": "Privacy", "/terms/": "Terms",
         "/sitemap.xml": "<loc>", "/robots.txt": "Sitemap", "/assets/pages.js": "print"}
for path, must in PAGES.items():
    code, _, body = curl(SITE + path)
    if check(code == 200, f"{path} returned {code}"):
        check(must.lower() in body.lower(), f"{path} loaded but looks wrong (no '{must}')")

# 2. Data file, freshness, and a few random home pages
code, _, body = curl(SITE + "/data/index.json")
idx = None
if check(code == 200, f"/data/index.json returned {code}"):
    try:
        idx = json.loads(body)
    except ValueError:
        problems.append("/data/index.json is not valid JSON")
if idx:
    homes = idx.get("h", [])
    check(len(homes) >= 10000, f"only {len(homes)} homes in the data (expected ~14,600)")
    as_of = idx.get("asOf", "")
    # CMS publishes monthly; the site rebuilds weekly. Compare with CMS's newest release.
    c2, _, meta = curl("https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/4pq5-n9py")
    try:
        cms = json.loads(meta)
        cms_mod, cms_rel = cms.get("modified", ""), cms.get("released", "")
        if cms_mod and cms_mod > as_of and cms_rel and days_since(cms_rel) > 9:
            problems.append(f"site data is from {as_of} but Medicare released {cms_mod} data on {cms_rel} (weekly refresh may be failing)")
    except ValueError:
        pass  # CMS being down isn't our site's problem
    if as_of:
        check(days_since(as_of) <= 75, f"site data is old: as of {as_of}")
    urls = [h[13] for h in homes if len(h) > 13 and h[13]]
    for u in random.sample(urls, min(5, len(urls))):
        code, _, body = curl(SITE + u)
        if check(code == 200, f"home page {u} returned {code}"):
            check("Medicare" in body, f"home page {u} is missing its record")

# 3. HTTPS, redirects, certificate
code, loc = head_location("http://beforemommoves.com/")
check(code in (301, 302, 307, 308) and loc.startswith("https://"), f"http:// doesn't redirect to https (got {code} {loc})")
code, final, _ = curl("https://www.beforemommoves.com/")
check(code == 200 and final.startswith(SITE), f"www.beforemommoves.com didn't land on the main site ({code} {final})")
for dom, who in (("beforedadmoves.com", "dad"), ("beforemymove.com", "me")):
    code, loc = head_location(f"https://{dom}/")
    check(f"for={who}" in loc and "beforemommoves.com" in loc, f"{dom} redirect is broken (got {code} {loc})")
try:
    ctx = ssl.create_default_context()
    with socket.create_connection(("beforemommoves.com", 443), timeout=20) as s:
        with ctx.wrap_socket(s, server_hostname="beforemommoves.com") as t:
            exp = dt.datetime.strptime(t.getpeercert()["notAfter"], "%b %d %H:%M:%S %Y %Z").date()
    check((exp - TODAY).days > 14, f"HTTPS certificate expires {exp}")
except Exception as ex:
    problems.append(f"HTTPS certificate check failed: {ex}")

# 4. Location Worker
code, _, body = curl("https://geo.beforemommoves.com/")
try:
    check(code == 200 and "country" in json.loads(body), f"location Worker returned {code}")
except ValueError:
    problems.append("location Worker didn't return JSON")

# 5. Weekly build is running and passing
code, _, body = curl(f"https://api.github.com/repos/{REPO}/actions/runs?per_page=10")
try:
    runs = json.loads(body)["workflow_runs"]
    done = [r for r in runs if r["status"] == "completed"]
    if done:
        last = done[0]
        check(last["conclusion"] == "success", f"last site build {last['conclusion']} ({last['html_url']})")
        ok = [r for r in done if r["conclusion"] == "success"]
        if ok:
            check(days_since(ok[0]["updated_at"]) <= 9, f"no successful site build since {ok[0]['updated_at'][:10]}")
except (ValueError, KeyError):
    pass  # GitHub API hiccup or rate limit; not a site problem

# 6. Facts that need yearly re-checks (see sources/README.md)
mc = json.loads((HERE / "sources/medicare.json").read_text())
check(mc["year"] == TODAY.year, f"Medicare figures are for {mc['year']}; update sources/medicare.json for {TODAY.year}")
for f in ("medicaid.json", "ombudsman.json"):
    chk = json.loads((HERE / "sources" / f).read_text())["checked"]
    check(days_since(chk) <= 200, f"sources/{f} last verified {chk}; re-check contacts and links")

for p in problems:
    print("- " + p)
print("WEBSITE IS WORKING" if not problems else "ERRORS WITH WEBSITE")
raise SystemExit(1 if problems else 0)
