"""Messy Data Cleaning Assistant — Streamlit UI.

Flow: upload → pandas profile → AI suggests rules → you approve or reject each one
→ pandas applies only the approved fixes → download the cleaned CSV and the log.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

import cleaner
import llm

SAMPLE_PATH = Path(__file__).resolve().parent / "data" / "messy_contacts.csv"
APPROVE, REJECT = "✅ Approve", "❌ Reject"

st.set_page_config(page_title="Messy Data Cleaning Assistant", page_icon="🧹", layout="wide")


# ---------------------------------------------------------------------------
# State helpers
# ---------------------------------------------------------------------------

DOWNSTREAM = ["explain", "explain_error", "rules", "rules_error", "rules_payload",
              "city", "city_error", "city_payload", "applied"]


def init_state() -> None:
    defaults = {"file_sig": None, "file_name": None, "df": None, "prof": None,
                "load_error": None, "gen": 0, "sample_bytes": None}
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)
    for key in DOWNSTREAM:
        st.session_state.setdefault(key, None)


def reset_downstream() -> None:
    for key in DOWNSTREAM:
        st.session_state[key] = None
    st.session_state.gen += 1


def show(value) -> str:
    """Make empty values and stray spaces visible in preview tables."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "∅ (empty)"
    text = str(value)
    if text == "":
        return "∅ (empty)"
    if text != text.strip() or "  " in text:
        return f'"{text}"'
    return text


def visible(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    out = df.copy()
    for c in cols:
        if c in out.columns:
            out[c] = out[c].map(show)
    return out


SEARCH_NAME, SEARCH_AI = "🔍 By name", "💬 Ask in plain English (AI)"


def search_box(data: pd.DataFrame, key: str) -> pd.DataFrame:
    """Search above a table. Read-only: it only filters what you see, the data is not changed."""
    mode = st.radio("Search mode", [SEARCH_NAME, SEARCH_AI], horizontal=True, key=f"{key}_mode",
                    label_visibility="collapsed")
    if mode == SEARCH_AI:
        return ai_search(data, key)
    q_col, all_col = st.columns([4, 1])
    query = q_col.text_input("🔍 Search by name", key=f"{key}_query", placeholder="e.g. priya raman",
                             help="Ignores letter case and extra spaces. Only filters what you see; the data is not changed.")
    with all_col:
        st.write("")
        st.write("")
        all_cols = st.checkbox("Search all columns", key=f"{key}_all")
    columns = list(data.columns) if all_cols else ["full_name"]
    shown = cleaner.search_rows(data, query, columns)
    if query.strip():
        if shown.empty:
            st.info(f"No rows match '{query.strip()}'.")
        else:
            st.caption(f"{len(shown)} of {len(data)} rows match '{query.strip()}'.")
    return shown


def city_mapping_for_search(data: pd.DataFrame, key: str) -> dict:
    """variant -> standard city name, so a search for one city also finds its other spellings.

    Reuses the mapping from 'Get AI cleaning suggestions' when it exists for this table,
    otherwise asks for it once and caches it. If that fails, search still works without it.
    """
    if key == "search_original" and st.session_state.get("city"):
        return {m["variant"]: m["standard"] for m in st.session_state.city.valid}
    cache_key = f"{key}_city_map"
    sig = hashlib.md5(pd.util.hash_pandas_object(data["city"].fillna(""), index=False).values.tobytes()).hexdigest()
    cached = st.session_state.get(cache_key)
    if cached and cached["sig"] == sig:
        return cached["mapping"]
    mapping = {}
    try:
        res = llm.suggest_city_mapping(cleaner.city_values_payload(data), api_key, model)
        mapping = {m["variant"]: m["standard"] for m in res.valid}
    except llm.LLMError:
        pass
    st.session_state[cache_key] = {"sig": sig, "mapping": mapping}
    return mapping


def ai_search(data: pd.DataFrame, key: str) -> pd.DataFrame:
    """The AI turns your sentence into a filter; pandas finds the rows."""
    q_col, b_col = st.columns([4, 1])
    question = q_col.text_input(
        "💬 Ask in plain English", key=f"{key}_ai_q",
        placeholder="e.g. people in Coimbatore who signed up in the first month",
        help="Only your question and the list of city names go to the AI, never the rows. pandas runs the filter.")
    with b_col:
        st.write("")
        st.write("")
        go = st.button("Search", key=f"{key}_ai_go", type="primary", width="stretch",
                       disabled=not (api_key and question.strip()))
    if not api_key:
        st.caption("Add a Groq API key to use plain-English search.")
    state_key = f"{key}_ai_result"
    if go:
        with st.spinner("Turning your question into a filter…"):
            try:
                cities = [v["value"] for v in cleaner.city_values_payload(data)]
                result = llm.parse_search(question, cities, api_key, model)
                if result.data.get("city_values"):
                    city_mapping_for_search(data, key)
                st.session_state[state_key] = {"question": question.strip(), "error": None, "result": result}
            except llm.LLMError as exc:
                st.session_state[state_key] = {"question": question.strip(), "error": str(exc), "result": None}
    saved = st.session_state.get(state_key)
    if not saved:
        return data
    if saved["error"]:
        st.error(saved["error"])
        return data
    res: llm.AIResult = saved["result"]
    spec = res.data
    if spec.get("city_values"):
        all_cities = [v["value"] for v in cleaner.city_values_payload(data)]
        spec, added = cleaner.expand_city_values(spec, all_cities, city_mapping_for_search(data, key))
        if added:
            st.caption("➕ Also included from the AI city mapping: " + ", ".join(added))
    st.markdown(f"**Understood as:** {cleaner.describe_filter(spec)}")
    for note in res.invalid:
        st.caption(f"⚠️ {note}")
    shown, notes = cleaner.apply_filter(data, spec)
    if shown.empty:
        st.info(f"No rows match '{saved['question']}'.")
    else:
        st.caption(f"{len(shown)} of {len(data)} rows match '{saved['question']}' (filtered by pandas).")
    for note in notes:
        st.caption(f"ℹ️ {note}")
    with st.expander("What was sent to the AI, and what it returned"):
        st.code(res.prompt, language="markdown")
        st.code(res.raw, language="json")
    return shown


init_state()


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

api_key = llm.get_api_key()
model = llm.get_model()

with st.sidebar:
    st.header("Settings")
    if api_key:
        st.success("Groq API key loaded (from secrets / .env)")
    else:
        st.error("No GROQ_API_KEY found. Add it to `.streamlit/secrets.toml` or `.env`. "
                 "The pandas report still works; AI features are disabled.")
    st.caption(f"Model: `{model}`")
    prompt_label = st.selectbox("Rule-suggestion prompt", list(llm.PROMPT_VERSIONS),
                                help="v2 adds one worked example to v1. Switch to compare them.")
    prompt_name = llm.PROMPT_VERSIONS[prompt_label]
    mask = st.toggle("Mask names, phones and emails before sending to the AI", value=True,
                     help="Letters become a/A and digits become 9, so the AI sees the format but not the person.")
    n_samples = st.slider("Sample values per column sent to the AI", 3, 15, 8)
    st.divider()
    st.markdown("**How it works**\n\n1. pandas profiles the file\n2. The AI suggests fixes from a fixed list\n"
                "3. You approve or reject each one\n4. pandas runs only the approved fixes\n5. Every change is logged")
    if st.button("Start over"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()


# ---------------------------------------------------------------------------
# 1. Upload
# ---------------------------------------------------------------------------

st.title("🧹 Messy Data Cleaning Assistant")
st.caption("The AI suggests fixes. You approve each one. pandas executes it. Nothing changes without your approval.")

st.header("1. Upload your CSV")
up_col, sample_col = st.columns([3, 1])
uploaded = up_col.file_uploader("Upload a CSV with columns: " + ", ".join(cleaner.REQUIRED_COLUMNS), type=["csv"])
with sample_col:
    st.write("")
    st.write("")
    if st.button("Use sample CSV", key="load_sample", width="stretch"):
        st.session_state.sample_bytes = SAMPLE_PATH.read_bytes()

if uploaded is not None:
    file_bytes, file_name = uploaded.getvalue(), uploaded.name
elif st.session_state.sample_bytes is not None:
    file_bytes, file_name = st.session_state.sample_bytes, SAMPLE_PATH.name
else:
    st.info("Upload a CSV or click **Use sample CSV** to start.")
    st.stop()

sig = hashlib.md5(file_bytes).hexdigest()
if sig != st.session_state.file_sig:
    st.session_state.file_sig = sig
    st.session_state.file_name = file_name
    reset_downstream()
    try:
        df_loaded = cleaner.load_csv(file_bytes)
        st.session_state.df = df_loaded
        st.session_state.prof = cleaner.profile(df_loaded)
        st.session_state.load_error = None
    except cleaner.DataLoadError as exc:
        st.session_state.df = None
        st.session_state.prof = None
        st.session_state.load_error = str(exc)

if st.session_state.load_error:
    st.error(f"**Can't use this file.** {st.session_state.load_error}")
    st.stop()

df: pd.DataFrame = st.session_state.df
prof: dict = st.session_state.prof

st.success(f"Loaded **{st.session_state.file_name}**: {len(df)} rows × {len(df.columns)} columns (all read as text, nothing changed).")
extras = cleaner.extra_columns(df)
if extras:
    st.info(f"Extra column(s) kept as they are and never sent to the AI: {', '.join(extras)}")
shown_df = search_box(df, "search_original")
st.dataframe(shown_df, height=260, width="stretch")


# ---------------------------------------------------------------------------
# 2. Data-quality report (pandas)
# ---------------------------------------------------------------------------

st.header("2. Data-quality report")
st.caption("Every number here is computed with pandas.")
m = st.columns(5)
m[0].metric("Quality score", f"{prof['quality_score']} / 100")
m[1].metric("Rows", prof["rows"])
m[2].metric("Missing cells", prof["missing_cells"])
m[3].metric("Exact duplicate rows", prof["exact_duplicate_rows"])
m[4].metric("Case-insensitive duplicates", prof["case_insensitive_duplicate_rows"])
parts = prof["score_parts"]
st.caption(f"Score = average of completeness {parts['completeness_pct']}%, validity {parts['validity_pct']}% "
           f"and uniqueness {parts['uniqueness_pct']}%.")

st.dataframe(cleaner.profile_table(prof), hide_index=True, width="stretch")

empty_cols = [c for c, p in prof["column_profile"].items() if p.get("entirely_empty")]
if empty_cols:
    st.warning(f"Entirely empty column(s): {', '.join(empty_cols)}. They are reported but no format fixes apply to them.")

with st.expander("How the quality score is calculated"):
    st.markdown(
        "- **Completeness** = share of required cells that are not empty.\n"
        "- **Validity** = share of filled cells (name, phone, email, city, date) already in the standard format.\n"
        "- **Uniqueness** = share of rows that are not exact or case-insensitive duplicates.\n"
        "- **Score** = the average of the three, × 100.\n\n"
        "'Non-standard' values can be fixed automatically; 'invalid' values cannot (for example a phone number "
        "with 5 digits) and are left for a human decision."
    )

groups = cleaner.case_duplicate_groups(df)
if not groups.empty:
    with st.expander(f"Rows that differ only in letter case / spacing ({len(groups)} group(s))"):
        st.dataframe(groups, hide_index=True, width="stretch")

if st.button("Explain this report in plain language (AI)", disabled=not api_key):
    with st.spinner("Asking the AI to explain the report…"):
        try:
            st.session_state.explain = llm.explain_report(cleaner.explain_payload(prof), api_key, model)
            st.session_state.explain_error = None
        except llm.LLMError as exc:
            st.session_state.explain_error = str(exc)

if st.session_state.explain_error:
    st.error(st.session_state.explain_error)
if st.session_state.explain:
    with st.container(border=True):
        st.markdown("**AI explanation** (numbers come from the pandas report above)")
        st.markdown(st.session_state.explain.data)
    with st.expander("What was sent to the AI (aggregate numbers only, no rows)"):
        st.code(st.session_state.explain.prompt, language="markdown")


# ---------------------------------------------------------------------------
# 3. AI suggestions
# ---------------------------------------------------------------------------

st.header("3. AI cleaning suggestions")
st.caption("The AI sees the profile numbers plus a few sample values per column — never the whole file. "
           "It can only choose fixes from a fixed list; it never edits rows.")

if st.button("Get AI cleaning suggestions", type="primary", disabled=not api_key):
    reset_downstream()
    payload = cleaner.ai_rules_payload(df, prof, n_samples=n_samples, mask=mask)
    city_payload = cleaner.city_values_payload(df)
    st.session_state.rules_payload = payload
    st.session_state.city_payload = city_payload
    with st.spinner("Asking the AI for cleaning rules…"):
        try:
            st.session_state.rules = llm.suggest_rules(payload, prompt_name, api_key, model)
        except llm.LLMError as exc:
            st.session_state.rules_error = str(exc)
    with st.spinner("Asking the AI to map city spelling variants…"):
        try:
            st.session_state.city = llm.suggest_city_mapping(city_payload, api_key, model)
        except llm.LLMError as exc:
            st.session_state.city_error = str(exc)
    st.session_state.rules_prompt_used = prompt_label

rules_res: llm.AIResult | None = st.session_state.rules
city_res: llm.AIResult | None = st.session_state.city
gen = st.session_state.gen

if st.session_state.rules_error:
    st.error(f"Rule suggestions failed: {st.session_state.rules_error}")
if st.session_state.city_error:
    st.error(f"City mapping failed: {st.session_state.city_error}")

if rules_res is None and city_res is None:
    st.info("Click **Get AI cleaning suggestions** when you're ready." if api_key
            else "Add a Groq API key to get AI suggestions.")
    st.stop()

previews = []
if rules_res:
    previews = [cleaner.preview_rule(df, r) for r in rules_res.valid]
    diag = llm.rules_diagnostics(rules_res, cleaner.issue_columns(prof),
                                 no_effect=sum(1 for p in previews if p["cells_changed"] == 0 and p["rows_removed"] == 0))
    st.markdown(f"**Prompt check** ({st.session_state.get('rules_prompt_used', prompt_label)}), computed in code:")
    st.dataframe(pd.DataFrame([diag]), hide_index=True, width="stretch")
    if rules_res.invalid:
        with st.expander(f"⚠️ {len(rules_res.invalid)} AI suggestion(s) rejected automatically (invalid output)"):
            st.dataframe(pd.DataFrame(rules_res.invalid), hide_index=True, width="stretch")
    if not rules_res.valid:
        st.info("The AI returned no valid rules for this file.")

with st.expander("What was sent to the AI, and what it returned"):
    if rules_res:
        st.markdown("**Rule prompt (sent)**")
        st.code(rules_res.prompt, language="markdown")
        st.markdown("**Raw AI reply**")
        st.code(rules_res.raw, language="json")
    if city_res:
        st.markdown("**City prompt (sent)** — distinct city values and counts only")
        st.code(city_res.prompt, language="markdown")
        st.markdown("**Raw AI reply**")
        st.code(city_res.raw, language="json")


# ---------------------------------------------------------------------------
# 4. Review and approve
# ---------------------------------------------------------------------------

st.header("4. Review and approve")
st.caption("Each card shows what pandas would change on your data. Pick Approve or Reject for every card. "
           "Cards left without a decision are not applied.")

decisions: list[tuple[dict, str | None]] = []
if rules_res:
    for i, (rule, pv) in enumerate(zip(rules_res.valid, previews)):
        spec = cleaner.FIX_LIBRARY[rule["fix"]]
        with st.container(border=True):
            st.markdown(f"**Rule {i + 1} · `{rule['column']}` · {spec.label}** &nbsp; (`{rule['fix']}`)")
            st.write(f"Issue (AI): {rule['issue']}")
            masked_note = " (masked sample)" if mask and rule["column"] in cleaner.PERSONAL_COLUMNS else ""
            st.markdown(f"AI example{masked_note}: `{show(rule['example_before'])}` → `{show(rule['example_after'])}`")
            st.caption(f"pandas will: {spec.description}")
            if pv["rows_removed"]:
                st.markdown(f"**pandas preview:** would remove **{pv['rows_removed']}** row(s)")
            elif pv["cells_changed"]:
                st.markdown(f"**pandas preview:** would change **{pv['cells_changed']}** cell(s) in {pv['rows_touched']} row(s)")
            else:
                st.warning("pandas preview: this rule would not change anything in your data.")
            for note in pv["notes"]:
                st.caption(f"ℹ️ {note}")
            if len(pv["sample"]):
                st.dataframe(visible(pv["sample"], ["before", "after"]), hide_index=True, width="stretch")
            choice = st.radio("Your decision", [APPROVE, REJECT], index=None, horizontal=True, key=f"dec_{gen}_{i}")
            decisions.append(({**rule, "source": "AI suggested, approved by user"}, choice))

city_rule, city_choice, city_rows = None, None, None
if city_res:
    with st.container(border=True):
        st.markdown("**City spelling variants · `city` · Map to standard names** &nbsp; (`map_city_variants`)")
        if not city_res.valid:
            st.info("The AI found no city spelling variants to map.")
        else:
            st.caption("Untick a row to reject that mapping, or edit the standard name. pandas applies only ticked rows.")
            counts = {v["value"]: v["rows"] for v in st.session_state.city_payload}
            editor_df = pd.DataFrame([{"apply": True, "variant": show(m["variant"]), "standard": m["standard"],
                                       "rows": counts.get(m["variant"], 0)} for m in city_res.valid])
            edited = st.data_editor(editor_df, key=f"city_editor_{gen}", hide_index=True, width="stretch",
                                    disabled=["variant", "rows"])
            city_rows = []
            for orig, (_, row) in zip(city_res.valid, edited.iterrows()):
                standard = str(row["standard"] or "").strip()
                city_rows.append({"variant": orig["variant"], "ai_standard": orig["standard"], "standard": standard,
                                  "apply": bool(row["apply"]) and bool(standard)})
            mapping = {r["variant"]: r["standard"] for r in city_rows if r["apply"]}
            edited_n = sum(1 for r in city_rows if r["apply"] and r["standard"] != r["ai_standard"])
            city_rule = {"column": "city", "fix": "map_city_variants", "issue": "City spelling variants",
                         "example_before": city_res.valid[0]["variant"], "example_after": city_res.valid[0]["standard"],
                         "source": f"AI mapping, reviewed by user ({edited_n} edited)", "mapping": mapping}
            pv = cleaner.preview_rule(df, city_rule, {"city_mapping": mapping})
            st.markdown(f"**pandas preview:** would change **{pv['cells_changed']}** cell(s) "
                        f"({len(mapping)} of {len(city_rows)} mappings ticked)")
            if len(pv["sample"]):
                st.dataframe(visible(pv["sample"], ["before", "after"]), hide_index=True, width="stretch")
            city_choice = st.radio("Your decision", [APPROVE, REJECT], index=None, horizontal=True, key=f"dec_{gen}_city")
        if city_res.invalid:
            with st.expander(f"⚠️ {len(city_res.invalid)} city mapping(s) rejected automatically (invalid output)"):
                st.dataframe(pd.DataFrame(city_res.invalid), hide_index=True, width="stretch")


# ---------------------------------------------------------------------------
# 5. Apply with pandas
# ---------------------------------------------------------------------------

st.header("5. Apply approved fixes")

approved = [r for r, c in decisions if c == APPROVE]
rejected = [r for r, c in decisions if c == REJECT]
undecided = [r for r, c in decisions if c is None]
city_mapping = {}
if city_rule:
    if city_choice == APPROVE and city_rule["mapping"]:
        approved.append(city_rule)
        city_mapping = city_rule["mapping"]
    elif city_choice == REJECT:
        rejected.append(city_rule)
    elif city_choice is None:
        undecided.append(city_rule)

c1, c2, c3 = st.columns(3)
c1.metric("Approved", len(approved))
c2.metric("Rejected", len(rejected))
c3.metric("No decision yet", len(undecided))
if undecided:
    st.warning(f"{len(undecided)} suggestion(s) have no decision and will **not** be applied.")

signature = json.dumps({"gen": gen, "approved": [(r["column"], r["fix"]) for r in approved],
                        "mapping": city_mapping}, sort_keys=True)

if st.button("Apply approved fixes with pandas", type="primary", disabled=not (approved or rejected)):
    ctx = {"city_mapping": city_mapping}
    cleaned, steps, change_log = cleaner.apply_rules(df, approved, ctx)
    st.session_state.applied = {"signature": signature, "cleaned": cleaned, "steps": steps,
                                "change_log": change_log, "prof_after": cleaner.profile(cleaned)}

applied = st.session_state.applied
if not applied:
    st.stop()
if applied["signature"] != signature:
    st.info("Your decisions changed since the last run. Click **Apply approved fixes with pandas** again.")
    st.stop()

cleaned: pd.DataFrame = applied["cleaned"]
steps = applied["steps"]
change_log: pd.DataFrame = applied["change_log"]
prof_after = applied["prof_after"]

r = st.columns(4)
r[0].metric("Rows", f"{prof['rows']} → {prof_after['rows']}", delta=prof_after["rows"] - prof["rows"], delta_color="off")
r[1].metric("Quality score", f"{prof['quality_score']} → {prof_after['quality_score']}",
            delta=round(prof_after["quality_score"] - prof["quality_score"], 1))
r[2].metric("Cells changed", int((change_log["column"] != "(row removed)").sum()))
r[3].metric("Rows removed", int((change_log["column"] == "(row removed)").sum()))

st.subheader("Cleaning log")
steps_df = pd.DataFrame([{
    "step": s.step, "column": s.column, "fix": s.fix_label, "source": s.source,
    "rows before": s.rows_before, "rows after": s.rows_after,
    "cells changed": s.cells_changed, "rows removed": s.rows_removed, "notes": " ".join(s.notes),
} for s in steps])
if steps_df.empty:
    st.info("No fixes were approved, so the data is unchanged.")
else:
    st.dataframe(steps_df, hide_index=True, width="stretch")
    for s in steps:
        part = change_log[change_log["step"] == s.step]
        with st.expander(f"Step {s.step}: {s.fix_label} on {s.column} — before / after ({len(part)} change(s))"):
            st.dataframe(visible(part.drop(columns=["step", "fix"]), ["old_value", "new_value"])
                         .rename(columns={"old_value": "before", "new_value": "after"}),
                         hide_index=True, width="stretch")

st.subheader("Suggestions you rejected")
rejected_rows = [{"column": x["column"], "fix": x["fix"], "issue": x.get("issue", "")} for x in rejected]
city_rejected = [r_ for r_ in (city_rows or []) if not r_["apply"]] if city_choice == APPROVE else []
city_edited = [r_ for r_ in (city_rows or []) if r_["apply"] and r_["standard"] != r_["ai_standard"]] if city_choice == APPROVE else []
for r_ in city_rejected:
    rejected_rows.append({"column": "city", "fix": "map_city_variants",
                          "issue": f"mapping '{r_['variant']}' → '{r_['ai_standard']}' unticked"})
if rejected_rows:
    st.dataframe(pd.DataFrame(rejected_rows), hide_index=True, width="stretch")
else:
    st.caption("None.")
if city_edited:
    st.caption("City mappings you edited: " + "; ".join(f"{e['variant']}: AI said '{e['ai_standard']}', you set '{e['standard']}'"
                                                        for e in city_edited))

st.subheader("Cleaned data")
shown_clean = search_box(cleaned, "search_cleaned")
st.dataframe(shown_clean, height=260, width="stretch")

report = {
    "generated_at": datetime.now().isoformat(timespec="seconds"),
    "source_file": st.session_state.file_name,
    "model": model,
    "rule_prompt": st.session_state.get("rules_prompt_used", prompt_label),
    "samples_masked_before_ai": mask,
    "rows_before": prof["rows"],
    "rows_after": prof_after["rows"],
    "quality_score_before": prof["quality_score"],
    "quality_score_after": prof_after["quality_score"],
    "steps": [asdict(s) for s in steps],
    "approved_rules": [{k: v for k, v in x.items() if k != "mapping"} for x in approved],
    "rejected_rules": rejected_rows,
    "undecided_rules": [{"column": x["column"], "fix": x["fix"]} for x in undecided],
    "invalid_ai_suggestions": (rules_res.invalid if rules_res else []) + (city_res.invalid if city_res else []),
    "city_mapping_applied": city_mapping,
    "city_mappings_edited": city_edited,
    "cell_level_changes": len(change_log),
}

stem = Path(st.session_state.file_name).stem
d1, d2, d3 = st.columns(3)
d1.download_button("⬇️ Cleaned CSV", cleaned.to_csv(index=False).encode("utf-8"),
                   file_name=f"{stem}_cleaned.csv", mime="text/csv", width="stretch")
d2.download_button("⬇️ Cleaning log (every change, CSV)", change_log.to_csv(index=False).encode("utf-8"),
                   file_name="cleaning_log.csv", mime="text/csv", width="stretch")
d3.download_button("⬇️ Cleaning report (JSON)", json.dumps(report, indent=2, default=str).encode("utf-8"),
                   file_name="cleaning_report.json", mime="application/json", width="stretch")
