"""End-to-end test of the Streamlit app with a simulated Groq reply (no network, no key).

Uses Streamlit's AppTest to click through: load sample → get suggestions →
approve some, reject one → apply → check row counts, log and rejected list.
"""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import llm

APP = str(Path(__file__).resolve().parent.parent / "app.py")

APPROVE, REJECT = "✅ Approve", "❌ Reject"

FAKE_RULES = {"rules": [
    {"column": "full_name", "issue": "Mixed case and extra spaces", "fix": "title_case",
     "example_before": "  aaaaa   AAAAA ", "example_after": "Aaaaa Aaaaa"},
    {"column": "phone", "issue": "Mixed phone formats", "fix": "standardize_phone",
     "example_before": "99999-99999", "example_after": "+919999999999"},
    {"column": "signup_date", "issue": "Mixed date formats", "fix": "standardize_date",
     "example_before": "04 Jul 2024", "example_after": "2024-07-04"},
    {"column": "ALL", "issue": "Exact duplicate rows", "fix": "drop_exact_duplicates",
     "example_before": "", "example_after": ""},
    {"column": "email", "issue": "Some emails invalid", "fix": "blank_invalid_email",
     "example_before": "aaaa@@aaaa.aaa", "example_after": ""},
    {"column": "email", "issue": "made-up fix", "fix": "rewrite_rows", "example_before": "", "example_after": ""},
]}
FAKE_CITY = {"mappings": [{"variant": "Madras", "standard": "Chennai"}, {"variant": "Bombay", "standard": "Mumbai"},
                          {"variant": "Atlantis", "standard": "Nowhere"}]}


def fake_chat(prompt, api_key, model, json_mode, max_tokens=2000):
    if "REQUEST:" in prompt:
        return json.dumps({"filter": {"city_values": ["Coimbatore", "Kovai", "Coimbatur", "coimbatore"], "signup_month": 1}})
    if "Suggest cleaning rules" in prompt:
        return json.dumps(FAKE_RULES)
    if "city" in prompt and "mappings" in prompt:
        return json.dumps(FAKE_CITY)
    return "- The score is 74.4 out of 100."


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(llm, "chat", fake_chat)
    monkeypatch.setattr(llm, "get_api_key", lambda: "test-key")
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def test_full_flow_with_approval(app):
    at = app
    assert not at.exception
    at.button(key="load_sample").click().run()
    assert any("Loaded" in s.value for s in at.main.success)
    assert at.metric[0].value.startswith("74.4")

    at.button[2].click().run()  # Get AI cleaning suggestions (sidebar 'Start over' is [0], sample is [1])
    assert not at.exception
    radios = [r for r in at.radio if r.key and r.key.startswith("dec_")]
    assert len(radios) == 6  # 5 valid rules + city card; the made-up fix was rejected by the validator

    # Nothing is applied before a decision
    assert at.session_state["applied"] is None

    for r in radios[:4]:
        r.set_value(APPROVE)
    radios[4].set_value(REJECT)  # reject blank_invalid_email
    radios[5].set_value(APPROVE)  # city mapping
    at.run()
    apply_btn = [b for b in at.button if "Apply approved" in b.label][0]
    apply_btn.click().run()
    assert not at.exception

    applied = at.session_state["applied"]
    steps = applied["steps"]
    assert [s.fix for s in steps] == ["title_case", "standardize_phone", "standardize_date",
                                      "map_city_variants", "drop_exact_duplicates"]
    assert steps[0].rows_before == 130 and steps[-1].rows_after == 124
    assert "blank_invalid_email" not in [s.fix for s in steps]
    # rejected rule is listed for the report
    texts = " ".join(str(df.value.to_dict()) for df in at.dataframe)
    assert "blank_invalid_email" in texts
    assert len(at.get("download_button")) == 3


def test_ai_failure_shows_clear_message(monkeypatch):
    def broken_chat(*a, **k):
        raise llm.LLMError("Groq rate limit reached (429). Wait a minute and try again.")

    monkeypatch.setattr(llm, "chat", broken_chat)
    monkeypatch.setattr(llm, "get_api_key", lambda: "test-key")
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.button(key="load_sample").click().run()
    at.button[2].click().run()
    assert not at.exception
    errors = " ".join(e.value for e in at.error)
    assert "rate limit" in errors


def test_invalid_json_shows_clear_message(monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda *a, **k: "Here you go: not json at all")
    monkeypatch.setattr(llm, "get_api_key", lambda: "test-key")
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.button(key="load_sample").click().run()
    at.button[2].click().run()
    assert not at.exception
    assert "not valid JSON" in " ".join(e.value for e in at.error)


def test_no_api_key_disables_ai_but_report_works(monkeypatch):
    monkeypatch.setattr(llm, "get_api_key", lambda: None)
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.button(key="load_sample").click().run()
    assert not at.exception
    assert "No GROQ_API_KEY" in at.sidebar.error[0].value
    ai_btn = [b for b in at.button if "Get AI" in b.label][0]
    assert ai_btn.disabled


def test_search_box_filters_preview(app):
    at = app
    at.button(key="load_sample").click().run()
    at.text_input(key="search_original_query").set_value("suhani pandya").run()
    assert not at.exception
    preview = at.dataframe[0].value
    assert len(preview) == 1 and preview["full_name"].iloc[0].strip().lower() == "suhani pandya"
    assert any("1 of 130 rows match" in c.value for c in at.caption)
    at.text_input(key="search_original_query").set_value("no such person").run()
    assert any("No rows match" in i.value for i in at.info)


def test_plain_english_search(app):
    at = app
    at.button(key="load_sample").click().run()
    at.radio(key="search_original_mode").set_value("💬 Ask in plain English (AI)").run()
    at.text_input(key="search_original_ai_q").set_value("coimbatore city on date for first month").run()
    at.button(key="search_original_ai_go").click().run()
    assert not at.exception
    assert any("Understood as:" in m.value and "January" in m.value for m in at.markdown)
    preview = at.dataframe[0].value
    assert sorted(preview["record_id"]) == ["C0038", "C0053", "C0069"]
    assert any("3 of 130 rows match" in c.value for c in at.caption)
