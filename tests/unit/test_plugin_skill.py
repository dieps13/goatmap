"""Unit tests for the single-source goatmap skill pack and plugin manifests."""

import json
import re
from pathlib import Path
from typing import cast

from goatmap.core import __version__

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO_ROOT / "skills" / "goat-trail"
SKILL_MD = SKILL_DIR / "SKILL.md"
REFS_DIR = SKILL_DIR / "references"
PACKS_CRAFT = REPO_ROOT / "packs" / "craft"
PACKS_CHECKS = REPO_ROOT / "packs" / "checks"

_ALLOWED_FRONTMATTER_KEYS = frozenset(
    {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
)
_MANIFEST_PATHS = (
    ".claude-plugin/plugin.json",
    ".claude-plugin/marketplace.json",
    ".codex-plugin/plugin.json",
    ".cursor-plugin/plugin.json",
    "opencode.json",
    "gemini-extension.json",
)
_FORBIDDEN_SUBSTRINGS = (
    "${CLAUDE_",
    "curl | sh",
    "irm | iex",
    "--no-verify",
    "--dangerously-",
)
_MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
_TABLE_BACKTICK_RE = re.compile(r"^\|\s*`([^`]+\.(?:md|py))`\s*\|", re.MULTILINE)


def _parse_frontmatter(text: str) -> dict[str, object]:
    lines = text.splitlines()
    assert lines and lines[0] == "---", "Missing opening frontmatter fence"
    end_idx = lines.index("---", 1)
    data: dict[str, object] = {}
    current_nested: dict[str, str] | None = None
    for line in lines[1:end_idx]:
        if not line.strip():
            continue
        if line.startswith("  ") and current_nested is not None:
            k, _, v = line.strip().partition(":")
            current_nested[k.strip()] = v.strip().strip('"')
            continue
        k, _, v = line.partition(":")
        key = k.strip()
        val = v.strip()
        if not val:
            nested: dict[str, str] = {}
            data[key] = nested
            current_nested = nested
        else:
            data[key] = val.strip('"')
            current_nested = None
    return data


def test_skill_frontmatter_size_links_and_safety() -> None:
    raw = SKILL_MD.read_bytes()
    assert b"\r\n" not in raw, "SKILL.md must use LF line endings"
    assert len(raw) < 20480, "SKILL.md must stay under 20 KB compaction cap"
    text = raw.decode("utf-8")
    assert text.isascii(), "SKILL.md must be pure ASCII"

    fm = _parse_frontmatter(text)
    assert set(fm).issubset(_ALLOWED_FRONTMATTER_KEYS)
    assert (REPO_ROOT / "LICENSE").is_file(), "Missing root LICENSE file"
    assert fm["name"] == "goat-trail"
    assert fm.get("license") == "MIT"
    desc = fm["description"]
    assert isinstance(desc, str) and 1 <= len(desc) <= 1024
    raw_metadata = fm["metadata"]
    assert isinstance(raw_metadata, dict)
    metadata = cast(dict[str, str], raw_metadata)
    assert metadata.get("version") == __version__

    # Every link in SKILL.md stays one-hop inside references/.
    links = _MD_LINK_RE.findall(text)
    assert links, "Expected references/ links in SKILL.md"
    assert "references/setup-interview.md" in links
    for target in links:
        assert ".." not in target
        assert target.startswith("references/")
        assert (SKILL_DIR / target).is_file(), f"Missing link target: {target}"

    for md_path in sorted(SKILL_DIR.rglob("*.md")):
        md_raw = md_path.read_bytes()
        assert b"\r\n" not in md_raw, f"CRLF found in {md_path}"
        md_text = md_raw.decode("utf-8")
        assert md_text.isascii(), f"Non-ASCII found in {md_path}"
        for token in _FORBIDDEN_SUBSTRINGS:
            assert token not in md_text, f"Forbidden token '{token}' in {md_path}"

    for ref_path in sorted(REFS_DIR.glob("*.md")):
        ref_text = ref_path.read_text(encoding="utf-8")
        assert "](" not in ref_text, f"Outbound link found in {ref_path}"


def test_plugin_manifests_valid_and_synced() -> None:
    for rel in _MANIFEST_PATHS:
        path = REPO_ROOT / rel
        raw = path.read_bytes()
        assert b"\r\n" not in raw, f"CRLF found in {rel}"
        text = raw.decode("utf-8")
        assert text.isascii(), f"Non-ASCII found in {rel}"
        raw_payload: object = json.loads(text)
        assert isinstance(raw_payload, dict), f"{rel} must contain a JSON object"
        payload = cast(dict[str, object], raw_payload)
        if rel != "opencode.json":
            assert payload.get("name") == "goatmap"
        if "version" in payload:
            assert payload["version"] == __version__, f"Version drift in {rel}"
        if rel in (
            ".claude-plugin/plugin.json",
            ".codex-plugin/plugin.json",
            ".cursor-plugin/plugin.json",
        ):
            assert payload.get("license") == "MIT", f"Missing MIT license in {rel}"
        if "skills" in payload:
            raw_skills = payload["skills"]
            if isinstance(raw_skills, str):
                entries: list[object] = [raw_skills]
            elif isinstance(raw_skills, list):
                entries = cast(list[object], raw_skills)
            else:
                raise AssertionError(f"Invalid skills field in {rel}")
            assert entries
            for entry in entries:
                assert isinstance(entry, str)
                target = (REPO_ROOT / entry).resolve()
                assert target == (REPO_ROOT / "skills").resolve()
                assert target.is_dir()

    gemini_raw: object = json.loads((REPO_ROOT / "gemini-extension.json").read_text("utf-8"))
    assert isinstance(gemini_raw, dict)
    assert "contextFileName" not in cast(dict[str, object], gemini_raw)


def test_skill_packs_menu_matches_packs_dirs() -> None:
    menu_text = (REFS_DIR / "packs-menu.md").read_text(encoding="utf-8")
    listed = set(_TABLE_BACKTICK_RE.findall(menu_text))
    actual_craft = {p.name for p in PACKS_CRAFT.glob("*.md")}
    actual_checks = {p.name for p in PACKS_CHECKS.glob("*.py")}
    assert actual_craft | actual_checks == listed


def test_readme_and_packs_prompt_first_onboarding() -> None:
    readme_raw = (REPO_ROOT / "README.md").read_bytes()
    packs_raw = (REPO_ROOT / "packs" / "README.md").read_bytes()
    assert b"\r\n" not in readme_raw
    assert b"\r\n" not in packs_raw
    readme = readme_raw.decode("utf-8")
    packs_readme = packs_raw.decode("utf-8")
    assert readme.isascii()
    assert packs_readme.isascii()

    for expected in (
        "skills/goat-trail/SKILL.md",
        "skills/goat-trail/references/setup-interview.md",
        "skills/goat-scout/SKILL.md",
        "packs/README.md",
        "baa init",
        "baa check",
        "Gate 1",
        "without overwriting existing",
    ):
        assert expected in readme, f"Missing '{expected}' in README.md"

    for expected in (
        "packs/README.md",
        "Gate 1",
        "without overwriting existing",
        "baa check",
    ):
        assert expected in packs_readme, f"Missing '{expected}' in packs/README.md"
