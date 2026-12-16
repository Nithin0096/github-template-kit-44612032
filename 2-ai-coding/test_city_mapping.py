import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "4-mini-project"))
import llm


def test_city_mapping_requires_text():
    items = [
        {"variant": "Kovai", "standard": ["Coimbatore"]},
        {"variant": 42, "standard": "Chennai"},
        {"variant": "Kovai", "standard": " Coimbatore "},
    ]
    valid, invalid = llm.validate_city_mapping(items, ["Kovai", "42"])
    assert valid == [{"variant": "Kovai", "standard": "Coimbatore"}]
    assert len(invalid) == 2
