#!/bin/bash
# Publishes the morning email Worker (worker/watchdog.js) to the Before Mom Moves Cloudflare account.
# Reads two private files that are never committed (both in .gitignore):
#   .alert-to          the address the email goes to (must be a verified destination in
#                      Cloudflare Email Routing for beforemommoves.com)
#   .cloudflare-token  a Cloudflare API key for the Before Mom Moves account (Workers Scripts: Edit)
# Using the key file means this never touches the Wrangler sign-in your other projects use.
# TEST=1 ./deploy-watchdog.sh  also prints a private link that sends one test email now;
# run ./deploy-watchdog.sh again afterwards to close that link.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
TO="$(cat .alert-to)"
if [ "${TEST:-}" = "1" ]; then FORCE=1; DEV=true; KEY="$(openssl rand -hex 16)"; else FORCE=0; DEV=false; KEY=""; fi
CRON="0 14 * * *"   # 14:00 UTC = 9 am Eastern in winter, 10 am in summer
mkdir -p worker/.wrangler
cat > worker/.wrangler/watchdog.jsonc <<CFG
{
  "name": "bmm-watchdog",
  "main": "../watchdog.js",
  "compatibility_date": "2026-12-01",
  "compatibility_flags": ["global_fetch_strictly_public"],
  "account_id": "975f2dad7c9c2cb15a30a2a2cca73675",
  "workers_dev": $DEV,
  "preview_urls": false,
  "triggers": { "crons": ["$CRON"] },
  "vars": { "ALERT_TO": "$TO", "FORCE_TEST": "$FORCE", "TEST_KEY": "$KEY" },
  "send_email": [{ "name": "ALERT", "destination_address": "$TO" }]
}
CFG
CLOUDFLARE_API_TOKEN="$(cat .cloudflare-token)" npx --yes wrangler@4 deploy -c worker/.wrangler/watchdog.jsonc
if [ -n "$KEY" ]; then echo "TEST LINK: https://bmm-watchdog.pathtothekeys-v2.workers.dev/$KEY"; fi
