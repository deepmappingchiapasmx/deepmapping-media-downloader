from __future__ import annotations

from deep_media_downloader.core.i18n import _STRINGS


def test_es_and_en_have_same_keys() -> None:
    es_keys = set(_STRINGS["es"])
    en_keys = set(_STRINGS["en"])
    assert es_keys == en_keys, (
        f"es-only: {sorted(es_keys - en_keys)}; "
        f"en-only: {sorted(en_keys - es_keys)}"
    )


def test_all_strings_are_non_empty() -> None:
    for language in ("es", "en"):
        for key, value in _STRINGS[language].items():
            assert value, f"Empty string for {language}.{key}"
