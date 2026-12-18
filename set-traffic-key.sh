#!/bin/bash
# Saves the read-only Cloudflare traffic key into the morning email Worker (bmm-watchdog)
# as the secret CF_ANALYTICS_TOKEN. You paste the key when asked; it is stored only in
# Cloudflare, never in this folder, git or backups.
# Make the key in Cloudflare (Before Mom Moves account): My Profile > API Tokens > Create Token >
# Custom token, permission Account > Account Analytics > Read.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
echo "Paste the new read-only traffic key and press Return (it won't show on screen):"
CLOUDFLARE_API_TOKEN="$(cat .cloudflare-token)" CLOUDFLARE_ACCOUNT_ID="975f2dad7c9c2cb15a30a2a2cca73675" \
  npx --yes wrangler@4 secret put CF_ANALYTICS_TOKEN --name bmm-watchdog
echo "Done. Tomorrow's morning email will include visit counts."
