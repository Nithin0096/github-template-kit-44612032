"""Tests for the pandas core. Run: pytest -q"""

from pathlib import Path

import pandas as pd
import pytest

import cleaner

DATA = Path(__file__).resolve().parent.parent / "data"
TEST_INPUTS = DATA / "test_inputs"


def load(name: str) -> pd.DataFrame:
    return cleaner.load_csv((TEST_INPUTS / name).read_bytes())


# --- Loading and validation -------------------------------------------------

def test_sample_csv_loads_with_required_columns():
    df = cleaner.load_csv((DATA / "messy_contacts.csv").read_bytes())
    assert len(df) >= 100
    assert list(df.columns) == cleaner.REQUIRED_COLUMNS


@pytest.mark.parametrize("name, expected", [
    ("01_empty_file.csv", "empty"),
    ("02_header_only.csv", "no data rows"),
    ("03_wrong_columns.csv", "Missing required column"),
    ("04_misnamed_headers.csv", "Did you mean"),
    ("05_not_a_csv.csv", "valid CSV"),
    ("10_semicolon_delimited.csv", "semicolon"),
])
def test_bad_files_give_clear_errors(name, expected):
    with pytest.raises(cleaner.DataLoadError, match=expected):
        load(name)


def test_extra_column_is_accepted_and_left_alone():
    df = load("09_extra_column.csv")
    assert cleaner.extra_columns(df) == ["notes"]
    out, _, _ = cleaner.apply_rules(df, [{"column": "full_name", "fix": "trim_whitespace"}])
    pd.testing.assert_series_equal(out["notes"], df["notes"])


def test_ids_and_phones_keep_leading_zeros():
    df = cleaner.load_csv(b"record_id,full_name,phone,email,city,signup_date\n007,A B,09876543210,a@example.com,Pune,2024-01-01\n")
    assert df.loc[0, "record_id"] == "007"
    assert df.loc[0, "phone"] == "09876543210"


# --- Edge cases from the brief ----------------------------------------------

def test_entirely_empty_column_is_reported_and_fixes_do_nothing():
    df = load("06_entirely_empty_column.csv")
    prof = cleaner.profile(df)
    assert prof["column_profile"]["email"]["entirely_empty"] is True
    assert prof["column_profile"]["email"]["missing"] == len(df)
    assert cleaner.column_samples(df, "email") == []
    for fix in ("lowercase_email", "blank_invalid_email", "trim_whitespace"):
        pv = cleaner.preview_rule(df, {"column": "email", "fix": fix})
        assert pv["cells_changed"] == 0 and pv["rows_removed"] == 0


def test_records_differing_only_in_letter_case_are_detected():
    df = load("07_case_only_duplicates.csv")
    prof = cleaner.profile(df)
    assert prof["exact_duplicate_rows"] == 0
    assert prof["case_insensitive_duplicate_rows"] == 1
    out, steps, log = cleaner.apply_rules(df, [{"column": "ALL", "fix": "drop_case_insensitive_duplicates"}])
    assert len(out) == 2 and steps[0].rows_removed == 1
    assert list(out["record_id"]) == ["D001", "D003"]  # first occurrence kept
    assert (log["column"] == "(row removed)").sum() == 1


def test_already_clean_file_scores_100():
    prof = cleaner.profile(load("08_already_clean.csv"))
    assert prof["quality_score"] == 100.0


# --- Individual fixes ---------------------------------------------------------

def make(**cols):
    base = {c: ["x"] * len(next(iter(cols.values()))) for c in cleaner.REQUIRED_COLUMNS}
    base.update(cols)
    return pd.DataFrame(base, dtype=str)


def test_phone_standardisation():
    df = make(phone=["098765 43210", "+91-9876543210", "91 9876543210", "987.654.3210", "12345", "(+91) 98765-43210"])
    out, notes = cleaner.run_fix(df, {"column": "phone", "fix": "standardize_phone"})
    assert list(out["phone"]) == ["+919876543210"] * 4 + ["12345", "+919876543210"]
    assert "1 phone value" in notes[0]


def test_date_standardisation_day_first_and_unreadable_left_alone():
    df = make(signup_date=["05/03/2024", "2024/03/05", "Mar 05, 2024", "5 March 2024", "31/02/2024", "05.03.2024"])
    out, notes = cleaner.run_fix(df, {"column": "signup_date", "fix": "standardize_date"})
    assert list(out["signup_date"]) == ["2024-03-05"] * 4 + ["31/02/2024", "2024-03-05"]
    assert "1 date value" in notes[0]


def test_email_fixes():
    df = make(email=[" A.B@Example.COM ", "bad@@example.com", "no-at-sign.example.com", "ok@example.org"])
    out, _ = cleaner.run_fix(df, {"column": "email", "fix": "lowercase_email"})
    assert out["email"].iloc[0] == "a.b@example.com"
    out2, _ = cleaner.run_fix(out, {"column": "email", "fix": "blank_invalid_email"})
    assert out2["email"].isna().tolist() == [False, True, True, False]


def test_name_title_case_and_trim():
    df = make(full_name=["  rAHUL   sharma ", "PRIYA RAMAN"])
    out, _ = cleaner.run_fix(df, {"column": "full_name", "fix": "title_case"})
    assert list(out["full_name"]) == ["Rahul Sharma", "Priya Raman"]


def test_city_mapping_matches_ignoring_case_and_spaces():
    df = make(city=["Madras", " madras ", "Chennai", "Pune"])
    out, _ = cleaner.run_fix(df, {"column": "city", "fix": "map_city_variants"}, {"city_mapping": {"Madras": "Chennai"}})
    assert list(out["city"]) == ["Chennai", "Chennai", "Chennai", "Pune"]


def test_whitespace_only_becomes_missing_on_trim():
    df = make(city=["   ", "Pune"])
    out, _ = cleaner.run_fix(df, {"column": "city", "fix": "trim_whitespace"})
    assert pd.isna(out["city"].iloc[0])


# --- The critical rule: nothing changes unless applied ------------------------

def test_preview_and_profile_never_modify_the_data():
    df = cleaner.load_csv((DATA / "messy_contacts.csv").read_bytes())
    snapshot = df.copy()
    cleaner.profile(df)
    cleaner.ai_rules_payload(df, cleaner.profile(df))
    for code, spec in cleaner.FIX_LIBRARY.items():
        cleaner.preview_rule(df, {"column": spec.columns[0], "fix": code}, {"city_mapping": {"Madras": "Chennai"}})
    pd.testing.assert_frame_equal(df, snapshot)


def test_apply_logs_every_change_and_row_counts():
    df = cleaner.load_csv((DATA / "messy_contacts.csv").read_bytes())
    rules = [{"column": "ALL", "fix": "drop_exact_duplicates"}, {"column": "phone", "fix": "standardize_phone"}]
    out, steps, log = cleaner.apply_rules(df, rules)
    # order is fixed by the library (formatting before duplicate removal)
    assert [s.fix for s in steps] == ["standardize_phone", "drop_exact_duplicates"]
    assert steps[0].rows_before == len(df) and steps[-1].rows_after == len(out)
    assert sum(s.cells_changed for s in steps) == (log["column"] != "(row removed)").sum()
    assert sum(s.rows_removed for s in steps) == len(df) - len(out)


def test_ai_payload_is_a_sample_not_the_file():
    df = cleaner.load_csv((DATA / "messy_contacts.csv").read_bytes())
    payload = cleaner.ai_rules_payload(df, cleaner.profile(df), n_samples=8, mask=True)
    for col, entry in payload["columns"].items():
        assert len(entry.get("samples", [])) <= 8
    # masked personal columns contain no real letters or digits other than a/A/9
    for col in cleaner.PERSONAL_COLUMNS:
        for v in payload["columns"][col]["samples"]:
            assert set(v) <= set("aA9 .@_-+(),%")
    assert "record_id" not in str(payload["columns"]["record_id"].get("samples", ""))


# --- Search box ---------------------------------------------------------------

def test_search_finds_messy_names_ignoring_case_and_spaces():
    df = make(full_name=["  SUHANI   PANDYA ", "Priya Raman", "priya  raman", None],
              email=["a@example.com", "p@example.org", "x@example.org", "z@example.net"])
    assert list(cleaner.search_rows(df, "suhani pandya").index) == [0]
    assert list(cleaner.search_rows(df, "  PRIYA   raman").index) == [1, 2]
    assert len(cleaner.search_rows(df, "")) == 4            # empty query shows everything
    assert cleaner.search_rows(df, "nobody").empty
    assert cleaner.search_rows(df, "a.b(").empty             # plain text, not regex: no crash
    assert list(cleaner.search_rows(df, "example.org", list(df.columns)).index) == [1, 2]


def test_search_never_changes_the_data():
    df = cleaner.load_csv((DATA / "messy_contacts.csv").read_bytes())
    snapshot = df.copy()
    cleaner.search_rows(df, "suhani pandya")
    pd.testing.assert_frame_equal(df, snapshot)


# --- Plain-English search: pandas side ------------------------------------------

def test_filter_city_variants_and_month():
    df = cleaner.load_csv((DATA / "messy_contacts.csv").read_bytes())
    coimbatore = ["Coimbatore", "Kovai", "Coimbatur", "coimbatore"]
    jan, notes = cleaner.apply_filter(df, {"city_values": coimbatore, "signup_month": 1})
    assert sorted(jan["record_id"]) == ["C0038", "C0053", "C0069"]   # includes the 'Coimbatur' spelling
    may, _ = cleaner.apply_filter(df, {"city_values": coimbatore, "signup_month": 5})
    assert len(may) == 3
    assert any("unreadable signup_date" in n for n in notes)


def test_filter_never_changes_data_and_empty_city_list_matches_nothing():
    df = cleaner.load_csv((DATA / "messy_contacts.csv").read_bytes())
    snapshot = df.copy()
    out, _ = cleaner.apply_filter(df, {"city_values": []})
    assert out.empty
    pd.testing.assert_frame_equal(df, snapshot)


def test_describe_filter_is_readable():
    text = cleaner.describe_filter({"city_values": ["Coimbatore", "Kovai"], "signup_month": 5})
    assert text == "city is Coimbatore / Kovai · signup month is May"


def test_city_mapping_fills_in_local_names_the_ai_search_missed():
    df = cleaner.load_csv((DATA / "messy_contacts.csv").read_bytes())
    cities = [v["value"] for v in cleaner.city_values_payload(df)]
    mapping = {"Kovai": "Coimbatore", "Coimbatur": "Coimbatore", "Madras": "Chennai"}
    spec, added = cleaner.expand_city_values({"city_values": ["Coimbatore", "Coimbatur", "coimbatore"], "signup_month": 4}, cities, mapping)
    assert added == ["Kovai"]
    assert len(cleaner.apply_filter(df, spec)[0]) == 4      # 1 row without Kovai
    same, none_added = cleaner.expand_city_values({"signup_month": 4}, cities, mapping)
    assert none_added == [] and same == {"signup_month": 4}
