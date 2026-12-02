# Before Mom Moves

Every U.S. nursing home's Medicare inspection record, ratings, staffing and fines, one page per home.

## Moving this to Claude Code

1. Unzip this folder somewhere on your computer (for example `Documents/beforemommoves`).
2. Open Claude Code in that folder.
3. Say: **"Read CLAUDE.md and start on Priority 1, then walk me through the launch checklist."**

Claude Code will ask you for the few things only you can do (buying the domains, approving GitHub and Cloudflare, Google Search Console, ad accounts).

## Try it locally

Build the pages first (about 10 seconds): `python3 build_pages.py`

```
python3 -m http.server 8000 --directory site
```
Then open http://localhost:8000. Add `?geo=DE` to see the "your state" opening list.

## Refresh the data by hand

```
python3 fetch_data.py && python3 build_data.py && python3 make_zips.py && python3 build_pages.py
```
Once it's on GitHub, the weekly workflow does this automatically.
