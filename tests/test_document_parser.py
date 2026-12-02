import pytest
from samples import make_docx, make_pdf, make_zip_bomb

from ai_agent.modules.documents.errors import UnreadableDocumentError
from ai_agent.modules.documents.parsing import DOCX, PDF, TEXT, DocumentParser

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20


def make(max_pages: int = 20, max_chars: int = 100_000) -> DocumentParser:
    return DocumentParser(max_pages=max_pages, max_chars=max_chars)


def failure_code(
    data: bytes, content_type: str, parser: DocumentParser | None = None
) -> str:
    with pytest.raises(UnreadableDocumentError) as caught:
        (parser or make()).extract_text(data, content_type)
    return caught.value.code


# --- recognising the file type ---


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (make_pdf([["hi"]]), PDF),
        (make_docx(["hi"]), DOCX),
        ("Résumé: Asha".encode(), TEXT),
        (b"\xef\xbb\xbfwith a byte-order mark", TEXT),
        (PNG, None),
        (b"\xff\xfe not utf-8", None),
        (make_zip_bomb(10), DOCX),  # shaped like a DOCX; caught when parsed
    ],
    ids=["pdf", "docx", "utf8", "utf8-bom", "png", "binary", "docx-shaped-zip"],
)
def test_content_type_comes_from_the_bytes(data: bytes, expected: str | None) -> None:
    assert make().content_type(data) == expected


def test_zip_that_is_not_a_docx_is_rejected() -> None:
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("photo.jpg", b"...")

    assert make().content_type(buffer.getvalue()) is None


# --- extracting text ---


def test_pdf_text_keeps_line_and_page_order() -> None:
    pdf = make_pdf([["Asha Rao", "Sales Lead (B2B)"], ["Page two"]])

    assert make().extract_text(pdf, PDF) == "Asha Rao\nSales Lead (B2B)\n\nPage two"


def test_docx_text_includes_paragraphs_and_tables() -> None:
    document = make_docx(
        ["Asha Rao", "Led a team of 5"], [["Skill", "Level"], ["CRM", "Expert"]]
    )

    assert make().extract_text(document, DOCX) == (
        "Asha Rao\nLed a team of 5\nSkill | Level\nCRM | Expert"
    )


def test_text_is_normalised() -> None:
    raw = b"Asha\x00 Rao  \r\n\r\n\r\n\r\n\tSales   lead \n"

    assert make().extract_text(raw, TEXT) == "Asha Rao\n\nSales lead"


# --- files we can't read: each gets a stable code ---


def test_pdf_without_text_is_no_text_found() -> None:
    assert failure_code(make_pdf([[]]), PDF) == "no_text_found"


def test_whitespace_only_text_is_no_text_found() -> None:
    assert failure_code(b"   \n\n  ", TEXT) == "no_text_found"


def test_pdf_page_limit() -> None:
    parser = make(max_pages=3)

    assert parser.extract_text(make_pdf([["page"]] * 3), PDF)
    assert failure_code(make_pdf([["page"]] * 4), PDF, parser) == "too_many_pages"


def test_text_length_limit() -> None:
    parser = make(max_chars=10)

    assert parser.extract_text(b"a" * 10, TEXT) == "a" * 10
    assert failure_code(b"a" * 11, TEXT, parser) == "text_too_long"


def test_broken_pdf_is_corrupt_file() -> None:
    assert failure_code(b"%PDF-1.4\nthis is not really a pdf", PDF) == "corrupt_file"


def test_docx_zip_bomb_is_rejected_before_unzipping() -> None:
    bomb = make_zip_bomb(51 * 1024 * 1024)

    assert len(bomb) < 1024 * 1024  # tiny upload ...
    assert failure_code(bomb, DOCX) == "corrupt_file"  # ... refused before it expands


def test_docx_shaped_zip_without_valid_content_is_corrupt_file() -> None:
    assert failure_code(make_zip_bomb(10), DOCX) == "corrupt_file"
