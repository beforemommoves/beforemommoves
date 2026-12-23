"""Before Mom Moves data builder: CMS Nursing Home Provider Data Catalog -> compact JSON.

Inputs (raw/): NH_ProviderInfo_*.csv, NH_HealthCitations_*.csv, NH_Penalties_*.csv, NH_Ownership_*.csv, NH_CHOW.csv, NH_Chains.csv
Outputs (site/data/): index.json (all homes, light), tags.json, states/XX.json (detail per state), chains.json
"""
import csv, glob, json, os, re, statistics
from collections import defaultdict

RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raw")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site", "data")
os.makedirs(os.path.join(OUT, "states"), exist_ok=True)

def f(path, enc="utf-8-sig"):
    return csv.DictReader(open(glob.glob(os.path.join(RAW, path))[0], encoding=enc, errors="replace"))

SMALL = {"of", "the", "and", "at", "in", "on", "for", "a", "an", "to", "by"}
KEEP = {"LLC", "INC", "LP", "LLP", "PC", "II", "III", "IV", "NW", "NE", "SW", "SE", "US", "USA", "HCR", "VA", "RN", "PO", "SNF", "CCRC", "DBA"}
def tc(s):
    words = re.split(r"(\s+|-|/)", (s or "").strip())
    out = []
    for i, w in enumerate(words):
        u = w.upper().strip(".,")
        if not w.strip() or w in "-/":
            out.append(w); continue
        if u in KEEP:
            out.append(w.upper())
        elif i > 0 and w.lower() in SMALL:
            out.append(w.lower())
        elif re.match(r"^\d+(st|nd|rd|th)$", w, re.I):
            out.append(w.lower())
        elif w.startswith("MC") and len(w) > 3:
            out.append("Mc" + w[2:].capitalize())
        else:
            # A letter right after a dot starts a new part: "L.L.C." stays "L.L.C.", "PH.D." -> "Ph.D.", "N.GLENDALE" -> "N.Glendale"
            out.append(re.sub(r"(?<=[A-Za-z]\.)[a-z]", lambda m: m.group().upper(), w[:1].upper() + w[1:].lower()))
    s = "".join(out)
    return re.sub(r"'S\b", "'s", s)

def num(x, cast=float):
    try:
        return cast(x)
    except (TypeError, ValueError):
        return None

# --- providers
homes, by_state = {}, defaultdict(list)
for r in f("NH_ProviderInfo_*.csv"):
    ccn = r["CMS Certification Number (CCN)"].strip()
    st = r["State"].strip()
    flags = (1 if r["Abuse Icon"] == "Y" else 0) | (2 if r["Special Focus Status"] == "SFF" else 0) | \
            (4 if r["Special Focus Status"] == "SFF Candidate" else 0) | (8 if r["Provider Changed Ownership in Last 12 Months"] == "Y" else 0) | \
            (16 if r.get("High Performing Icon") == "Y" else 0)
    h = {
        "n": tc(r["Provider Name"]), "a": tc(r["Provider Address"]), "c": tc(r["City/Town"]), "s": st,
        "z": r["ZIP Code"].strip()[:5].zfill(5), "ph": r["Telephone Number"].strip(), "co": tc(r["County/Parish"]),
        "own": r["Ownership Type"].strip(), "chain": tc(r["Chain Name"]), "chainN": num(r["Number of Facilities in Chain"], int),
        "chainId": r["Chain ID"].strip(),
        "beds": num(r["Number of Certified Beds"], int), "res": num(r["Average Number of Residents per Day"]),
        "since": r["Date First Approved to Provide Medicare and Medicaid Services"][:10],
        "r": [num(r[k], int) for k in ["Overall Rating", "Health Inspection Rating", "Staffing Rating", "QM Rating"]],
        "hrs": num(r["Reported Total Nurse Staffing Hours per Resident per Day"]),
        "rn": num(r["Reported RN Staffing Hours per Resident per Day"]),
        "wk": num(r["Total number of nurse staff hours per resident per day on the weekend"]),
        "to": num(r["Total nursing staff turnover"]), "rnto": num(r["Registered Nurse turnover"]),
        "adm": num(r["Number of administrators who have left the nursing home"], int),
        "fines": num(r["Number of Fines"], int) or 0, "fineAmt": num(r["Total Amount of Fines in Dollars"]) or 0,
        "denials": num(r["Number of Payment Denials"], int) or 0,
        "survey": r["Rating Cycle 1 Standard Survey Health Date"][:10],
        "old": r["Most Recent Health Inspection More Than 2 Years Ago"] == "Y",
        "council": r["With a Resident and Family Council"].strip(), "sprink": r["Automatic Sprinkler Systems in All Required Areas"].strip(),
        "fl": flags, "lat": round(num(r["Latitude"]) or 0, 4), "lon": round(num(r["Longitude"]) or 0, 4),
        "ccrc": r["Continuing Care Retirement Community"] == "Y",
    }
    homes[ccn] = h
    by_state[st].append(ccn)

# --- tags and citations
tags, tag_idx, cats = [], {}, []
cit = defaultdict(list)
STATUS = ["Deficient, Provider has date of correction", "Past Non-Compliance", "Deficient, Provider has plan of correction",
          "Deficient, Provider has no plan of correction", "Waiver has been granted", "No revisit needed"]
for r in f("NH_HealthCitations_*.csv"):
    ccn = r["CMS Certification Number (CCN)"].strip()
    if ccn not in homes:
        continue
    key = r["Deficiency Prefix"] + r["Deficiency Tag Number"]
    if key not in tag_idx:
        cat = r["Deficiency Category"].replace(" Deficiencies", "")
        if cat not in cats:
            cats.append(cat)
        tag_idx[key] = len(tags)
        tags.append([key, cats.index(cat), r["Deficiency Description"].strip()])
    fl = (1 if r["Complaint Deficiency"] == "Y" else 0) | (2 if r["Standard Deficiency"] == "Y" else 0) | \
         (4 if r["Infection Control Inspection Deficiency"] == "Y" else 0)
    st = STATUS.index(r["Deficiency Corrected"]) if r["Deficiency Corrected"] in STATUS else -1
    cit[ccn].append([r["Survey Date"][:10], tag_idx[key], r["Scope Severity Code"], fl, st, r["Correction Date"][:10]])

pen = defaultdict(list)
for r in f("NH_Penalties_*.csv"):
    ccn = r["CMS Certification Number (CCN)"].strip()
    if ccn in homes:
        pen[ccn].append([r["Penalty Date"][:10], r["Penalty Type"], num(r["Fine Amount"]) or 0, num(r["Payment Denial Length in Days"], int) or 0])

# --- ownership (who owns and who runs each home, as reported to Medicare)
def mdy(s):  # "since 05/13/2021" or "05/13/2021" -> "2021-05-13"
    m = re.search(r"(\d\d)/(\d\d)/(\d{4})", s or "")
    return f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else ""

own, own_ind = defaultdict(dict), defaultdict(set)
for r in f("NH_Ownership_*.csv"):
    ccn = r["CMS Certification Number (CCN)"].strip()
    role, kind, name = r["Role played by Owner or Manager in Facility"].upper(), r["Owner Type"], r["Owner Name"].strip()
    if ccn not in homes or not name:
        continue
    code = ("i" if "INDIRECT" in role else "d") if ("OWNERSHIP INTEREST" in role or "PARTNERSHIP INTEREST" in role) else \
           "m" if role == "OPERATIONAL/MANAGERIAL CONTROL" else None
    if not code:
        continue
    if kind != "Organization":
        if code in "di":
            own_ind[ccn].add(name)
        continue
    pct = r["Ownership Percentage"].strip()
    key = (tc(name), code)
    if key not in own[ccn]:
        own[ccn][key] = [key[0], code, pct if pct.endswith("%") else "", mdy(r["Association Date"])]
for ccn, h in homes.items():
    h["ow"] = sorted(own.get(ccn, {}).values(), key=lambda x: ("dim".index(x[1]), x[0]))
    h["owI"] = len(own_ind.get(ccn, ()))

# --- changes of ownership (Medicare-recorded sales of the home's operating license)
chow = defaultdict(list)
for r in f("NH_CHOW.csv", enc="latin-1"):
    ccn = r["CCN - BUYER"].strip()
    if ccn in homes:
        chow[ccn].append([mdy(r["EFFECTIVE DATE"]), tc(r["ORGANIZATION NAME - BUYER"]), tc(r["ORGANIZATION NAME - SELLER"])])
for ccn, h in homes.items():
    h["chow"] = sorted(chow.get(ccn, []), reverse=True)[:5]

# --- chains: Medicare's own averages for each chain
def pnum(x):
    return num((x or "").replace(",", "").replace("$", "").strip())
chains, chain_nat = {}, None
for r in f("NH_Chains.csv"):
    g = lambda k: pnum(r.get(k))
    c = {"n": tc(r["Chain"]), "f": num(r["Number of facilities"], int), "st": num(r["Number of states and territories with operations"], int),
         "sff": num(r["Number of Special Focus Facilities (SFF)"], int), "sffc": num(r["Number of SFF candidates"], int),
         "abuse": g("Percentage of facilities with an abuse icon"),
         "fp": g("Percent of facilities classified as for-profit"), "np": g("Percent of facilities classified as non-profit"),
         "gov": g("Percent of facilities classified as government-owned"),
         "r": [g("Average overall 5-star rating"), g("Average health inspection rating"), g("Average staffing rating"), g("Average quality rating")],
         "hrs": g("Average total nurse hours per resident day"), "to": g("Average total nursing staff turnover percentage"),
         "fines": g("Total number of fines"), "fineAmt": g("Total amount of fines in dollars"), "denials": g("Total number of payment denials")}
    if r["Chain ID"].strip():
        chains[r["Chain ID"].strip()] = c
    elif r["Chain"].strip().lower() == "national":
        chain_nat = c

def med(vals):
    v = [x for x in vals if x is not None]
    return round(statistics.median(v), 2) if v else None

nat = {"hrs": med(h["hrs"] for h in homes.values()), "rn": med(h["rn"] for h in homes.values()),
       "wk": med(h["wk"] for h in homes.values()), "to": med(h["to"] for h in homes.values()),
       "cit": med(sum(1 for c in cit.get(k, []) if True) for k in homes)}

for k in homes:
    cs = cit.get(k, [])
    homes[k]["nc"] = len(cs)
    homes[k]["harm"] = sum(1 for c in cs if c[2] in "GHIJKL")
    homes[k]["ij"] = sum(1 for c in cs if c[2] in "JKL")

idx = []
for k, h in sorted(homes.items(), key=lambda kv: (kv[1]["s"], kv[1]["n"])):
    idx.append([k, h["n"], h["c"], h["s"], h["z"], h["r"][0] or 0, h["lat"], h["lon"], h["fl"], h["nc"], h["harm"], round(h["fineAmt"]), h["beds"] or 0])

proc = next(f("NH_ProviderInfo_*.csv"))["Processing Date"]
json.dump({"asOf": proc, "nat": nat, "cats": cats, "h": idx}, open(os.path.join(OUT, "index.json"), "w"), separators=(",", ":"))
json.dump(tags, open(os.path.join(OUT, "tags.json"), "w"), separators=(",", ":"))
json.dump({"nat": chain_nat, "chains": chains}, open(os.path.join(OUT, "chains.json"), "w"), separators=(",", ":"))
for st, ccns in by_state.items():
    json.dump({"homes": {c: homes[c] for c in ccns}, "cit": {c: sorted(cit.get(c, []), reverse=True) for c in ccns},
               "pen": {c: sorted(pen.get(c, []), reverse=True) for c in ccns}},
              open(os.path.join(OUT, "states", st + ".json"), "w"), separators=(",", ":"))
print(f"{len(homes)} homes, {sum(len(v) for v in cit.values())} citations, {sum(len(v) for v in pen.values())} penalties, {len(tags)} tags, {len(by_state)} states, data {proc}")
print("national medians:", nat)
print(f"ownership for {sum(1 for h in homes.values() if h['ow'] or h['owI'])} homes, {sum(len(v) for v in chow.values())} recorded sales, {len(chains)} chains")
