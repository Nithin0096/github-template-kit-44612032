"""Recompute the app's "Prompt check" numbers for the saved live Groq runs.

Uses the same validator (llm.validate_rules) and pandas previews (cleaner.preview_rule)
as the app, so the numbers match what the app showed. Also flags AI examples that
don't match what pandas really does. Run from the project root:

    python scripts/score_live_runs.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import cleaner  # noqa: E402
import llm  # noqa: E402

df = cleaner.load_csv((ROOT / "data" / "messy_contacts.csv").read_bytes())
prof = cleaner.profile(df)
issue_cols = cleaner.issue_columns(prof)
city_values = [v["value"] for v in cleaner.city_values_payload(df)]

rows = []
for path in sorted((ROOT / "docs" / "live-runs").glob("sample_*.json")):
    run = json.loads(path.read_text(encoding="utf-8"))
    valid, invalid = llm.validate_rules(run["rules_raw"])
    previews = [cleaner.preview_rule(df, r) for r in valid]
    no_effect = [f"{r['fix']} on {r['column']}" for r, p in zip(valid, previews)
                 if p["cells_changed"] == 0 and p["rows_removed"] == 0]
    covered = {r["column"] for r in valid} & issue_cols
    missed = sorted(issue_cols - covered)
    c_valid, c_invalid = llm.validate_city_mapping(run["city_raw"], city_values)
    rows.append({
        "prompt": run["prompt"], "run": run["run"],
        "returned": len(valid) + len(invalid), "valid": len(valid), "rejected": len(invalid),
        "no_effect": len(no_effect), "covered": f"{len(covered)}/{len(issue_cols)}",
        "missed": ", ".join(missed) or "-", "no_effect_rules": "; ".join(no_effect) or "-",
        "city_valid": len(c_valid), "city_rejected": "; ".join(f"{json.loads(i['suggestion'])['variant']}: {i['reason']}" for i in c_invalid) or "-",
    })

for r in rows:
    print(json.dumps(r))
