#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


REQUIRED_DOC_KEYS = {"doc_slug", "document", "sections", "versions"}
REQUIRED_SECTION_KEYS = {"section_id", "doc_slug", "section_label", "normalized_text", "original_text"}


def validate_file(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"{path.name}: invalid JSON ({exc})"]

    missing = REQUIRED_DOC_KEYS - set(payload.keys())
    if missing:
        errors.append(f"{path.name}: missing top-level keys {sorted(missing)}")

    sections = payload.get("sections")
    if not isinstance(sections, list) or not sections:
        errors.append(f"{path.name}: sections missing or empty")
        return errors

    for idx, section in enumerate(sections[:25]):
        if not isinstance(section, dict):
            errors.append(f"{path.name}: section[{idx}] is not object")
            continue

        missing_section = REQUIRED_SECTION_KEYS - set(section.keys())
        if missing_section:
            errors.append(f"{path.name}: section[{idx}] missing {sorted(missing_section)}")

        original = str(section.get("original_text", "")).strip()
        normalized = str(section.get("normalized_text", "")).strip()
        if not original and not normalized:
            errors.append(f"{path.name}: section[{idx}] has empty original_text and normalized_text")

    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate extraction structured docs integrity")
    parser.add_argument("--docs-dir", default="data/structured/docs")
    parser.add_argument("--max-files", type=int, default=0)
    args = parser.parse_args()

    docs_dir = Path(args.docs_dir)
    files = sorted(docs_dir.glob("*.json"))
    if args.max_files > 0:
        files = files[: args.max_files]

    all_errors: list[str] = []
    for path in files:
        all_errors.extend(validate_file(path))

    print({"checked_files": len(files), "errors": len(all_errors)})
    if all_errors:
        for item in all_errors[:100]:
            print(item)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
