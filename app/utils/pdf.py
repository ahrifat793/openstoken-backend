from functools import cache
from pathlib import Path
from threading import Lock

import pypdfium2
from fontTools.ttLib import TTFont
from fpdf import FPDF

FONTS = Path(__file__).parent / "fonts"
MAX_PAGES = 10

# The PDF reader can only do one thing at a time
reader_lock = Lock()


class PdfError(Exception):
    """The file is not a PDF we can use. The message is written for the user."""


def get_pdf_type(data: bytes) -> str | None:
    return ".pdf" if data.startswith(b"%PDF-") else None


def read_pdf(path: Path) -> str:
    """Return the text of a PDF. A scanned PDF gives an empty text."""
    with reader_lock:
        try:
            document = pypdfium2.PdfDocument(path)
        except pypdfium2.PdfiumError:
            raise PdfError("This PDF can't be opened. It may be damaged or locked.") from None
        try:
            if len(document) > MAX_PAGES:
                raise PdfError(f"The PDF is too long. The limit is {MAX_PAGES} pages.")
            return "\n".join(page.get_textpage().get_text_range() for page in document).strip()
        except pypdfium2.PdfiumError:
            raise PdfError("This PDF can't be read. It may be damaged.") from None
        finally:
            document.close()


def make_resume_pdf(name: str, contact: str, sections: list[tuple[str, str]]) -> bytes:
    pdf = FPDF()
    pdf.set_margin(20)
    pdf.set_auto_page_break(True, margin=20)
    pdf.add_font("Noto", "", FONTS / "NotoSansBengali-Regular.ttf")
    pdf.add_font("Noto", "B", FONTS / "NotoSansBengali-Bold.ttf")
    # The script is fixed, or Bangla letters don't join in a line that starts in English
    pdf.set_text_shaping(True, direction="ltr", script="beng")
    pdf.set_title(name)
    pdf.add_page()

    write(pdf, name, size=22, bold=True)
    write(pdf, contact, size=10)
    for title, text in sections:
        pdf.ln(4)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(3)
        write(pdf, title, size=13, bold=True)
        write(pdf, text, size=11)
    return bytes(pdf.output())


def write(pdf: FPDF, text: str, *, size: int, bold: bool = False) -> None:
    # Letters the font does not have, like emoji, would become empty boxes
    text = "".join(char for char in text if char == "\n" or ord(char) in font_letters())
    if text.strip():
        pdf.set_font("Noto", "B" if bold else "", size)
        pdf.multi_cell(0, size * 0.55, text, align="L", new_x="LMARGIN", new_y="NEXT")


@cache
def font_letters() -> frozenset[int]:
    return frozenset(TTFont(FONTS / "NotoSansBengali-Regular.ttf").getBestCmap())
