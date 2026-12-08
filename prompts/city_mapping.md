Below are the distinct values of the "city" column and how many rows use each (counted by pandas).

Find values that refer to the same city: spelling mistakes, letter-case differences, extra spaces, and old or local names (for example Madras → Chennai). Map each such value to one standard name: the official modern English name of the city, in Title Case.

Rules:
- "variant" must be copied exactly from the list, including any spaces.
- Do not merge two genuinely different places. If you are not sure, leave the value out.
- Leave out values that are already the standard name.

Return JSON only, in exactly this shape:
{"mappings": [{"variant": "...", "standard": "..."}]}

City values:
{{CITY_VALUES_JSON}}
