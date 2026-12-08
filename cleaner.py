"""Pandas core of the Messy Data Cleaning Assistant.

Everything that counts, filters or changes data lives here and runs on pandas:
loading and validation, the data-quality profile, the quality score, and the
library of fixes. The AI never edits rows. It can only *name* a fix from
FIX_LIBRARY, and after a human approves it, the matching pandas function below
is what actually changes the data.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

import pandas as pd

REQUIRED_COLUMNS = ["record_id", "full_name", "phone", "email", "city", "signup_date"]
CHECKED_COLUMNS = ["full_name", "phone", "email", "city", "signup_date"]
ROW_LEVEL = "ALL"  # column value used by row-level fixes such as duplicate removal

# Columns treated as personal data: their sample values are masked before any AI call
PERSONAL_COLUMNS = ["full_name", "phone", "email"]

EMAIL_RE = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"
ISO_DATE_RE = r"\d{4}-\d{2}-\d{2}"
# Tried in order. Slash/dash/dot dates are read day-first (Indian convention).
DATE_FORMATS = [
    "%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
    "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y",
]


class DataLoadError(Exception):
    """Raised with a user-friendly message when an uploaded file can't be used."""


# ---------------------------------------------------------------------------
# Loading and validation
# ---------------------------------------------------------------------------

def load_csv(file_bytes: bytes) -> pd.DataFrame:
    """Read CSV bytes into a DataFrame of strings and validate the columns.

    Every column is read as text (dtype=str) so pandas never silently changes
    values on load (e.g. dropping leading zeros from IDs or phone numbers).
    """
    if not file_bytes or not file_bytes.strip():
        raise DataLoadError("The file is empty. Upload a CSV with a header row and at least one data row.")

    df = None
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            df = pd.read_csv(io.BytesIO(file_bytes), dtype=str, encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
        except pd.errors.EmptyDataError:
            raise DataLoadError("The file is empty. Upload a CSV with a header row and at least one data row.")
        except pd.errors.ParserError as exc:
            raise DataLoadError(
                "This doesn't look like a valid CSV: some lines have a different number of fields "
                f"than the header. Details: {exc}"
            )
    if df is None:
        raise DataLoadError("Could not decode the file. Save it as a UTF-8 CSV and try again.")

    df.columns = [str(c) for c in df.columns]
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        # Hint only for real near-misses: same letters once case, spaces and punctuation are ignored
        squash = lambda name: re.sub(r"[^a-z0-9]", "", name.lower())
        found = {squash(c): c for c in df.columns}
        hints = [f"'{found[squash(col)]}' → rename to '{col}'" for col in missing if squash(col) in found]
        message = f"Missing required column(s): {', '.join(missing)}. Found: {', '.join(df.columns[:10])}."
        if len(df.columns) == 1 and ";" in df.columns[0]:
            message += " The file looks semicolon-separated; save it as a comma-separated CSV."
        elif len(missing) == len(REQUIRED_COLUMNS) and not hints:
            message += " This doesn't look like the contacts file."
        if hints:
            message += " Did you mean: " + "; ".join(hints) + "?"
        raise DataLoadError(message)

    if len(df) == 0:
        raise DataLoadError("The file has the right headers but no data rows.")
    return df


def extra_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c not in REQUIRED_COLUMNS]


# ---------------------------------------------------------------------------
# Small vectorised helpers (all pandas)
# ---------------------------------------------------------------------------

def as_bool(mask: pd.Series, default: bool = False) -> pd.Series:
    """Turn a mask that may contain NaN into a plain True/False Series (works on pandas 2 and 3)."""
    return mask.astype("boolean").fillna(default).astype(bool)


def is_missing(s: pd.Series) -> pd.Series:
    """True for NaN and for cells that are empty or whitespace only."""
    return s.isna() | s.fillna("x").astype(str).str.strip().eq("")


def collapse_spaces(s: pd.Series) -> pd.Series:
    return s.str.replace(r"\s+", " ", regex=True).str.strip()


def normalise_for_compare(s: pd.Series) -> pd.Series:
    """Lower-case and collapse spaces: used to spot rows that differ only in case/spacing."""
    return collapse_spaces(s.fillna("").astype(str)).str.lower()


def standard_phone(s: pd.Series) -> pd.Series:
    """Indian mobile numbers in E.164 form (+91XXXXXXXXXX); NaN where it can't be fixed."""
    digits = s.str.replace(r"\D", "", regex=True)
    has_91 = digits.str.len().eq(12) & digits.str.startswith("91")
    digits = digits.mask(as_bool(has_91), digits.str[2:])
    has_0 = digits.str.len().eq(11) & digits.str.startswith("0")
    digits = digits.mask(as_bool(has_0), digits.str[1:])
    valid = as_bool(digits.str.fullmatch(r"[6-9]\d{9}"))
    return ("+91" + digits).where(valid)


def parse_dates(s: pd.Series) -> pd.Series:
    """Try each known format in turn; returns datetimes (NaT where nothing matched)."""
    text = s.str.strip()
    parsed = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    for fmt in DATE_FORMATS:
        todo = parsed.isna() & text.notna()
        if not todo.any():
            break
        attempt = pd.to_datetime(text[todo], format=fmt, errors="coerce")
        parsed.loc[todo] = attempt
    return parsed


def column_status(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Per-cell status for one column: 'missing', 'ok', 'non_standard' (fixable) or 'invalid'.

    'invalid' means no automatic fix in the library can repair the value.
    """
    s = df[column]
    missing = is_missing(s)
    status = pd.Series("ok", index=s.index, dtype=object)
    status[missing] = "missing"
    present = ~missing

    if column == "full_name":
        clean = collapse_spaces(s).str.title()
        status[present & as_bool(s.ne(clean))] = "non_standard"
    elif column == "city":
        clean = collapse_spaces(s).str.title()
        status[present & as_bool(s.ne(clean))] = "non_standard"
    elif column == "phone":
        std = standard_phone(s)
        status[present & std.isna()] = "invalid"
        status[present & std.notna() & as_bool(s.ne(std))] = "non_standard"
    elif column == "email":
        cleaned = s.str.strip().str.lower()
        valid_after = as_bool(cleaned.str.fullmatch(EMAIL_RE))
        status[present & ~valid_after] = "invalid"
        status[present & valid_after & as_bool(s.ne(cleaned))] = "non_standard"
    elif column == "signup_date":
        parsed = parse_dates(s)
        is_iso = as_bool(s.str.fullmatch(ISO_DATE_RE))
        status[present & parsed.isna()] = "invalid"
        status[present & parsed.notna() & ~is_iso] = "non_standard"
    return pd.DataFrame({"status": status})


CHECK_DESCRIPTIONS = {
    "record_id": "Unique ID: missing or repeated values",
    "full_name": "Trimmed, single spaces, Title Case",
    "phone": "Indian mobile in +91XXXXXXXXXX form; 'invalid' = wrong number of digits",
    "email": "Lower-case, no spaces, valid name@domain.tld; 'invalid' = can't be auto-fixed",
    "city": "Trimmed, Title Case (spelling variants are found by the AI mapping step)",
    "signup_date": "ISO YYYY-MM-DD; 'invalid' = not a real or readable date",
}


# ---------------------------------------------------------------------------
# Duplicates
# ---------------------------------------------------------------------------

def duplicate_masks(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Return (exact_duplicate, case_insensitive_duplicate) masks, keeping the first row.

    exact: every column identical, including record_id.
    case-insensitive: same values in every required column except record_id,
    ignoring letter case and extra spaces. Exact duplicates are excluded from it.
    """
    exact = df.duplicated(keep="first")
    compare_cols = [c for c in REQUIRED_COLUMNS if c != "record_id"]
    key = pd.DataFrame({c: normalise_for_compare(df[c]) for c in compare_cols})
    ci = key.duplicated(keep="first") & ~exact
    return exact, ci


def search_rows(df: pd.DataFrame, query: str, columns: list[str] | None = None) -> pd.DataFrame:
    """Rows where any of `columns` (default: full_name) contains the query.

    Ignores letter case and extra spaces, so 'priya raman' finds '  PRIYA   Raman '.
    Plain text match (no regex). Read-only: returns a filtered view, never changes data.
    """
    q = re.sub(r"\s+", " ", query or "").strip().lower()
    if not q:
        return df
    mask = pd.Series(False, index=df.index)
    for col in columns or ["full_name"]:
        mask |= as_bool(normalise_for_compare(df[col]).str.contains(q, regex=False))
    return df[mask]


MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]


def apply_filter(df: pd.DataFrame, spec: dict) -> tuple[pd.DataFrame, list[str]]:
    """Run a validated search filter with pandas. Read-only: returns matching rows and notes.

    spec keys (all optional): name_contains, city_values, signup_month, signup_year,
    date_from, date_to, email_contains, phone_contains.
    """
    mask = pd.Series(True, index=df.index)
    notes = []
    if spec.get("name_contains"):
        q = normalise_for_compare(pd.Series([spec["name_contains"]])).iloc[0]
        mask &= as_bool(normalise_for_compare(df["full_name"]).str.contains(q, regex=False))
    if "city_values" in spec:
        mask &= as_bool(df["city"].isin(spec["city_values"]))
    if spec.get("email_contains"):
        mask &= as_bool(normalise_for_compare(df["email"]).str.contains(spec["email_contains"].lower(), regex=False))
    if spec.get("phone_contains"):
        digits = df["phone"].fillna("").astype(str).str.replace(r"\D", "", regex=True)
        mask &= as_bool(digits.str.contains(spec["phone_contains"], regex=False))
    date_keys = [k for k in ("signup_month", "signup_year", "date_from", "date_to") if k in spec]
    if date_keys:
        parsed = parse_dates(df["signup_date"])
        before = mask.copy()
        mask &= parsed.notna()
        if "signup_month" in spec:
            mask &= as_bool(parsed.dt.month.eq(spec["signup_month"]))
        if "signup_year" in spec:
            mask &= as_bool(parsed.dt.year.eq(spec["signup_year"]))
        if "date_from" in spec:
            mask &= as_bool(parsed.ge(pd.Timestamp(spec["date_from"])))
        if "date_to" in spec:
            mask &= as_bool(parsed.le(pd.Timestamp(spec["date_to"])))
        skipped = int((before & parsed.isna()).sum())
        if skipped:
            notes.append(f"{skipped} row(s) otherwise matching have a missing or unreadable signup_date, so they can't be checked against the date filter.")
    return df[mask], notes


def expand_city_values(spec: dict, all_values: list[str], mapping: dict[str, str]) -> tuple[dict, list[str]]:
    """Add every city spelling that the city mapping sends to the same standard name.

    Example: AI search picked ['Coimbatore', 'Coimbatur']; mapping says Kovai -> Coimbatore,
    so 'Kovai' is added. Returns (new spec, values added). Pure Python/pandas, no AI call.
    """
    if not spec.get("city_values") or not mapping:
        return spec, []
    norm = lambda v: re.sub(r"\s+", " ", str(v)).strip().lower()
    lookup = {norm(k): v for k, v in mapping.items()}
    standard = lambda v: norm(lookup.get(norm(v), v))
    wanted = {standard(v) for v in spec["city_values"]}
    added = [v for v in all_values if v not in spec["city_values"] and standard(v) in wanted]
    if not added:
        return spec, []
    return {**spec, "city_values": list(spec["city_values"]) + added}, added


def describe_filter(spec: dict) -> str:
    """Plain-English version of a filter, shown to the user before results."""
    parts = []
    if spec.get("name_contains"):
        parts.append(f"name contains '{spec['name_contains']}'")
    if "city_values" in spec:
        parts.append("city is " + (" / ".join(spec["city_values"]) if spec["city_values"] else "(no matching city in the data)"))
    if "signup_month" in spec:
        parts.append(f"signup month is {MONTH_NAMES[spec['signup_month'] - 1]}")
    if "signup_year" in spec:
        parts.append(f"signup year is {spec['signup_year']}")
    if "date_from" in spec:
        parts.append(f"signed up on or after {spec['date_from']}")
    if "date_to" in spec:
        parts.append(f"signed up on or before {spec['date_to']}")
    if spec.get("email_contains"):
        parts.append(f"email contains '{spec['email_contains']}'")
    if spec.get("phone_contains"):
        parts.append(f"phone contains {spec['phone_contains']}")
    return " · ".join(parts) if parts else "(no filter)"


def case_duplicate_groups(df: pd.DataFrame, limit: int = 10) -> pd.DataFrame:
    """Groups of rows that match after ignoring case/spacing/record_id but are not exact copies."""
    compare_cols = [c for c in REQUIRED_COLUMNS if c != "record_id"]
    key = pd.DataFrame({c: normalise_for_compare(df[c]) for c in compare_cols}).agg("|".join, axis=1)
    deduped = df.drop_duplicates()
    groups = []
    for _, idx in deduped.groupby(key.loc[deduped.index]).groups.items():
        if len(idx) > 1:
            rows = df.loc[idx]
            groups.append({
                "rows": ", ".join(str(i + 1) for i in idx),
                "record_ids": ", ".join(rows["record_id"].fillna("?").astype(str)),
                "full_name values": " | ".join(rows["full_name"].fillna("").astype(str)),
            })
        if len(groups) >= limit:
            break
    return pd.DataFrame(groups)


# ---------------------------------------------------------------------------
# Profile and quality score
# ---------------------------------------------------------------------------

def profile(df: pd.DataFrame) -> dict:
    """Data-quality profile computed entirely with pandas."""
    rows = len(df)
    columns = {}
    missing_cells = 0
    checked_present = 0
    checked_ok = 0

    for col in REQUIRED_COLUMNS:
        if col == "record_id":
            miss = int(is_missing(df[col]).sum())
            dup_ids = int(df.loc[~is_missing(df[col]), col].duplicated(keep="first").sum())
            columns[col] = {
                "missing": miss,
                "missing_pct": round(100 * miss / rows, 1) if rows else 0.0,
                "distinct": int(df[col].nunique(dropna=True)),
                "non_standard": 0,
                "invalid": 0,
                "duplicate_ids": dup_ids,
                "check": CHECK_DESCRIPTIONS[col],
            }
            missing_cells += miss
            continue

        status = column_status(df, col)["status"]
        counts = status.value_counts()
        miss = int(counts.get("missing", 0))
        non_std = int(counts.get("non_standard", 0))
        invalid = int(counts.get("invalid", 0))
        ok = int(counts.get("ok", 0))
        columns[col] = {
            "missing": miss,
            "missing_pct": round(100 * miss / rows, 1) if rows else 0.0,
            "distinct": int(df[col].nunique(dropna=True)),
            "non_standard": non_std,
            "invalid": invalid,
            "entirely_empty": miss == rows,
            "check": CHECK_DESCRIPTIONS[col],
        }
        missing_cells += miss
        checked_present += ok + non_std + invalid
        checked_ok += ok

    exact, ci = duplicate_masks(df)
    total_cells = rows * len(REQUIRED_COLUMNS)
    completeness = 1 - missing_cells / total_cells if total_cells else 0.0
    validity = checked_ok / checked_present if checked_present else 1.0
    uniqueness = 1 - (int(exact.sum()) + int(ci.sum())) / rows if rows else 0.0
    score = round(100 * (completeness + validity + uniqueness) / 3, 1)

    city_norm = normalise_for_compare(df["city"])[~is_missing(df["city"])]
    return {
        "rows": rows,
        "columns": len(df.columns),
        "missing_cells": missing_cells,
        "exact_duplicate_rows": int(exact.sum()),
        "case_insensitive_duplicate_rows": int(ci.sum()),
        "duplicate_record_ids": columns["record_id"]["duplicate_ids"],
        "distinct_city_values": int(df["city"].nunique(dropna=True)),
        "distinct_city_values_ignoring_case": int(city_norm.nunique()),
        "column_profile": columns,
        "quality_score": score,
        "score_parts": {
            "completeness_pct": round(100 * completeness, 1),
            "validity_pct": round(100 * validity, 1),
            "uniqueness_pct": round(100 * uniqueness, 1),
        },
    }


def profile_table(prof: dict) -> pd.DataFrame:
    rows = []
    for col, p in prof["column_profile"].items():
        rows.append({
            "column": col,
            "missing": p["missing"],
            "missing %": p["missing_pct"],
            "distinct": p["distinct"],
            "non-standard (fixable)": p["non_standard"],
            "invalid (not auto-fixable)": p["invalid"],
            "duplicate IDs": str(p["duplicate_ids"]) if "duplicate_ids" in p else "—",
            "what is checked": p["check"],
        })
    return pd.DataFrame(rows)


def issue_columns(prof: dict) -> set[str]:
    """Columns (and 'ALL' for duplicates) where pandas found something a fix could change."""
    cols = {c for c, p in prof["column_profile"].items() if p["non_standard"] > 0}
    if prof["exact_duplicate_rows"] or prof["case_insensitive_duplicate_rows"]:
        cols.add(ROW_LEVEL)
    return cols


# ---------------------------------------------------------------------------
# What the AI is allowed to see
# ---------------------------------------------------------------------------

def mask_value(value: str) -> str:
    """Keep the *shape* of a value but hide its content: letters → a/A, digits → 9."""
    out = []
    for ch in value:
        if ch.isdigit():
            out.append("9")
        elif ch.isalpha():
            out.append("A" if ch.isupper() else "a")
        else:
            out.append(ch)
    return "".join(out)


def column_samples(df: pd.DataFrame, column: str, n: int = 8, mask: bool = True) -> list[str]:
    """A few distinct values from one column. Never the whole column.

    Mixes problem values with good ones (about a quarter invalid, a quarter ok,
    the rest non-standard) and de-duplicates by what is actually sent, so masked
    samples show different *formats* rather than the same shape repeated.
    """
    s = df[column]
    present = s[~is_missing(s)].astype(str)
    if present.empty:
        return []
    do_mask = mask and column in PERSONAL_COLUMNS
    shown = present.map(mask_value) if do_mask else present

    if column in CHECKED_COLUMNS:
        status = column_status(df, column)["status"].loc[present.index]
    else:
        status = pd.Series("ok", index=present.index)

    def distinct(group: str) -> list[str]:
        return list(dict.fromkeys(shown[status.eq(group)].tolist()))

    groups = {g: distinct(g) for g in ("invalid", "non_standard", "ok")}
    quarter = max(1, n // 4)
    picked = groups["invalid"][:quarter] + groups["ok"][:quarter]
    picked += [v for v in groups["non_standard"] if v not in picked][: n - len(picked)]
    for g in ("non_standard", "invalid", "ok"):  # top up if a group was short
        picked += [v for v in groups[g] if v not in picked][: n - len(picked)]
    return picked[:n]


def ai_rules_payload(df: pd.DataFrame, prof: dict, n_samples: int = 8, mask: bool = True) -> dict:
    """Profile numbers plus a handful of sample values per column — nothing more."""
    cols = {}
    for col in REQUIRED_COLUMNS:
        p = prof["column_profile"][col]
        entry = {k: p[k] for k in ("missing", "missing_pct", "non_standard", "invalid")}
        if col == "record_id":
            entry["duplicate_ids"] = p["duplicate_ids"]
        else:
            entry["entirely_empty"] = p["entirely_empty"]
            entry["samples"] = column_samples(df, col, n_samples, mask)
            entry["samples_masked"] = bool(mask and col in PERSONAL_COLUMNS)
        cols[col] = entry
    return {
        "rows": prof["rows"],
        "exact_duplicate_rows": prof["exact_duplicate_rows"],
        "case_insensitive_duplicate_rows": prof["case_insensitive_duplicate_rows"],
        "columns": cols,
    }


def city_values_payload(df: pd.DataFrame, limit: int = 100) -> list[dict]:
    """Distinct city spellings with row counts (counted by pandas)."""
    s = df["city"][~is_missing(df["city"])]
    counts = s.value_counts().head(limit)
    return [{"value": v, "rows": int(c)} for v, c in counts.items()]


def explain_payload(prof: dict) -> dict:
    """Only aggregate numbers go to the AI for the plain-language explanation."""
    return {
        "rows": prof["rows"],
        "quality_score_out_of_100": prof["quality_score"],
        "score_parts": prof["score_parts"],
        "missing_cells": prof["missing_cells"],
        "exact_duplicate_rows": prof["exact_duplicate_rows"],
        "case_insensitive_duplicate_rows": prof["case_insensitive_duplicate_rows"],
        "duplicate_record_ids": prof["duplicate_record_ids"],
        "distinct_city_values": prof["distinct_city_values"],
        "columns": {
            c: {k: v for k, v in p.items() if k in ("missing", "missing_pct", "non_standard", "invalid", "check", "entirely_empty")}
            for c, p in prof["column_profile"].items()
        },
    }


# ---------------------------------------------------------------------------
# Fix library — the ONLY ways data can change
# ---------------------------------------------------------------------------

@dataclass
class FixSpec:
    label: str
    description: str
    columns: list[str]          # allowed columns ([ROW_LEVEL] for row-level fixes)
    order: int                  # execution order when several rules are approved
    func: Callable


def _fix_trim(df, col, ctx):
    s = df[col]
    new = collapse_spaces(s)
    new = new.where(as_bool(new.ne(""), default=True))  # whitespace-only → missing
    df[col] = new
    return df, []


def _fix_title(df, col, ctx):
    df[col] = collapse_spaces(df[col]).str.title()
    return df, []


def _fix_lower_email(df, col, ctx):
    df[col] = df[col].str.strip().str.lower()
    return df, []


def _fix_phone(df, col, ctx):
    std = standard_phone(df[col])
    present = ~is_missing(df[col])
    unfixable = int((present & std.isna()).sum())
    df[col] = std.where(std.notna(), df[col])
    notes = [f"{unfixable} phone value(s) have the wrong number of digits and were left unchanged."] if unfixable else []
    return df, notes


def _fix_date(df, col, ctx):
    parsed = parse_dates(df[col])
    present = ~is_missing(df[col])
    unparsed = int((present & parsed.isna()).sum())
    iso = parsed.dt.strftime("%Y-%m-%d")
    df[col] = iso.where(parsed.notna(), df[col])
    notes = [f"{unparsed} date value(s) could not be read and were left unchanged."] if unparsed else []
    return df, notes


def _fix_city_map(df, col, ctx):
    mapping = ctx.get("city_mapping") or {}
    if not mapping:
        return df, ["No approved city mappings, nothing changed."]
    lookup = {re.sub(r"\s+", " ", k).strip().lower(): v for k, v in mapping.items()}
    key = normalise_for_compare(df[col])
    mapped = key.map(lookup)
    df[col] = mapped.where(mapped.notna() & ~is_missing(df[col]), df[col])
    return df, []


def _fix_blank_invalid_email(df, col, ctx):
    cleaned = df[col].str.strip().str.lower()
    valid = as_bool(cleaned.str.fullmatch(EMAIL_RE))
    present = ~is_missing(df[col])
    df[col] = df[col].mask(present & ~valid)
    return df, ["Original invalid values are kept in the cleaning log."]


def _fix_fill_unknown(df, col, ctx):
    df[col] = df[col].mask(is_missing(df[col]), "Unknown")
    return df, []


def _fix_drop_missing(df, col, ctx):
    return df[~is_missing(df[col])], []


def _fix_drop_exact(df, col, ctx):
    return df[~df.duplicated(keep="first")], []


def _fix_drop_case_dupes(df, col, ctx):
    exact, ci = duplicate_masks(df)
    return df[~(exact | ci)], []


FIX_LIBRARY: dict[str, FixSpec] = {
    "trim_whitespace": FixSpec(
        "Trim extra spaces", "Remove leading/trailing spaces and collapse repeated spaces; blank cells become missing",
        ["record_id", "full_name", "phone", "email", "city", "signup_date"], 10, _fix_trim),
    "title_case": FixSpec(
        "Title Case", "Trim spaces and convert to Title Case (e.g. 'rAHUL  sharma' → 'Rahul Sharma')",
        ["full_name", "city"], 20, _fix_title),
    "lowercase_email": FixSpec(
        "Lower-case emails", "Trim spaces and lower-case email addresses",
        ["email"], 30, _fix_lower_email),
    "standardize_phone": FixSpec(
        "Standardise phone numbers", "Convert Indian mobile numbers to +91XXXXXXXXXX; numbers with the wrong digit count are left unchanged",
        ["phone"], 40, _fix_phone),
    "standardize_date": FixSpec(
        "Standardise dates", "Convert readable dates to YYYY-MM-DD (dd/mm/yyyy read day-first); unreadable dates are left unchanged",
        ["signup_date"], 50, _fix_date),
    "map_city_variants": FixSpec(
        "Map city spelling variants", "Replace each approved variant with its standard city name (pandas map)",
        ["city"], 60, _fix_city_map),
    "blank_invalid_email": FixSpec(
        "Blank invalid emails", "Set emails that are invalid even after trimming/lower-casing to empty",
        ["email"], 70, _fix_blank_invalid_email),
    "fill_missing_unknown": FixSpec(
        "Fill missing with 'Unknown'", "Replace missing values with the text 'Unknown'",
        ["full_name", "city"], 80, _fix_fill_unknown),
    "drop_rows_missing": FixSpec(
        "Drop rows missing this value", "Remove rows where this column is empty",
        ["record_id", "full_name", "phone", "email", "city", "signup_date"], 90, _fix_drop_missing),
    "drop_exact_duplicates": FixSpec(
        "Drop exact duplicate rows", "Remove rows identical to an earlier row in every column (keep the first)",
        [ROW_LEVEL], 100, _fix_drop_exact),
    "drop_case_insensitive_duplicates": FixSpec(
        "Drop case-insensitive duplicates", "Remove rows that match an earlier row when letter case, extra spaces and record_id are ignored (keep the first)",
        [ROW_LEVEL], 110, _fix_drop_case_dupes),
}

# The AI suggests these through the rules prompt. City spellings use their own prompt.
AI_RULE_FIXES = [k for k in FIX_LIBRARY if k != "map_city_variants"]


def fix_catalog_text() -> str:
    lines = []
    for code in AI_RULE_FIXES:
        spec = FIX_LIBRARY[code]
        lines.append(f"- {code} (columns: {', '.join(spec.columns)}): {spec.description}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Applying fixes with a full change log
# ---------------------------------------------------------------------------

@dataclass
class StepResult:
    step: int
    column: str
    issue: str
    fix: str
    fix_label: str
    source: str
    rows_before: int
    rows_after: int
    rows_removed: int
    cells_changed: int
    notes: list[str] = field(default_factory=list)
    timestamp: str = ""


def _diff(before: pd.DataFrame, after: pd.DataFrame, step: int, fix: str) -> pd.DataFrame:
    """Cell-level differences and removed rows between two versions of the data."""
    records = []
    removed = before.index.difference(after.index)
    for idx in removed:
        row = before.loc[idx]
        records.append({
            "step": step, "fix": fix, "row_number": int(idx) + 1,
            "record_id": row.get("record_id"), "column": "(row removed)",
            "old_value": " | ".join("" if pd.isna(v) else str(v) for v in row.tolist()),
            "new_value": "",
        })
    kept = after.index
    for col in after.columns:
        old = before.loc[kept, col]
        new = after[col]
        changed = old.fillna("\x00").astype(str) != new.fillna("\x00").astype(str)
        for idx in changed[changed].index:
            records.append({
                "step": step, "fix": fix, "row_number": int(idx) + 1,
                "record_id": after.at[idx, "record_id"] if "record_id" in after.columns else None,
                "column": col,
                "old_value": None if pd.isna(old.at[idx]) else str(old.at[idx]),
                "new_value": None if pd.isna(new.at[idx]) else str(new.at[idx]),
            })
    return pd.DataFrame(records, columns=["step", "fix", "row_number", "record_id", "column", "old_value", "new_value"])


def run_fix(df: pd.DataFrame, rule: dict, ctx: dict | None = None) -> tuple[pd.DataFrame, list[str]]:
    spec = FIX_LIBRARY[rule["fix"]]
    out, notes = spec.func(df.copy(), rule["column"], ctx or {})
    return out, notes


def preview_rule(df: pd.DataFrame, rule: dict, ctx: dict | None = None, limit: int = 8) -> dict:
    """Run one fix on a copy of the data and report what it would change. Nothing is saved."""
    after, notes = run_fix(df, rule, ctx)
    diff = _diff(df, after, step=0, fix=rule["fix"])
    removed = diff[diff["column"] == "(row removed)"]
    cells = diff[diff["column"] != "(row removed)"]
    return {
        "cells_changed": len(cells),
        "rows_touched": cells["row_number"].nunique() if len(cells) else 0,
        "rows_removed": len(removed),
        "sample": diff.head(limit)[["row_number", "record_id", "column", "old_value", "new_value"]]
                      .rename(columns={"old_value": "before", "new_value": "after"}),
        "notes": notes,
    }


def order_rules(rules: list[dict]) -> list[dict]:
    col_order = {c: i for i, c in enumerate(REQUIRED_COLUMNS + [ROW_LEVEL])}
    return sorted(rules, key=lambda r: (FIX_LIBRARY[r["fix"]].order, col_order.get(r["column"], 99)))


def apply_rules(df: pd.DataFrame, rules: list[dict], ctx: dict | None = None) -> tuple[pd.DataFrame, list[StepResult], pd.DataFrame]:
    """Apply approved rules in a safe order. Returns (cleaned_df, step log, cell-level change log)."""
    current = df.copy()
    steps: list[StepResult] = []
    changes = []
    for i, rule in enumerate(order_rules(rules), start=1):
        before = current
        after, notes = run_fix(before, rule, ctx)
        diff = _diff(before, after, step=i, fix=rule["fix"])
        removed = int((diff["column"] == "(row removed)").sum())
        steps.append(StepResult(
            step=i, column=rule["column"], issue=rule.get("issue", ""), fix=rule["fix"],
            fix_label=FIX_LIBRARY[rule["fix"]].label, source=rule.get("source", "AI suggested"),
            rows_before=len(before), rows_after=len(after), rows_removed=removed,
            cells_changed=len(diff) - removed, notes=notes,
            timestamp=datetime.now().isoformat(timespec="seconds"),
        ))
        changes.append(diff)
        current = after
    change_log = pd.concat(changes, ignore_index=True) if changes else _diff(df, df, 0, "")
    return current, steps, change_log
