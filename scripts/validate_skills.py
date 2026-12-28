#!/usr/bin/env python3
"""Validate the Agent Skills in this repository.

Standard library only. Checks every skill directory under ``skills/``:

* contains ``SKILL.md`` with a closed YAML frontmatter block delimited by ``---``
* frontmatter has only ``name`` and ``description`` (both required, strings)
* ``name`` matches the folder name and ``^[a-z0-9]+(-[a-z0-9]+)*$``
* ``description`` is non-empty and at most 1024 characters
* the markdown body after the frontmatter is non-empty
* every relative markdown link resolves to an existing file in the repository
* every GitHub reference to a sibling Sydia repository uses its canonical
  ``https://github.com/stev3fvcks/<repo>`` URL

Usage:
    python3 scripts/validate_skills.py [--skills-dir skills] [--json]

Exit status is 0 when every skill is valid (warnings are allowed), 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Sequence

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_DESCRIPTION_LENGTH = 1024
ALLOWED_FRONTMATTER_KEYS = ("name", "description")

# Advisory range for body length (lines); outside it produces a warning only.
MIN_BODY_LINES = 60
MAX_BODY_LINES = 260

REPO_ROOT = Path(__file__).resolve().parent.parent

# Lower-case repo name -> canonical spelling on GitHub. The app repo is "Sydia"
# (capital S); every other sibling is lower-case. The packaging MCP server was
# previously called cydia-package-mcp; its canonical repository is now
# sydia-package-mcp, and links using the old name are rejected.
CANONICAL_REPO_NAMES = {
    "sydia": "Sydia",
    "sydia-server": "sydia-server",
    "sydia-server-mcp": "sydia-server-mcp",
    "sydia-package-mcp": "sydia-package-mcp",
    "cydia-package-mcp": "sydia-package-mcp",
    "sydia-package-template": "sydia-package-template",
    "sydia-sdk": "sydia-sdk",
    "sydia-skills": "sydia-skills",
    "stev3ui": "stev3ui",
}
CANONICAL_OWNER = "stev3fvcks"

# Any GitHub repository reference: https://github.com/o/r, http://..., www.,
# github.com/o/r, or git@github.com:o/r(.git).
GITHUB_REF_RE = re.compile(
    r"(?:(?:https?://)?(?:www\.)?github\.com[/:]|git@github\.com:)"
    r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)
# Markdown inline links/images: [text](target) or ![alt](target).
MARKDOWN_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
URL_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def canonical_url(repo_key: str) -> str:
    return f"https://github.com/{CANONICAL_OWNER}/{CANONICAL_REPO_NAMES[repo_key.lower()]}"


# ---------------------------------------------------------------------------
# Frontmatter parsing (a small YAML subset)
# ---------------------------------------------------------------------------


def split_frontmatter(text: str) -> tuple[str | None, str, list[str]]:
    """Split SKILL.md into (frontmatter block or None, body, errors)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text, ["SKILL.md must start with a '---' frontmatter delimiter"]
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return "\n".join(lines[1:index]), "\n".join(lines[index + 1 :]), []
    return None, text, ["frontmatter block is not closed with '---'"]


def _parse_quoted(value: str) -> tuple[str | None, str | None]:
    """Parse a single- or double-quoted YAML scalar. Returns (value, error)."""
    quote = value[0]
    if quote == '"':
        chars: list[str] = []
        i = 1
        while i < len(value):
            ch = value[i]
            if ch == "\\":
                if i + 1 >= len(value):
                    return None, "dangling escape in double-quoted value"
                nxt = value[i + 1]
                escapes = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "/": "/", "r": "\r"}
                if nxt not in escapes:
                    return None, f"unsupported escape '\\{nxt}' in double-quoted value"
                chars.append(escapes[nxt])
                i += 2
                continue
            if ch == '"':
                trailing = value[i + 1 :].strip()
                if trailing:
                    return None, f"unexpected text after closing quote: {trailing!r}"
                return "".join(chars), None
            chars.append(ch)
            i += 1
        return None, "unterminated double-quoted value"
    if quote == "'":
        chars = []
        i = 1
        while i < len(value):
            ch = value[i]
            if ch == "'":
                if i + 1 < len(value) and value[i + 1] == "'":
                    chars.append("'")
                    i += 2
                    continue
                trailing = value[i + 1 :].strip()
                if trailing:
                    return None, f"unexpected text after closing quote: {trailing!r}"
                return "".join(chars), None
            chars.append(ch)
            i += 1
        return None, "unterminated single-quoted value"
    return None, None


def parse_frontmatter(block: str) -> tuple[dict[str, str], list[str]]:
    """Parse the ``name``/``description`` frontmatter subset."""
    values: dict[str, str] = {}
    errors: list[str] = []
    lines = block.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        if line[0] in (" ", "\t"):
            errors.append(f"unexpected indented line in frontmatter: {line.strip()[:60]!r}")
            index += 1
            continue
        match = re.match(r"^([A-Za-z0-9_-]+):(?:[ \t]+(.*))?$", line)
        if not match:
            errors.append(f"malformed frontmatter line: {line.strip()[:60]!r}")
            index += 1
            continue
        key = match.group(1)
        raw = (match.group(2) or "").rstrip()
        index += 1
        if key not in ALLOWED_FRONTMATTER_KEYS:
            errors.append(
                f"frontmatter key '{key}' is not allowed "
                f"(only {', '.join(ALLOWED_FRONTMATTER_KEYS)})"
            )
        if key in values:
            errors.append(f"duplicate frontmatter key '{key}'")
            continue

        if raw in ("|", "|-", "|+", ">", ">-", ">+"):
            # Block scalar: collect the following indented/blank lines.
            collected: list[str] = []
            while index < len(lines) and (lines[index].strip() == "" or lines[index][0] in (" ", "\t")):
                collected.append(lines[index])
                index += 1
            while collected and collected[-1].strip() == "":
                collected.pop()
            indents = [len(l) - len(l.lstrip(" ")) for l in collected if l.strip()]
            indent = min(indents) if indents else 0
            stripped = [l[indent:] if l.strip() else "" for l in collected]
            if raw.startswith("|"):
                value = "\n".join(stripped)
            else:
                # Fold: single newlines become spaces, blank lines stay breaks.
                paragraphs: list[str] = []
                current: list[str] = []
                for part in stripped:
                    if part:
                        current.append(part.strip())
                    else:
                        if current:
                            paragraphs.append(" ".join(current))
                            current = []
                if current:
                    paragraphs.append(" ".join(current))
                value = "\n".join(paragraphs)
            values[key] = value.strip()
        elif raw[:1] in ('"', "'"):
            parsed, error = _parse_quoted(raw)
            if error:
                errors.append(f"{key}: {error}")
                continue
            assert parsed is not None
            values[key] = parsed
        else:
            if not raw:
                errors.append(f"frontmatter key '{key}' has no value")
                values[key] = ""
            else:
                values[key] = raw

    for key in ALLOWED_FRONTMATTER_KEYS:
        if key not in values:
            errors.append(f"frontmatter is missing required key '{key}'")
    return values, errors


# ---------------------------------------------------------------------------
# Link checks
# ---------------------------------------------------------------------------


def check_github_references(text: str, label: str) -> list[str]:
    """Require canonical GitHub URLs for every sibling-repository reference."""
    errors: list[str] = []
    for match in GITHUB_REF_RE.finditer(text):
        matched = match.group(0)
        repo = match.group(2)
        repo_key = repo.lower()
        if repo_key.endswith(".git"):
            repo_key = repo_key[:-4]
        if repo_key not in CANONICAL_REPO_NAMES:
            continue
        canonical = canonical_url(repo_key)
        if matched != canonical:
            owner = match.group(1)
            hint = ""
            if repo_key == "cydia-package-mcp":
                hint = " (the packaging MCP repository is named sydia-package-mcp)"
            elif owner.lower() == CANONICAL_OWNER.lower() and owner != CANONICAL_OWNER:
                hint = ""
            errors.append(
                f"{label}: non-canonical GitHub reference {matched!r}; "
                f"use {canonical}{hint}"
            )
    return errors


def check_relative_links(text: str, skill_dir: Path, repo_root: Path, label: str) -> list[str]:
    """Check that relative markdown links resolve to existing repo files."""
    errors: list[str] = []
    root = repo_root.resolve()
    for match in MARKDOWN_LINK_RE.finditer(text):
        target = match.group(1).strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1]
        if not target or target.startswith("#") or target.startswith("//"):
            continue
        if URL_SCHEME_RE.match(target):
            continue
        path_part = target.split("#", 1)[0].split("?", 1)[0]
        if not path_part:
            continue
        resolved = (skill_dir / path_part).resolve()
        try:
            resolved.relative_to(root)
        except ValueError:
            errors.append(f"{label}: relative link escapes the repository: {target!r}")
            continue
        if not resolved.exists():
            errors.append(f"{label}: broken relative link: {target!r}")
    return errors


# ---------------------------------------------------------------------------
# Skill validation
# ---------------------------------------------------------------------------


def validate_skill_dir(skill_dir: Path, repo_root: Path) -> dict[str, object]:
    """Validate one ``skills/<name>/`` directory and return a report dict."""
    folder = skill_dir.name
    label = f"skills/{folder}/SKILL.md"
    errors: list[str] = []
    warnings: list[str] = []
    report: dict[str, object] = {
        "name": folder,
        "path": label,
        "description_length": 0,
        "body_lines": 0,
        "errors": errors,
        "warnings": warnings,
    }

    if not NAME_RE.fullmatch(folder):
        errors.append(
            f"skills/{folder}: folder name must match ^[a-z0-9]+(-[a-z0-9]+)*$"
        )

    skill_file = skill_dir / "SKILL.md"
    if not skill_file.is_file():
        errors.append(f"skills/{folder}: missing SKILL.md")
        return report

    try:
        text = skill_file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"{label}: cannot read as UTF-8: {exc}")
        return report

    if "\r" in text:
        errors.append(f"{label}: use LF line endings, not CRLF")
    if "\x00" in text:
        errors.append(f"{label}: contains a NUL byte")

    frontmatter_block, body, split_errors = split_frontmatter(text)
    errors.extend(f"{label}: {e}" for e in split_errors)

    if frontmatter_block is not None:
        values, fm_errors = parse_frontmatter(frontmatter_block)
        errors.extend(f"{label}: {e}" for e in fm_errors)

        name = values.get("name")
        if name is not None:
            if not name:
                errors.append(f"{label}: 'name' must not be empty")
            else:
                if not NAME_RE.fullmatch(name):
                    errors.append(
                        f"{label}: name {name!r} must match ^[a-z0-9]+(-[a-z0-9]+)*$"
                    )
                if name != folder:
                    errors.append(
                        f"{label}: frontmatter name {name!r} does not match folder name {folder!r}"
                    )

        description = values.get("description")
        if description is not None:
            report["description_length"] = len(description)
            if not description.strip():
                errors.append(f"{label}: 'description' must not be empty")
            elif len(description) > MAX_DESCRIPTION_LENGTH:
                errors.append(
                    f"{label}: description is {len(description)} characters; "
                    f"maximum is {MAX_DESCRIPTION_LENGTH}"
                )
            elif len(description) < 40:
                warnings.append(
                    f"{label}: description is only {len(description)} characters; "
                    "make the trigger conditions more specific"
                )

    if not body.strip():
        errors.append(f"{label}: markdown body after the frontmatter is empty")
    else:
        body_lines = len(body.strip("\n").splitlines())
        report["body_lines"] = body_lines
        if not body.startswith("\n"):
            warnings.append(f"{label}: expected a blank line between frontmatter and body")
        if not re.search(r"^#{1,6}\s+\S", body, re.MULTILINE):
            warnings.append(f"{label}: body has no markdown heading")
        if body_lines < MIN_BODY_LINES or body_lines > MAX_BODY_LINES:
            warnings.append(
                f"{label}: body is {body_lines} lines; aim for 80-200 lines"
            )

    errors.extend(check_relative_links(text, skill_dir, repo_root, label))
    errors.extend(check_github_references(text, label))
    return report


def validate_repository(skills_dir: Path, repo_root: Path | None = None) -> dict[str, object]:
    """Validate every skill directory and README canonical links."""
    skills_path = skills_dir.resolve()
    root = (repo_root or REPO_ROOT).resolve()
    errors: list[str] = []
    warnings: list[str] = []
    skills: list[dict[str, object]] = []

    if not skills_path.is_dir():
        return {
            "ok": False,
            "skills": [],
            "errors": [f"skills directory not found: {skills_path}"],
            "warnings": [],
        }

    for entry in sorted(skills_path.iterdir(), key=lambda p: p.name):
        if entry.name.startswith("."):
            continue
        if not entry.is_dir():
            errors.append(f"skills/{entry.name}: unexpected file in skills/ (expected skill directories)")
            continue
        report = validate_skill_dir(entry, root)
        skills.append(report)
        errors.extend(report["errors"])  # type: ignore[arg-type]
        warnings.extend(report["warnings"])  # type: ignore[arg-type]

    if not skills:
        errors.append("no skills found under skills/")

    readme = root / "README.md"
    if readme.is_file():
        readme_text = readme.read_text(encoding="utf-8", errors="replace")
        errors.extend(check_github_references(readme_text, "README.md"))

    return {"ok": not errors, "skills": skills, "errors": errors, "warnings": warnings}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate Agent Skills in this repository.")
    parser.add_argument(
        "--skills-dir",
        default=str(REPO_ROOT / "skills"),
        help="directory containing one sub-directory per skill (default: <repo>/skills)",
    )
    parser.add_argument("--json", action="store_true", help="emit a machine-readable JSON report")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    skills_dir = Path(args.skills_dir)
    repo_root = skills_dir.resolve().parent if args.skills_dir != str(REPO_ROOT / "skills") else REPO_ROOT
    result = validate_repository(skills_dir, repo_root)

    if args.json:
        print(json.dumps(result, indent=2))
        return 0 if result["ok"] else 1

    for report in result["skills"]:  # type: ignore[assignment]
        status = "OK  " if not report["errors"] else "FAIL"
        detail = (
            f"description={report['description_length']} chars, "
            f"body={report['body_lines']} lines"
        )
        print(f"{status} {report['name']} ({detail})")
        for warning in report["warnings"]:
            print(f"     warning: {warning}")
        for error in report["errors"]:
            print(f"     error: {error}", file=sys.stderr)
    for error in result["errors"]:
        if not any(error in report["errors"] for report in result["skills"]):  # type: ignore[operator]
            print(f"error: {error}", file=sys.stderr)
    print(
        f"{'OK' if result['ok'] else 'FAILED'}: {len(result['skills'])} skill(s), "
        f"{len(result['errors'])} error(s), {len(result['warnings'])} warning(s)"
    )
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
