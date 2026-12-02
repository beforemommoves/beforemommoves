"""Before Mom Moves data builder: CMS Nursing Home Provider Data Catalog -> compact JSON.

Inputs (raw/): NH_ProviderInfo_*.csv, NH_HealthCitations_*.csv, NH_Penalties_*.csv
Outputs (site/data/): index.json (all homes, light), tags.json, states/XX.json (detail per state)
"""
import csv, glob, json, os, re, statistics
from collections import defaultdict

RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raw")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site", "data")
os.makedirs(os.path.join(OUT, "states"), exist_ok=True)

def f(path):
    return csv.DictReader(open(glob.glob(os.path.join(RAW, path))[0], encoding="utf-8-sig", errors="replace"))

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
            out.append(w[:1].upper() + w[1:].lower())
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
            (4 if r["Special Focus Status"] == "SFF Candidate" else 0) | (8 if r["Provider Changed Ownership in Last 12 Months"] == "Y" else 0)
    h = {
        "n": tc(r["Provider Name"]), "a": tc(r["Provider Address"]), "c": tc(r["City/Town"]), "s": st,
        "z": r["ZIP Code"].strip()[:5].zfill(5), "ph": r["Telephone Number"].strip(), "co": tc(r["County/Parish"]),
        "own": r["Ownership Type"].strip(), "chain": tc(r["Chain Name"]), "chainN": num(r["Number of Facilities in Chain"], int),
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
for st, ccns in by_state.items():
    json.dump({"homes": {c: homes[c] for c in ccns}, "cit": {c: sorted(cit.get(c, []), reverse=True) for c in ccns},
               "pen": {c: sorted(pen.get(c, []), reverse=True) for c in ccns}},
              open(os.path.join(OUT, "states", st + ".json"), "w"), separators=(",", ":"))
print(f"{len(homes)} homes, {sum(len(v) for v in cit.values())} citations, {sum(len(v) for v in pen.values())} penalties, {len(tags)} tags, {len(by_state)} states, data {proc}")
print("national medians:", nat)
