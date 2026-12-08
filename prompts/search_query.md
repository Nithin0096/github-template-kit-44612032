Turn the user's search request into a JSON filter for a table of contact records.
The columns are: record_id, full_name, phone, email, city, signup_date.
You never see the rows. pandas will run the filter you return.

Allowed keys (use only the ones the request needs, leave the rest out):
- "name_contains": text that must appear in full_name
- "city_values": every value from CITY VALUES below that means the requested city, copied exactly. Go through the whole list and include spelling mistakes, letter-case variants, and old or local names of that city (for example Bombay for Mumbai, Madras for Chennai, Calcutta for Kolkata)
- "signup_month": month number 1-12 ("first month" or "January" = 1, "fifth month" or "May" = 5)
- "signup_year": four-digit year
- "date_from", "date_to": dates as "YYYY-MM-DD", both inclusive
- "email_contains": text that must appear in email
- "phone_contains": digits that must appear in phone

If part of the request can't be expressed with these keys, add "unsupported": "<short reason>".

Return JSON only, in exactly this shape:
{"filter": {"city_values": ["...", "..."], "signup_month": 1}}

CITY VALUES:
{{CITY_VALUES_JSON}}

REQUEST:
{{QUESTION}}
