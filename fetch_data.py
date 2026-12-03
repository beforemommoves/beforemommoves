"""Download the public data Before Mom Moves is built from into raw/.

CMS Provider Data Catalog (public, updated monthly):
  4pq5-n9py  Provider Information        -> NH_ProviderInfo_<Mon><Year>.csv
  r5ix-sfxw  Health Deficiencies         -> NH_HealthCitations_<Mon><Year>.csv
  g6vv-u9sr  Penalties                   -> NH_Penalties_<Mon><Year>.csv
  y2hd-n93e  Ownership                   -> NH_Ownership_<Mon><Year>.csv
CMS data.cms.gov (newest release of each, found through the data.json catalog):
  Skilled Nursing Facility Change of Ownership -> NH_CHOW.csv   (sales since 2016, updated quarterly)
  Nursing Home Chain Performance Measures      -> NH_Chains.csv (Medicare's averages per chain, monthly)
U.S. Census Bureau Gazetteer: ZIP Code Tabulation Areas (for ZIP code search).

Needs Python 3 and curl. Usage: python fetch_data.py
"""
import io, json, os, shutil, subprocess, sys, zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "raw")
CMS = "https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/{}"
DATASETS = {"4pq5-n9py": "NH_ProviderInfo_", "r5ix-sfxw": "NH_HealthCitations_", "g6vv-u9sr": "NH_Penalties_", "y2hd-n93e": "NH_Ownership_"}
CATALOG = "https://data.cms.gov/data.json"
DCMS = {"Skilled Nursing Facility Change of Ownership": "NH_CHOW.csv", "Nursing Home Chain Performance Measures": "NH_Chains.csv"}
# Census publishes a new Gazetteer each year; bump the year when a newer one exists.
GAZ_YEAR = os.environ.get("GAZ_YEAR", "2025")
GAZ = f"https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{GAZ_YEAR}_Gazetteer/{GAZ_YEAR}_Gaz_zcta_national.zip"


def get(url):
    # CMS's web server refuses some download clients (Python's urllib gets HTTP 403), but accepts curl,
    # which GitHub Actions runners and most computers have.
    r = subprocess.run(["curl", "-sSfL", "--retry", "3", "--max-time", "600", url], capture_output=True)
    if r.returncode != 0:
        sys.exit(f"Download failed ({r.returncode}): {url}\n{r.stderr.decode(errors='replace')}")
    return r.stdout


def main():
    os.makedirs(RAW, exist_ok=True)
    for old in os.listdir(RAW):
        if old.startswith(("NH_", "gaz")):
            p = os.path.join(RAW, old)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    modified = {}
    for ds, prefix in DATASETS.items():
        meta = json.loads(get(CMS.format(ds)))
        url = next(d["downloadURL"] for d in meta["distribution"] if d.get("downloadURL", "").endswith(".csv"))
        name = os.path.basename(url)
        if not name.startswith(prefix):
            sys.exit(f"Unexpected file name for {ds}: {name}")
        print(f"{ds}: {name} (modified {meta.get('modified')})")
        open(os.path.join(RAW, name), "wb").write(get(url))
        modified[ds] = meta.get("modified")
    catalog = json.loads(get(CATALOG))["dataset"]
    for title, name in DCMS.items():
        # Each release is its own catalog entry titled "<title> : <date>"; take the newest.
        rel = [d for d in catalog if d.get("title", "").split(" : ")[0].strip() == title]
        if not rel:
            sys.exit(f"Not in the data.cms.gov catalog: {title}")
        newest = max(rel, key=lambda d: d.get("modified", ""))
        url = next(x["downloadURL"] for x in newest["distribution"] if x.get("mediaType") == "text/csv" and x.get("downloadURL"))
        print(f"{title}: {os.path.basename(url)} (modified {newest.get('modified')})")
        open(os.path.join(RAW, name), "wb").write(get(url))
        modified[title] = newest.get("modified")
    z = zipfile.ZipFile(io.BytesIO(get(GAZ)))
    os.makedirs(os.path.join(RAW, "gaz"), exist_ok=True)
    z.extractall(os.path.join(RAW, "gaz"))
    print("Gazetteer:", z.namelist())
    json.dump(modified, open(os.path.join(RAW, "modified.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
