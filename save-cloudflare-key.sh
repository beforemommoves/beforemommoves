#!/bin/bash
# Saves the Before Mom Moves Cloudflare publishing key into .cloudflare-token (private, never committed).
# Make the key in Cloudflare, signed in to the Before Mom Moves account:
#   My Profile > API Tokens > Create Token > "Edit Cloudflare Workers" template >
#   Account Resources: the Before Mom Moves account, Zone Resources: All zones from that account.
set -euo pipefail
cd "$(dirname "$0")"
echo "Paste the Cloudflare publishing key and press Return (it won't show on screen):"
read -rs KEY
[ -n "$KEY" ] || { echo "Nothing pasted; nothing saved."; exit 1; }
umask 077
printf '%s' "$KEY" > .cloudflare-token
echo "Saved. Tell Claude it's done."
