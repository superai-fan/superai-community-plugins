"""Unit tests for SuperAI Office Preview."""
import sys, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import office_preview as mod


def test_preview_docx_xlsx_pptx_and_security(tmp_path: Path) -> None:
    docx = tmp_path / "demo.docx"
    with zipfile.ZipFile(docx, "w") as zf:
        zf.writestr("word/document.xml", "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'><w:body><w:p><w:r><w:t>Hello Office</w:t></w:r></w:p></w:body></w:document>")
    dres = mod.preview_office_document(str(docx))
    assert dres["ok"] is True and "Hello Office" in dres["markdown"] and dres["has_macros"] is False

    xlsx = tmp_path / "demo.xlsx"
    with zipfile.ZipFile(xlsx, "w") as zf:
        zf.writestr("xl/sharedStrings.xml", "<sst><si><t>Item</t></si><si><t>Qty</t></si></sst>")
        zf.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData><row><c t='s'><v>0</v></c><c t='s'><v>1</v></c></row><row><c><v>10</v></c><c><v>2</v></c></row></sheetData></worksheet>")
    xres = mod.preview_office_document(str(xlsx))
    assert xres["ok"] is True and "| Item | Qty |" in xres["markdown"]

    pptx = tmp_path / "demo.pptx"
    with zipfile.ZipFile(pptx, "w") as zf:
        zf.writestr("ppt/slides/slide1.xml", "<p:sld xmlns:p='urn:p' xmlns:a='urn:a'><a:t>Slide One Title</a:t></p:sld>")
    pres = mod.preview_office_document(str(pptx))
    assert pres["ok"] is True and "Slide One Title" in pres["markdown"]
    sec = mod.inspect_office_security(str(pptx))
    assert sec["ok"] is True and sec["safe_readonly"] is True
