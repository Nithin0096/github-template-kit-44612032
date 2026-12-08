# Test log — Messy Data Cleaning Assistant (AI-60)

Two kinds of tests are recorded here:

- **Part A – pandas, validation and error handling.** These have been run. They are automated in `tests/` (`pytest -q` → 49 passed, on pandas 3.0 / Streamlit 1.68 and on pandas 2.2 / Streamlit 1.50). Where the AI is involved, the Groq reply is *simulated* so the app's handling can be checked without a key or network.
- **Part B – live Groq runs.** Run on the deployed app (https://nithin0096-messy-data-cleaning-project-app-ahpkfr.streamlit.app/) on 8 Dec 2026 with model `openai/gpt-oss-120b`. The raw AI replies are saved in `docs/live-runs/`, and `python scripts/score_live_runs.py` recomputes the Prompt-check numbers from them with the app's own code.

Test files live in `data/test_inputs/`. The main sample is `data/messy_contacts.csv` (130 rows).

## Part A — run, results recorded

| # | Test input | Expected | Actual result | Status |
|---|---|---|---|---|
| 1 | `data/messy_contacts.csv` | Loads, preview shown, profile computed by pandas | 130 rows × 6 cols; score 74.4; 26 missing cells; 6 exact duplicates; 4 case-insensitive duplicates; 6 duplicate IDs | PASS |
| 2 | `01_empty_file.csv` (0 bytes) | Clear error, no crash | "The file is empty. Upload a CSV with a header row and at least one data row." | PASS |
| 3 | `02_header_only.csv` | Clear error | "The file has the right headers but no data rows." | PASS |
| 4 | `03_wrong_columns.csv` (sales data) | Clear error listing missing columns | Lists all 6 missing columns, shows the columns found, "This doesn't look like the contacts file." | PASS |
| 5 | `04_misnamed_headers.csv` ("Full Name", "E-mail"…) | Error with rename hints | "Did you mean: 'Record ID' → rename to 'record_id'; 'Full Name' → …" | PASS |
| 6 | `05_not_a_csv.csv` (free text) | Clear error | "This doesn't look like a valid CSV: some lines have a different number of fields…" | PASS |
| 7 | `06_entirely_empty_column.csv` (**edge case**: email column 100% empty) | Reported as entirely empty; no crash; no format fix changes anything; AI gets no samples for it | 20 rows; email missing = 20 (100%), flagged "entirely empty"; warning shown; email fixes preview "would not change anything"; `samples: []` in AI payload | PASS |
| 8 | `07_case_only_duplicates.csv` (**edge case**: two records differ only in letter case) | Detected as duplicate, removed only if approved, first row kept | Profile: 0 exact, 1 case-insensitive duplicate (D001 / D002 shown as a group). After approving `drop_case_insensitive_duplicates`: 3 → 2 rows, D001 kept, removal logged | PASS |
| 9 | `08_already_clean.csv` | Score 100, nothing to fix | Score 100.0, 0 non-standard / invalid values | PASS |
| 10 | `09_extra_column.csv` (extra `notes` column) | Accepted; extra column untouched and never sent to AI | Accepted with info message; `notes` identical after cleaning; not in AI payload | PASS |
| 11 | `10_semicolon_delimited.csv` | Clear error | "…The file looks semicolon-separated; save it as a comma-separated CSV." | PASS |
| 12 | Simulated AI reply that is not JSON | Clear error, nothing used | "The AI's reply was not valid JSON, so nothing was used…" | PASS |
| 13 | Simulated AI reply with an invented fix (`rewrite_rows`), unknown column, wrong column for a fix, duplicate rule | Each rejected by the validator with a reason, shown in UI | All rejected with reasons; listed under "AI suggestion(s) rejected automatically" | PASS |
| 14 | Simulated Groq errors (401 bad key, 429 rate limit) | Clear message in UI | "Groq rejected the API key (401)…" / "Groq rate limit reached (429)…" | PASS |
| 15 | No API key | AI buttons disabled, pandas report still works | Sidebar error, AI buttons disabled, report shown | PASS |
| 16 | Approve 5, reject 1 (simulated rules on sample) | Rejected rule not applied; listed as rejected; row counts and log shown | Steps applied in fixed order; 130 → 124 rows; rejected `blank_invalid_email` not applied and listed; 3 downloads offered | PASS |
| 17 | Nothing applied before approval | Data unchanged by profiling and previews | `test_preview_and_profile_never_modify_the_data` passes; `applied` stays empty until Apply is clicked | PASS |
| 18 | **Live:** wrong key in Streamlit Secrets | Clear message, no crash | "Groq rejected the API key (401). Check GROQ_API_KEY in your secrets or .env file." (happened for real on the first deploy) | PASS |
| 19 | **Live:** retired model | Clear message, no crash | "Model 'llama-3.3-70b-versatile' was not found on Groq…" (happened for real: Groq retired it for free-tier keys in Aug 2026; switched to `openai/gpt-oss-120b`) | PASS |
| 20 | Search box: `suhani pandya`, `  PRIYA   raman`, `nobody`, `a.b(`, empty | Finds messy names ignoring case/spaces; clear message when nothing matches; no crash on symbols; data unchanged | `suhani pandya` → 1 of 130 rows (`  SUHANI PANDYA   `); `nobody` → "No rows match"; `a.b(` → no match, no error; empty → all rows; data identical before/after | PASS |
| 21 | **Live:** Groq JSON mode fails on the city-mapping call | Clear message, rest of the page still works | "City mapping failed: The AI could not produce valid JSON this time. Click the button again to retry." Rule suggestions still loaded; a second click worked (happened for real during the demo run) | PASS |
| 22 | Plain-English search (simulated AI reply): "coimbatore city on date for first month", plus bad replies | Filter shown as "Understood as"; pandas finds rows incl. spelling variants; bad values dropped with notes | City = Coimbatore / Kovai / Coimbatur / coimbatore, month = January → 3 of 130 rows (C0069, C0053 *Coimbatur*, C0038). Month 5 → 3 rows. Made-up city, month 13, unknown key → dropped with notes; nothing usable → clear error | PASS |

## Part B — live Groq runs (deployed app, 8 Dec 2026)

Model: `openai/gpt-oss-120b`. Raw replies: `docs/live-runs/`.

| # | Test input | What was checked | Result | Status |
|---|---|---|---|---|
| L1 | Sample CSV, prompt **v1** (3 runs) | Prompt-check numbers | 11 / 10 / 10 rules, all valid, 0 rejected by the validator. Run 2 skipped `signup_date` entirely (covered 5/6). See table below | PASS (with one coverage miss) |
| L2 | Sample CSV, prompt **v2** (3 runs) | Prompt-check numbers | 8 / 13 / 10 rules, all valid, 0 rejected by the validator; covered 6/6 problem areas in all 3 runs | PASS |
| L3 | Sample CSV, city mapping (6 runs) | Are the mappings right? Any wrong merges? | Every spelling variant and old name mapped correctly in all 6 runs (Madras→Chennai, Bombay→Mumbai, Calcutta→Kolkata, Poona→Pune, Kovai→Coimbatore, Banglore→Bengaluru…). **New Delhi → Delhi** in 6/6 runs: debatable, they are not strictly the same place. The validator auto-rejected one hallucinated variant `"hyd..."` (2 runs) and one no-op `Delhi → Delhi` (1 run) | PASS — New Delhi flagged for human review |
| L4 | Sample CSV, "Explain this report" | Uses only report numbers? | Every number matched the pandas report (74.4; 96.7 / 34.1 / 92.3; 26 missing split 8/7/5/4/2; 9 and 12 invalid; 6 / 4 / 6 duplicates). No invented numbers. One misleading claim: it blamed low validity on the 21 *invalid* values, when it is mostly the ~390 *non-standard* (fixable) ones | PASS (no invented numbers), interpretation partly wrong |
| L5 | `06_entirely_empty_column.csv` | No format fixes suggested for `email` | AI received `"entirely_empty": true, "samples": []` for email and suggested **no** email rule. 4 rules for the other columns. (City mapping on this file missed `Kovai → Coimbatore`.) | PASS |
| L6 | `07_case_only_duplicates.csv` | AI suggests `drop_case_insensitive_duplicates` | Suggested it (and correctly no exact-duplicate rule). Approved all 5 cards on this test file and applied live: 3 → 2 rows, score 82.2 → 100.0, 3 cells changed, D002 removed, 5 steps logged | PASS |
| L7 | `08_already_clean.csv` | Few or no rules | Returned `{"rules": []}` and `{"mappings": []}`; app showed "The AI returned no valid rules for this file." Nothing to apply | PASS |
| L8 | Sample CSV, full demo run with human decisions | Approve/reject, apply, log | 10 rules + 27 city mappings. Approved 7 rules + city mapping (New Delhi → Delhi unticked); rejected `blank_invalid_email` and both `fill_missing_unknown`. Result: 130 → 120 rows, score 74.4 → 97.7, 423 cells changed, 10 rows removed, 8 steps logged | PASS |
| L9 | Plain-English search on the live app: "coimbatore city on date for first month", "coimbatore  fifth month singnup date", "coimbatore april" | Correct filter shown; pandas returns the right rows | Jan → 3 of 130 ✓, May → 3 of 130 ✓ (typo handled). For April the AI left out **Kovai** (local name) in both prompt wordings: 1 row instead of 4 ✗. Fixed in code: the search now adds spellings from the AI city mapping (which maps Kovai → Coimbatore reliably) and lists them | Jan/May PASS; April FAIL → fixed |
| L10 | Re-check on the live app after the fix: "coimbatore april" | Kovai rows included | "➕ Also included from the AI city mapping: Kovai"; Understood as city = Coimbatore / Coimbatur / coimbatore / Kovai, month = April → **4 of 130 rows** | PASS |

## Prompt change and re-test

**The one change:** `prompts/suggest_rules_v2.md` = `prompts/suggest_rules_v1.md` + one worked example of a correct rule. Nothing else differs (checked by `test_both_prompt_versions_differ_only_by_the_worked_example`).

**Why:** I expected the model to invent fix codes or use a fix on the wrong column. A worked example should make the format and codes clearer.

**Results** (sample CSV, same settings, 3 runs each; numbers from `scripts/score_live_runs.py`, which uses the app's validator and pandas previews):

| Prompt | Run | Rules returned | Valid | Rejected by validator | Valid but change nothing | Issue columns covered |
|---|---|---|---|---|---|---|
| v1 | 1 | 11 | 11 | 0 | 1 (`trim_whitespace` on phone) | 6/6 |
| v1 | 2 | 10 | 10 | 0 | 1 (`trim_whitespace` on phone) | **5/6** (missed `signup_date`) |
| v1 | 3 | 10 | 10 | 0 | 0 | 6/6 |
| v2 | 1 | 8 | 8 | 0 | 0 | 6/6 |
| v2 | 2 | 13 | 13 | 0 | 1 (`trim_whitespace` on phone) | 6/6 |
| v2 | 3 | 10 | 10 | 0 | 1 (`trim_whitespace` on phone) | 6/6 |

**Did it help? Slightly, and not conclusively.**
- The failure the change targeted never happened: the validator rejected **0** rules in all 6 runs, for both versions. With `gpt-oss-120b` and JSON mode the fix codes were always valid, so the example had nothing to fix there.
- v2 covered every problem area in 3/3 runs; v1 missed the date column once (2/3). That is the only measurable difference, and with 3 runs each it could be chance.
- "Change nothing" suggestions were the same for both (2 of 3 runs each).
- Example quality problems appeared with both: v1 run 3 made up whole example rows ("John Doe", `john@example.com`) instead of copying from the samples; v2 run 2 claimed `31/02/2024 → 2024-02-31`, an impossible date. In both cases pandas does the real work and the preview shows the true result: that date is left unchanged.

I kept v2 as the default because it never missed a column, but I would not claim it is better without more runs.

## AI suggestions rejected or flagged

Rejected automatically by the validator (live runs):

| Where | AI suggestion | Why it was rejected |
|---|---|---|
| City mapping (v2 runs 1–2) | `"hyd..." → Hyderabad` | Not a real value in the column (the model abbreviated `hyderabad`) |
| City mapping (v1 run 1) | `Delhi → Delhi` | Already standard, changes nothing |

Flagged during testing as suggestions a human should reject or think twice about:

| Column | AI suggestion | Why |
|---|---|---|
| city | `New Delhi → Delhi` | New Delhi is a district of Delhi, not a spelling variant. Merging them loses information. Untick this row in the city-mapping card |
| phone | `trim_whitespace` (4 of 6 runs) | pandas preview shows it changes 0 cells (no phone has extra spaces). In 2 runs the AI's example also claimed it would remove the space inside a number (`99 9999999999` → `999999999999`), which this fix doesn't do |
| email | `blank_invalid_email` | Destructive: 12 emails would be emptied. Originals stay in the log, but you may prefer to keep them and fix by hand |
| full_name / city | `fill_missing_unknown` (5 of 6 runs) | Writes the word "Unknown" into the data; leaving the cell empty is more honest for analysis |

_Your own final decisions when you run the app can be added here; the app also lists them under "Suggestions you rejected" and in `cleaning_report.json`._
