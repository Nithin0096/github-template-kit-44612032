# AI-assisted coding | Validating city names

**Reusable debugging prompt**

> Review validate_city_mapping for unexpected JSON types. Show how a malformed suggestion could reach the preview. Write a Python regression test and preserve valid spelling corrections.

## Bug found

The [validator](../4-mini-project/llm.py) called `str()` before checking the types. For the input below it accepted the literal text `['Coimbatore']` as a city name. That could put brackets and quotes into the exported CSV if approved.

```json
{"variant": "Kovai", "standard": ["Coimbatore"]}
```

## Fix

The AI-assisted patch checks both fields before stripping whitespace. Invalid items go into the rejection list so a later valid suggestion for the same city still works.

```python
if not isinstance(item["variant"], str) or not isinstance(item["standard"], str):
    invalid.append({"suggestion": json.dumps(item)[:200], "reason": "City names must be strings"})
    continue
variant, standard = item["variant"], item["standard"].strip()
```

## Verification

The [Python regression test](test_city_mapping.py) failed on the original function and passed on the patched function in isolation. It rejects a list and a numeric variant, then accepts the text mapping from Kovai to Coimbatore.

From the repository root, install dependencies with `python -m pip install -r 4-mini-project/requirements-dev.txt`. Run the regression with `python -m pytest -q 2-ai-coding/test_city_mapping.py`.
