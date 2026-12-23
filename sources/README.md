# Sources for facts shown on the site

Each file records where its facts came from and when they were checked (`checked`). Re-verify against the listed official sources; don't update from memory.

| File | Used on | Re-check |
|---|---|---|
| `medicare.json` | `/paying-for-care/` calculator and rules | Every January (CMS publishes new Part A amounts each fall: search "Medicare Parts A & B premiums and deductibles <year>" on cms.gov) |
| `medicaid.json` | `/paying-for-care/` state table, "Help in <state>" box on state pages | Yearly, or when a link breaks |
| `ombudsman.json` | `/ombudsman/<st>/`, the line at the bottom of each home page, state pages | Twice a year. `note` is for maintainers (how it was verified, conflicting sources); only `publicNote` appears on the site |

Data files themselves (CMS Provider Data Catalog, Change of Ownership, Chain Performance Measures, Census Gazetteer) are downloaded fresh on every build by `fetch_data.py`.

## Rules quoted in copy (federal nursing home requirements, 42 CFR Part 483)

- Moving guide, admission agreement: no third-party guarantee of payment as a condition of admission, and no waiver of Medicare/Medicaid rights: 42 CFR 483.15(a)(2)–(3).
- Moving guide, care plan timing: baseline care plan within 48 hours, 483.21(a); comprehensive assessment within 14 days, 483.20(b)(2)(i); right to take part in care planning, 483.10(c).
- Tour checklist: daily posting of nurse staffing, 483.35(g); most recent inspection results available to read, 483.10(g)(11).
- Ombudsman program description: Older Americans Act, Title VII; 45 CFR Part 1324.
- Medicaid look-back on transfers: Social Security Act §1917(c) (60 months).

Inspection report guide (`content/inspection_guide.html`, checked 2026-12-23): inspection frequency, 42 CFR 488.308; seriousness levels, 488.404; immediate jeopardy, 488.301; posting reports and keeping 3 years available, 483.10(g)(11); star rating method and disputed citations, data.cms.gov/provider-data/topics/nursing-homes/technical-details. Figures are counted from the Health Deficiencies file on each build.

Staffing guide (`content/staffing_guide.html`, checked 2026-12-23): sufficient staff, RN 8 hours a day, licensed nurse around the clock, daily posting and 18-month retention, 42 CFR 483.35; national hours minimum repealed, 90 FR 55687 (Dec. 3, 2025), re-check for new rules each year; what the measures and star rating include, data.cms.gov/provider-data/topics/nursing-homes/technical-details and Medicare.gov Care Compare. Figures are counted from the Provider Information file on each build; the turnover comparison is left out if the data stops supporting it.

Star ratings guide (`content/star_guide.html`, checked 2026-12-23): rating steps, state curve, abuse icon cap, Special Focus Facilities, 15 quality measures and trophy icon, CMS Five-Star Technical Users' Guide, September 2026 (cms.gov/medicare/provider-enrollment-and-certification/certificationandcomplianc/downloads/usersguide.pdf); choosing a nearby home, CMS Five-Star Quality Rating System page. CMS revises the guide a few times a year; re-check its "Revisions" section. Trophy icon: CMS memo QSO-26-14-NH, revised 2026-09-29 (icon shown from October 8, 2026; criteria in Appendix A); re-check the criteria when CMS revises the memo.

Choosing guide (`content/choosing_guide.html`, checked 2026-12-23): hospital list and freedom to choose, 42 CFR 482.43; no third-party guarantee, 483.15(a)(3); three-day stay, see medicare.json. Fines guide (`content/fines_guide.html`): 42 CFR 488.404, 488.408, 488.417, 488.436, 488.438. Ownership guide (`content/ownership_guide.html`): reasons for discharge, 42 CFR 483.15(c)(1); surveys after a change, 488.308(e). Figures are counted from the CMS files on each build.

Citation tag explanations (`content/tag_explanations.json`) were written from Medicare's tag descriptions and 42 CFR Part 483 / CMS State Operations Manual Appendix PP. Tags that predate the 2017 renumbering are marked "(older tag)".
