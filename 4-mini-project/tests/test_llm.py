"""Tests for AI-output handling (no network: the Groq call is simulated)."""

import json

import pytest

import llm


def test_parse_json_handles_code_fences():
    assert llm.parse_json('```json\n{"rules": []}\n```') == {"rules": []}


def test_parse_json_rejects_garbage_with_clear_message():
    with pytest.raises(llm.LLMError, match="not valid JSON"):
        llm.parse_json("Sure! Here are some rules: trim the names")


def test_validate_rules_keeps_good_and_rejects_bad():
    data = {"rules": [
        {"column": "phone", "issue": "mixed formats", "fix": "standardize_phone", "example_before": "a", "example_after": "b"},
        {"column": "phone", "issue": "again", "fix": "standardize_phone", "example_before": "a", "example_after": "b"},
        {"column": "email", "issue": "x", "fix": "delete_everything", "example_before": "", "example_after": ""},
        {"column": "salary", "issue": "x", "fix": "trim_whitespace", "example_before": "", "example_after": ""},
        {"column": "email", "issue": "x", "fix": "title_case", "example_before": "", "example_after": ""},
        {"column": "city", "issue": "variants", "fix": "map_city_variants", "example_before": "", "example_after": ""},
        {"column": "all", "issue": "dupes", "fix": "DROP_EXACT_DUPLICATES", "example_before": "", "example_after": ""},
        {"column": "full_name", "issue": "missing fields"},
        "not an object",
    ]}
    valid, invalid = llm.validate_rules(data)
    assert [(r["column"], r["fix"]) for r in valid] == [("phone", "standardize_phone"), ("ALL", "drop_exact_duplicates")]
    reasons = " | ".join(i["reason"] for i in invalid)
    for expected in ("Duplicate", "Unknown fix", "Unknown column", "not allowed", "separate city-mapping", "Missing field", "Not a JSON"):
        assert expected in reasons


def test_validate_rules_requires_rules_list():
    with pytest.raises(llm.LLMError, match="rules"):
        llm.validate_rules({"suggestions": "none"})


def test_empty_rules_list_is_valid_but_empty():
    assert llm.validate_rules({"rules": []}) == ([], [])


def test_city_mapping_validation():
    data = {"mappings": [
        {"variant": "Madras", "standard": "Chennai"},
        {"variant": "Atlantis", "standard": "Chennai"},
        {"variant": "Pune", "standard": "Pune"},
        {"variant": "Bombay", "standard": ""},
        {"variant": "Madras", "standard": "Chennai"},
    ]}
    valid, invalid = llm.validate_city_mapping(data, ["Madras", "Pune", "Bombay"])
    assert valid == [{"variant": "Madras", "standard": "Chennai"}]
    assert len(invalid) == 4


def test_missing_api_key_gives_clear_error():
    with pytest.raises(llm.LLMError, match="No Groq API key"):
        llm.chat("hi", api_key=None, model="x", json_mode=False)


def test_bad_api_key_is_reported_clearly(monkeypatch):
    """Simulate Groq returning 401 without touching the network."""
    import groq
    import httpx

    def fake_create(self, **kwargs):
        response = httpx.Response(401, request=httpx.Request("POST", "https://api.groq.com"))
        raise groq.AuthenticationError("Invalid API Key", response=response, body=None)

    monkeypatch.setattr("groq.resources.chat.completions.Completions.create", fake_create)
    with pytest.raises(llm.LLMError, match="rejected the API key"):
        llm.chat("hi", api_key="gsk_fake", model="llama-3.3-70b-versatile", json_mode=True)


def test_suggest_rules_end_to_end_with_simulated_reply(monkeypatch):
    reply = {"rules": [{"column": "phone", "issue": "mixed", "fix": "standardize_phone",
                        "example_before": "99999-99999", "example_after": "+919999999999"}]}
    sent = {}

    def fake_chat(prompt, api_key, model, json_mode, max_tokens=2000):
        sent["prompt"] = prompt
        return json.dumps(reply)

    monkeypatch.setattr(llm, "chat", fake_chat)
    res = llm.suggest_rules({"rows": 3, "columns": {}}, "suggest_rules_v2", "key", "model")
    assert len(res.valid) == 1 and not res.invalid
    assert "standardize_phone" in sent["prompt"] and "{{" not in sent["prompt"]


def test_both_prompt_versions_differ_only_by_the_worked_example():
    v1 = (llm.PROMPTS_DIR / "suggest_rules_v1.md").read_text().splitlines()
    v2 = (llm.PROMPTS_DIR / "suggest_rules_v2.md").read_text().splitlines()
    added = [line for line in v2 if line not in v1]
    removed = [line for line in v1 if line not in v2]
    assert removed == []
    assert any("Example of one correct rule" in line for line in added)


def test_request_settings_for_default_reasoning_model(monkeypatch):
    """gpt-oss gets low reasoning effort, hidden reasoning and extra token room; JSON mode is kept."""
    captured = {}

    class FakeMessage:
        content = '{"rules": []}'

    class FakeChoice:
        message = FakeMessage()
        finish_reason = "stop"

    class FakeResponse:
        choices = [FakeChoice()]

    def fake_create(self, **kwargs):
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr("groq.resources.chat.completions.Completions.create", fake_create)
    out = llm.chat("hi", api_key="gsk_fake", model=llm.DEFAULT_MODEL, json_mode=True, max_tokens=2000)
    assert out == '{"rules": []}'
    assert llm.DEFAULT_MODEL == "openai/gpt-oss-120b"
    assert captured["extra_body"] == {"reasoning_effort": "low", "include_reasoning": False}
    assert captured["max_completion_tokens"] == 5000
    assert captured["response_format"] == {"type": "json_object"}


def test_truncated_reply_gives_clear_message(monkeypatch):
    class FakeMessage:
        content = ""

    class FakeChoice:
        message = FakeMessage()
        finish_reason = "length"

    class FakeResponse:
        choices = [FakeChoice()]

    monkeypatch.setattr("groq.resources.chat.completions.Completions.create", lambda self, **k: FakeResponse())
    with pytest.raises(llm.LLMError, match="ran out of output tokens"):
        llm.chat("hi", api_key="gsk_fake", model=llm.DEFAULT_MODEL, json_mode=True)


# --- Plain-English search: AI side ----------------------------------------------

CITIES = ["Coimbatore", "Kovai", "Coimbatur", "coimbatore", "Pune"]


def test_search_spec_matches_city_case_insensitively_and_coerces_month():
    spec, notes = llm.validate_search_spec({"filter": {"city_values": ["COIMBATORE", "Kovai"], "signup_month": "1"}}, CITIES)
    assert spec == {"city_values": ["Coimbatore", "Kovai", "coimbatore"], "signup_month": 1}
    assert notes == []


def test_search_spec_drops_bad_values_with_notes():
    spec, notes = llm.validate_search_spec(
        {"filter": {"city_values": ["Atlantis"], "signup_month": 13, "shoe_size": 9, "date_from": "31/01/2024",
                    "phone_contains": "98-765", "unsupported": "sort by age"}}, CITIES)
    assert spec == {"city_values": [], "phone_contains": "98765"}
    joined = " | ".join(notes)
    for expected in ("shoe_size", "atlantis", "signup_month", "YYYY-MM-DD", "sort by age"):
        assert expected in joined


def test_search_spec_with_nothing_usable_raises():
    with pytest.raises(llm.LLMError, match="Couldn't turn that request"):
        llm.validate_search_spec({"filter": {"colour": "blue"}}, CITIES)
    with pytest.raises(llm.LLMError, match="no 'filter'"):
        llm.validate_search_spec(["not", "a", "dict"], CITIES)


def test_parse_search_sends_only_question_and_city_names(monkeypatch):
    sent = {}

    def fake_chat(prompt, api_key, model, json_mode, max_tokens=2000):
        sent["prompt"] = prompt
        return '{"filter": {"city_values": ["Coimbatore", "Kovai"], "signup_month": 5}}'

    monkeypatch.setattr(llm, "chat", fake_chat)
    res = llm.parse_search("coimbatore fifth month signup date", CITIES, "key", "model")
    assert res.data == {"city_values": ["Coimbatore", "Kovai", "coimbatore"], "signup_month": 5}  # lower-case spelling added by the validator
    assert "coimbatore fifth month signup date" in sent["prompt"] and "{{" not in sent["prompt"]
    assert "@" not in sent["prompt"]  # no emails / rows in the prompt
