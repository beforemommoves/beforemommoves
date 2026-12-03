// Run the /app page's device detection (app_install.js) against real user-agent strings.
//   node check_install_detect.mjs      (must end with "All correct.")
import { readFileSync } from "node:fs";
import vm from "node:vm";

const ctx = {};
vm.runInNewContext(readFileSync(new URL("./app_install.js", import.meta.url), "utf8"), ctx);
const { detectInstall } = ctx;

const CASES = [
  ["iPhone Safari (iOS 26)", "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1", {}, "ios", "safari"],
  ["iPhone Chrome", "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/141.0.7390.96 Mobile/15E148 Safari/604.1", {}, "ios", "chrome"],
  ["iPad (desktop-style)", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Safari/605.1.15", { maxTouchPoints: 5 }, "ios", "safari"],
  ["Facebook on iPhone", "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 [FBAN/FBIOS;FBAV/530.0.0.41.106;FBBV/770000000;FBDV/iPhone16,2;FBMD/iPhone;FBSN/iOS;FBSV/18.6;FBSS/3;FBCR/;FBID/phone;FBLC/en_US;FBOP/80]", {}, "inapp", null],
  ["Instagram on Android", "Mozilla/5.0 (Linux; Android 15; SM-S921U Build/AP3A.240905.015.A2; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/141.0.7390.97 Mobile Safari/537.36 Instagram 400.0.0.47.70 Android (35/15; 480dpi; 1080x2340; samsung; SM-S921U; e1q; qcom; en_US; 812345678)", {}, "inapp", null],
  ["Android WebView", "Mozilla/5.0 (Linux; Android 14; Pixel 8 Build/AP2A.240905.003; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/141.0.7390.97 Mobile Safari/537.36", {}, "inapp", null],
  ["Samsung Internet", "Mozilla/5.0 (Linux; Android 15; SAMSUNG SM-S921U) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/28.0 Chrome/130.0.0.0 Mobile Safari/537.36", {}, "android", "samsung"],
  ["Chrome on Android", "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Mobile Safari/537.36", {}, "android", "chrome"],
  ["Desktop Safari (Mac)", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Safari/605.1.15", { maxTouchPoints: 0 }, "desktop", "safari"],
  ["Desktop Chrome (Windows)", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36", {}, "desktop", "chrome"],
  ["Opened from home screen", "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148", { standalone: true }, "installed", null],
];

let bad = 0;
for (const [name, ua, c, wantMode, wantBrowser] of CASES) {
  const r = detectInstall(ua, c);
  const ok = r.mode === wantMode && (wantBrowser == null || r.browser === wantBrowser);
  if (!ok) bad++;
  console.log(`${ok ? "✓" : "✗"} ${name.padEnd(26)} → ${r.mode}${r.browser ? ` (${r.browser})` : ""}${r.inApp ? ` (in ${r.inApp})` : ""}${r.ipad ? " [iPad]" : ""}`);
}
console.log(bad ? `\n${bad} wrong` : "\nAll correct.");
process.exit(bad ? 1 : 0);
