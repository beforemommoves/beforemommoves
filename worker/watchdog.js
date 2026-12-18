// Before Mom Moves morning notice (Cloudflare Worker "bmm-watchdog", runs once a
// day on its own, so it works with the Mac off). Every morning it emails one of:
//   ✅ Before Mom Moves: website is working
//   ⚠️ Before Mom Moves: errors with website, requires your look
// plus yesterday's visits and the last 7 days, from Cloudflare Web Analytics.
//
// "Working" means: the main pages and a few random home pages load with the right
// text, the data holds every home and isn't stale, the weekly rebuild is passing,
// beforedadmoves.com and beforemymove.com forward correctly, the location helper
// answers, and the yearly Medicare figures are for this year.
// (The fuller hand-run check is check_site.py.)
//
// Settings: ALERT_TO (from .alert-to, set by deploy-watchdog.sh) and the secret
// CF_ANALYTICS_TOKEN (a read-only "Account Analytics: Read" Cloudflare key, set
// with ./set-traffic-key.sh). Without the key the email still comes, without counts.
import { EmailMessage } from "cloudflare:email";

const SITE = "https://beforemommoves.com";
const HOST = "beforemommoves.com";
const FROM = "alerts@beforemommoves.com";
const ACCOUNT = "975f2dad7c9c2cb15a30a2a2cca73675";
const REPO = "beforemommoves/beforemommoves";
const ACTIONS = `https://github.com/${REPO}/actions`;
// The rebuild runs every Tuesday; Medicare publishes about monthly.
const MAX_BUILD_AGE_DAYS = 9;
const MAX_DATA_AGE_DAYS = 75;
const MIN_HOMES = 10000;
const PAGES = [
  ["/", "Before"],
  ["/de/", "Delaware"],
  ["/paying-for-care/", "Medicare"],
  ["/moving-guide/", "pack"],
  ["/ombudsman/", "ombudsman"],
  ["/chains/", "chain"],
  ["/this-month/", "Medicare"],
  ["/app/", "Moving Mom"],
  ["/about/", "Before Mom Moves"],
  ["/sitemap.xml", "<loc>"],
];
const REDIRECTS = [["beforedadmoves.com", "dad"], ["beforemymove.com", "me"]];
const RANDOM_HOMES = 3;
const UA = { "User-Agent": "Mozilla/5.0 (Before Mom Moves morning check)" };

async function get(url, opts = {}) {
  let last;
  for (let i = 0; i < 2; i++) {
    try {
      const r = await fetch(url, { headers: UA, cf: { cacheTtl: 0 }, ...opts });
      return { status: r.status, text: r.ok ? await r.text() : "", location: r.headers.get("location") || "" };
    } catch (e) {
      last = e;
      await new Promise(ok => setTimeout(ok, 5000));
    }
  }
  return { status: 0, text: "", location: "", error: String(last) };
}
const why = r => r.error || "HTTP " + r.status;
const daysSince = iso => (Date.now() - Date.parse(iso)) / 864e5;

async function checkSite() {
  const problems = [];

  for (const [path, must] of PAGES) {
    const r = await get(SITE + path);
    if (r.status !== 200) problems.push(`${path} didn't load (${why(r)}).`);
    else if (!r.text.toLowerCase().includes(must.toLowerCase())) problems.push(`${path} is missing its usual text ("${must}").`);
  }

  const d = await get(`${SITE}/data/index.json?t=${Date.now()}`);
  let idx = null;
  try { idx = JSON.parse(d.text); } catch {}
  if (!idx) problems.push(`The homes data file didn't load (${why(d)}).`);
  else {
    const homes = idx.h || [];
    if (homes.length < MIN_HOMES) problems.push(`Only ${homes.length} homes in the data (normally about 14,600).`);
    if (!(daysSince(idx.asOf) <= MAX_DATA_AGE_DAYS))
      problems.push(`Medicare's data on the site is old: as of ${idx.asOf}. Check the weekly rebuild: ${ACTIONS}`);
    const urls = homes.map(h => h[13]).filter(Boolean);
    for (let i = 0; i < RANDOM_HOMES && urls.length; i++) {
      const path = urls[Math.floor(Math.random() * urls.length)];
      const r = await get(SITE + path);
      if (r.status !== 200) problems.push(`Home page ${path} didn't load (${why(r)}).`);
      else if (!r.text.includes("Medicare")) problems.push(`Home page ${path} is missing its record.`);
    }
  }

  // Weekly rebuild on GitHub
  const g = await get(`https://api.github.com/repos/${REPO}/actions/runs?per_page=10`, { headers: { ...UA, Accept: "application/vnd.github+json" } });
  try {
    const done = JSON.parse(g.text).workflow_runs.filter(r => r.status === "completed");
    if (done.length && done[0].conclusion !== "success")
      problems.push(`The last site rebuild ended in "${done[0].conclusion}". See ${done[0].html_url}`);
    const ok = done.find(r => r.conclusion === "success");
    if (ok && !(daysSince(ok.updated_at) <= MAX_BUILD_AGE_DAYS))
      problems.push(`No successful rebuild since ${ok.updated_at.slice(0, 10)}. See ${ACTIONS}`);
  } catch {} // GitHub hiccup or rate limit; not a site problem

  for (const [dom, who] of REDIRECTS) {
    const r = await get(`https://${dom}/`, { redirect: "manual" });
    if (!(r.location.includes("beforemommoves.com") && r.location.includes("for=" + who)))
      problems.push(`${dom} isn't forwarding to the site (got ${why(r)}${r.location ? " to " + r.location : ""}).`);
  }

  const geo = await get("https://geo.beforemommoves.com/");
  try { if (!("country" in JSON.parse(geo.text))) throw 0; }
  catch { problems.push(`The location helper (geo.beforemommoves.com) didn't answer (${why(geo)}).`); }

  // Yearly figures that need re-checking (see sources/README.md)
  const mc = await get(`https://raw.githubusercontent.com/${REPO}/main/sources/medicare.json`);
  try {
    const year = JSON.parse(mc.text).year, now = new Date().getUTCFullYear();
    if (year !== now) problems.push(`The Medicare cost figures are for ${year}; update sources/medicare.json and the calculator for ${now}.`);
  } catch {}

  return problems;
}

// --- Traffic (Cloudflare Web Analytics: real browsers, bots left out) ---

// UTC instant of midnight in New York on the given YYYY-MM-DD.
function easternMidnight(ymd) {
  for (const off of [5, 4]) {
    const t = new Date(`${ymd}T0${off}:00:00Z`);
    const h = new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", hour: "numeric", hourCycle: "h23" }).format(t);
    if (Number(h) === 0) return t;
  }
  return new Date(`${ymd}T05:00:00Z`);
}
const easternYmd = t => new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(t);
const addDays = (ymd, n) => new Date(Date.parse(ymd + "T12:00:00Z") + n * 864e5).toISOString().slice(0, 10);

async function visitsOn(env, ymd) {
  // One day per query: longer ranges come back sampled and miss days.
  const query = `query($a:String!,$f:AccountRumPageloadEventsAdaptiveGroupsFilter_InputObject){viewer{accounts(filter:{accountTag:$a}){rumPageloadEventsAdaptiveGroups(limit:100,filter:$f){sum{visits}}}}}`;
  const f = { AND: [
    { datetime_geq: easternMidnight(ymd).toISOString(), datetime_lt: easternMidnight(addDays(ymd, 1)).toISOString() },
    { requestHost: HOST }, { bot: 0 }] };
  const r = await fetch("https://api.cloudflare.com/client/v4/graphql", {
    method: "POST",
    headers: { Authorization: `Bearer ${env.CF_ANALYTICS_TOKEN}`, "Content-Type": "application/json" },
    body: JSON.stringify({ query, variables: { a: ACCOUNT, f } }),
  });
  const d = await r.json();
  if (d.errors && d.errors.length) throw new Error(d.errors[0].message);
  const g = d.data.viewer.accounts[0].rumPageloadEventsAdaptiveGroups;
  return g.reduce((n, x) => n + x.sum.visits, 0);
}

async function traffic(env) {
  if (!env.CF_ANALYTICS_TOKEN) return ["Visit counts: not set up yet (run ./set-traffic-key.sh)."];
  try {
    const yesterday = addDays(easternYmd(new Date()), -1);
    const days = Array.from({ length: 14 }, (_, i) => addDays(yesterday, -i));
    const v = await Promise.all(days.map(d => visitsOn(env, d)));
    const week = v.slice(0, 7).reduce((a, b) => a + b, 0);
    const before = v.slice(7).reduce((a, b) => a + b, 0);
    const label = new Date(yesterday + "T12:00:00Z").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", timeZone: "UTC" });
    return [`Visits yesterday (${label}): ${v[0]}`, `Last 7 days: ${week} (the 7 days before: ${before})`];
  } catch (e) {
    return [`Visit counts: couldn't be read today (${e.message || e}).`];
  }
}

// --- Email ---

const b64 = s => btoa(String.fromCharCode(...new TextEncoder().encode(s)));

async function send(env, subject, lines) {
  const raw = [
    `From: Before Mom Moves <${FROM}>`,
    `To: ${env.ALERT_TO}`,
    `Subject: =?UTF-8?B?${b64(subject)}?=`,
    `Message-ID: <${crypto.randomUUID()}@beforemommoves.com>`,
    `Date: ${new Date().toUTCString()}`,
    "MIME-Version: 1.0",
    "Content-Type: text/plain; charset=utf-8",
    "Content-Transfer-Encoding: base64",
    "", b64(lines.join("\r\n")).replace(/.{76}/g, "$&\r\n")].join("\r\n");
  await env.ALERT.send(new EmailMessage(FROM, env.ALERT_TO, raw));
}

export async function morningNotice(env, test = false, sendIt = true) {
  const [problems, counts] = await Promise.all([checkSite(), traffic(env)]);
  const ok = problems.length === 0;
  const subject = (test ? "TEST: " : "") + (ok
    ? "✅ Before Mom Moves: website is working"
    : "⚠️ Before Mom Moves: errors with website, requires your look");
  const lines = [ok ? "Website is working." : "Errors with website, requires your look:", ""];
  if (!ok) lines.push(...problems.map(p => "- " + p), "");
  lines.push(...counts);
  if (sendIt) await send(env, subject, lines);
  return { ok, subject, lines };
}

export default {
  // Test trigger: only exists while deployed with TEST=1 (a private random link).
  async fetch(request, env) {
    const url = new URL(request.url);
    if (env.FORCE_TEST !== "1" || !env.TEST_KEY || url.pathname !== "/" + env.TEST_KEY)
      return new Response("Not found", { status: 404 });
    try {
      return Response.json({ sent: true, ...(await morningNotice(env, true)) });
    } catch (e) {
      return Response.json({ sent: false, error: String(e && (e.stack || e.message) || e) }, { status: 500 });
    }
  },
  async scheduled(event, env, ctx) {
    await morningNotice(env, env.FORCE_TEST === "1");
  },
};
