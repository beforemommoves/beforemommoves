// The /app page ("Get the app"): shows only the steps this visitor's device needs to add the
// site's icon to a home screen or Dock. build_pages.py copies this file to site/assets/app.js.
// Without JavaScript the page shows both the Android and the iPhone steps.
// detectInstall() is pure so check_install_detect.mjs can test it against real user-agent strings.

// In-app browsers that cannot add home-screen icons (checked first).
var IN_APP = [
  ["Facebook", /FBAN|FBAV|FB_IAB|FBIOS/i],
  ["Messenger", /Messenger|MessengerForiOS|Orca-Android/i],
  ["Instagram", /Instagram/i],
  ["TikTok", /musical_ly|TikTok|BytedanceWebview|trill_/i],
  ["Snapchat", /Snapchat/i],
  ["LinkedIn", /LinkedInApp/i],
  ["Pinterest", /Pinterest/i],
  ["the Google app", /\bGSA\//],
  ["Line", /\bLine\//],
];

// Returns { mode, browser, inApp, ipad }; mode is installed | inapp | ios | android | desktop.
function detectInstall(ua, ctx) {
  ua = ua || ""; ctx = ctx || {};
  if (ctx.standalone) return { mode: "installed", browser: null, inApp: null, ipad: false };
  var ipadAsMac = /Macintosh/.test(ua) && (ctx.maxTouchPoints || 0) > 0; // Macs report no touch points
  var ios = /iPhone|iPad|iPod/.test(ua) || ipadAsMac;
  var android = /Android/.test(ua);
  for (var i = 0; i < IN_APP.length; i++) {
    if (IN_APP[i][1].test(ua)) return { mode: "inapp", browser: null, inApp: IN_APP[i][0], ipad: false };
  }
  // A bare Android WebView (an app showing a page) marks itself "; wv)".
  if (android && /;\s*wv\)/.test(ua)) return { mode: "inapp", browser: null, inApp: "this app", ipad: false };
  if (ios) {
    var b = /CriOS/.test(ua) ? "chrome" : /FxiOS/.test(ua) ? "firefox" : /EdgiOS/.test(ua) ? "edge" : "safari";
    return { mode: "ios", browser: b, inApp: null, ipad: ipadAsMac || /iPad/.test(ua) };
  }
  if (android) {
    var a = /SamsungBrowser/.test(ua) ? "samsung" : /Firefox/.test(ua) ? "firefox" : /EdgA/.test(ua) ? "edge" : "chrome";
    return { mode: "android", browser: a, inApp: null, ipad: false };
  }
  var d = /Edg\//.test(ua) ? "edge" : /Chrome\//.test(ua) ? "chrome" : /Safari\//.test(ua) ? "safari" : "other";
  return { mode: "desktop", browser: d, inApp: null, ipad: false, mac: /Macintosh/.test(ua) };
}

if (typeof document !== "undefined") (function () {
  var box = document.getElementById("ga");
  if (!box) return;
  var $ = function (s) { return box.querySelector(s); };
  var url = box.getAttribute("data-url");
  var prompt = null;

  function show(info) {
    box.setAttribute("data-mode", info.mode);
    box.setAttribute("data-browser", info.browser || "");
    if (info.inApp) $("#gaInApp").textContent = info.inApp;
    if (info.mode === "ios") $("#gaIosH").textContent = info.ipad ? "On iPad" : "On iPhone";
    if (info.ipad) $("#gaIosAlt").textContent = "On iPad, tap the Share button at the top of the screen instead.";
    var other = { chrome: "Chrome", edge: "Edge", firefox: "Firefox" }[info.browser];
    if (info.mode === "ios" && other) $("#gaIosApp").textContent = other;
    paintButton();
  }
  function paintButton() {
    var on = !!prompt && box.getAttribute("data-mode") !== "installed";
    box.querySelectorAll(".ga-install").forEach(function (b) { b.hidden = !on; });
    box.classList.toggle("has-prompt", on);
  }

  var standalone = (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || window.navigator.standalone === true;
  var info = detectInstall(navigator.userAgent, { maxTouchPoints: navigator.maxTouchPoints || 0, standalone: standalone });
  show(info);

  window.addEventListener("beforeinstallprompt", function (e) { e.preventDefault(); prompt = e; paintButton(); });
  window.addEventListener("appinstalled", function () { prompt = null; info.mode = "installed"; show(info); });
  box.addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) return;
    if (b.classList.contains("ga-install") && prompt) {
      var p = prompt; prompt = null; p.prompt();
      (p.userChoice || Promise.resolve({})).then(function (c) {
        if (c && c.outcome === "accepted") info.mode = "installed";
        show(info);
      }, function () { show(info); });
    } else if (b.id === "gaShare") {
      navigator.share({ title: document.querySelector(".brandTxt").textContent, text: "Look up any nursing home’s Medicare inspection record.", url: url }).catch(function () {});
    } else if (b.id === "gaCopy") {
      var done = function () { b.textContent = "Link copied"; setTimeout(function () { b.textContent = "Copy link"; }, 2500); };
      var fallback = function () {
        var t = document.createElement("textarea"); t.value = url; document.body.appendChild(t); t.select();
        try { document.execCommand("copy"); } catch (x) {}
        t.remove(); done();
      };
      if (navigator.clipboard) navigator.clipboard.writeText(url).then(done, fallback); else fallback();
    }
  });
  if (typeof navigator.share === "function") $("#gaShare").hidden = false;
})();
