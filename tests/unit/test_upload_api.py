from __future__ import annotations

from app.api import upload


def test_upload_allows_pdf_only() -> None:
    assert upload.ALLOWED_EXTENSIONS == {".pdf"}


def test_slugify_filename_normalizes_basic_input() -> None:
    assert upload._slugify_filename("My Law File.pdf") == "my-law-file"


def test_slugify_filename_keeps_arabic_letters() -> None:
    assert upload._slugify_filename("قانون_تجاري_جديد.pdf") == "قانون-تجاري-جديد"
