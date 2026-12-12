from __future__ import annotations

from pathlib import Path

import pytest

from deep_media_downloader.core.naming import (
    FilenameError,
    build_basename,
    ensure_within_directory,
    extension_from_mime,
    sanitize_component,
    sanitize_filename,
    unique_path,
    validate_template,
)


def test_sanitize_component_preserves_unicode_and_spaces() -> None:
    value = sanitize_component("  Ñandú 测试 — vídeo final  ")
    assert value == "Ñandú 测试 — vídeo final"


def test_sanitize_component_replaces_forbidden_characters() -> None:
    value = sanitize_component('a<b>c:d"e/f\\g|h?i*j')
    assert not any(char in value for char in '<>:"/\\|?*')
    assert value == "a_b_c_d_e_f_g_h_i_j"


def test_sanitize_component_handles_reserved_names_and_dots() -> None:
    assert sanitize_component("CON") == "_CON"
    assert sanitize_component("nul.txt") == "_nul.txt"
    assert sanitize_component("...") == "Sin titulo"
    assert sanitize_component("nombre. . ") == "nombre"


def test_sanitize_filename_keeps_extension() -> None:
    assert sanitize_filename("mi vídeo.mp4", extension="mkv") == "mi vídeo.mkv"
    assert sanitize_filename("", extension="mp4") == "Sin titulo.mp4"


def test_build_basename_tokens() -> None:
    result = build_basename(
        title="Ñandú: el regreso",
        template="{date} - {title} [{resolution}]",
        date="2026-12-02",
        resolution="1920x1080",
    )
    assert result == "2026-12-02 - Ñandú_ el regreso [1920x1080]"


def test_build_basename_falls_back_when_template_is_only_empty_tokens() -> None:
    result = build_basename(title="Título real", template="{author}", author="")
    assert result == "Título real"


@pytest.mark.parametrize("template", ["", "   ", "a/b", "a\\b", ".oculto", "x" * 201])
def test_validate_template_rejects_invalid(template: str) -> None:
    with pytest.raises(FilenameError):
        validate_template(template)


def test_unique_path_does_not_overwrite(tmp_path: Path) -> None:
    first = unique_path(tmp_path, "archivo", "mkv")
    first.write_text("x", encoding="utf-8")
    second = unique_path(tmp_path, "archivo", "mkv")
    assert second.name == "archivo (1).mkv"
    second.write_text("y", encoding="utf-8")
    third = unique_path(tmp_path, "archivo", "mkv")
    assert third.name == "archivo (2).mkv"


def test_unique_path_respects_reserved_set(tmp_path: Path) -> None:
    reserved = {tmp_path / "archivo.mkv"}
    result = unique_path(tmp_path, "archivo", "mkv", reserved=reserved)
    assert result.name == "archivo (1).mkv"


def test_ensure_within_directory(tmp_path: Path) -> None:
    inside = tmp_path / "sub" / "archivo.mp4"
    assert ensure_within_directory(inside, tmp_path) == inside.resolve()
    outside = tmp_path.parent / "fuera.mp4"
    with pytest.raises(FilenameError):
        ensure_within_directory(outside, tmp_path)


def test_extension_from_mime() -> None:
    assert extension_from_mime("video/mp4; charset=binary") == "mp4"
    assert extension_from_mime("audio/ogg") == "ogg"
    assert extension_from_mime("application/octet-stream") == ""
