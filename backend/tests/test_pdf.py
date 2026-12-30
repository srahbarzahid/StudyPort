from io import BytesIO

import pytest
from pypdf import PdfWriter

from app.services.pdf import PdfError, extract_pages


def test_extracts_text_from_every_page(make_pdf):
    pages = extract_pages(make_pdf(["Cells are alive.", "Atoms are small."]))

    assert [page.number for page in pages] == [1, 2]
    assert "Cells are alive." in pages[0].text
    assert "Atoms are small." in pages[1].text


def test_blank_page_has_no_text(make_pdf):
    pages = extract_pages(make_pdf([""]))

    assert len(pages) == 1
    assert pages[0].text.strip() == ""


@pytest.mark.parametrize(
    "data",
    [b"", b"hello", b"%PDF-1.4 not really a pdf"],
    ids=["empty", "plain-text", "broken-pdf"],
)
def test_unreadable_file_rejected(data):
    with pytest.raises(PdfError):
        extract_pages(data)


def test_password_protected_pdf_rejected(make_pdf):
    writer = PdfWriter(clone_from=BytesIO(make_pdf()))
    writer.encrypt("secret")
    locked = BytesIO()
    writer.write(locked)

    with pytest.raises(PdfError, match="Password"):
        extract_pages(locked.getvalue())
