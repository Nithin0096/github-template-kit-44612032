"""Groq API layer: key handling, prompt loading, calls, and strict checking of AI output.

The AI only ever receives profile numbers and a few sample values per column
(see cleaner.ai_rules_payload), and its JSON is validated here before the app
shows it. Anything that doesn't fit the allowed fixes is rejected with a reason.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from dataclasses import dataclass, field
from pathlib import Path

from cleaner import AI_RULE_FIXES, FIX_LIBRARY, REQUIRED_COLUMNS, ROW_LEVEL, fix_catalog_text

DEFAULT_MODEL = "openai/gpt-oss-120b"  # Groq production model (llama-3.3-70b-versatile was retired Aug 2026)
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
RULE_FIELDS = ["column", "issue", "fix", "example_before", "example_after"]
PROMPT_VERSIONS = {"v2 (with worked example)": "suggest_rules_v2", "v1 (original)": "suggest_rules_v1"}


class LLMError(Exception):
    """Carries a message that is safe and clear to show in the UI."""


@dataclass
class AIResult:
    prompt: str                 # exact user prompt sent (system prompt is prompts/system.md)
    raw: str                    # raw text the model returned
    data: object = None         # parsed JSON (or text for the explanation)
    valid: list = field(default_factory=list)
    invalid: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def _from_secrets(name: str) -> str | None:
    try:
        import streamlit as st
        value = st.secrets.get(name)  # raises if there is no secrets file at all
        return str(value).strip() if value else None
    except Exception:
        return None


def get_api_key() -> str | None:
    """GROQ_API_KEY from Streamlit secrets first, then a local .env file."""
    key = _from_secrets("GROQ_API_KEY")
    if not key:
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass
        key = (os.getenv("GROQ_API_KEY") or "").strip() or None
    return key


def get_model() -> str:
    return _from_secrets("GROQ_MODEL") or (os.getenv("GROQ_MODEL") or "").strip() or DEFAULT_MODEL


def load_prompt(name: str, **values: str) -> str:
    text = (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


# ---------------------------------------------------------------------------
# Calling Groq
# ---------------------------------------------------------------------------

def chat(prompt: str, api_key: str, model: str, json_mode: bool, max_tokens: int = 2000) -> str:
    """One chat completion. Every failure becomes an LLMError with a readable message."""
    if not api_key:
        raise LLMError("No Groq API key found. Add GROQ_API_KEY to .streamlit/secrets.toml or a .env file.")
    try:
        from groq import (APIConnectionError, APIStatusError, APITimeoutError, AuthenticationError,
                          BadRequestError, Groq, NotFoundError, RateLimitError)
    except ImportError:
        raise LLMError("The 'groq' package is not installed. Run: pip install -r requirements.txt")

    client = Groq(api_key=api_key, timeout=60, max_retries=1)
    kwargs = {
        "model": model,
        "messages": [
            {"role": "system", "content": load_prompt("system")},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_completion_tokens": max_tokens,
    }
    if is_reasoning_model(model):
        # gpt-oss models think before answering. Keep thinking short, leave it out of the
        # reply, and give extra token room so the final answer isn't cut off.
        kwargs["max_completion_tokens"] = max_tokens + 3000
        kwargs["extra_body"] = {"reasoning_effort": "low", "include_reasoning": False}
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    try:
        response = client.chat.completions.create(**kwargs)
    except AuthenticationError:
        raise LLMError("Groq rejected the API key (401). Check GROQ_API_KEY in your secrets or .env file.")
    except RateLimitError:
        raise LLMError("Groq rate limit reached (429). Wait a minute and try again; the free tier has per-minute limits.")
    except NotFoundError:
        raise LLMError(f"Model '{model}' was not found on Groq. Set GROQ_MODEL to a current model from console.groq.com/docs/models.")
    except BadRequestError as exc:
        if "json_validate_failed" in str(exc):
            raise LLMError("The AI could not produce valid JSON this time. Click the button again to retry.")
        raise LLMError(f"Groq refused the request (400): {_short(exc)}")
    except APITimeoutError:
        raise LLMError("The Groq API timed out. Try again in a moment.")
    except APIConnectionError:
        raise LLMError("Could not connect to the Groq API. Check your internet connection.")
    except APIStatusError as exc:
        raise LLMError(f"Groq API error ({exc.status_code}): {_short(exc)}")

    choice = response.choices[0] if response.choices else None
    content = (choice.message.content or "").strip() if choice else ""
    if not content:
        if choice is not None and choice.finish_reason == "length":
            raise LLMError("The AI ran out of output tokens before answering. Try again, or use fewer sample values.")
        raise LLMError("The AI returned an empty response. Try again.")
    return content


def is_reasoning_model(model: str) -> bool:
    return model.startswith("openai/gpt-oss")


def _short(exc: Exception, limit: int = 200) -> str:
    text = str(exc)
    return text if len(text) <= limit else text[:limit] + "…"


def parse_json(text: str) -> object:
    """Parse the model's reply as JSON, tolerating ```json fences around it."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError:
                pass
    raise LLMError("The AI's reply was not valid JSON, so nothing was used. Try again, or switch prompt version.")


# ---------------------------------------------------------------------------
# Validating AI output
# ---------------------------------------------------------------------------

def validate_rules(data: object) -> tuple[list[dict], list[dict]]:
    """Keep only rules that name an allowed fix on an allowed column. Returns (valid, invalid)."""
    if isinstance(data, dict):
        items = data.get("rules")
    elif isinstance(data, list):
        items = data
    else:
        items = None
    if not isinstance(items, list):
        raise LLMError("The AI's JSON did not contain a 'rules' list, so no suggestions could be used.")

    valid, invalid, seen = [], [], set()
    for item in items:
        if not isinstance(item, dict):
            invalid.append({"suggestion": str(item)[:200], "reason": "Not a JSON object"})
            continue
        missing = [f for f in RULE_FIELDS if f not in item]
        if missing:
            invalid.append({"suggestion": json.dumps(item)[:200], "reason": f"Missing field(s): {', '.join(missing)}"})
            continue
        rule = {f: ("" if item[f] is None else str(item[f]).strip()) for f in RULE_FIELDS}
        rule["fix"] = rule["fix"].lower()
        if rule["column"].upper() == ROW_LEVEL:
            rule["column"] = ROW_LEVEL

        reason = None
        if rule["fix"] == "map_city_variants":
            reason = "City spelling mapping is handled by the separate city-mapping step"
        elif rule["fix"] not in FIX_LIBRARY:
            reason = f"Unknown fix '{rule['fix']}' (not in the allowed fix list)"
        elif rule["column"] not in REQUIRED_COLUMNS + [ROW_LEVEL]:
            reason = f"Unknown column '{rule['column']}'"
        elif rule["column"] not in FIX_LIBRARY[rule["fix"]].columns:
            reason = f"Fix '{rule['fix']}' is not allowed on column '{rule['column']}'"
        elif (rule["column"], rule["fix"]) in seen:
            reason = "Duplicate of an earlier suggestion"

        if reason:
            invalid.append({"suggestion": json.dumps(item)[:200], "reason": reason})
        else:
            seen.add((rule["column"], rule["fix"]))
            valid.append(rule)
    return valid, invalid


def validate_city_mapping(data: object, allowed_values: list[str]) -> tuple[list[dict], list[dict]]:
    """Keep mappings whose variant really exists in the column and whose standard name is sensible."""
    items = data.get("mappings") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise LLMError("The AI's JSON did not contain a 'mappings' list, so no city mapping could be used.")
    allowed = set(allowed_values)
    valid, invalid, seen = [], [], set()
    for item in items:
        if not isinstance(item, dict) or "variant" not in item or "standard" not in item:
            invalid.append({"suggestion": str(item)[:200], "reason": "Needs 'variant' and 'standard'"})
            continue
        if not isinstance(item["variant"], str) or not isinstance(item["standard"], str):
            invalid.append({"suggestion": json.dumps(item)[:200], "reason": "City names must be strings"})
            continue
        variant, standard = item["variant"], item["standard"].strip()
        if variant not in allowed:
            reason = "Variant is not a value in the city column"
        elif not standard or len(standard) > 60:
            reason = "Standard name is empty or too long"
        elif variant == standard:
            reason = "Already standard (no change)"
        elif variant in seen:
            reason = "Duplicate variant"
        else:
            reason = None
        if reason:
            invalid.append({"suggestion": json.dumps(item)[:200], "reason": reason})
        else:
            seen.add(variant)
            valid.append({"variant": variant, "standard": standard})
    return valid, invalid


# ---------------------------------------------------------------------------
# The three AI features
# ---------------------------------------------------------------------------

def suggest_rules(payload: dict, prompt_name: str, api_key: str, model: str) -> AIResult:
    prompt = load_prompt(prompt_name, FIX_CATALOG=fix_catalog_text(), PROFILE_JSON=json.dumps(payload, indent=1))
    raw = chat(prompt, api_key, model, json_mode=True)
    data = parse_json(raw)
    valid, invalid = validate_rules(data)
    return AIResult(prompt=prompt, raw=raw, data=data, valid=valid, invalid=invalid)


def suggest_city_mapping(city_values: list[dict], api_key: str, model: str) -> AIResult:
    if not city_values:
        raise LLMError("The city column is empty, so there is nothing to map.")
    prompt = load_prompt("city_mapping", CITY_VALUES_JSON=json.dumps(city_values, indent=1))
    raw = chat(prompt, api_key, model, json_mode=True)
    data = parse_json(raw)
    valid, invalid = validate_city_mapping(data, [v["value"] for v in city_values])
    return AIResult(prompt=prompt, raw=raw, data=data, valid=valid, invalid=invalid)


def explain_report(summary: dict, api_key: str, model: str) -> AIResult:
    prompt = load_prompt("explain_report", REPORT_JSON=json.dumps(summary, indent=1))
    raw = chat(prompt, api_key, model, json_mode=False, max_tokens=600)
    return AIResult(prompt=prompt, raw=raw, data=raw)


SEARCH_KEYS = {"name_contains", "city_values", "signup_month", "signup_year",
               "date_from", "date_to", "email_contains", "phone_contains", "unsupported"}


def validate_search_spec(data: object, city_values: list[str]) -> tuple[dict, list[str]]:
    """Check the AI's filter. Returns (clean spec, notes about anything dropped)."""
    raw = data.get("filter", data) if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        raise LLMError("The AI's reply had no 'filter' object, so the search couldn't run.")
    spec, notes = {}, []
    for key in raw:
        if key not in SEARCH_KEYS:
            notes.append(f"Ignored unknown filter '{key}'")
    for key in ("name_contains", "email_contains"):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            spec[key] = val.strip()[:60]
    if raw.get("phone_contains") is not None:
        digits = re.sub(r"\D", "", str(raw["phone_contains"]))
        if 0 < len(digits) <= 12:
            spec["phone_contains"] = digits
        else:
            notes.append("Ignored phone filter: needs 1-12 digits")
    if "city_values" in raw:
        vals = raw["city_values"] if isinstance(raw["city_values"], list) else [raw["city_values"]]
        norm = lambda v: re.sub(r"\s+", " ", str(v)).strip().lower()
        wanted = {norm(v) for v in vals if str(v).strip()}
        matched = [v for v in city_values if norm(v) in wanted]
        unknown = sorted(w for w in wanted if w not in {norm(v) for v in city_values})
        if unknown:
            notes.append("Not in the data, ignored: " + ", ".join(unknown))
        spec["city_values"] = matched
    for key, lo, hi in (("signup_month", 1, 12), ("signup_year", 1900, 2100)):
        if raw.get(key) is not None:
            try:
                num = int(str(raw[key]).strip())
            except ValueError:
                num = None
            if num is not None and lo <= num <= hi:
                spec[key] = num
            else:
                notes.append(f"Ignored {key} '{raw[key]}': not a valid value")
    for key in ("date_from", "date_to"):
        if raw.get(key):
            try:
                spec[key] = datetime.strptime(str(raw[key]).strip(), "%Y-%m-%d").strftime("%Y-%m-%d")
            except ValueError:
                notes.append(f"Ignored {key} '{raw[key]}': use YYYY-MM-DD")
    if "date_from" in spec and "date_to" in spec and spec["date_from"] > spec["date_to"]:
        notes.append("date_from was after date_to, so both were ignored")
        spec.pop("date_from"), spec.pop("date_to")
    if isinstance(raw.get("unsupported"), str) and raw["unsupported"].strip():
        notes.append("Part of the request can't be searched: " + raw["unsupported"].strip()[:150])
    if not any(k in spec for k in SEARCH_KEYS - {"unsupported"}):
        raise LLMError("Couldn't turn that request into a filter. Try naming a city, a month, a year or a name.")
    return spec, notes


def parse_search(question: str, city_values: list[str], api_key: str, model: str) -> AIResult:
    """The AI turns a plain-English request into a filter; pandas runs it (cleaner.apply_filter)."""
    question = (question or "").strip()
    if not question:
        raise LLMError("Type what you're looking for first.")
    prompt = load_prompt("search_query", CITY_VALUES_JSON=json.dumps(city_values), QUESTION=question[:300])
    raw = chat(prompt, api_key, model, json_mode=True, max_tokens=400)
    data = parse_json(raw)
    spec, notes = validate_search_spec(data, city_values)
    return AIResult(prompt=prompt, raw=raw, data=spec, invalid=notes)


def rules_diagnostics(result: AIResult, issue_cols: set[str], no_effect: int) -> dict:
    """Numbers used to compare prompt versions (all computed in code)."""
    returned = len(result.valid) + len(result.invalid)
    covered = {r["column"] for r in result.valid} & issue_cols
    return {
        "rules returned": returned,
        "valid": len(result.valid),
        "rejected by validator": len(result.invalid),
        "valid but change nothing": no_effect,
        "issue columns covered": f"{len(covered)}/{len(issue_cols)}",
    }
