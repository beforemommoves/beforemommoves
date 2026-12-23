"""Before Mom Moves page builder: site/data/*.json -> real, crawlable HTML pages.

Run after build_data.py. Standard library only. Writes:
  site/<st>/index.html                       one page per state (e.g. /de/)
  site/<st>/<city>/index.html                one page per city (e.g. /de/dover/)
  site/<st>/<city>/<home>/index.html         one page per nursing home, full record rendered into the HTML
  site/assets/site.css, site/assets/pages.js shared style (taken from index.html) and a little script
  site/sitemap.xml (+ sitemap-N.xml), site/robots.txt, site/404.html
It also adds each home's page address to site/data/index.json (14th field) so the search page can link to it,
and refreshes the "Nursing homes by state" links in site/index.html between <!--states--> markers.

Set SITE_URL to change the canonical domain (default https://beforemommoves.com).
"""
import hashlib, html, json, os, re, shutil, statistics, unicodedata
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(ROOT, "site")
DATA = os.path.join(SITE, "data")
BASE = os.environ.get("SITE_URL", "https://beforemommoves.com").rstrip("/")
BRAND = "Before Mom Moves"
PAGE = 8  # homes shown before "Show more", per Wes
CONTACT = "hello@beforemommoves.com"  # set up with Cloudflare Email Routing (Wes)
UPDATED = "December 3, 2026"           # last change to the About, Privacy and Terms wording
# Ads stay off until Wes has an AdSense account. Then set these two (repo Settings > Secrets and variables > Actions > Variables).
# Use manual ad units only; leave Google's "Auto ads" off so ads never land inside a home's record or next to a warning.
ADSENSE_CLIENT = os.environ.get("ADSENSE_CLIENT", "").strip()   # e.g. ca-pub-1234567890123456
ADSENSE_SLOT = os.environ.get("ADSENSE_SLOT", "").strip()       # one responsive display unit, used in every spot
ADS_PREVIEW = os.environ.get("ADS_PREVIEW") == "1"             # draws empty labeled boxes where ads will go, for review
ADS_ON = bool(ADSENSE_CLIENT and ADSENSE_SLOT)

STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado", "CT": "Connecticut",
          "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "GU": "Guam", "HI": "Hawaii", "ID": "Idaho",
          "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
          "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska",
          "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
          "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "PR": "Puerto Rico", "RI": "Rhode Island",
          "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
          "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "VI": "U.S. Virgin Islands"}
# These mirror the wording in site/index.html; change both together.
SEV = {**{k: "Potential for minimal harm" for k in "BC"}, **{k: "No actual harm, potential for more than minimal harm" for k in "DEF"},
       **{k: "Actual harm" for k in "GHI"}, **{k: "Immediate jeopardy to resident health or safety" for k in "JKL"}}
SCOPE = {"B": "pattern", "C": "widespread", "D": "isolated", "E": "pattern", "F": "widespread", "G": "isolated", "H": "pattern",
         "I": "widespread", "J": "isolated", "K": "pattern", "L": "widespread"}
STATUS = ["Corrected", "Past non-compliance (already fixed)", "Plan of correction in place", "No plan of correction yet", "Waiver granted", "No revisit needed"]
ASK = {
    "Quality of Life and Care": "How do you make sure each resident’s daily care needs are met, and how quickly do staff answer call lights?",
    "Resident Rights": "How can residents and families raise a concern, and how is it resolved?",
    "Resident Assessment and Care Planning": "How often is a resident’s care plan reviewed, and can our family take part?",
    "Pharmacy Service": "How are medications reviewed and given, and who checks for errors?",
    "Nutrition and Dietary": "Can we see the kitchen and this week’s menu? How do you handle special diets?",
    "Infection Control": "What is your infection prevention plan, and how do you tell families about outbreaks?",
    "Freedom from Abuse, Neglect, and Exploitation": "How do you screen and train staff, and how are reports of abuse or neglect investigated?",
    "Nursing and Physician Services": "How many nurses and aides are on each shift, including nights and weekends?",
    "Administration": "Who runs the home day to day, and how long have they been here?",
    "Environmental": "How are the building, equipment and safety systems maintained?"}
# Printed tour checklist (every home): things to look for and ask, beyond the home's own tailored questions.
LOOK = ["Do staff greet residents by name and knock before going into rooms?",
        "How long do call lights stay on before someone answers?",
        "Does the home look and smell clean, including bathrooms and dining areas?",
        "Are residents up, dressed and doing things, or mostly alone in their rooms?",
        "Is today’s nurse staffing posted where you can see it? Homes must post it every day.",
        "Can you read the home’s most recent inspection report? Homes must make it available."]
TOUR_ASK = ["Who would provide day-to-day care, and how often do staff assignments change?",
            "How do you handle a fall or a change in health, and when do you call the family?",
            "What does the daily rate include, and what costs extra?",
            "Do you accept Medicare and Medicaid? If savings run out, could the resident stay in the same room?",
            "When can family visit, and how do we take part in care plan meetings?"]
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

e = lambda s: html.escape(str(s if s is not None else ""), quote=True)


def fd(d):
    p = str(d or "").split("-")
    return f"{MON[int(p[1]) - 1]} {int(p[2])}, {p[0]}" if len(p) == 3 and p[1].isdigit() and p[2].isdigit() else "Date not listed"


money = lambda n: "${:,}".format(round(n or 0))
pl = lambda n, a, b: a if n == 1 else b


def slug(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    s = re.sub(r"['`.]", "", s)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def med(vals):
    v = [x for x in vals if x is not None]
    return round(statistics.median(v), 2) if v else None


def phone_fmt(p):
    return re.sub(r"^(\d{3})(\d{3})(\d{4})$", r"(\1) \2-\3", p or "")


def dots(n, big=False):
    if not n:
        return '<span class="mini">Not rated</span>'
    sz = ' style="width:16px;height:16px"' if big else ""
    return f'<span class="dots" role="img" aria-label="{n} of 5 stars">' + "".join(f'<i class="{"on" if i <= n else ""}"{sz}></i>' for i in range(1, 6)) + "</span>"


def flag_chips(fl, harm):
    c = []
    if fl & 1: c.append('<span class="chip bad">Abuse citation</span>')
    if fl & 2: c.append('<span class="chip bad">Special Focus Facility</span>')
    if fl & 4: c.append('<span class="chip warn">Special Focus candidate</span>')
    if harm: c.append(f'<span class="chip warn">{harm} harm-level {pl(harm, "citation", "citations")}</span>')
    return "".join(c)


def ld(obj):
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + "</script>"


def write(rel, text):
    p = os.path.join(SITE, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)


# ---------------------------------------------------------------- load
IDX = json.load(open(os.path.join(DATA, "index.json"), encoding="utf-8"))
TAGS = json.load(open(os.path.join(DATA, "tags.json"), encoding="utf-8"))
NAT, CATS, AS_OF = IDX["nat"], IDX["cats"], IDX["asOf"]
rows = [r[:13] for r in IDX["h"]]  # drop any page address from an earlier run
R = {r[0]: dict(zip(["k", "n", "c", "s", "z", "r", "la", "lo", "fl", "nc", "harm", "fine", "beds"], r)) for r in rows}

CH = json.load(open(os.path.join(DATA, "chains.json"), encoding="utf-8"))
SRC = os.path.join(ROOT, "sources")
OMB = json.load(open(os.path.join(SRC, "ombudsman.json"), encoding="utf-8"))
MCARE = json.load(open(os.path.join(SRC, "medicare.json"), encoding="utf-8"))
MCAID = json.load(open(os.path.join(SRC, "medicaid.json"), encoding="utf-8"))
TAGX = json.load(open(os.path.join(ROOT, "content", "tag_explanations.json"), encoding="utf-8"))
CHAINS, CHAIN_NAT = CH["chains"], CH["nat"]

# ---------------------------------------------------------------- addresses
city_homes = defaultdict(list)            # (ST, city-slug) -> [ccn]
for r in R.values():
    city_homes[(r["s"], slug(r["c"]) or "city")].append(r["k"])
city_name = {key: Counter(R[k]["c"] for k in ks).most_common(1)[0][0] for key, ks in city_homes.items()}
PATH = {}
for (st, cs), ks in city_homes.items():
    seen = Counter(slug(R[k]["n"]) or k.lower() for k in ks)
    for k in ks:
        hs = slug(R[k]["n"]) or k.lower()
        if seen[hs] > 1:  # two homes with the same name in one city
            hs = f"{hs}-{k.lower()}"
        PATH[k] = f"/{st.lower()}/{cs}/{hs}/"
        R[k]["u"] = PATH[k]
        R[k]["cs"] = cs
assert len(set(PATH.values())) == len(PATH), "duplicate page addresses"

IDX["h"] = [r + [PATH[r[0]]] for r in rows]
with open(os.path.join(DATA, "index.json"), "w", encoding="utf-8") as fh:
    json.dump(IDX, fh, separators=(",", ":"), ensure_ascii=False)

# ---------------------------------------------------------------- clean old output
GENERATED_DIRS = {"chains", "this-month", "citations", "ombudsman", "paying-for-care", "moving-guide", "how-to-read-an-inspection-report", "nursing-home-staffing", "star-ratings",
    "how-to-choose-a-nursing-home", "nursing-home-fines", "nursing-home-ownership"}
for name in os.listdir(SITE):
    p = os.path.join(SITE, name)
    if (re.fullmatch(r"[a-z]{2}", name) and os.path.isdir(p)) or re.fullmatch(r"sitemap(-\d+)?\.xml", name) or name in GENERATED_DIRS:
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)

# ---------------------------------------------------------------- shared assets
index_html = open(os.path.join(SITE, "index.html"), encoding="utf-8").read()
base_css = re.search(r"<style>(.*?)</style>", index_html, re.S).group(1).strip()
EXTRA_CSS = """
/* ---- generated pages (build_pages.py) ---- */
.top{padding-bottom:0}.top .nav{margin-bottom:clamp(18px,3vw,30px)}
.crumbs ol{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;align-items:center;font-size:15px;color:var(--soft)}
.crumbs li+li::before{content:"›";margin:0 8px;color:var(--soft)}
.crumbs a{color:var(--act);text-underline-offset:3px;display:inline-block;padding:10px 0}
.pg #main{padding-top:clamp(14px,2vw,24px)}
.ph1{font-size:clamp(32px,4.6vw,52px);line-height:1.04;margin:0 0 8px}
.intro{font-size:18px;max-width:64ch;margin:18px 0 0}
.js .book .row.x{display:none}
.vs{max-width:720px}.vs td.n,.vs th.n{width:9em}
.ci[hidden],.visit[hidden]{display:none}
.sq{display:flex;flex-wrap:wrap;gap:8px;max-width:560px;margin-top:22px}
.sq input{flex:1 1 220px;border:1.5px solid var(--line);border-radius:12px;padding:10px 14px;font-size:18px;min-height:52px;background:var(--card)}
.prose{max-width:68ch}.prose h2{font-size:clamp(24px,2.6vw,30px);margin:38px 0 8px}.prose p{margin:0 0 14px}.prose a{color:var(--act);text-underline-offset:3px}.prose ul{padding-left:1.2em}.prose li{margin:0 0 10px}
.ga{max-width:640px}.ga-box{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px 22px;margin:0 0 16px}
.ga-box h2{font-size:clamp(22px,2.4vw,26px);margin:0 0 8px}.ga-box p{margin:0 0 10px}.ga-box ol{margin:0;padding-left:1.3em}.ga-box li{margin:0 0 8px}
.ga-key{display:inline-block;border:1px solid var(--line);background:var(--tint);border-radius:7px;padding:0 7px;font-weight:600;white-space:nowrap}
.ga-icon{vertical-align:-3px}.ga-alt,.ga-note{color:var(--soft);font-size:15px}.ga-hero{display:flex;gap:18px;align-items:center;margin:0 0 22px}
.ga-hero img{width:84px;height:84px;border-radius:19px;flex:none;box-shadow:0 2px 10px rgba(0,0,0,.18)}
.gbtn{border:0;border-radius:12px;background:var(--act);color:var(--actink);font:600 17px/1 Lexend,sans-serif;padding:0 22px;min-height:52px;cursor:pointer}
.gbtn.ghost{background:transparent;color:var(--act);border:1.5px solid var(--act)}.ga-share{display:flex;flex-wrap:wrap;gap:10px;margin-top:6px}
.ga-only,.ga-sam,.ga-other,.ga-mac,.ga-pc{display:none}
.ga[data-mode] .ga-and,.ga[data-mode] .ga-ios{display:none}
.ga[data-mode=installed] .ga-done,.ga[data-mode=inapp] .ga-inapp,.ga[data-mode=desktop] .ga-desk,.ga[data-mode=android] .ga-and,.ga[data-mode=ios] .ga-ios{display:block}
.ga[data-browser=samsung] .ga-sam,.ga[data-browser=chrome] .ga-ios .ga-other,.ga[data-browser=edge] .ga-ios .ga-other,.ga[data-browser=firefox] .ga-ios .ga-other{display:block}
.ga[data-browser=samsung] .ga-chr,.ga[data-browser=chrome] .ga-ios .ga-saf,.ga[data-browser=edge] .ga-ios .ga-saf,.ga[data-browser=firefox] .ga-ios .ga-saf{display:none}
.ga[data-mode=desktop][data-browser=safari] .ga-mac{display:block}.ga[data-mode=desktop].has-prompt .ga-pc{display:block}
.ga.has-prompt .ga-and ol{display:none}
.own .ownr{display:grid;grid-template-columns:minmax(140px,220px) 1fr;gap:4px 18px;padding:12px 0;border-top:1px solid var(--line)}
.own .ownr .k{font-weight:600}.own ul{list-style:none;margin:0;padding:0}.own li{margin:0 0 4px}.own a,.sub a{color:var(--act);text-underline-offset:3px}
@media (max-width:640px){.own .ownr{grid-template-columns:1fr}}
.checklist{display:none}.prbtn{font:inherit}
@media print{
 body{background:#fff!important;color:#000!important}.tray,.acts,.filt,.ad,.navlink,.more,#cmpGo{display:none!important}
 a{color:#000!important}.band{padding:0!important}
 body.print-cl>:not(main),body.print-cl main article,body.print-cl main .ad,body.print-cl main .sec,body.print-cl .crumbs{display:none!important}
 body.print-cl .checklist{display:block;font:12pt/1.4 Lexend,sans-serif;color:#000}
 .checklist h1{font:22pt/1.15 "Young Serif",serif;margin:6pt 0 2pt}.checklist h2{font:14pt "Young Serif",serif;margin:12pt 0 4pt}
 .checklist p{margin:0 0 4pt}.checklist ol,.checklist ul{margin:0;padding-left:18pt}.checklist li{margin:0 0 6pt;break-inside:avoid}
 .checklist i{color:#444;font-size:10pt}.checklist .ln{border-bottom:1px solid #999;height:18pt}
 .checklist .clh{display:flex;justify-content:space-between;font-size:9pt;color:#444;border-bottom:2px solid #4b53c4;padding-bottom:4pt}
 .checklist ul.box{list-style:none;padding-left:0}.checklist ul.box li::before{content:"☐ ";font-size:13pt}
}
.help{margin-top:24px;padding:14px 18px;border-radius:14px;background:var(--tint)}.help a,.helpl a,.tagl a,.ombc a,.calcout a,.rules a{color:var(--act);text-underline-offset:3px}
.helpl,.tagl{list-style:none;margin:0;padding:0}.helpl li,.tagl li{padding:10px 0;border-top:1px solid var(--line)}.tagl a{font-weight:600}
.ombc{overflow-wrap:anywhere;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 20px;margin:20px 0}.omb-ph a{display:inline-flex;align-items:center;min-height:52px;padding:0 22px;border-radius:12px;background:var(--act);color:var(--actink)!important;font-weight:600;text-decoration:none;font-size:19px}
.calc{display:grid;gap:14px;max-width:560px;margin:18px 0}.calc label{display:grid;gap:6px;font-weight:600}.calc input[type=number]{border:1.5px solid var(--line);border-radius:12px;padding:10px 14px;font-size:18px;min-height:52px;background:var(--card);color:var(--ink);max-width:200px}
.calc fieldset{border:1px solid var(--line);border-radius:12px;padding:10px 16px}.calc legend{font-weight:600;padding:0 6px}.calc .chk{display:flex;gap:10px;align-items:flex-start;font-weight:400;min-height:44px;padding:6px 0}.calc .chk input{width:22px;height:22px;flex:none;margin-top:2px;accent-color:var(--act)}
.calcout{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 20px;max-width:640px}.calcout .calcbig{font-size:21px;margin:0 0 8px}.calcout ul{margin:0 0 8px;padding-left:1.2em}
.grid-sev{width:100%;border-collapse:collapse;margin:14px 0 8px}.grid-sev th,.grid-sev td{border-top:1px solid var(--line);padding:12px 8px;text-align:center}
.grid-sev th:first-child{text-align:left;font-weight:600}.grid-sev thead th,.grid-sev thead td{font-weight:600;font-size:15px;border-top:0}.grid-sev .sev{margin:0 auto}
.alert.ok{background:light-dark(#e1f1e8,#16382a);color:light-dark(#1d4a35,#cdeedb);border-left-color:light-dark(#2f7d5a,#6cc79b)}
.nums{width:100%;border-collapse:collapse;margin:14px 0 8px}.nums th,.nums td{border-top:1px solid var(--line);padding:12px 8px;text-align:left;vertical-align:top}
.nums thead th{font-weight:600;font-size:15px;border-top:0}.nums tbody th{font-weight:600}
.samp{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 20px;margin:16px 0}.samp .mini{margin:0 0 10px}
.rules{max-width:68ch;padding-left:1.2em;margin-top:16px}.rules li{margin:0 0 6px}.rules li:empty{display:none}
.sq button{border:0;border-radius:12px;background:var(--act);color:var(--actink);font-weight:600;padding:0 22px;min-height:52px;cursor:pointer;font-size:17px}
"""
CSS = base_css + "\n" + EXTRA_CSS
JS = r"""(()=>{
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const store={get(k){try{return localStorage.getItem(k)}catch(e){return null}},set(k,v){try{localStorage.setItem(k,v)}catch(e){}}};
// Who's moving: ?for= in the link, then the saved choice, then the domain. Changes the site name and the tour heading.
const WHO={mom:['Before Mom Moves','Questions to ask on Mom’s tour'],dad:['Before Dad Moves','Questions to ask on Dad’s tour'],me:['Before My Move','Questions to ask on your tour']};
let w=null;try{w=new URL(location.href).searchParams.get('for')}catch(e){}
if(WHO[w])store.set('bmm-who',w);else w=store.get('bmm-who');
if(!WHO[w]){const h=location.hostname;w=/dad/.test(h)?'dad':/mymove/.test(h)?'me':null}
if(WHO[w]){$$('.brandTxt').forEach(x=>x.textContent=WHO[w][0]);const t=$('[data-tour]');if(t)t.textContent=WHO[w][1];
 document.title=document.title.replace(/Before Mom Moves$/,WHO[w][0])}
// Lists: 8 at a time.
const more=$('#more');if(more){const left=()=>$$('.book .row.x');const lab=()=>{const n=left().length;more.hidden=!n;more.textContent=`Show more homes (${n.toLocaleString()} left)`};
 lab();more.onclick=()=>{left().slice(0,8).forEach(r=>r.classList.remove('x'));lab()}}
// Citation filters on a home's page.
const filt=$('#filt');if(filt)filt.onclick=ev=>{const b=ev.target.closest('button');if(!b)return;for(const x of filt.children)x.setAttribute('aria-pressed',String(x===b));
 const f=b.dataset.f;let any=false;for(const v of $$('.visit')){let n=0;for(const c of v.querySelectorAll('.ci')){const on=f==='all'||c.dataset[f]==='1';c.hidden=!on;if(on)n++}v.hidden=!n;if(n)any=true}
 $('#nomatch').hidden=any};
// Compare (shared with the search page through sessionStorage).
let cmp=[];try{cmp=JSON.parse(sessionStorage.getItem('bmm-cmp')||'[]')}catch(e){}
const save=()=>{try{sessionStorage.setItem('bmm-cmp',JSON.stringify(cmp))}catch(e){}};
function paint(){for(const b of $$('[data-cmp]')){const on=cmp.includes(b.dataset.cmp);b.setAttribute('aria-pressed',String(on));b.textContent=on?'✓ Comparing':'+ Compare'}
 $('#tray').classList.toggle('on',cmp.length>0);$('#trayLbl').textContent=`${cmp.length} of 3 selected`;$('#cmpGo').disabled=cmp.length<2;$('#cmpGo').textContent=cmp.length<2?'Pick one more':'Compare'}
document.addEventListener('click',ev=>{const b=ev.target.closest('[data-cmp]');if(!b)return;const k=b.dataset.cmp,i=cmp.indexOf(k);if(i>=0)cmp.splice(i,1);else{if(cmp.length>=3)cmp.shift();cmp.push(k)}save();paint()});
$('#cmpGo').onclick=()=>{if(cmp.length>=2)location.href='/#compare'};$('#cmpClr').onclick=()=>{cmp=[];save();paint()};
paint();
// Printable tour checklist on a home's page.
for(const b of $$('[data-print]'))b.onclick=()=>{document.body.classList.add('print-cl');window.print()};
addEventListener('afterprint',()=>document.body.classList.remove('print-cl'));
})();
"""
VER = hashlib.sha1((CSS + JS).encode()).hexdigest()[:8]
write("assets/site.css", CSS)
write("assets/pages.js", JS)

LOGO = ('<a class="logo" href="/"><svg viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="9" fill="#4b53c4"/>'
        '<path d="M10 25V14.5a6 6 0 0 1 12 0V25" fill="none" stroke="#fff" stroke-width="2.6"/><circle cx="19" cy="19.5" r="1.4" fill="#f0a830"/>'
        '<path d="M6 25h20" stroke="#f0a830" stroke-width="2.6" stroke-linecap="round"/></svg><span class="brandTxt">Before Mom Moves</span></a>')
TRAY = ('<div class="tray" id="tray" role="region" aria-label="Compare"><span id="trayLbl"></span><button type="button" id="cmpGo">Compare</button>'
        '<button type="button" class="x" id="cmpClr" aria-label="Clear comparison">✕</button></div>')
AD_HEAD = (f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE_CLIENT}" crossorigin="anonymous"></script>'
           if ADS_ON else "")


def ad():
    """One clearly labeled ad space. Only placed between whole sections, never inside a record."""
    if ADS_ON:
        return (f'<aside class="ad" aria-label="Advertisement"><span>Advertisement</span><ins class="adsbygoogle" style="display:block" '
                f'data-ad-client="{ADSENSE_CLIENT}" data-ad-slot="{ADSENSE_SLOT}" data-ad-format="auto" data-full-width-responsive="true"></ins>'
                '<script>(adsbygoogle=window.adsbygoogle||[]).push({})</script></aside>')
    if ADS_PREVIEW:
        return '<aside class="ad preview" aria-label="Advertisement"><span>Advertisement</span><div>Ad space</div></aside>'
    return ""


# Cloudflare Web Analytics: counts visits without cookies. The token is public (it's in every page). Remove to turn off.
ANALYTICS = '<!-- Cloudflare Web Analytics (no cookies) --><script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon=\'{"token": "fac741fbc3bd469b9a542fca6bdea809"}\'></script>'
ORG = {"@type": "Organization", "@id": BASE + "/#org", "name": BRAND, "url": BASE + "/"}


def page(title, desc, path, body, crumbs, extra_ld=(), noindex=False):
    """crumbs: [(name, path or None)]; the last one is the current page."""
    bc = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, **({"item": BASE + p} if p else {})} for i, (n, p) in enumerate(crumbs)]}
    trail = "".join(f'<li><a href="{e(p)}">{e(n)}</a></li>' if i < len(crumbs) - 1 else f'<li aria-current="page">{e(n)}</li>'
                    for i, (n, p) in enumerate(crumbs))
    meta = ('<meta name="robots" content="noindex">' if noindex else
            f'<link rel="canonical" href="{BASE}{path}">\n<meta property="og:type" content="website"><meta property="og:site_name" content="{BRAND}">'
            f'<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{BASE}{path}">')
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="/favicon.ico" sizes="32x32"><link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="/apple-touch-icon.png"><link rel="manifest" href="/site.webmanifest"><meta name="apple-mobile-web-app-title" content="Moving Mom"><meta name="theme-color" content="#f6f5fb" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#14152a" media="(prefers-color-scheme: dark)">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
{meta}
<script>document.documentElement.classList.add('js')</script>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Young+Serif&family=Lexend:wght@400;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/site.css?v={VER}">
{AD_HEAD}
{'' if noindex else ld(bc)}{''.join(ld(x) for x in extra_ld)}
</head>
<body class="pg">
<header class="band top"><div class="wrap">
 <nav class="nav">{LOGO}<a class="navlink" href="/#how">How to read a record</a></nav>
 {f'<nav class="crumbs" aria-label="Breadcrumb"><ol>{trail}</ol></nav>' if len(crumbs) > 1 else ''}
</div></header>
<main class="band" id="main"><div class="wrap">
{body}
</div></main>
<footer class="band"><div class="wrap">
 <p>Source: Centers for Medicare &amp; Medicaid Services (CMS), Nursing Home Provider Data Catalog: Provider Information, Health Deficiencies and Penalties. Data as of {e(fd(AS_OF))}.</p>
 <p><span class="brandTxt">Before Mom Moves</span> is an independent site and is not affiliated with CMS, Medicare or any nursing home. Records are shown as published and may contain errors. This site does not give medical or legal advice. Always confirm details with the facility and on Medicare.gov.</p>
 <p class="flinks"><a href="/">Search all nursing homes</a> · <a href="/#states">Nursing homes by state</a> · <a href="/how-to-choose-a-nursing-home/">How to choose</a> · <a href="/paying-for-care/">Paying for care</a> · <a href="/moving-guide/">Moving guide</a> · <a href="/how-to-read-an-inspection-report/">Reading an inspection report</a> · <a href="/nursing-home-staffing/">Staffing numbers</a> · <a href="/star-ratings/">Star ratings</a> · <a href="/nursing-home-fines/">Fines</a> · <a href="/nursing-home-ownership/">Ownership changes</a> · <a href="/ombudsman/">Who to call</a> · <a href="/citations/">Citations explained</a> · <a href="/chains/">Chains</a> · <a href="/this-month/">What changed this month</a><br><a href="/about/">About</a> · <a href="/privacy/">Privacy</a> · <a href="/terms/">Terms of use</a> · <a href="/app/">Get the app</a></p>
 <p><a class="pmi-badge" href="https://protectmyinterests.org/" title="Protect My Interests: a network of public-records sites">
  <span class="pmi-badge__stamp" aria-hidden="true">P</span>
  <span class="pmi-badge__text">Part of the <b>PROTECT MY INTERESTS</b> network</span>
</a></p>
</div></footer>
{TRAY}
<script src="/assets/pages.js?v={VER}" defer></script>
{ANALYTICS}
</body>
</html>
"""


def home_row(r, i):
    sub = f'{e(r["c"])}, {e(r["s"])} {e(r["z"])}' + (f' · {r["beds"]} beds' if r["beds"] else "")
    chips = flag_chips(r["fl"], r["harm"]) or '<span class="chip ok">No harm-level citations</span>'
    fines = f' · {money(r["fine"])} in fines' if r["fine"] else ""
    return (f'<div class="row{" x" if i >= PAGE else ""}"><div><h3><a class="rowl" href="{e(r["u"])}">{e(r["n"])}</a></h3><div class="sub">{sub}</div></div>'
            f'<div class="c2">{dots(r["r"])}<div class="mini">Medicare rating</div></div>'
            f'<div class="c3"><div class="chips">{chips}</div><div class="mini" style="margin-top:4px">{r["nc"]} {pl(r["nc"], "citation", "citations")} in 3 years{fines}</div></div>'
            f'<button class="cmpbtn" type="button" data-cmp="{e(r["k"])}" aria-pressed="false">+ Compare</button></div>')


def home_list(ks, label):
    hs = sorted((R[k] for k in ks), key=lambda r: (-(r["r"] or 0), r["nc"], r["n"]))
    n = len(hs)
    return (f'<section id="list"><div class="bar"><h2 class="count" style="margin:0">{n:,} nursing {pl(n, "home", "homes")}<span>{e(label)}, sorted by Medicare overall rating</span></h2></div>'
            f'<div class="book">{"".join(home_row(r, i) for i, r in enumerate(hs))}</div>'
            f'<button class="more" id="more" type="button" hidden>Show more homes</button></section>')


pages = 0
sitemap = [("/", AS_OF)]

tag_cites = defaultdict(list)  # tag index -> [(date, severity, ccn)]


def omb_line(st):
    o = OMB["states"].get(st) or {}
    if not o.get("phone") and not o.get("url"):
        return ""
    ph_ = o.get("phone")
    return (f'<p class="help">Something wrong? The {e(STATES.get(st, st))} long-term care ombudsman helps residents and families for free'
            + (f': <a href="tel:{e(re.sub(r"[^0-9]", "", ph_))}">{e(ph_)}</a>' if ph_ else "")
            + f'. <a href="/ombudsman/{st.lower()}/">More about the ombudsman</a></p>')


# Chain page addresses: /chains/<name>/ (Medicare's chain ID added if two chains share a name).
chain_homes = defaultdict(list)
CHAIN_PATH = {}
_cs = Counter(slug(c["n"]) for c in CHAINS.values())
for cid, c in CHAINS.items():
    cs_ = slug(c["n"]) or f"chain-{cid}"
    CHAIN_PATH[cid] = f"/chains/{cs_ if _cs[slug(c['n'])] == 1 else f'{cs_}-{cid}'}/"


def own_section(h, k, st):
    ow, rows = h.get("ow", []), []
    def names(code, cap=8):
        xs = [o for o in ow if o[1] == code]
        out = [f'{e(o[0])}' + (f' ({e(o[2])})' if o[2] else "") + (f'<span class="mini"> · since {e(fd(o[3]))}</span>' if o[3] else "") for o in xs[:cap]]
        if len(xs) > cap:
            out.append(f'<span class="mini">and {len(xs) - cap} more</span>')
        return "".join(f"<li>{x}</li>" for x in out)
    if any(o[1] == "m" for o in ow):
        rows.append(("Operated by", names("m")))
    if any(o[1] == "d" for o in ow):
        rows.append(("Owned by", names("d")))
    if any(o[1] == "i" for o in ow):
        rows.append(("Which is owned, in turn, by", names("i")))
    cid = h.get("chainId")
    if cid and cid in CHAIN_PATH:
        rows.append(("Part of a chain", f'<li><a href="{CHAIN_PATH[cid]}">{e(CHAINS[cid]["n"])}</a><span class="mini"> · {CHAINS[cid]["f"]} homes in {CHAINS[cid]["st"]} {pl(CHAINS[cid]["st"], "state", "states")}</span></li>'))
    if h.get("chow"):
        rows.append(("Changes of ownership", "".join(
            f'<li>{e(fd(d))}: {e(seller) or "previous owner"} to {e(buyer) or "new owner"}</li>' for d, buyer, seller in h["chow"])))
    ind = h.get("owI", 0)
    body = "".join(f'<div class="ownr"><div class="k">{a}</div><ul>{b}</ul></div>' for a, b in rows) if rows else \
        '<p class="mini">Medicare has no ownership details on file for this home.</p>'
    care = f'https://www.medicare.gov/care-compare/details/nursing-home/{k}/?state={st}'
    return (f'<section class="sec own"><h2 style="font-size:30px;margin:0 0 6px">Who owns this home</h2>'
            f'<p class="sub">{e(h["own"]) + ". " if h.get("own") else ""}Owners and operators as the home reported them to Medicare.'
            + (f' Medicare also lists {ind} {pl(ind, "person", "people")} with an ownership stake;' if ind else "")
            + f' <a href="{e(care)}" target="_blank" rel="noopener">see every name on Medicare.gov</a>. Recently sold? See <a href="/nursing-home-ownership/">what to ask when a home changes owners</a>.</p>{body}</section>')

# ---------------------------------------------------------------- home pages
by_state = defaultdict(list)
for k, r in R.items():
    by_state[r["s"]].append(k)

state_detail = {}
for st in sorted(by_state):
    S = json.load(open(os.path.join(DATA, "states", st + ".json"), encoding="utf-8"))
    state_detail[st] = S
    sname = STATES.get(st, st)
    for k in by_state[st]:
        h, cs, ps, r = S["homes"][k], S["cit"].get(k, []), S["pen"].get(k, []), R[k]
        cname, cpath, spath = city_name[(st, r["cs"])], f'/{st.lower()}/{r["cs"]}/', f"/{st.lower()}/"
        ph = phone_fmt(h["ph"])
        harm = sum(1 for c in cs if c[2] in "GHIJKL")
        ij = sum(1 for c in cs if c[2] in "JKL")
        comp = sum(1 for c in cs if c[3] & 1)
        al = []
        if h["fl"] & 1: al.append(("", "Cited for abuse or neglect", "Medicare flags homes cited for abuse or neglect at the harm level or above in the latest inspection cycle, or at the potential-harm level in each of the last two cycles."))
        if h["fl"] & 2: al.append(("", "Special Focus Facility", "Medicare places homes with a history of serious quality problems in its Special Focus Facility program, with more frequent inspections."))
        if h["fl"] & 4: al.append(("w", "Special Focus Facility candidate", "Medicare lists this home as a candidate for its Special Focus Facility program."))
        if h["fl"] & 8: al.append(("w", "Changed ownership in the last 12 months", "Medicare notes this home changed owners within the past year."))
        if h.get("old"): al.append(("w", "Last standard inspection was more than two years ago", "The newest inspection on file is older than Medicare’s usual schedule."))

        if h["fl"] & 16: al.append(("ok", "Medicare’s trophy for high performance", "Medicare gives this to homes with five stars overall, at least three for staffing, and no citation for harm in the latest inspection cycle, among other checks. It is Medicare’s designation, not ours, and it can change. Read the full record too."))

        def cmp_to(v, m, unit):
            if v is None:
                return '<span class="c">Not reported</span>'
            v = round(v, 2)
            rel = "above" if v > m else "below" if v < m else "equal to"
            return f'<div class="c">National median <b>{m}{unit}</b> · {rel} median</div>'

        fact = lambda k_, v, c: f'<div class="fact"><div class="k">{k_}</div><div class="v">{v}</div>{c}</div>'
        by_date = defaultdict(list)
        for c in cs:
            by_date[c[0]].append(c)
        cat_count = Counter(CATS[TAGS[c[1]][1]] for c in cs)
        qs = [(c, n) for c, n in cat_count.most_common(5) if c in ASK]

        visits = []
        for d in sorted(by_date, reverse=True):
            items = by_date[d]
            cis = []
            for c in items:
                t = TAGS[c[1]]
                sc = "j" if c[2] in "JKL" else "g" if c[2] in "GHI" else "d" if c[2] in "DEF" else ""
                meta = (f'{e(SEV.get(c[2], ""))}, {e(SCOPE.get(c[2], ""))} · {e(CATS[t[1]])} · {"Complaint inspection" if c[3] & 1 else "Standard inspection"}'
                        f'{" · Infection control" if c[3] & 4 else ""} · {e(STATUS[c[4]] if 0 <= c[4] < len(STATUS) else "Status not listed")}'
                        f'{" " + e(fd(c[5])) if c[5] else ""} · <a href="/citations/{t[0].lower()}/">Tag {e(t[0])}</a>')
                cis.append(f'<div class="ci" data-harm="{1 if c[2] in "GHIJKL" else 0}" data-comp="{c[3] & 1}"><span class="sev {sc}" title="Severity {e(c[2])}">{e(c[2])}</span>'
                           f'<div class="t">{e(t[2])}</div><div class="m">{meta}</div></div>')
            visits.append(f'<article class="visit"><header>{e(fd(d))}<span>{len(items)} {pl(len(items), "citation", "citations")}</span></header>{"".join(cis)}</article>')

        rating_txt = f'Medicare rates it {h["r"][0]} out of 5 stars overall' if h["r"][0] else "Medicare has not given it an overall star rating"
        intro = (f'{e(h["n"])} is a nursing home in {e(cname)}, {e(sname)}. {rating_txt}. Inspectors wrote {len(cs)} health '
                 f'{pl(len(cs), "citation", "citations")} here in the last three inspection cycles (the national median is {NAT["cit"]:g})'
                 + (f', {harm} of them at the level of actual harm or worse' if harm else ', none at the level of actual harm')
                 + (f'. Medicare fined the home {money(h["fineAmt"])} over that time.' if h["fineAmt"] else '. Medicare has not fined the home in that time.'))
        care = f'https://www.medicare.gov/care-compare/details/nursing-home/{k}/?state={st}'
        maps = "https://www.google.com/maps/search/?api=1&query=" + re.sub(r"[^A-Za-z0-9]+", "+", f'{h["n"]} {h["a"]} {h["c"]} {h["s"]} {h["z"]}').strip("+")
        details = e(h["own"]) + (f' · Part of {e(h["chain"])}' + (f' ({h["chainN"]} homes)' if h["chainN"] else "") if h["chain"] else "") \
            + (f' · {h["beds"]} certified beds' if h["beds"] else "") + (f', about {round(h["res"])} residents a day' if h["res"] else "") \
            + (" · Continuing care retirement community" if h.get("ccrc") else "")
        ratings = "".join(f'<div class="rt"><div class="k">Medicare {n.lower()} rating</div><div class="v"><span style="white-space:nowrap">{f"{v} of 5" if v else "—"}</span> {dots(v, True)}</div></div>'
                          for n, v in [("Overall", h["r"][0]), ("Health inspections", h["r"][1]), ("Staffing", h["r"][2]), ("Quality measures", h["r"][3])])
        pens = "".join(f'<tr><td>{e(fd(p[0]))}</td><td>{"Fine" if p[1] == "Fine" else "Medicare payment denial"}</td><td class="n">{money(p[2]) if p[1] == "Fine" else e(str(p[3]) + " days")}</td></tr>' for p in ps)
        body = f"""<article>
 <div class="rh"><div><h1 class="ph1">{e(h["n"])}</h1><div>{e(h["a"])}, {e(h["c"])}, {e(h["s"])} {e(h["z"])}{f" · {e(ph)}" if ph else ""}</div>
 <div class="mini">{details}</div>
 <div class="acts">{f'<a href="tel:{e(h["ph"])}">Call {e(ph)}</a>' if ph else ""}<a href="{e(maps)}" target="_blank" rel="noopener">Directions</a><a href="{e(care)}" target="_blank" rel="noopener">See it on Medicare.gov</a><button type="button" data-cmp="{e(k)}" class="cmpbtn" aria-pressed="false">+ Compare</button><button type="button" class="prbtn" data-print>Print a tour checklist</button></div></div></div>
 <p class="intro">{intro}</p>
 {('<div class="alerts">' + "".join(f'<div class="alert {w}"><div><b>{e(b)}</b>{e(t)}</div></div>' for w, b, t in al) + "</div>") if al else ""}
 <div class="ratings">{ratings}</div>
 <p class="mini" style="margin:4px 0 8px"><a href="/star-ratings/" style="display:inline-block;padding:12px 0">What these star ratings tell you</a></p>
 <div class="facts">
  {fact("Health citations, last 3 years", len(cs), f'<div class="c">National median <b>{NAT["cit"]:g}</b> · {harm} at harm level or worse · {comp} from complaints</div>')}
  {fact("Fines", money(h["fineAmt"]), f'<div class="c">{h["fines"]} {pl(h["fines"], "fine", "fines")}' + (f' · {h["denials"]} Medicare payment {pl(h["denials"], "denial", "denials")}' if h["denials"] else "") + "</div>")}
  {fact("Nurse staff time per resident per day", f'{h["hrs"]:.2f} hrs' if h["hrs"] is not None else "—", cmp_to(h["hrs"], NAT["hrs"], " hrs"))}
  {fact("Registered nurse time per resident per day", f'{round(h["rn"] * 60)} min' if h["rn"] is not None else "—", '<span class="c">Not reported</span>' if h["rn"] is None else f'<div class="c">National median <b>{round(NAT["rn"] * 60)} min</b></div>')}
  {fact("Nurse staff time on weekends", f'{h["wk"]:.2f} hrs' if h["wk"] is not None else "—", cmp_to(h["wk"], NAT["wk"], " hrs"))}
  {fact("Nursing staff turnover", f'{h["to"]:g}%' if h["to"] is not None else "—", '<span class="c">Not reported</span>' if h["to"] is None else f'<div class="c">National median <b>{NAT["to"]:g}%</b>' + (f' · {h["adm"]} {pl(h["adm"], "administrator", "administrators")} left in the past year' if h["adm"] is not None else "") + "</div>")}
 </div>
 <p class="mini" style="margin:4px 0 0"><a href="/nursing-home-staffing/" style="display:inline-block;padding:12px 0">What these staffing numbers mean</a></p>
 {f'<section class="sec"><h2 class="h3" data-tour style="font-size:30px;margin:0 0 6px">Questions to ask on your tour</h2><p class="sub">Based on the areas where this home was cited most in the last three years.</p><ol class="qs">' + "".join(f'<li><b>{e(ASK[c])}</b><span>{n} {pl(n, "citation", "citations")} in {e(c.lower())}</span></li>' for c, n in qs) + "</ol></section>" if qs else ""}
 <section class="sec"><h2 style="font-size:30px;margin:0 0 6px">Inspection citations</h2><p class="sub">Every health citation from the last three inspection cycles, newest first. Letters show severity; see <a href="/how-to-read-an-inspection-report/">how to read an inspection report</a>.</p>
 <div class="filt" id="filt"><button type="button" data-f="all" aria-pressed="true">All ({len(cs)})</button><button type="button" data-f="harm" aria-pressed="false">Harm or worse ({harm})</button><button type="button" data-f="comp" aria-pressed="false">From complaints ({comp})</button></div>
 <div id="visits">{"".join(visits) if cs else '<p class="mini">No health citations in the last three inspection cycles.</p>'}<p class="mini" id="nomatch" hidden>No citations match this filter.</p></div></section>
 {f'<section class="sec"><h2 style="font-size:30px;margin:0 0 6px">Fines and payment denials</h2><p class="sub">See <a href="/nursing-home-fines/">what nursing home fines mean</a>.</p><div class="scroll"><table><thead><tr><th>Date</th><th>Type</th><th class="n">Amount or length</th></tr></thead><tbody>{pens}</tbody></table></div></section>' if ps else ""}
 {own_section(h, k, st)}
 {omb_line(st)}
 <p class="mini" style="margin-top:28px">Medicare inspection data as of {e(fd(AS_OF))}. Latest standard inspection: {e(fd(h["survey"]))}. Resident and family council: {e(h["council"] or "Not reported")}. Sprinklers in all required areas: {e(h["sprink"] or "Not reported")}. Medicare-certified since {e(fd(h["since"]))}.</p>
 <p style="margin-top:22px"><a href="{cpath}" style="color:var(--act);font-weight:600">← All nursing homes in {e(cname)}, {e(st)}</a></p>
</article>{ad()}
<section class="checklist" aria-hidden="true">
 <div class="clh"><b class="brandTxt">Before Mom Moves</b><span>Tour checklist · beforemommoves.com{PATH[k]}</span></div>
 <h1>{e(h["n"])}</h1><p>{e(h["a"])}, {e(h["c"])}, {e(h["s"])} {e(h["z"])}{f" · {e(ph)}" if ph else ""}</p>
 <p>Medicare ratings (out of 5): overall {h["r"][0] or "—"} · health inspections {h["r"][1] or "—"} · staffing {h["r"][2] or "—"} · quality {h["r"][3] or "—"}</p>
 <p>Record: {len(cs)} health {pl(len(cs), "citation", "citations")} in 3 years ({harm} at harm level or worse) · fines {money(h["fineAmt"])}. Data as of {e(fd(AS_OF))}.</p>
 <p>Tour date: ______________ &nbsp; Spoke with: ______________________________</p>
 {('<h2>Questions based on this home’s record</h2><ol>' + "".join(f'<li>{e(ASK[c])} <i>({n} {pl(n, "citation", "citations")} in {e(c.lower())})</i><div class="ln"></div></li>' for c, n in qs) + '</ol>') if qs else ''}
 <h2>Look for</h2><ul class="box">{"".join(f"<li>{e(x)}</li>" for x in LOOK)}</ul>
 <h2>Also ask</h2><ol>{"".join(f'<li>{e(x)}<div class="ln"></div></li>' for x in TOUR_ASK)}</ol>
 <h2>Notes</h2><div class="ln"></div><div class="ln"></div><div class="ln"></div><div class="ln"></div>
</section>"""
        title = f'{h["n"]}, {h["c"]}, {st}: Inspection Record | {BRAND}'
        desc = (f'{h["n"]} in {h["c"]}, {st}: ' + (f'Medicare overall rating {h["r"][0]} of 5, ' if h["r"][0] else "not rated by Medicare, ")
                + f'{len(cs)} health {pl(len(cs), "citation", "citations")} in 3 years' + (f', {money(h["fineAmt"])} in fines' if h["fineAmt"] else "")
                + ". Staffing, inspection details and questions to ask on a tour.")
        ent = {"@context": "https://schema.org", "@type": "MedicalOrganization", "name": h["n"], "url": BASE + PATH[k],
               "address": {"@type": "PostalAddress", "streetAddress": h["a"], "addressLocality": h["c"], "addressRegion": st, "postalCode": h["z"], "addressCountry": "US"}}
        write(PATH[k].strip("/") + "/index.html",
              page(title, desc, PATH[k], body, [("Home", "/"), (sname, spath), (cname, cpath), (h["n"], PATH[k])], [ent]))
        sitemap.append((PATH[k], AS_OF))
        pages += 1
        for c in cs:
            tag_cites[c[1]].append((c[0], c[2], k))
        if h.get("chainId") in CHAIN_PATH:
            chain_homes[h["chainId"]].append(k)

# ---------------------------------------------------------------- city pages
# Towns with fewer than CITY_MIN homes still get a page (links keep working), but it is marked noindex and left
# out of the sitemap: a one- or two-home list repeats the home's own page and reads as thin content to Google/AdSense.
CITY_MIN = 3
for (st, cs), ks in sorted(city_homes.items()):
    cname, sname, path = city_name[(st, cs)], STATES.get(st, st), f"/{st.lower()}/{cs}/"
    n = len(ks)
    rated = [R[k]["r"] for k in ks if R[k]["r"]]
    intro = (f'Medicare’s inspection records for {"the" if n == 1 else f"all {n}"} nursing {pl(n, "home", "homes")} in {e(cname)}, {e(sname)}, sorted by Medicare’s overall star rating. '
             f'Open a home to see its citations, staffing and fines, and the questions worth asking when you visit.')
    body = (f'<h1 class="ph1">Nursing homes in {e(cname)}, {e(st)}</h1><p class="intro">{intro}</p>'
            f'<div style="margin-top:clamp(24px,3vw,36px)">{home_list(ks, f"in {cname}, {st}")}</div>'
            f'<p style="margin-top:28px"><a href="/{st.lower()}/" style="color:var(--act);font-weight:600">All nursing homes in {e(sname)} →</a></p>' + ad())
    desc = (f'Medicare inspection records for {n} nursing {pl(n, "home", "homes")} in {cname}, {st}: star ratings, citations, staffing and fines'
            + (f'. Medicare ratings here range from {min(rated)} to {max(rated)} stars.' if len(rated) > 1 and min(rated) != max(rated) else "."))
    write(path.strip("/") + "/index.html",
          page(f"Nursing Homes in {cname}, {st}: Inspection Records | {BRAND}", desc, path, body,
               [("Home", "/"), (sname, f"/{st.lower()}/"), (cname, path)], noindex=n < CITY_MIN))
    if n >= CITY_MIN:
        sitemap.append((path, AS_OF))
    pages += 1

# ---------------------------------------------------------------- state pages
def state_help(st):
    sname, o, m = STATES.get(st, st), OMB["states"].get(st) or {}, MCAID["states"].get(st) or {}
    items = []
    if o.get("phone") or o.get("url"):
        items.append(f'<li><b>If something is wrong:</b> the {e(sname)} long-term care ombudsman'
                     + (f', <a href="tel:{e(re.sub(r"[^0-9]", "", o["phone"]))}">{e(o["phone"])}</a>' if o.get("phone") else "")
                     + f'. <a href="/ombudsman/{st.lower()}/">What the ombudsman does</a></li>')
    if m.get("program"):
        items.append(f'<li><b>If savings run out:</b> {e(m["program"])} can pay for long-term nursing home care for people who qualify.'
                     + (f' <a href="{e(m["url"])}" target="_blank" rel="noopener">{e(m["program"])} long-term care</a> ·' if m.get("url") else "")
                     + ' <a href="/paying-for-care/">Paying for care</a></li>')
    items.append('<li><b>Getting ready to move:</b> <a href="/moving-guide/">Moving guide</a> · <a href="/paying-for-care/#medicare">What Medicare pays</a></li>')
    return f'<section class="sec"><h2 style="font-size:30px;margin:0 0 10px">Help in {e(sname)}</h2><ul class="helpl">{"".join(items)}</ul></section>'



nat_hi = sum(1 for r in R.values() if r["r"] >= 4) / len(R)
state_links = []
for st in sorted(by_state, key=lambda s: STATES.get(s, s)):
    S, sname, ks, path = state_detail[st], STATES.get(st, st), by_state[st], f"/{st.lower()}/"
    H = [S["homes"][k] for k in ks]
    n = len(ks)
    sm = {"hrs": med(h["hrs"] for h in H), "rn": med(h["rn"] for h in H), "to": med(h["to"] for h in H),
          "cit": med(len(S["cit"].get(k, [])) for k in ks)}
    hi = sum(1 for k in ks if R[k]["r"] >= 4) / n
    fmt = lambda v, f: "—" if v is None else f(v)
    vs = [("Median nurse staff time per resident per day", fmt(sm["hrs"], lambda v: f"{v:.2f} hrs"), f'{NAT["hrs"]:.2f} hrs'),
          ("Median registered nurse time per resident per day", fmt(sm["rn"], lambda v: f"{round(v * 60)} min"), f'{round(NAT["rn"] * 60)} min'),
          ("Median nursing staff turnover", fmt(sm["to"], lambda v: f"{v:g}%"), f'{NAT["to"]:g}%'),
          ("Median health citations per home, last 3 years", fmt(sm["cit"], lambda v: f"{v:g}"), f'{NAT["cit"]:g}'),
          ("Homes Medicare rates 4 or 5 stars overall", f"{hi:.0%}", f"{nat_hi:.0%}")]
    cities = sorted(((city_name[(st, cs)], cs, len(v)) for (s2, cs), v in city_homes.items() if s2 == st), key=lambda x: x[0])
    body = (f'<h1 class="ph1">Nursing homes in {e(sname)}</h1>'
            f'<p class="intro">Medicare’s inspection records for all {n:,} nursing {pl(n, "home", "homes")} in {e(sname)}, sorted by Medicare’s overall star rating. '
            f'Each home’s page lists its inspection citations, staffing and fines, so you know what to ask before a visit.</p>'
            f'<section class="sec"><h2 style="font-size:30px;margin:0 0 6px">{e(sname)} compared with the nation</h2><p class="sub">Medians across every Medicare-certified nursing home, from Medicare’s own figures.</p>'
            f'<div class="scroll book vs"><table><thead><tr><th></th><th class="n">{e(sname)}</th><th class="n">Nation</th></tr></thead><tbody>'
            + "".join(f'<tr><td>{e(a)}</td><td class="n">{e(b)}</td><td class="n">{e(c)}</td></tr>' for a, b, c in vs)
            + f'</tbody></table></div></section>'
            f'<div class="sec">{home_list(ks, f"in {sname}")}</div>'
            + ad() + state_help(st)
            + f'<section class="sec"><h2 style="font-size:30px;margin:0 0 14px">Nursing homes by city</h2><ul class="cities">'
            + "".join(f'<li><a href="/{st.lower()}/{cs}/">{e(c)}</a> <span>{cnt}</span></li>' for c, cs, cnt in cities) + "</ul></section>")
    desc = (f'Medicare inspection records for all {n:,} nursing homes in {sname}: star ratings, inspection citations, staffing and fines, '
            f'sorted by Medicare rating, with {sname} compared with national medians.')
    write(path.strip("/") + "/index.html",
          page(f"Nursing Homes in {sname}: Ratings and Inspection Records | {BRAND}", desc, path, body, [("Home", "/"), (sname, path)]))
    sitemap.append((path, AS_OF))
    state_links.append(f'<li><a href="{path}">{e(sname)}</a> <span>{n:,}</span></li>')
    pages += 1

# ---------------------------------------------------------------- search page: state links
new_index = re.sub(r"<!--states-->.*?<!--/states-->", lambda m: "<!--states-->" + "".join(state_links) + "<!--/states-->", index_html, flags=re.S)
new_index = re.sub(r"<!--ad-->.*?<!--/ad-->", lambda m: "<!--ad-->" + ad() + "<!--/ad-->", new_index, flags=re.S)
new_index = re.sub(r"<!--adhead-->.*?<!--/adhead-->", lambda m: "<!--adhead-->" + AD_HEAD + "<!--/adhead-->", new_index, flags=re.S)
if new_index != index_html:
    open(os.path.join(SITE, "index.html"), "w", encoding="utf-8").write(new_index)

# ---------------------------------------------------------------- chain pages
def avg(v, f):
    return "—" if v is None else f(v)
chain_index = []
for cid, ks in chain_homes.items():
    c, path = CHAINS[cid], CHAIN_PATH[cid]
    n = len(ks)
    states_ = sorted({R[k]["s"] for k in ks}, key=lambda s_: STATES.get(s_, s_))
    N = CHAIN_NAT or {}
    rows_ = [("Average Medicare overall rating", avg(c["r"][0], lambda v: f"{v:g} of 5"), avg(N.get("r", [None])[0], lambda v: f"{v:g} of 5")),
             ("Average health inspection rating", avg(c["r"][1], lambda v: f"{v:g} of 5"), avg((N.get("r") or [None, None])[1], lambda v: f"{v:g} of 5")),
             ("Average staffing rating", avg(c["r"][2], lambda v: f"{v:g} of 5"), avg((N.get("r") or [None] * 3)[2], lambda v: f"{v:g} of 5")),
             ("Average quality measures rating", avg(c["r"][3], lambda v: f"{v:g} of 5"), avg((N.get("r") or [None] * 4)[3], lambda v: f"{v:g} of 5")),
             ("Average nurse staff time per resident per day", avg(c["hrs"], lambda v: f"{v:.2f} hrs"), avg(N.get("hrs"), lambda v: f"{v:.2f} hrs")),
             ("Average nursing staff turnover", avg(c["to"], lambda v: f"{v:g}%"), avg(N.get("to"), lambda v: f"{v:g}%")),
             ("Homes flagged for abuse or neglect", avg(c["abuse"], lambda v: f"{v:g}%"), avg(N.get("abuse"), lambda v: f"{v:g}%")),
             ("Special Focus Facilities (serious quality problems)", avg(c["sff"], lambda v: f"{v:g}"), avg(N.get("sff"), lambda v: f"{v:g}")),
             ("Fines in the last three years", avg(c["fineAmt"], money) + avg(c["fines"], lambda v: f" ({v:g} fines)"), avg(N.get("fineAmt"), money))]
    body = (f'<h1 class="ph1">{e(c["n"])} nursing homes</h1>'
            f'<p class="intro">Medicare groups {c["f"]:,} nursing {pl(c["f"], "home", "homes")} in {c["st"]} {pl(c["st"], "state", "states")} under {e(c["n"])}. '
            f'Medicare treats homes as a chain when they share owners, officers or the company that manages them. Below are Medicare’s own averages for the chain, then each of its homes.</p>'
            f'<section class="sec"><h2 style="font-size:30px;margin:0 0 6px">Compared with all nursing homes</h2><p class="sub">Averages Medicare publishes for each chain, from its Nursing Home Chain Performance Measures.</p>'
            f'<div class="scroll book vs"><table><thead><tr><th></th><th class="n">This chain</th><th class="n">All homes</th></tr></thead><tbody>'
            + "".join(f'<tr><td>{e(a)}</td><td class="n">{e(b)}</td><td class="n">{e(c_)}</td></tr>' for a, b, c_ in rows_)
            + f'</tbody></table></div></section>'
            f'<div class="sec">{home_list(ks, f"in this chain")}</div>'
            + (f'<p class="mini">Homes in {", ".join(e(STATES.get(s_, s_)) for s_ in states_)}.</p>' if len(states_) > 1 else "")
            + f'<p style="margin-top:22px"><a href="/chains/" style="color:var(--act);font-weight:600">← All nursing home chains</a></p>' + ad())
    desc = (f'{c["n"]}: Medicare inspection records for its {c["f"]:,} nursing {pl(c["f"], "home", "homes")}, with Medicare’s chain averages for ratings, staffing and fines.')
    write(path.strip("/") + "/index.html", page(f'{c["n"]} Nursing Homes: Ratings and Inspection Records | {BRAND}', desc, path, body,
          [("Home", "/"), ("Chains", "/chains/"), (c["n"], path)]))
    sitemap.append((path, AS_OF))
    pages += 1
    chain_index.append((c["n"], path, c["f"]))
chain_index.sort(key=lambda x: x[0].lower())
write("chains/index.html", page(f"Nursing Home Chains: Who Runs Which Homes | {BRAND}",
      f"Every nursing home chain Medicare tracks, {len(chain_index)} in all, with links to each chain’s homes and Medicare’s averages.", "/chains/",
      f'<h1 class="ph1">Nursing home chains</h1><p class="intro">Many nursing homes belong to a chain: a group of homes with shared owners or managers. '
      f'Medicare tracks {len(chain_index)} of them. Open a chain to see Medicare’s averages across its homes and each home’s record.</p>'
      f'<ul class="cities" style="margin-top:28px">' + "".join(f'<li><a href="{p_}">{e(n_)}</a> <span>{f_}</span></li>' for n_, p_, f_ in chain_index) + "</ul>",
      [("Home", "/"), ("Chains", "/chains/")]))
sitemap.append(("/chains/", AS_OF))
pages += 1

# ---------------------------------------------------------------- citation pages (one per tag)
n_homes_all = len(R)
tag_rows = []
for ti, t in enumerate(TAGS):
    key, cat, desc0 = t[0], CATS[t[1]], t[2]
    x = TAGX.get(key) or {}
    cites = sorted(tag_cites.get(ti, []), reverse=True)
    homes_ = {c[2] for c in cites}
    harm_ = sum(1 for c in cites if c[1] in "GHIJKL")
    path = f"/citations/{key.lower()}/"
    title_ = x.get("title") or desc0
    tag_rows.append((cat, title_, key, path, len(cites), len(homes_)))
    recent = []
    seen = set()
    for d, sv, k in cites:
        if k in seen:
            continue
        seen.add(k)
        r = R[k]
        sc = "j" if sv in "JKL" else "g" if sv in "GHI" else "d" if sv in "DEF" else ""
        recent.append(f'<tr><td><a href="{PATH[k]}">{e(r["n"])}</a><div class="mini">{e(r["c"])}, {e(r["s"])}</div></td><td>{e(fd(d))}</td>'
                      f'<td class="n"><span class="sev {sc}" title="Severity {e(sv)}">{e(sv)}</span></td></tr>')
        if len(recent) >= 30:
            break
    stats = (f'In the last three inspection cycles, inspectors cited this rule {len(cites):,} {pl(len(cites), "time", "times")} at {len(homes_):,} '
             f'{pl(len(homes_), "home", "homes")} ({len(homes_) / n_homes_all:.0%} of all homes)'
             + (f', {harm_:,} of them at the level of actual harm or worse.' if harm_ else ', none at the level of actual harm.')) if cites else \
        "Inspectors haven’t cited this rule at any home in the last three inspection cycles."
    body = (f'<article class="prose"><p class="mini">{e(cat)} · Tag {e(key)}</p><h1 class="ph1">{e(title_)}</h1>'
            + (f'<p class="intro">{e(x["what"])}</p>' if x.get("what") else "")
            + f'<p><b>Medicare’s wording:</b> {e(desc0)}</p>'
            + (f'<h2>What a citation can mean</h2><p>{e(x["means"])}</p>' if x.get("means") else "")
            + (f'<h2>A question to ask on a tour</h2><p>{e(x["ask"])}</p>' if x.get("ask") else "")
            + f'<h2>How often it’s cited</h2><p>{stats} A citation’s letter shows how serious it was; see <a href="/how-to-read-an-inspection-report/">how to read an inspection report</a>.</p></article>'
            + (f'<section class="sec"><h2 style="font-size:30px;margin:0 0 6px">Homes cited most recently</h2><p class="sub">The {len(recent)} homes cited for this rule most recently. Open a home to read the full citation in context.</p>'
               f'<div class="scroll book"><table><thead><tr><th>Home</th><th>Inspection</th><th class="n">Severity</th></tr></thead><tbody>{"".join(recent)}</tbody></table></div></section>' if recent else "")
            + f'<p style="margin-top:22px"><a href="/citations/" style="color:var(--act);font-weight:600">← All citation types</a></p>' + ad())
    write(path.strip("/") + "/index.html", page(f"{title_} ({key}): Nursing Home Citation Explained | {BRAND}",
          f"What nursing home citation {key} means, in everyday words: {x.get('what') or desc0}"[:300], path, body,
          [("Home", "/"), ("Citations", "/citations/"), (key, path)]))
    sitemap.append((path, AS_OF))
    pages += 1
by_cat = defaultdict(list)
for row in tag_rows:
    by_cat[row[0]].append(row)
cit_body = (f'<h1 class="ph1">Nursing home citations, explained</h1><p class="intro">When inspectors find that a nursing home didn’t meet a federal rule, they write a citation '
            f'under a tag number. Here is every tag Medicare has used in the last three inspection cycles, in everyday words, grouped by area.</p>'
            + "".join(f'<section class="sec"><h2 style="font-size:28px;margin:0 0 10px">{e(cat)}</h2><ul class="tagl">'
                      + "".join(f'<li><a href="{p_}">{e(t_)}</a> <span class="mini">{e(k_)} · {n_:,} {pl(n_, "citation", "citations")}</span></li>'
                                for _, t_, k_, p_, n_, _h in sorted(rows, key=lambda r_: -r_[4]))
                      + "</ul></section>" for cat, rows in sorted(by_cat.items(), key=lambda kv: -sum(r_[4] for r_ in kv[1]))))
write("citations/index.html", page(f"Nursing Home Citations Explained: Every Inspection Tag | {BRAND}",
      "Every federal nursing home citation tag, explained in everyday words, with how often inspectors cite it and which homes were cited.",
      "/citations/", cit_body, [("Home", "/"), ("Citations", "/citations/")]))
sitemap.append(("/citations/", AS_OF))
pages += 1

# ---------------------------------------------------------------- ombudsman pages (one per state)
OMB_ABOUT = ("A long-term care ombudsman is a free, confidential advocate for people who live in nursing homes and other long-term care, and for their families. "
             "Every state has an ombudsman program under the federal Older Americans Act. Ombudsmen visit homes, listen to concerns, and work with the home to resolve them. "
             "They take the resident’s side, and they won’t act without the resident’s permission.")
OMB_WHEN = ["Care that isn’t being given as planned, such as missed medications, slow help with meals or long waits for call lights.",
            "Concerns about dignity, respect, privacy or a resident’s rights.",
            "A notice that a resident must move out or be discharged, or a transfer you don’t agree with.",
            "Questions about billing, a resident’s money or belongings.",
            "Anything you’ve raised with the home that hasn’t been fixed."]
omb_index = []
for st in sorted(by_state, key=lambda s_: STATES.get(s_, s_)):
    sname, o = STATES.get(st, st), OMB["states"].get(st) or {}
    path = f"/ombudsman/{st.lower()}/"
    contact = []
    if o.get("phone"):
        contact.append(f'<p class="omb-ph"><a href="tel:{e(re.sub(r"[^0-9]", "", o["phone"]))}">Call {e(o["phone"])}</a></p>')
    if o.get("program"):
        contact.append(f'<p><b>{e(o["program"])}</b>' + (f'<br>{e(o["agency"])}' if o.get("agency") else "") + "</p>")
    if o.get("email"):
        contact.append(f'<p>Email: <a href="mailto:{e(o["email"])}">{e(o["email"])}</a></p>')
    if o.get("url"):
        contact.append(f'<p><a href="{e(o["url"])}" target="_blank" rel="noopener">The program’s website</a></p>')
    if o.get("publicNote"):
        contact.append(f'<p class="mini">{e(o["publicNote"])}</p>')
    body = (f'<article class="prose"><h1 class="ph1">Something wrong at a nursing home in {e(sname)}?</h1>'
            f'<p class="intro">Start with the home: the nurse in charge, the social worker or the administrator. If that doesn’t solve it, the {e(sname)} long-term care ombudsman can help, for free.</p>'
            f'<div class="ombc">{"".join(contact)}</div>'
            f'<h2>What an ombudsman does</h2><p>{OMB_ABOUT}</p>'
            f'<h2>When to call</h2><ul>{"".join(f"<li>{e(x)}</li>" for x in OMB_WHEN)}</ul>'
            f'<h2>If someone is in danger</h2><p>Call 911. To report suspected abuse, neglect or exploitation, you can also contact the state agency that inspects nursing homes; the ombudsman can help you reach it.</p>'
            f'<p class="mini">Contact details checked {e(fd(OMB["checked"]))}'
            + (f' against <a href="{e(o["source"])}" target="_blank" rel="noopener">this official source</a>' if o.get("source") else "")
            + '. If a number has changed, please <a href="mailto:' + CONTACT + '">tell us</a>.</p>'
            f'<p><a href="/{st.lower()}/">Nursing homes in {e(sname)}</a> · <a href="/ombudsman/">Ombudsman programs in every state</a></p></article>')
    write(path.strip("/") + "/index.html", page(f"{sname} Long-Term Care Ombudsman: Who to Call About a Nursing Home | {BRAND}",
          f"How to reach the {sname} long-term care ombudsman, a free advocate for nursing home residents and families, and when to call.",
          path, body, [("Home", "/"), ("Ombudsman", "/ombudsman/"), (sname, path)]))
    sitemap.append((path, AS_OF))
    pages += 1
    omb_index.append(f'<li><a href="{path}">{e(sname)}</a>' + (f' <span>{e(o["phone"])}</span>' if o.get("phone") else "") + "</li>")
write("ombudsman/index.html", page(f"Who to Call About a Nursing Home Problem: Ombudsman in Every State | {BRAND}",
      "Every state’s long-term care ombudsman, a free advocate for nursing home residents and families, with phone numbers and when to call.", "/ombudsman/",
      f'<article class="prose"><h1 class="ph1">Something wrong? Who to call</h1><p class="intro">{OMB_ABOUT}</p></article>'
      f'<ul class="cities" style="margin-top:24px">{"".join(omb_index)}</ul>', [("Home", "/"), ("Ombudsman", "/ombudsman/")]))
sitemap.append(("/ombudsman/", AS_OF))
pages += 1

# ---------------------------------------------------------------- paying for care: Medicare calculator + Medicaid by state
MC, MF = MCARE, MCAID["federal"]
RATE = MC["snfCoinsurance"]
mrules = {k_: (v_ or "").replace("SNF", "skilled nursing facility").replace("days 1-20", "days 1 to 20") for k_, v_ in MC.get("rules", {}).items()}
med_rows = "".join(
    f'<tr><td><a href="/{st.lower()}/">{e(STATES.get(st, st))}</a></td><td>'
    + (f'<a href="{e(m.get("url") or m["apply"])}" target="_blank" rel="noopener">{e(m["program"])}</a>' if (m.get("url") or m.get("apply")) and m.get("program") else e(m.get("program") or "—"))
    + f'</td><td>{e(m.get("agency") or "")}</td></tr>'
    for st in sorted(by_state, key=lambda s_: STATES.get(s_, s_)) for m in [MCAID["states"].get(st) or {}])
PAY = f"""
<h1 class="ph1">Paying for nursing home care</h1>
<p class="intro">Most families pay for a nursing home in some mix of three ways: Medicare for a short stay after a hospital visit, Medicaid for long-term care once savings are low, and their own money or long-term care insurance. Here’s how each one works, with {MC["year"]} figures from Medicare.</p>
<section class="sec" id="medicare"><h2 style="font-size:30px;margin:0 0 6px">What will Medicare pay?</h2>
<p class="sub">Medicare Part A covers a short stay in a skilled nursing facility, such as rehab after a hospital stay. It doesn’t cover long-term care.</p>
<form class="calc" id="calc" onsubmit="return false">
 <label>How many days will the stay last?<input id="cDays" type="number" min="1" max="365" value="30" inputmode="numeric"></label>
 <label>Days already used in this benefit period <span class="mini">(usually 0)</span><input id="cUsed" type="number" min="0" max="100" value="0" inputmode="numeric"></label>
 <fieldset><legend>Before the stay</legend>
  <label class="chk"><input id="cHosp" type="checkbox" checked> Admitted to a hospital as an inpatient for at least 3 days in a row</label>
  <label class="chk"><input id="cSkill" type="checkbox" checked> A doctor says daily skilled nursing or therapy is needed</label></fieldset>
</form>
<div class="calcout" id="calcOut" aria-live="polite"><noscript><p>Days 1 to 20: Medicare pays in full. Days 21 to 100: you pay up to ${RATE:,.2f} a day. After day 100: Medicare pays nothing.</p></noscript></div>
<ul class="mini rules">
<li>{e(mrules.get("threeDay") or "")}</li><li>{e(mrules.get("skilled") or "")}</li><li>{e(mrules.get("benefitPeriod") or "")}</li>
<li>{e(mrules.get("custodial") or "")}</li><li>{e(mrules.get("advantage") or "")}</li></ul>
<p class="mini">{MC["year"]} amounts, checked {e(fd(MC["checked"]))}. A Medicare supplement (Medigap) plan may pay the daily coinsurance. <a href="{e(MC["link"])}" target="_blank" rel="noopener">Medicare’s page on skilled nursing facility care</a>.</p>
</section>
<section class="sec prose" id="medicaid"><h2 style="font-size:30px;margin:0 0 6px">When Medicaid pays</h2>
<p>Medicaid is the largest payer of long-term nursing home care. It pays for people whose income and savings are low enough and who need a nursing home’s level of care. Each state runs its own program and sets its own limits, so the details differ from state to state.</p>
<ul>{"".join(f"<li>{e(x)}</li>" for x in MF.get("publicNotes", []))}</ul>
<p>Not every home accepts Medicaid for every bed. Before moving in, ask whether a resident can stay in the same room if their care is later paid by Medicaid. An elder law attorney or your state’s Medicaid office can explain the rules where you live.</p>
</section>
<section class="sec"><h2 style="font-size:30px;margin:0 0 6px">Medicaid programs by state</h2><p class="sub">Each state’s program, linked to its official page on long-term care. Checked {e(fd(MCAID["checked"]))}.</p>
<div class="scroll book"><table><thead><tr><th>State</th><th>Program</th><th>Run by</th></tr></thead><tbody>{med_rows}</tbody></table></div></section>
<p class="mini" style="margin-top:22px">This page explains the general rules. It isn’t legal or financial advice; confirm the details with Medicare, your state Medicaid office or an elder law attorney.</p>
<script>(()=>{{const R={RATE},$=s=>document.getElementById(s),m=n=>'$'+n.toLocaleString('en-US',{{minimumFractionDigits:2,maximumFractionDigits:2}});
function run(){{const days=Math.max(0,Math.min(365,parseInt($('cDays').value)||0)),used=Math.max(0,Math.min(100,parseInt($('cUsed').value)||0));
 const o=$('calcOut');if(!$('cHosp').checked||!$('cSkill').checked){{o.innerHTML='<p class="calcbig">Medicare likely won’t pay for this stay.</p><p>Medicare covers a skilled nursing facility stay only after a qualifying inpatient hospital stay and only while daily skilled care is needed. Long-term custodial care is paid out of pocket, by long-term care insurance or by Medicaid. Some Medicare Advantage plans drop the hospital-stay requirement; check with the plan.</p>';return}}
 let full=0,co=0,none=0;for(let d=used+1;d<=used+days;d++){{if(d<=20)full++;else if(d<=100)co++;else none++}}
 o.innerHTML=`<p class="calcbig">You could owe up to <b>${{m(co*R)}}</b>${{none?` plus the full cost of ${{none}} ${{none==1?'day':'days'}}`:''}}.</p>
 <ul><li><b>${{full}}</b> ${{full==1?'day':'days'}} Medicare pays in full</li><li><b>${{co}}</b> ${{co==1?'day':'days'}} at up to ${{m(R)}} a day coinsurance</li><li><b>${{none}}</b> ${{none==1?'day':'days'}} Medicare doesn’t pay for (after day 100)</li></ul>
 <p class="mini">Medicare pays only while daily skilled care is still needed; many stays end coverage before day 100.</p>`}}
for(const id of ['cDays','cUsed','cHosp','cSkill'])$(id).addEventListener('input',run);run()}})()</script>
"""
write("paying-for-care/index.html", page(f"What Will Medicare Pay for a Nursing Home? Calculator and Medicaid by State | {BRAND}",
      f"How Medicare, Medicaid and your own money pay for nursing home care, with a {MC['year']} Medicare cost calculator and each state’s Medicaid program.",
      "/paying-for-care/", PAY + ad(), [("Home", "/"), ("Paying for care", "/paying-for-care/")]))
sitemap.append(("/paying-for-care/", AS_OF))
pages += 1

# ---------------------------------------------------------------- moving guide
# Rules cited here are federal nursing home requirements (42 CFR Part 483); see sources/README.md.
GUIDE = f"""
<p class="intro">A move into a nursing home is a big day, for the person moving and for everyone helping. This guide covers what to sort out first, what to pack, and what to expect in the first weeks. Take it a piece at a time.</p>
<h2>Paperwork to sort out first</h2>
<ul>
<li><b>Power of attorney for finances.</b> A durable power of attorney lets someone handle bills, benefits and accounts if the person moving can’t. It has to be signed while they can still make that decision, so start early.</li>
<li><b>A health care decision-maker.</b> A health care proxy (sometimes called a health care power of attorney), plus any living will or other advance directive. Bring copies; the home will keep one in the chart.</li>
<li><b>Insurance cards.</b> Medicare, any Medicare Advantage or supplement plan, Medicaid, and long-term care insurance if there is a policy.</li>
<li><b>A current medication list</b> with doses, plus the names and numbers of every doctor and the preferred pharmacy.</li>
<li><b>Medicaid, if savings may run out.</b> Medicaid pays for long-term nursing home care for people who qualify, and most states review money given away or moved in the five years before applying. If Medicaid might be needed, ask the state Medicaid office or an elder law attorney before moving money. Our <a href="/paying-for-care/">guide to paying for care</a> has each state’s program.</li>
</ul>
<h2>Before you sign the admission agreement</h2>
<p>Read it before move-in day if you can, and ask for a copy to keep. Two federal rules are worth knowing:</p>
<ul>
<li>A Medicare- or Medicaid-certified home can’t require a family member to guarantee payment as a condition of admission. If you sign, you can sign as the resident’s representative, using the resident’s own money, without promising to pay from yours.</li>
<li>A home can’t ask a resident to give up their right to Medicare or Medicaid benefits.</li>
</ul>
<p>Ask what the daily rate includes, what costs extra (such as hair care, phone or cable), and how much notice the home gives before rates change.</p>
<h2>What to pack</h2>
<ul>
<li><b>Clothing for about a week,</b> easy to put on and wash: elastic waists, cardigans, non-slip shoes and slippers. Ask how the home labels clothing; many label it for you.</li>
<li><b>Glasses, hearing aids and dentures,</b> each labeled, plus spare batteries and a case for each.</li>
<li><b>Things that make the room feel like home:</b> photos, a favorite blanket or quilt, a small lamp, a calendar and a clock. Ask about space and fire rules before bringing furniture.</li>
<li><b>A phone or tablet with a long charging cord,</b> and a list of family phone numbers written out large.</li>
<li><b>Leave valuables at home.</b> Ask the home to make a written list of what you bring, and keep your own photo of each item.</li>
</ul>
<h2>The first day</h2>
<ul>
<li>Meet the nurse and aides who will provide day-to-day care, and the social worker, who is often the best person to call with questions.</li>
<li>Share a one-page “about me”: preferred name, daily routine, foods, faith, what helps on a hard day, and what they love to talk about.</li>
<li>Make sure the home has the medication list, the advance directive and a family contact who can be reached any time.</li>
</ul>
<h2>The first weeks</h2>
<ul>
<li><b>The care plan.</b> The home must make a starting care plan within 48 hours, finish a full assessment within 14 days, and then write a complete care plan. Ask when the first care plan meeting is; residents and families have a right to take part.</li>
<li><b>Visit at different times,</b> including evenings and a weekend, and get to know the staff by name.</li>
<li><b>Expect a hard stretch.</b> Many people need a few weeks to settle in. Tell the staff what you notice; small changes in routine often help.</li>
<li><b>Know who to call.</b> Start with the nurse or social worker. If a problem isn’t solved, every state has a free long-term care ombudsman who helps residents and families. <a href="/ombudsman/">Find your state’s ombudsman</a>.</li>
</ul>
<h2>Look after yourself, too</h2>
<p>Helping someone move is hard work, and mixed feelings are normal. Ask whether the home has a family council, where relatives meet and share what works. You don’t have to do all of this alone.</p>
<p class="mini">These are general pointers, not legal or medical advice. Rules for admission agreements and care plans come from federal nursing home requirements (42 CFR Part 483). States can add their own.</p>
"""
write("moving-guide/index.html", page(f"Moving Into a Nursing Home: A Checklist for Families | {BRAND}",
      "What to sort out, pack and expect when a parent moves into a nursing home: paperwork, the admission agreement, the first day and the first weeks.",
      "/moving-guide/", f'<article class="prose"><h1 class="ph1">Moving into a nursing home</h1>{GUIDE}</article>{ad()}',
      [("Home", "/"), ("Moving guide", "/moving-guide/")]))
sitemap.append(("/moving-guide/", AS_OF))
pages += 1

# ---------------------------------------------------------------- how to read an inspection report
# Wording lives in content/inspection_guide.html; the {{NUMBERS}} are counted here so they follow each data refresh.
def inspection_guide():
    harm_l, cites, none, with_harm = "GHIJKL", 0, 0, 0
    tag_n, tag_h, kind_n, kind_h, counts, st_med = Counter(), Counter(), Counter(), Counter(), [], {}
    for st, S in state_detail.items():
        ns = []
        for k in S["homes"]:
            cs = S["cit"].get(k, [])
            ns.append(len(cs))
            none += not cs
            with_harm += any(c[2] in harm_l for c in cs)
            for c in cs:
                h_, kind = c[2] in harm_l, c[3] & 1
                tag_n[c[1]] += 1; kind_n[kind] += 1
                tag_h[c[1]] += h_; kind_h[kind] += h_
        cites += sum(ns)
        counts += ns
        if len(ns) >= 100:  # small states swing too much to be a fair example
            st_med[STATES.get(st, st)] = med(ns)
    lo, hi = min(st_med, key=st_med.get), max(st_med, key=st_med.get)
    pct = lambda a, b: f"{100 * a / b:.0f}"
    def tl(counter):
        return "".join(f'<li><a href="/citations/{TAGS[i][0].lower()}/">{e((TAGX.get(TAGS[i][0]) or {}).get("title") or TAGS[i][2])} ({TAGS[i][0]})</a></li>'
                       for i, _ in counter.most_common(3))
    vals = {"CITES": f"{cites:,}", "HOMES": f"{len(counts):,}", "ASOF": fd(AS_OF), "MEDIAN": f"{med(counts):g}", "NONE": f"{none:,}",
            "BELOW": pct(cites - sum(tag_h.values()), cites), "HARMHOMES": pct(with_harm, len(counts)),
            "COMPHARM": pct(kind_h[1], kind_n[1]), "STDHARM": pct(kind_h[0], kind_n[0]),
            "LOWST": lo, "LOWN": f"{st_med[lo]:g}", "HIGHST": hi, "HIGHN": f"{st_med[hi]:g}", "TOP": tl(tag_n), "TOPHARM": tl(tag_h)}
    text = open(os.path.join(ROOT, "content", "inspection_guide.html"), encoding="utf-8").read()
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda m: vals[m.group(1)], text)

path = "/how-to-read-an-inspection-report/"
write(path.strip("/") + "/index.html", page(f"How to Read a Nursing Home Inspection Report | {BRAND}",
      "What the citations and letters in a nursing home inspection report mean, what to look at first, how to find the full report, and what to ask the home.",
      path, f'<article class="prose"><h1 class="ph1">How to read a nursing home inspection report</h1>{inspection_guide()}</article>{ad()}',
      [("Home", "/"), ("How to read an inspection report", path)]))
sitemap.append((path, AS_OF))
pages += 1

# ---------------------------------------------------------------- what staffing numbers mean
# Wording lives in content/staffing_guide.html; the {{NUMBERS}} are counted here so they follow each data refresh.
def staffing_guide():
    from statistics import quantiles
    rows = [(st, h, any(c[2] in "GHIJKL" for c in S["cit"].get(k, []))) for st, S in state_detail.items() for k, h in S["homes"].items()]
    vals = lambda key: [h[key] for _, h, _ in rows if h[key] is not None]
    quart = lambda key: quantiles(vals(key), n=4)
    hrs, rn, wk, to = quart("hrs"), [x * 60 for x in quart("rn")], quart("wk"), quart("to")
    by_st = defaultdict(list)
    for st, h, _ in rows:
        if h["hrs"] is not None:
            by_st[STATES.get(st, st)].append(h["hrs"])
    st_med = {n: med(v) for n, v in by_st.items() if len(v) >= 100}
    lo, hi = min(st_med, key=st_med.get), max(st_med, key=st_med.get)
    def harm_share(lo_beds, hi_beds):  # % of homes with a harm-level citation: lowest and highest turnover quarters
        z = sorted(((h["to"], harm) for _, h, harm in rows if h["to"] is not None and lo_beds < (h["beds"] or 0) <= hi_beds), key=lambda x: x[0])
        q = len(z) // 4
        return [100 * sum(x[1] for x in part) / q for part in (z[:q], z[-q:])]
    low, high = harm_share(-1, 10 ** 6)
    same = all(b > a for a, b in (harm_share(-1, 80), harm_share(80, 120), harm_share(120, 10 ** 6)))
    drops = [(h["hrs"] - h["wk"]) / h["hrs"] for _, h, _ in rows if h["hrs"] and h["wk"] is not None]
    adm = vals("adm")
    v = {"ASOF": fd(AS_OF), "HRS": f"{hrs[1]:.1f}", "HRSLO": f"{hrs[0]:.1f}", "HRSHI": f"{hrs[2]:.1f}",
         "RN": f"{rn[1]:.0f}", "RNLO": f"{rn[0]:.0f}", "RNHI": f"{rn[2]:.0f}", "WK": f"{wk[1]:.1f}", "WKLO": f"{wk[0]:.1f}", "WKHI": f"{wk[2]:.1f}",
         "TO": f"{to[1]:.0f}", "TOLO": f"{to[0]:.0f}", "TOHI": f"{to[2]:.0f}", "HIGHST": hi, "HIGHN": f"{st_med[hi]:.1f}", "LOWST": lo, "LOWN": f"{st_med[lo]:.1f}",
         "HARMLO": f"{low:.0f}", "HARMHI": f"{high:.0f}", "SIZES": " The same pattern showed up in small, medium and large homes." if same else "",
         "ADM": f"{100 * sum(x >= 2 for x in adm) / len(adm):.0f}", "DROP": f"{100 * med(drops):.0f}", "BIGDROP": f"{100 * sum(x >= .2 for x in drops) / len(drops):.0f}"}
    text = open(os.path.join(ROOT, "content", "staffing_guide.html"), encoding="utf-8").read()
    if high < low + 5:  # leave the comparison out if a data refresh ever stops supporting it
        text = re.sub(r"<p>We compared turnover.*?</p>\n", "", text)
        print("NOTE: staffing guide left out its turnover comparison; the data no longer supports it")
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda m: v[m.group(1)], text)

path = "/nursing-home-staffing/"
write(path.strip("/") + "/index.html", page(f"What Nursing Home Staffing Numbers Really Mean | {BRAND}",
      "What nursing hours per resident, weekend staffing and staff turnover mean, what is typical, and what to ask and look for when you visit a nursing home.",
      path, f'<article class="prose"><h1 class="ph1">What nursing home staffing numbers really mean</h1>{staffing_guide()}</article>{ad()}',
      [("Home", "/"), ("What staffing numbers mean", path)]))
sitemap.append((path, AS_OF))
pages += 1

# ---------------------------------------------------------------- what star ratings tell you
# Wording lives in content/star_guide.html; the {{NUMBERS}} are counted here so they follow each data refresh.
def star_guide():
    rows = [(st, h, len(S["cit"].get(k, [])), any(c[2] in "GHIJKL" for c in S["cit"].get(k, [])))
            for st, S in state_detail.items() for k, h in S["homes"].items()]
    pct = lambda part, whole: f"{100 * part / whole:.0f}"
    five = lambda i: pct(sum(h["r"][i] == 5 for _, h, _, _ in rows), len(rows))
    rated = [h["r"] for _, h, _, _ in rows if all(h["r"])]
    def formula(insp, staff, qual):  # Medicare's published steps
        o = min(5, max(1, insp + (1 if staff == 5 and staff > insp else -1 if staff == 1 else 0)))
        o = min(5, max(1, o + (1 if qual == 5 else -1 if qual == 1 else 0)))
        return min(o, 2) if insp == 1 else o
    table = ""
    for n in (5, 4, 3, 2, 1):
        g = [x for x in rows if x[1]["r"][0] == n]
        table += (f'<tr><th scope="row">{n} {pl(n, "star", "stars")}</th><td>{med(x[2] for x in g):g}</td><td>{pct(sum(x[3] for x in g), len(g))} in 100</td>'
                  f'<td>{med(x[1]["to"] for x in g):.0f}%</td></tr>')
    top = [x for x in rows if x[1]["r"][0] == 5]
    q5, four = [r for r in rated if r[3] == 5], [r for r in rated if r[0] == 4]
    by_st = defaultdict(list)
    for st, h, n, _ in rows:
        if h["r"][1] == 4:
            by_st[STATES.get(st, st)].append(n)
    st_med = {n: med(v) for n, v in by_st.items() if len(v) >= 20}
    lo, hi = min(st_med, key=st_med.get), max(st_med, key=st_med.get)
    v = {"ASOF": fd(AS_OF), "RATED": f"{len(rated):,}", "FIVEO": five(0), "FIVEI": five(1), "FIVES": five(2), "FIVEQ": five(3), "BYSTAR": table,
         "QLOW": pct(sum(r[1] <= 2 for r in q5), len(q5)), "FOURLOW": pct(sum(r[1] <= 3 for r in four), len(four)),
         "TROPHY": f"{sum(h['fl'] & 16 > 0 for _, h, _, _ in rows):,}", "TROPHYHARM": pct(sum(x[3] for x in rows if x[1]["fl"] & 16), max(1, sum(x[1]["fl"] & 16 > 0 for x in rows))),
         "FIVEHARM": pct(sum(x[3] for x in top), len(top)), "LOWST": lo, "LOWN": f"{st_med[lo]:g}", "HIGHST": hi, "HIGHN": f"{st_med[hi]:g}"}
    text = open(os.path.join(ROOT, "content", "star_guide.html"), encoding="utf-8").read()
    if v["TROPHY"] == "0":  # data file without the trophy column
        text = re.sub(r" <!--count-->.*?<!--/count-->", "", text)
    if any(formula(*r[1:]) != r[0] for r in rated):  # Medicare may have changed its method
        text = re.sub(r"<p>We ran this formula.*?</p>\n", "", text)
        print("NOTE: Medicare's overall stars no longer match the formula in content/star_guide.html; check whether the method changed")
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda m: v[m.group(1)], text)

path = "/star-ratings/"
write(path.strip("/") + "/index.html", page(f"What Medicare’s Nursing Home Star Ratings Really Tell You | {BRAND}",
      "How Medicare’s nursing home star ratings are worked out, why the inspection star matters most, what the abuse icon means, and what stars leave out.",
      path, f'<article class="prose"><h1 class="ph1">What Medicare’s nursing home star ratings really tell you</h1>{star_guide()}</article>{ad()}',
      [("Home", "/"), ("What star ratings tell you", path)]))
sitemap.append((path, AS_OF))
pages += 1

# ---------------------------------------------------------------- choosing, fines and ownership guides
# Wording lives in content/*_guide.html; the {{NUMBERS}} are counted here so they follow each data refresh.
G_ROWS = [(k, st, h, S["cit"].get(k, []), S["pen"].get(k, [])) for st, S in state_detail.items() for k, h in S["homes"].items()]
g_harm = lambda x: any(c[2] in "GHIJKL" for c in x[3])
g_pct = lambda part, whole: f"{100 * part / whole:.0f}"
g_share = lambda rows, test: g_pct(sum(1 for x in rows if test(x)), len(rows))

def choosing_numbers():
    import math
    pts, grid = [(x[2]["r"][0] or 0, x[2]["lat"], x[2]["lon"]) for x in G_ROWS if x[2]["lat"] and x[2]["lon"]], defaultdict(list)
    for i, (_, a, o) in enumerate(pts):
        grid[(int(a // .25), int(o // .25))].append(i)
    def near(i, miles=10):
        _, a, o = pts[i]
        c = math.cos(math.radians(a)); dy, dx = miles / 69, miles / (69 * c)
        return [pts[j][0] for y in range(int((a - dy) // .25), int((a + dy) // .25) + 1) for x in range(int((o - dx) // .25), int((o + dx) // .25) + 1)
                for j in grid.get((y, x), ()) if j != i and ((pts[j][1] - a) * 69) ** 2 + ((pts[j][2] - o) * 69 * c) ** 2 <= miles * miles]
    around = [(pts[i][0], near(i)) for i in range(len(pts))]
    low = [n for r, n in around if r in (1, 2)]
    return {"NEARBY": f"{med(len(n) for _, n in around):g}", "BETTER": g_pct(sum(any(r >= 4 for r in n) for n in low), len(low)),
            "ALONE": g_pct(sum(not n for _, n in around), len(around))}

def fines_numbers():
    fined = [x for x in G_ROWS if x[2]["fines"]]
    harmed = [x for x in G_ROWS if g_harm(x)]
    fines = [p[2] for x in G_ROWS for p in x[4] if p[1] == "Fine"]
    days = [p[3] for x in G_ROWS for p in x[4] if p[1] != "Fine" and p[3]]
    by_st = defaultdict(list)
    for x in G_ROWS:
        by_st[STATES.get(x[1], x[1])].append(x[2]["fines"] > 0)
    share = {n: 100 * sum(v) / len(v) for n, v in by_st.items() if len(v) >= 100}
    lo, hi = min(share, key=share.get), max(share, key=share.get)
    return {"FINED": g_pct(len(fined), len(G_ROWS)), "MIDFINE": f"{round(med(fines), -2):,.0f}", "MIDTOTAL": f"{round(med(x[2]['fineAmt'] for x in fined), -3):,.0f}",
            "BIG": f"{sum(x[2]['fineAmt'] >= 100000 for x in fined):,}", "TOTAL": f"{sum(fines) / 1e6:,.0f}", "FINEDHARM": g_share(fined, g_harm),
            "NOFINE": g_share(harmed, lambda x: not x[2]["fines"]), "HIGHST": hi, "HIGHF": f"{share[hi]:.0f}", "LOWST": lo, "LOWF": f"{share[lo]:.0f}",
            "DENIED": f"{sum(x[2]['denials'] > 0 for x in G_ROWS):,}", "DENDAYS": f"{med(days):.0f}"}

def ownership_numbers():
    since = f"{int(AS_OF[:4]) - 3}{AS_OF[4:]}"
    recent = [x for x in G_ROWS if x[2]["chow"] and x[2]["chow"][0][0] >= since]
    ids = {x[0] for x in recent}
    other = [x for x in G_ROWS if x[0] not in ids]
    low, turn = lambda x: x[2]["r"][0] in (1, 2), lambda rows: f"{med(x[2]['to'] for x in rows):.0f}"
    types = ""
    for name, label in (("For profit", "For-profit"), ("Non profit", "Nonprofit"), ("Government", "Government")):
        g = [x for x in G_ROWS if x[2]["own"].startswith(name)]
        types += (f'<tr><th scope="row">{label}</th><td>{g_pct(len(g), len(G_ROWS))} in 100</td><td>{med(x[2]["hrs"] for x in g):.1f}</td><td>{med(len(x[3]) for x in g):g}</td></tr>')
    return {"SOLD": g_share(G_ROWS, lambda x: x[2]["chow"]), "RECENT": f"{len(recent):,}", "RLOW": g_share(recent, low), "OLOW": g_share(other, low),
            "RHARM": g_share(recent, g_harm), "OHARM": g_share(other, g_harm), "RTO": turn(recent), "OTO": turn(other), "TYPES": types}

for path, src, numbers, h1, crumb, desc in [
    ("/how-to-choose-a-nursing-home/", "choosing_guide.html", choosing_numbers, "How to choose a nursing home, step by step", "How to choose a nursing home",
     "Seven steps for choosing a nursing home, even when time is short: your rights at the hospital, what to check in a home’s record, and what to look for on a visit."),
    ("/nursing-home-fines/", "fines_guide.html", fines_numbers, "What nursing home fines mean", "What fines mean",
     "Why nursing homes are fined, what a typical fine is, why no fine doesn’t mean no serious problem, and what a Medicare payment denial means for families."),
    ("/nursing-home-ownership/", "ownership_guide.html", ownership_numbers, "When a nursing home changes owners", "When a home changes owners",
     "How to find out who owns and runs a nursing home, what the records show after a sale, and your parent’s rights if their home is sold."),
]:
    v = {"ASOF": fd(AS_OF), **numbers()}
    text = open(os.path.join(ROOT, "content", src), encoding="utf-8").read()
    text = re.sub(r"\{\{([A-Z]+)\}\}", lambda m: v[m.group(1)], text)
    write(path.strip("/") + "/index.html", page(f"{h1[0].upper() + h1[1:]} | {BRAND}", desc, path,
          f'<article class="prose"><h1 class="ph1">{h1}</h1>{text}</article>{ad()}', [("Home", "/"), (crumb, path)]))
    sitemap.append((path, AS_OF))
    pages += 1

# ---------------------------------------------------------------- About, Privacy, Terms
mail = f'<a href="mailto:{CONTACT}">{CONTACT}</a>'
n_homes = f"{len(R):,}"
ads_now = ADS_ON or ADS_PREVIEW
INFO = {
"about": ("About", f"Who runs {BRAND}, where its nursing home records come from, and how the site pays for itself.", f"""
<h2>What this site is</h2>
<p>{BRAND} puts Medicare’s inspection record for every Medicare- and Medicaid-certified nursing home in the United States on one page per home: star ratings, inspection citations, staffing, fines and payment denials. That is {n_homes} homes today. The site also speaks as Before Dad Moves and Before My Move, depending on who is moving.</p>
<p>It is meant for families choosing a nursing home for a parent, and for people choosing for themselves. A record will not tell you everything about a home, but it tells you what to ask and what to look for when you visit.</p>
<h2>Who runs it</h2>
<p>{BRAND} is run by Wesley T. Stefanick, who also publishes <a href="https://thekitchensnitches.com">Kitchen Snitches</a>, a search site for Delaware restaurant inspections.</p>
<h2>Where the records come from</h2>
<p>Every record comes from the Centers for Medicare &amp; Medicaid Services (CMS) Provider Data Catalog: the Provider Information, Health Deficiencies and Penalties files. State inspectors carry out the inspections for Medicare, and CMS publishes the results, usually once a month. {BRAND} checks for new files every week, so new records appear here within days of Medicare releasing them. The records shown now are dated {e(fd(AS_OF))}.</p>
<p>ZIP code locations for “Homes near me” come from the U.S. Census Bureau’s Gazetteer files.</p>
<h2>What we don’t do</h2>
<p>The 1 to 5 star ratings are Medicare’s own. We do not create our own score, grade or ranking. We sort and explain the records; we do not edit them or comment on individual homes. A count of citations is not a safety rating, so read the descriptions for context, and visit in person.</p>
<h2>How the site makes money</h2>
<p>{BRAND} is free to use. {"It is paid for by advertising." if ads_now else "It will be paid for by advertising."} Ads are labeled “Advertisement,” kept out of each home’s record and away from Medicare’s warnings, and never made to look like part of a record.</p>
<p>In the future we may also link to services families often need during a move, such as elder law attorneys or home care agencies, and we may be paid if you use them. When a link could earn us money, we will say so right next to it and list the arrangement on this page.</p>
<p>Nursing homes cannot pay to change their record, their place in a list, or what this site says about them.</p>
<h2>Corrections</h2>
<p>We publish Medicare’s data as it is released. If an inspection record is wrong, the nursing home can raise it with its state survey agency, which inspects homes for Medicare. Corrections Medicare publishes appear here after our next weekly update. If you spot a mistake that we made, such as a wrong address or a broken page, please tell us.</p>
<h2>Contact</h2>
<p>Questions, tips or feedback: {mail}.</p>
"""),
"privacy": ("Privacy policy", f"What {BRAND} collects (very little), how location is used, and how ads and cookies work on this site.", f"""
<p class="mini">Last updated {UPDATED}.</p>
<p>{BRAND} does not ask you to create an account and does not collect your name, email address or other personal information.</p>
<h2>Your choices, saved in your own browser</h2>
<p>The site remembers who is moving (Mom, Dad or you) and the last state you picked, using your browser’s own storage, so the site greets you the same way next time. The homes you choose to compare are kept only until you close the tab. None of this is sent to us.</p>
<h2>Your location</h2>
<p>If you tap “Homes near me,” your browser asks whether to share your location. {BRAND} uses it only inside your browser to sort homes by distance; it is never sent to us or stored. If you type a ZIP code instead, the same applies: the lookup happens in your browser.</p>
<p>So the first list you see can start with your own state, the site asks a Cloudflare service which state and city your internet connection appears to be in. That rough estimate comes back to your browser for that visit only. {BRAND} does not store it.</p>
<h2>Advertising and cookies</h2>
{"<p>This site shows ads from Google and its partners. They" if ads_now else "<p>We plan to show ads on this site. When we do, ads will come from Google and its partners, who"} may use cookies and similar technologies to show ads based on your visits to this and other websites. You can learn how Google uses this information at <a href="https://policies.google.com/technologies/partner-sites">policies.google.com/technologies/partner-sites</a> and manage ad personalization at <a href="https://myadcenter.google.com/">myadcenter.google.com</a>. Visitors in places with consent or opt-out rules, including the European Economic Area, the United Kingdom and several U.S. states, {"are" if ads_now else "will be"} asked for their choice on their first visit.</p>
<h2>Services that deliver the site</h2>
<p>The site is hosted on GitHub Pages; its domain names and the location helper run on Cloudflare. Like any web host, they process your internet address to deliver pages and to protect against abuse. The site’s fonts come from Google Fonts, so your browser requests them from Google. {BRAND} counts visits with Cloudflare Web Analytics, which doesn’t use cookies or track you across other sites; it tells us which pages are read, roughly where visitors are and what kind of device they use, but not who they are.</p>
<h2>Links to other sites</h2>
<p>Home pages link to Medicare.gov and Google Maps. Those sites have their own privacy policies.</p>
<h2>Children</h2>
<p>This site is not meant for children under 13, and we do not knowingly collect information from them.</p>
<h2>Changes and contact</h2>
<p>If this policy changes, we will update this page and the date at the top. Questions can be sent to {mail}.</p>
"""),
"terms": ("Terms of use", f"The terms for using {BRAND}: where the information comes from, its limits, and what the site is not.", f"""
<p class="mini">Last updated {UPDATED}.</p>
<p>By using {BRAND} you agree to these terms. They are short, and they are mostly about what the site can and can’t tell you.</p>
<h2>Information, not advice</h2>
<p>{BRAND} shares public inspection records to help you prepare for a decision. It does not give medical, legal or financial advice, and it does not recommend, endorse or rate any nursing home. Talk with the people involved in your family member’s care, and visit any home you are considering.</p>
<h2>Where the records come from, and their limits</h2>
<p>Records come from Medicare (the Centers for Medicare &amp; Medicaid Services) and are shown as Medicare publishes them. They can be out of date, incomplete or wrong, and they describe past inspections, not how a home is today. Always confirm details with the home and on <a href="https://www.medicare.gov/care-compare/">Medicare.gov</a>.</p>
<p>{BRAND} is independent. It is not affiliated with Medicare, CMS, any state agency or any nursing home. The star ratings are Medicare’s.</p>
<h2>Using what you find here</h2>
<p>You are welcome to share links to any page and to quote records. The records themselves are U.S. government works. The site’s own writing and design belong to {BRAND}; please don’t copy whole pages or the site’s design.</p>
<p>Please don’t try to disrupt the site or copy it in bulk with automated tools. Medicare offers the same data for download at <a href="https://data.cms.gov/provider-data/">data.cms.gov</a>.</p>
<h2>Ads and links to other sites</h2>
<p>The site carries ads and links to other websites. We don’t control those sites and aren’t responsible for their content or offers. If we are ever paid for a link, we will say so next to it, as described on our <a href="/about/">About page</a>.</p>
<h2>No warranty</h2>
<p>The site is provided as is, without warranties of any kind. To the fullest extent the law allows, {BRAND} and the people who run it are not liable for any loss or harm that comes from using the site or relying on its information.</p>
<h2>Changes and contact</h2>
<p>We may update these terms; the date at the top shows the latest version. Questions can be sent to {mail}.</p>
"""),
}
for slug_, (h1, desc, body) in INFO.items():
    path = f"/{slug_}/"
    write(f"{slug_}/index.html", page(f"{h1} | {BRAND}", desc, path,
          f'<article class="prose"><h1 class="ph1">{e(h1)}</h1>{body}</article>', [("Home", "/"), (h1, path)]))
    sitemap.append((path, AS_OF))
    pages += 1

# ---------------------------------------------------------------- /app/: "Get the app" (not in the sitemap)
APP_URL = BASE + "/app/"
SHARE_SVG = ('<svg class="ga-icon" viewBox="0 0 20 24" width="16" height="19" role="img" aria-label="Share button">'
             '<path d="M10 2v13M5.5 6.5 10 2l4.5 4.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
             '<path d="M6.5 10H3.5v12h13V10h-3" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>')
K = lambda t: f'<b class="ga-key">{t}</b>'
INSTALL_BTN = '<p class="ga-install" hidden><button type="button" class="gbtn ga-install">Add to home screen</button></p>'
app_body = f"""
<div class="ga-hero"><img src="/apple-touch-icon.png" alt="" width="84" height="84"><div>
<h1 class="ph1">Get the app</h1>
<p class="intro" style="margin-top:6px">Put <span class="brandTxt">Before Mom Moves</span> on your home screen. One tap opens any nursing home’s Medicare record, no app store needed.</p></div></div>
<div class="ga" id="ga" data-url="{APP_URL}">
<section class="ga-box ga-only ga-done" aria-live="polite"><h2>You’re all set</h2>
 <p>The app is on your home screen. Tap its icon any time to look up a nursing home.</p><p><a href="/">Search nursing homes</a> · <a href="/#states">Browse by state</a></p></section>
<section class="ga-box ga-only ga-inapp"><h2>Open this page in your browser first</h2>
 <p>You’re reading this inside <span id="gaInApp">another app</span>, which can’t add icons to your home screen. Tap the menu ({K("⋯")} or {K("⋮")}) and choose {K("Open in browser")} (it may say {K("Open in Safari")} or {K("Open in Chrome")}). Or copy the link below and paste it into your browser.</p></section>
<section class="ga-box ga-only ga-desk"><h2>Open this on your phone</h2>
 <p>On your phone, go to <b>beforemommoves.com/app</b> and follow the steps there. Or use the button below to send the link to yourself.</p>
 <div class="ga-mac"><p>To put it in this Mac’s Dock: in Safari, choose {K("File")} → {K("Add to Dock")}, then click {K("Add")}.</p></div>
 <div class="ga-pc"><p>Or add it to this computer:</p>{INSTALL_BTN}</div></section>
<section class="ga-box ga-and"><h2>On Android</h2>
 {INSTALL_BTN}
 <ol class="ga-chr"><li>Tap the menu {K("⋮")} at the top right of Chrome.</li><li>Tap {K("Add to Home screen")} or {K("Install app")}.</li><li>Tap {K("Install")} (or {K("Add")}).</li></ol>
 <ol class="ga-sam"><li>Tap the menu {K("☰")} at the bottom right.</li><li>Tap {K("Add page to")}, then {K("Home screen")}.</li><li>Tap {K("Add")}.</li></ol></section>
<section class="ga-box ga-ios"><h2 id="gaIosH">On iPhone or iPad</h2>
 <p class="ga-note">Apple doesn’t allow an install button, so it takes three taps:</p>
 <ol class="ga-saf"><li>Tap {K("⋯")} beside the address bar, then {K("Share")}. <span class="ga-alt" id="gaIosAlt">On older iPhones, tap the Share button {SHARE_SVG} in the toolbar instead.</span></li>
  <li>Scroll down and tap {K("Add to Home Screen")} (it may be under {K("View More")}).</li><li>Leave {K("Open as Web App")} on, and tap {K("Add")}.</li></ol>
 <ol class="ga-other"><li>In <span id="gaIosApp">your browser</span>, tap the Share button {SHARE_SVG} beside the address bar (in Firefox, it is in the {K("☰")} menu).</li>
  <li>Tap {K("Add to Home Screen")}.</li><li>Tap {K("Add")}.</li></ol></section>
<p class="ga-share"><button type="button" class="gbtn" id="gaShare" hidden>Share this page</button><button type="button" class="gbtn ghost" id="gaCopy">Copy link</button></p>
</div>
<script src="/assets/app.js?v={hashlib.sha1(open(os.path.join(ROOT, 'app_install.js'), 'rb').read()).hexdigest()[:8]}" defer></script>
"""
shutil.copyfile(os.path.join(ROOT, "app_install.js"), os.path.join(SITE, "assets", "app.js"))
write("app/index.html", page(f"Get the app | {BRAND}", f"Add {BRAND} to your phone’s home screen: one tap opens any nursing home’s Medicare inspection record.",
      "/app/", app_body, [("Home", "/"), ("Get the app", "/app/")]))
pages += 1

# ---------------------------------------------------------------- /this-month.json (read by protectmyinterests.org/this-month/)
# Inspections (a home + an inspection date) from the citations and each home's latest standard inspection date.
# CMS dates lag, so the 30-day window ends on the newest inspection date in the data, not today.
# Neutral facts only: no citation counts, ratings or fines here.
import datetime as _dt
insp = set()
for st, S in state_detail.items():
    for k in by_state[st]:
        insp.update((k, c[0]) for c in S["cit"].get(k, []) if c[0])
        if S["homes"][k].get("survey"):
            insp.add((k, S["homes"][k]["survey"]))
newest = max(d for _, d in insp)
start = (_dt.date.fromisoformat(newest) - _dt.timedelta(days=29)).isoformat()
window = sorted((x for x in insp if start <= x[1] <= newest), key=lambda x: (x[1], R[x[0]]["n"]), reverse=True)
items, shown = [], set()
for k, d in window:
    if k in shown:
        continue
    shown.add(k)
    n = R[k]["n"]
    items.append({"title": n if len(n) <= 90 else n[:89].rstrip() + "…", "detail": f'{R[k]["c"]}, {R[k]["s"]}',
                  "source": "CMS", "date": d, "date_label": "Inspected", "url": BASE + PATH[k]})
    if len(items) == 5:
        break
nd = _dt.date.fromisoformat(newest)
write("this-month.json", json.dumps({
    "version": 1, "site": BRAND, "site_url": BASE + "/",
    "generated_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "data_as_of": newest, "window_days": 30, "count": len(window),
    "count_label": f"nursing home inspections in the 30 days ending {nd:%B} {nd.day}, {nd.year}, in Medicare’s latest data",
    "items": items, "all_url": BASE + "/"}, ensure_ascii=False, indent=1) + "\n")

# ---------------------------------------------------------------- /this-month/: what's new in Medicare's latest data
# Rebuilt with every data refresh. Each part uses a 30-day window ending on the newest date in that part of the data,
# because Medicare publishes inspections, fines and sales weeks after they happen. Facts only, as published.
def _win(dates, days=30):
    end = max(dates) if dates else None
    if not end:
        return None, None
    return (_dt.date.fromisoformat(end) - _dt.timedelta(days=days - 1)).isoformat(), end

def _rng(a, b):
    da, db = _dt.date.fromisoformat(a), _dt.date.fromisoformat(b)
    return f"{da:%B} {da.day} to {db:%B} {db.day}, {db.year}" if da.year == db.year else f"{fd(a)} to {fd(b)}"

def _home(k):
    r = R[k]
    return f'<a href="{PATH[k]}">{e(r["n"])}</a><div class="mini">{e(r["c"])}, {e(r["s"])}</div>'

i_start, i_end = start, newest
win_insp = {x for x in insp if i_start <= x[1] <= i_end}
insp_homes = {k for k, _ in win_insp}
serious, pen_all, sales_all = [], [], []
for st, S in state_detail.items():
    for k in by_state[st]:
        for c in S["cit"].get(k, []):
            if i_start <= c[0] <= i_end and c[2] in "GHIJKL":
                serious.append((c[0], c[2], c[1], k))
        for p_ in S["pen"].get(k, []):
            if p_[0]:
                pen_all.append((p_[0], p_[1], p_[2], p_[3], k))
        for c in S["homes"][k].get("chow") or []:
            if c[0] and c[0] <= _dt.date.today().isoformat():
                sales_all.append((c[0], c[1], c[2], k))
p_start, p_end = _win([x[0] for x in pen_all])
pens_w = [x for x in pen_all if p_start and p_start <= x[0] <= p_end]
# Medicare's sales file is updated less often than inspections, so sales use a 12-month window.
s_start, s_end = _win([x[0] for x in sales_all], 365)
sales_w = sorted({x for x in sales_all if s_start and s_start <= x[0] <= s_end}, key=lambda x: (x[0], R[x[3]]["n"]), reverse=True)
fines_w = sorted((x for x in pens_w if x[1] == "Fine"), key=lambda x: -x[2])
deny_w = [x for x in pens_w if x[1] != "Fine"]
ij_homes = {x[3] for x in serious if x[1] in "JKL"}
harm_homes = {x[3] for x in serious}
serious.sort(key=lambda x: ("JKL".find(x[1]) < 0, x[0] and -int(x[0].replace("-", "")), R[x[3]]["n"]))

def _cite_title(ti):
    t = TAGS[ti]
    return (TAGX.get(t[0]) or {}).get("title") or t[2], t[0]

SHOW = 40
rows_s = "".join(
    f'<tr><td>{_home(k)}</td><td>{e(fd(d))}</td><td><a href="/citations/{TAGS[ti][0].lower()}/">{e(_cite_title(ti)[0])}</a></td>'
    f'<td class="n"><span class="sev {"j" if sv in "JKL" else "g"}" title="Severity {e(sv)}">{e(sv)}</span></td></tr>'
    for d, sv, ti, k in serious[:SHOW])
rows_f = "".join(f'<tr><td>{_home(k)}</td><td>{e(fd(d))}</td><td class="n">{money(amt)}</td></tr>' for d, _t, amt, _dd, k in fines_w[:SHOW])
rows_o = "".join(f'<tr><td>{_home(k)}</td><td>{e(fd(d))}</td><td>{e(buyer or "Not listed")}</td><td>{e(seller or "Not listed")}</td></tr>'
                 for d, buyer, seller, k in sales_w[:20])
by_st = Counter(R[k]["s"] for k in insp_homes)
rows_st = "".join(f'<tr><td><a href="/{st.lower()}/">{e(STATES.get(st, st))}</a></td><td class="n">{by_st.get(st, 0):,}</td></tr>'
                  for st in sorted(by_state, key=lambda x: STATES.get(x, x)))
more = lambda n, what: f'<p class="mini">Showing {SHOW} of {n:,} {what}. Each home’s page has its full record.</p>' if n > SHOW else ""
sec = lambda h, sub_, inner: f'<section class="sec"><h2 style="font-size:30px;margin:0 0 6px">{h}</h2><p class="sub">{sub_}</p>{inner}</section>'
tbl = lambda head, rows: f'<div class="scroll book"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
fine_total = sum(x[2] for x in fines_w)
month_body = (
    f'<h1 class="ph1">What changed this month</h1>'
    f'<p class="intro">Medicare publishes new nursing home inspection results about once a month. This page gathers what is new in its latest '
    f'data (as of {e(fd(AS_OF))}): recent inspections, citations at the level of harm or worse, fines and ownership changes. '
    f'It updates on its own each time Medicare releases new records. A single inspection is one moment in a home’s history, so open a home '
    f'to see its full record before drawing conclusions.</p>'
    f'<div class="facts">'
    f'<div class="fact"><div class="k">Homes inspected</div><div class="v">{len(insp_homes):,}</div><div class="c">{e(_rng(i_start, i_end))}</div></div>'
    f'<div class="fact"><div class="k">Homes cited at harm level or worse</div><div class="v">{len(harm_homes):,}</div><div class="c">{len(ij_homes):,} for immediate jeopardy</div></div>'
    f'<div class="fact"><div class="k">Fines</div><div class="v">{len(fines_w):,}</div><div class="c">{money(fine_total)} in all' + (f' · {len(deny_w):,} payment {pl(len(deny_w), "denial", "denials")}' if deny_w else "") + '</div></div>'
    f'<div class="fact"><div class="k">Ownership changes</div><div class="v">{len(sales_w):,}</div><div class="c">' + (f"in the 12 months to {e(fd(s_end))}" if s_start else "None recorded") + '</div></div>'
    f'</div>'
    + (sec("Citations at the harm level or worse",
           f'Inspections dated {e(_rng(i_start, i_end))}. Immediate jeopardy (J, K, L) first, then actual harm (G, H, I). '
           f'Most homes are inspected about once a year, and complaints can lead to extra visits.',
           tbl('<th>Home</th><th>Inspection</th><th>What was cited</th><th class="n">Severity</th>', rows_s) + more(len(serious), "citations"))
       if serious else "")
    + ad()
    + (sec("Fines", f'Fines Medicare dated {e(_rng(p_start, p_end))}, largest first.',
           tbl('<th>Home</th><th>Date</th><th class="n">Amount</th>', rows_f) + more(len(fines_w), "fines")) if fines_w else "")
    + (sec("Latest ownership changes", f'The most recent sales in Medicare’s change of ownership file, which is updated less often than inspections '
           f'({len(sales_w):,} in the 12 months to {e(fd(s_end))}). A new owner can bring changes in staff and policies, '
           f'so it is worth asking what has changed and what will stay the same.',
           tbl('<th>Home</th><th>Effective</th><th>New owner</th><th>Previous owner</th>', rows_o)) if sales_w else "")
    + sec("Homes inspected, by state", f'Homes with an inspection dated {e(_rng(i_start, i_end))} in Medicare’s latest data.',
          tbl('<th>State</th><th class="n">Homes inspected</th>', rows_st))
    + '<p class="mini" style="margin-top:22px">Source: CMS Nursing Home Provider Data Catalog (Health Deficiencies, Penalties) and the Skilled Nursing Facility '
      'Change of Ownership file. Dates are those Medicare publishes; inspection results usually appear four to eight weeks after the visit.</p>')
write("this-month/index.html", page(f"What Changed This Month: New Nursing Home Inspections, Fines and Sales | {BRAND}",
      f"New in Medicare’s latest nursing home data: {len(insp_homes):,} homes inspected, {len(harm_homes):,} cited at the harm level or worse, "
      f"{len(fines_w):,} fines and the latest ownership changes. Updated with every Medicare release.",
      "/this-month/", month_body, [("Home", "/"), ("What changed this month", "/this-month/")]))
sitemap.append(("/this-month/", AS_OF))
pages += 1

# ---------------------------------------------------------------- 404, robots, sitemap, ads.txt
if ADS_ON:
    write("ads.txt", f"google.com, {ADSENSE_CLIENT.replace('ca-', '')}, DIRECT, f08c47fec0942fa0\n")
elif os.path.exists(os.path.join(SITE, "ads.txt")):
    os.remove(os.path.join(SITE, "ads.txt"))
write("404.html", page(f"Page not found | {BRAND}", "This page could not be found.", "/404.html",
      '<h1 class="ph1">We couldn’t find that page</h1><p class="intro">The address may have changed when Medicare updated its records. '
      'Search for the home by name, city or ZIP code instead.</p>'
      '<form class="sq" action="/" method="get" role="search"><label class="sr" for="q404">Search nursing homes</label>'
      '<input id="q404" name="q" type="search" placeholder="Nursing home, city or ZIP"><button type="submit">Find homes</button></form>',
      [("Home", "/")], noindex=True))
CHUNK = 45000
chunks = [sitemap[i:i + CHUNK] for i in range(0, len(sitemap), CHUNK)]
for i, ch in enumerate(chunks, 1):
    write(f"sitemap-{i}.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"<url><loc>{BASE}{e(p)}</loc><lastmod>{d}</lastmod></url>\n" for p, d in ch) + "</urlset>\n")
write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
      + "".join(f"<sitemap><loc>{BASE}/sitemap-{i}.xml</loc><lastmod>{AS_OF}</lastmod></sitemap>\n" for i in range(1, len(chunks) + 1)) + "</sitemapindex>\n")
write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\n")
# Short guide to the site for AI tools (llmstxt.org).
write("llms.txt", f"""# Before Mom Moves

> Every U.S. nursing home's Medicare inspection record, star ratings, staffing and fines, from CMS Care Compare data: {len(PATH):,} homes in {len(by_state)} states and territories, one page per home. Data as of {AS_OF}.

Each home's page shows its inspection citations, ratings, staffing levels and penalties as published by the Centers for Medicare & Medicaid Services. CMS's records are the final word.

## Guides for families
- [How to choose a nursing home, step by step]({BASE}/how-to-choose-a-nursing-home/)
- [Moving into a nursing home: a checklist]({BASE}/moving-guide/)
- [How to read a nursing home inspection report]({BASE}/how-to-read-an-inspection-report/)
- [What nursing home staffing numbers really mean]({BASE}/nursing-home-staffing/)
- [What Medicare's nursing home star ratings really tell you]({BASE}/star-ratings/)
- [What nursing home fines mean]({BASE}/nursing-home-fines/)
- [When a nursing home changes owners]({BASE}/nursing-home-ownership/)
- [What Medicare pays for a nursing home, and Medicaid by state]({BASE}/paying-for-care/)
- [Who to call about a nursing home problem: ombudsman in every state]({BASE}/ombudsman/)
- [Nursing home citations explained]({BASE}/citations/)
- [Nursing home chains: who runs which homes]({BASE}/chains/)
- [What changed this month: new inspections, fines and ownership changes]({BASE}/this-month/)

## Find a home
- [Search all nursing homes]({BASE}/)
- [Sitemap of every state, city and home page]({BASE}/sitemap.xml)
- [About the data]({BASE}/about/)

## Source
- [CMS Care Compare: nursing homes](https://www.medicare.gov/care-compare/?providerType=NursingHome)
""")

print(f"{pages:,} pages ({len(PATH):,} homes, {len(city_homes):,} cities, {len(by_state)} states), {len(sitemap):,} sitemap URLs in {len(chunks)} file(s)")
