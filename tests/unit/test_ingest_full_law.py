from __future__ import annotations

import json
from pathlib import Path

from app.nebula.ingest import _collect_structured_files


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_collect_structured_files_prefers_full_docs_over_summaries(tmp_path: Path) -> None:
    _write_json(tmp_path / "summaries" / "law-1_summary.json", {"doc_slug": "law-1"})
    _write_json(tmp_path / "docs" / "law-1.json", {"document": {"doc_slug": "law-1"}})
    _write_json(tmp_path / "summaries" / "law-2_summary.json", {"doc_slug": "law-2"})

    files = _collect_structured_files(tmp_path)
    names = [path.name for path in files]

    assert "law-1.json" in names
    assert "law-1_summary.json" not in names
    assert "law-2_summary.json" in names


def test_collect_structured_files_supports_flat_directory(tmp_path: Path) -> None:
    _write_json(tmp_path / "law-1.json", {"document": {"doc_slug": "law-1"}})
    _write_json(tmp_path / "law-2_summary.json", {"doc_slug": "law-2"})
    _write_json(tmp_path / "documents_index.json", {"items": []})

    files = _collect_structured_files(tmp_path)
    assert [path.name for path in files] == ["law-1.json", "law-2_summary.json"]
