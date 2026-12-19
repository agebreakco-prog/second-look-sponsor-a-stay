# Second Look: 3-minute demo video (script + storyboard)

Target length 2:45 (limit 3:00). Plain screen recording of the live demo, no fancy editing (rubric: "flashy video editing earns no extra points"; the Top-100 shortlist is decided on how clearly the video shows a WORKING system on fresh input).
Record at 1920x1080, browser zoom 110%, light theme. Narration = `narration.txt` (TTS file `narration.wav`, Windows SAPI voice, made locally). Cut the screen recording to the narration timings below.

| # | Time | Screen (what to record) | Narration |
|---|------|------------------------|-----------|
| 1 | 0:00-0:15 | Title card: "Second Look - Sponsor-a-Stay" + one line "runs entirely in your browser". Then the Sponsor board, top row. | S1 |
| 2 | 0:15-0:40 | Sponsor board. Hover a high-risk card (badge "68% risk of 100+ days", "gifts matched 1:1"). Point at the breakdown line "RM 10/day × 92 d". Switch sort to "Least funded", back to "Longest expected wait". | S2 |
| 3 | 0:40-1:05 | Click RM 25 on a high-risk pet → sandbox checkout dialog → Pay (simulated) → "Thank you! RM 25 settled + RM 25 matched". Progress bar moves; matching pool counter drops by 25. | S3 |
| 4 | 1:05-1:45 | Listing doctor → **Blank form** (fresh input). Type a new pet live: name "Kopi", cat, 14 months, 0 photos, fee RM 80, care "Not sure", description "Kopi is a calm adult cat. Looking for a home." (expect ~92 days, 68% risk; photo fix → ~86 d; apply all → ~71 d). Show expected wait, 100+ day risk, care cost, the coloured distribution bar. Show fixes with evidence labels ("Supported ..." in green on the photo fix, "Model estimate only" on the others). Click Apply on the photo fix, then Apply all: numbers update instantly. Click "Add to sponsor board". | S4 |
| 5 | 1:45-2:05 | Shelter batch → "Use sample CSV (30 listings)": table appears, "30 listings scored in ~25 ms in this browser". Click Download results. | S5 |
| 6 | 2:05-2:25 | Safeguards & ledger → "Simulate a bot burst": "25 blocked" summary; ledger rows in red. Point at Settled / Matched totals from step 3. | S6 |
| 7 | 2:25-2:45 | How it works & costs: model card (QWK, AUC, ms per prediction) and the cost table (≈$0 per 1,000 users vs ≈RM 900 raised). End card: links to notebook + GitHub. | S7 |

## Narration (also in narration.txt)

**S1.** Shelters pay for every day a pet waits. In PetFinder dot my's data, more than a quarter of listed pets were still waiting after one hundred days. Second Look turns that wait into a clear, fundable goal, and it runs entirely in your browser.

**S2.** This is the sponsor board. For every pet, a model trained on fifteen thousand PetFinder listings predicts how long it will wait. The goal is simple: expected days, times the shelter's daily care cost, plus any vet care still missing. Pets most likely to wait over a hundred days come first.

**S3.** A donor picks a pet and gives twenty five ringgit. This checkout is a sandbox, so no money moves. For high risk pets a sponsor matches the gift, so the progress bar moves by fifty.

**S4.** Rescuers get the listing doctor for free. Here is a brand new cat, typed in now. The model scores it instantly: about ninety days expected, and a two in three chance of waiting over a hundred days. It ranks fixes by estimated days saved, and labels the evidence honestly. Adding photos is backed by the data, because the same rescuer's listings with a photo waited about eleven days less. Other fixes are marked as model estimates. One click applies them, and one more puts the pet on the sponsor board.

**S5.** Shelters with many animals can upload a spreadsheet. Thirty listings are scored in a few milliseconds, ranked by risk, with the top fix and goal for each.

**S6.** Fundraising attracts abuse, so checkout has guards: rate limits, a honeypot field, a minimum form time, duplicate holds, match caps and velocity checks. Here, a burst of twenty five fake payments is fully blocked.

**S7.** The model is validated with cross validation grouped by rescuer, and its expected days are calibrated. It ships as a two hundred kilobyte file, so hosting is free and inference costs nothing. The notebook and code are linked below. Thank you.
