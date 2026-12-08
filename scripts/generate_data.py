"""Generate the synthetic messy_contacts.csv dataset and the edge-case test inputs.

Everything here is fake: names come from Faker, phone numbers are random digits,
and every email uses the reserved example.com / example.org / example.net domains.

Run from the project root:
    python scripts/generate_data.py
"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

SEED = 60
random.seed(SEED)
fake = Faker("en_IN")
Faker.seed(SEED)

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
TEST_DIR = DATA_DIR / "test_inputs"

COLUMNS = ["record_id", "full_name", "phone", "email", "city", "signup_date"]
BASE_ROWS = 120
EXACT_DUPLICATES = 6
CASE_ONLY_DUPLICATES = 4

CITY_VARIANTS = {
    "Chennai": ["chennai", "CHENNAI", " Chennai ", "Chenai", "Madras", "Chennnai"],
    "Bengaluru": ["Bangalore", "bangalore", "Banglore", "BENGALURU", "Bengaluru  "],
    "Mumbai": ["mumbai", "Bombay", "Mumbay", "MUMBAI"],
    "Delhi": ["delhi", "New Delhi", "Dehli", "DELHI"],
    "Hyderabad": ["hyderabad", "Hyderbad", "Hydrabad"],
    "Kolkata": ["Calcutta", "kolkata", "Kolkatta"],
    "Pune": ["pune", "Poona", "PUNE"],
    "Coimbatore": ["coimbatore", "Coimbatur", "Kovai"],
}

DATE_FORMATS = [
    "%Y-%m-%d",   # already standard (ISO)
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d %b %Y",
    "%b %d, %Y",
    "%B %d %Y",
    "%Y/%m/%d",
    "%d.%m.%Y",
]
BAD_DATES = ["31/02/2024", "2024-13-05", "not available", "32-01-2025"]

EMAIL_DOMAINS = ["example.com", "example.org", "example.net", "mail.example.com"]


def messy_name(name: str) -> str:
    """Randomly mess up the letter case and spacing of a name."""
    style = random.random()
    if style < 0.25:
        name = name.lower()
    elif style < 0.40:
        name = name.upper()
    elif style < 0.50:
        name = "".join(c.upper() if random.random() < 0.5 else c.lower() for c in name)
    # else keep proper case
    if random.random() < 0.35:
        name = name.replace(" ", "   ", 1)
    if random.random() < 0.25:
        name = "  " + name
    if random.random() < 0.25:
        name = name + "   "
    return name


def messy_phone() -> str:
    digits = str(random.choice([6, 7, 8, 9])) + "".join(str(random.randint(0, 9)) for _ in range(9))
    roll = random.random()
    if roll < 0.04:
        return digits[:5]                      # too short -> cannot be fixed
    if roll < 0.06:
        return digits + "1234"                 # too long -> cannot be fixed
    formats = [
        digits,
        f"+91 {digits[:5]} {digits[5:]}",
        f"+91-{digits}",
        f"0{digits[:5]} {digits[5:]}",
        f"(+91) {digits[:5]}-{digits[5:]}",
        f"91 {digits}",
        f"{digits[:5]}-{digits[5:]}",
        f"{digits[:3]}.{digits[3:6]}.{digits[6:]}",
        f"+91{digits}",
    ]
    return random.choice(formats)


def messy_email(name: str, n: int) -> str:
    first, *rest = name.lower().split()
    last = rest[-1] if rest else "user"
    local = random.choice([f"{first}.{last}", f"{first}{last}{n}", f"{first[0]}{last}", f"{first}_{n}"])
    domain = random.choice(EMAIL_DOMAINS)
    email = f"{local}@{domain}"
    roll = random.random()
    if roll < 0.03:
        return email.replace("@", "")            # missing @
    if roll < 0.05:
        return email.replace("@", "@@")          # double @
    if roll < 0.07:
        return email.split("@")[0] + "@"          # missing domain
    if roll < 0.09:
        return email.rsplit(".", 1)[0]            # missing top-level domain
    if roll < 0.10:
        return email.replace(".", ",", 1) if "." in local else email.replace(".", ",")
    if roll < 0.25:
        email = email.upper() if random.random() < 0.5 else email.title()
    if random.random() < 0.15:
        email = " " + email + " "
    return email


def messy_city() -> str:
    canonical = random.choice(list(CITY_VARIANTS))
    if random.random() < 0.5:
        return canonical
    return random.choice(CITY_VARIANTS[canonical])


def messy_date() -> str:
    if random.random() < 0.03:
        return random.choice(BAD_DATES)
    start = date(2023, 1, 1)
    d = start + timedelta(days=random.randint(0, 1095))
    return d.strftime(random.choice(DATE_FORMATS))


def maybe_missing(value: str, p: float) -> str:
    return "" if random.random() < p else value


def build_messy_contacts() -> list[dict]:
    rows = []
    for i in range(1, BASE_ROWS + 1):
        name = fake.name()
        rows.append({
            "record_id": f"C{i:04d}",
            "full_name": maybe_missing(messy_name(name), 0.02),
            "phone": maybe_missing(messy_phone(), 0.03),
            "email": maybe_missing(messy_email(name, i), 0.04),
            "city": maybe_missing(messy_city(), 0.04),
            "signup_date": maybe_missing(messy_date(), 0.03),
        })

    # Exact duplicates: same row repeated, same record_id.
    for row in random.sample(rows, EXACT_DUPLICATES):
        rows.append(dict(row))

    # Case-only duplicates: new record_id, same values with different letter case.
    next_id = BASE_ROWS + 1
    candidates = [r for r in rows[:BASE_ROWS] if r["full_name"] and r["email"] and r["city"]]
    for row in random.sample(candidates, CASE_ONLY_DUPLICATES):
        dup = dict(row)
        dup["record_id"] = f"C{next_id:04d}"
        dup["full_name"] = row["full_name"].swapcase()
        dup["email"] = row["email"].upper() if row["email"] != row["email"].upper() else row["email"].lower()
        dup["city"] = row["city"].upper() if row["city"] != row["city"].upper() else row["city"].lower()
        rows.append(dup)
        next_id += 1

    random.shuffle(rows)
    return rows


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def build_test_inputs() -> None:
    TEST_DIR.mkdir(parents=True, exist_ok=True)

    # 01 Empty file (0 bytes)
    (TEST_DIR / "01_empty_file.csv").write_text("", encoding="utf-8")

    # 02 Header only, no data rows
    (TEST_DIR / "02_header_only.csv").write_text(",".join(COLUMNS) + "\n", encoding="utf-8")

    # 03 Wrong file: a sales CSV with none of the required columns
    write_csv(
        TEST_DIR / "03_wrong_columns.csv",
        [{"order_id": f"O{i}", "product": random.choice(["Pen", "Book", "Bag"]), "amount": random.randint(50, 900)}
         for i in range(1, 11)],
        ["order_id", "product", "amount"],
    )

    # 04 Misnamed headers (close but not exact) -> error with suggestions
    misnamed = ["Record ID", "Full Name", "phone", "E-mail", "city", "Signup Date"]
    with (TEST_DIR / "04_misnamed_headers.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(misnamed)
        for i in range(1, 6):
            w.writerow([f"C{i:04d}", fake.name(), "9876543210", f"user{i}@example.com", "Chennai", "2024-01-15"])

    # 05 Not really a CSV: free text with inconsistent commas
    (TEST_DIR / "05_not_a_csv.csv").write_text(
        "Meeting notes\n"
        "We discussed the budget, timeline, and hiring\n"
        "Action items: call vendor, send deck, book room, follow up, review, ship\n",
        encoding="utf-8",
    )

    # 06 Edge case: a column that is entirely empty (email)
    rows = []
    for i in range(1, 21):
        rows.append({
            "record_id": f"E{i:03d}",
            "full_name": messy_name(fake.name()),
            "phone": messy_phone(),
            "email": "",
            "city": messy_city(),
            "signup_date": messy_date(),
        })
    write_csv(TEST_DIR / "06_entirely_empty_column.csv", rows, COLUMNS)

    # 07 Edge case: two records that differ only in letter case
    base = {"record_id": "D001", "full_name": "Priya Raman", "phone": "+919876501234",
            "email": "priya.raman@example.com", "city": "Chennai", "signup_date": "2024-05-10"}
    twin = {"record_id": "D002", "full_name": "PRIYA RAMAN", "phone": "+919876501234",
            "email": "Priya.Raman@Example.com", "city": "chennai", "signup_date": "2024-05-10"}
    other = {"record_id": "D003", "full_name": "Arjun Mehta", "phone": "+919812345678",
             "email": "arjun.mehta@example.org", "city": "Pune", "signup_date": "2024-06-01"}
    write_csv(TEST_DIR / "07_case_only_duplicates.csv", [base, twin, other], COLUMNS)

    # 08 Already clean data -> score should be 100
    clean = []
    for i in range(1, 16):
        name = fake.name()
        first, *rest = name.lower().split()
        clean.append({
            "record_id": f"K{i:03d}",
            "full_name": name.title(),
            "phone": "+91" + str(random.choice([7, 8, 9])) + "".join(str(random.randint(0, 9)) for _ in range(9)),
            "email": f"{first}.{rest[-1] if rest else 'user'}{i}@example.com",
            "city": random.choice(list(CITY_VARIANTS)),
            "signup_date": (date(2024, 1, 1) + timedelta(days=random.randint(0, 365))).isoformat(),
        })
    write_csv(TEST_DIR / "08_already_clean.csv", clean, COLUMNS)

    # 09 Required columns plus an extra column -> accepted, extra column untouched
    extra = []
    for r in clean[:8]:
        extra.append({**r, "notes": random.choice(["", "VIP", "call back", "  needs follow-up "])})
    write_csv(TEST_DIR / "09_extra_column.csv", extra, COLUMNS + ["notes"])

    # 10 Semicolon-delimited file -> parsed as one column -> clear error
    with (TEST_DIR / "10_semicolon_delimited.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(COLUMNS)
        for r in clean[:5]:
            w.writerow([r[c] for c in COLUMNS])


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    rows = build_messy_contacts()
    write_csv(DATA_DIR / "messy_contacts.csv", rows, COLUMNS)
    build_test_inputs()
    print(f"Wrote {len(rows)} rows to data/messy_contacts.csv and test inputs to data/test_inputs/")


if __name__ == "__main__":
    main()
