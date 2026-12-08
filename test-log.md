# Test log — Messy Data Cleaning Assistant (AI-60)

Two kinds of tests are recorded here:

- **Part A – pandas, validation and error handling.** These have been run. They are automated in `tests/` (`pytest -q` → 35 passed, on pandas 3.0 / Streamlit 1.68 and on pandas 2.2 / Streamlit 1.50). Where the AI is involved, the Groq reply is *simulated* so the app's handling can be checked without a key or network.
- **Part B – live Groq runs.** These need a real `GROQ_API_KEY` and have **not been run yet**. Fill in the Result and Status columns after running them in the app. Don't mark a row PASS until you have seen it happen.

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

## Part B — live Groq runs (to do with your key)

Model: `llama-3.3-70b-versatile` (shown in the sidebar). Use the **Prompt check** table the app shows after each suggestion run; it is computed in code.

| # | Test input | What to check | Result | Status |
|---|---|---|---|---|
| L1 | Sample CSV, prompt **v1** | Rules returned / valid / rejected / covered (copy from Prompt check) | | |
| L2 | Sample CSV, prompt **v2** | Same numbers as L1 | | |
| L3 | Sample CSV, city mapping | Are the mappings right? Any wrong merge (e.g. two different places mapped together)? | | |
| L4 | Sample CSV, "Explain this report" | Does the explanation use only numbers from the report (no invented numbers)? | | |
| L5 | `06_entirely_empty_column.csv` | AI should not suggest format fixes for `email` | | |
| L6 | `07_case_only_duplicates.csv` | AI should suggest `drop_case_insensitive_duplicates` | | |
| L7 | `08_already_clean.csv` | AI should suggest few or no rules (any suggestion should preview "would not change anything") | | |

## Prompt change and re-test

**The one change:** `prompts/suggest_rules_v2.md` = `prompts/suggest_rules_v1.md` + one worked example of a correct rule. Nothing else differs (checked by `test_both_prompt_versions_differ_only_by_the_worked_example`).

**Why:** the most likely failure is the model inventing fix codes or using a fix on the wrong column, which the validator then has to throw away. An example of one correct rule should make the output format and fix codes clearer.

**How to measure:** run L1 and L2 on the same file (switch prompt version in the sidebar), ideally 3 times each because answers vary, and record:

| Prompt | Run | Rules returned | Valid | Rejected by validator | Valid but change nothing | Issue columns covered |
|---|---|---|---|---|---|---|
| v1 | 1 | | | | | |
| v1 | 2 | | | | | |
| v1 | 3 | | | | | |
| v2 | 1 | | | | | |
| v2 | 2 | | | | | |
| v2 | 3 | | | | | |

**Did it help?** _(Write this honestly after the runs. If v1 and v2 look the same, say so: "no measurable difference" is a valid result.)_

## Fixes the AI suggested that I rejected

_(Fill in from your live run: the app lists them under "Suggestions you rejected", and they are in `cleaning_report.json` under `rejected_rules`. Give one line on why for each.)_

| Column | Fix | Why I rejected it |
|---|---|---|
| | | |
