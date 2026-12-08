You are given a data-quality profile of a CSV file of contact records.
The counts were computed with pandas and are correct; do not recalculate them.
"samples" are a few values from each column, not the whole file. When "samples_masked" is true, letters were replaced with a/A and digits with 9, but spaces and punctuation were kept, so you can still see the format.

Suggest cleaning rules. Each rule must use exactly one fix code from this list, and only on the columns listed for that code:
{{FIX_CATALOG}}

Rules:
- Only suggest a rule when the profile counts or samples show the problem.
- Use column "ALL" for row-level fixes (duplicate removal).
- Do not suggest city spelling mappings; they are handled in a separate step.
- Do not suggest anything for a column that is entirely empty except dropping or filling it.
- example_before must be copied from the samples; example_after is how that value should look after the fix.

Example of one correct rule (it shows the format only; include it only if the data has this problem):
{"column": "phone", "issue": "Phone numbers use mixed formats (spaces, dashes, leading 0, +91 prefix)", "fix": "standardize_phone", "example_before": "099999 99999", "example_after": "+919999999999"}

Return JSON only, in exactly this shape:
{"rules": [{"column": "...", "issue": "...", "fix": "...", "example_before": "...", "example_after": "..."}]}

Data profile:
{{PROFILE_JSON}}
