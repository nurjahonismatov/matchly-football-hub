import json
from functools import lru_cache
from pathlib import Path
from typing import Any

SUPPORTED_LANGUAGES = {"en": "English", "uz": "O‘zbekcha", "ru": "Русский"}
LOCALES_PATH = Path(__file__).resolve().parents[2] / "locales"


@lru_cache
def load_locale(language: str) -> dict[str, Any]:
    path = LOCALES_PATH / f"{language}.json"
    with path.open(encoding="utf-8") as locale_file:
        return json.load(locale_file)


def translate(language: str, key: str, **values: Any) -> str:
    def lookup(source: dict[str, Any]) -> Any:
        current: Any = source
        for part in key.split("."):
            if not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
        return current

    text = lookup(load_locale(language)) or lookup(load_locale("en")) or key
    return str(text).format(**values)


@lru_cache
def language_names() -> dict[str, str]:
    return SUPPORTED_LANGUAGES.copy()
