"""Build site/data/zips.json ({"19971": [lat, lon], ...}) from the Census Gazetteer in raw/gaz/.
Used by the "Homes near me" ZIP fallback. Standard library only."""
import glob, json, os

ROOT = os.path.dirname(os.path.abspath(__file__))
src = glob.glob(os.path.join(ROOT, "raw", "gaz", "*_Gaz_zcta_national.txt"))[0]
out = {}
with open(src, encoding="utf-8") as fh:
    head = [h.strip() for h in fh.readline().split("|")]
    gi, la, lo = head.index("GEOID"), head.index("INTPTLAT"), head.index("INTPTLONG")
    for line in fh:
        p = [x.strip() for x in line.split("|")]
        out[p[gi].zfill(5)] = [round(float(p[la]), 3), round(float(p[lo]), 3)]
json.dump(out, open(os.path.join(ROOT, "site", "data", "zips.json"), "w"), separators=(",", ":"))
print(len(out), "ZIP codes")
