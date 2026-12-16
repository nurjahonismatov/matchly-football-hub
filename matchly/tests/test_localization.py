import json
from pathlib import Path

import pytest

from app.utils.localization import SUPPORTED_LANGUAGES, load_locale, translate


def flatten(data: dict, prefix: str = "") -> set[str]:
    keys = set()
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            keys.update(flatten(value, path))
        else:
            keys.add(path)
    return keys


@pytest.mark.parametrize("language", SUPPORTED_LANGUAGES)
def test_locale_is_complete(language: str) -> None:
    assert flatten(load_locale(language)) == flatten(load_locale("en"))
    assert translate(language, "menu.matches") != "menu.matches"


def test_locale_files_are_valid_json() -> None:
    for path in Path("locales").glob("*.json"):
        assert json.loads(path.read_text(encoding="utf-8"))
