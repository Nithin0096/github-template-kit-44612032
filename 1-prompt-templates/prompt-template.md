# Five prompt templates

These before/after pairs illustrate revisions for the contacts app. The first four link to the app prompts. The fifth is a manual review exercise. Replace double-braced fields with the relevant input.

## 1. Cleaning rules

**Before**

> Clean my CSV.

**After**

> Given {{PROFILE_JSON}}, suggest fixes only for observed problems. Choose a permitted column and fix from {{FIX_CATALOG}}. Copy the original sample exactly. Return JSON rules with column, issue, fix, example_before and example_after. Skip city mappings.

**Check** — A phone rule uses standardize_phone. Reject a made-up fix code.

[App prompt](../4-mini-project/prompts/suggest_rules_v2.md) · [Score 1/5 → 5/5](score-sheet.md)

## 2. City names

**Before**

> Correct the city names.

**After**

> Group spelling variants in {{CITY_VALUES_JSON}}. Copy each variant exactly. Omit uncertain matches and unchanged names. Return a JSON mappings array with variant and standard as strings.

**Check** — Accept Kovai → Coimbatore. Flag New Delhi → Delhi for review.

[App prompt](../4-mini-project/prompts/city_mapping.md) · [Score 1/5 → 5/5](score-sheet.md)

## 3. Quality summary

**Before**

> Summarize the report.

**After**

> Explain {{REPORT_JSON}} to a spreadsheet user in 4–7 bullets under 180 words. Use only supplied numbers. Cover completeness, validity and uniqueness. Name the worst columns and separate automatic fixes from human decisions.

**Check** — Do not invent percentages or suggest guessing missing emails.

[App prompt](../4-mini-project/prompts/explain_report.md) · [Score 1/5 → 5/5](score-sheet.md)

## 4. Contact search

**Before**

> Find January signups.

**After**

> Convert {{QUESTION}} into a JSON filter using cities in {{CITY_VALUES_JSON}}. Include all matching spellings. Use signup_month from 1 to 12. Report unsupported requests and never invent rows.

**Check** — For Coimbatore in January, check month 1 and include Kovai when listed.

[App prompt](../4-mini-project/prompts/search_query.md) · [Score 1/5 → 5/5](score-sheet.md)

## 5. Review a proposed fix

**Before**

> Check the AI output.

**After**

> Compare {{SUGGESTION}} with {{PANDAS_PREVIEW}}. Return a table with fix, changed cells, decision and reason. Reject zero-change fixes. Escalate deletions or conflicting examples to a human. Never infer a missing count.

**Check** — Reject phone whitespace trimming when the preview shows zero changes.

[Score 1/5 → 5/5](score-sheet.md)
