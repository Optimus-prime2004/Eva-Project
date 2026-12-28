"""Reading Word and PDF files made here, and refusing the ones that can't be read honestly."""

from __future__ import annotations

import io
import threading
import time
import tracemalloc
import zipfile
import zlib
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

import pytest

from eva.core.assistant.finding import Find, finding
from eva.core.services.workspaces import FolderError
from eva.infra.document_process import DocumentReader
from eva.infra.documents import DocumentError, docx_text, pdf_text
from eva.infra.workspace import LocalFolders

_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def make_docx(*lines: str, extra: str = "") -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in lines)
    box = io.BytesIO()
    with zipfile.ZipFile(box, "w", zipfile.ZIP_DEFLATED) as out:
        out.writestr(
            "word/document.xml", f"{extra}<w:document {_NS}><w:body>{body}</w:body></w:document>"
        )
    return box.getvalue()


def make_pdf(content: bytes, font: bytes = b"<< /Type /Font /Subtype /Type1 >>",
             *more: bytes, extra: bytes = b"") -> bytes:  # fmt: skip
    packed = zlib.compress(content)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Type /Page /Parent 2 0 R /Contents 4 0 R >>",
        b"<< /Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream" % (len(packed), packed),
        font,
        *more,
    ]
    said = b"".join(b"%d 0 obj\n%s\nendobj\n" % (i, o) for i, o in enumerate(objects, 1))
    return b"%PDF-1.4\n" + said + b"trailer << /Root 1 0 R " + extra + b" >>\n%%EOF"


def test_a_word_document() -> None:
    assert docx_text(make_docx("Invoice 42", "மொத்தம் 100")) == "Invoice 42\nமொத்தம் 100"


def test_word_documents_that_are_refused() -> None:
    bomb = make_docx("a", extra='<!DOCTYPE x [<!ENTITY a "aaaa">]>')
    for data in (b"not a zip", bomb, make_docx("x")[:80]):
        with pytest.raises(DocumentError):
            docx_text(data)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "utf-16-le", "utf-7"])
def test_no_document_type_gets_through_in_any_spelling(encoding: str) -> None:
    """A document type can define text that grows without end, or point at other files."""
    kind = '<!DOCTYPE x [<!ENTITY a "SMUGGLED">]>'
    xml = f"""<?xml version="1.0" encoding="{encoding}"?><!--{"x" * 5000}-->{kind}
        <w:document {_NS}><w:body><w:p><w:r><w:t>&a;</w:t></w:r></w:p></w:body></w:document>"""
    box = io.BytesIO()
    with zipfile.ZipFile(box, "w") as out:
        out.writestr("word/document.xml", xml.encode(encoding))
    with pytest.raises(DocumentError):
        docx_text(box.getvalue())


def test_a_simple_pdf() -> None:
    text = pdf_text(
        make_pdf(rb"BT /F1 12 Tf 72 700 Td (Invoice \(42\)) Tj 0 -14 Td (Total 100) Tj ET")
    )
    assert text.splitlines() == ["Invoice (42)", "Total 100"]


def test_a_pdf_with_its_own_letters() -> None:
    table = b"1 beginbfrange <0001> <0003> <0B95> endbfrange 1 beginbfchar <0009> <0020> endbfchar"
    font = b"<< /Type /Font /Subtype /Type0 /Encoding /Identity-H /ToUnicode 6 0 R >>"
    stream = b"<< /Length %d >>\nstream\n%s\nendstream" % (len(table), table)
    text = pdf_text(make_pdf(b"BT /F1 9 Tf [<0001> -10 <0002>] TJ <00090003> Tj ET", font, stream))
    assert text == "\u0b95\u0b96 \u0b97"


def test_pdfs_that_cannot_be_read_say_so() -> None:
    unknown = b"<< /Type /Font /Subtype /Type0 /Encoding /Identity-H >>"
    for data in (
        b"hello",
        make_pdf(b"q 100 0 0 100 0 0 cm /Im1 Do Q"),
        make_pdf(b"BT /F1 9 Tf <00010002000300040005> Tj ET", unknown),
        make_pdf(b"BT (secret text) Tj ET", extra=b"/Encrypt 9 0 R"),
    ):
        with pytest.raises(DocumentError):
            pdf_text(data)


def test_a_hostile_pdf_ends_in_time() -> None:
    zeros = zlib.compress(b"(a) Tj " * 6_000_000, 9)
    page = b"%PDF-1.4\n" + b"".join(
        b"%d 0 obj << /Type /Page /Contents 900 0 R >> endobj\n" % i for i in range(1, 400)
    )
    page += b"900 0 obj << /Filter /FlateDecode >>\nstream\n" + zeros + b"\nendstream endobj"
    began = time.monotonic()
    with suppress(DocumentError):
        pdf_text(page, seconds=1.0)
    assert time.monotonic() - began < 6


@pytest.mark.parametrize(
    ("said", "wanted"),
    [
        ("find file invoice", Find("invoice")),
        ("find the budget file", Find("budget")),
        ("where is my report pdf", Find("report", (".pdf",))),
        ("show my latest file", Find(newest=True)),
        ("open the latest pdf", Find(kinds=(".pdf",), newest=True)),
        ("latest python file", Find(kinds=(".py",), newest=True)),
        ("find files that contain total amount", Find(inside="total amount")),
        ("invoice file thedu", Find("invoice")),
        ("invoice file enga irukku", Find("invoice")),
        ("where is the error in this file", None),
        ("how do I find a file in linux", None),
        ("explain this file", None),
    ],
)
def test_asking_for_files(said: str, wanted: Find | None) -> None:
    assert finding(said) == wanted or (wanted is None and finding(said) is None)


def test_folders_list_search_and_read_documents(tmp_path: Path) -> None:
    (tmp_path / "a.docx").write_bytes(make_docx("Total amount 42"))
    (tmp_path / "b.pdf").write_bytes(make_pdf(b"BT (No amount here) Tj ET"))
    (tmp_path / "c.txt").write_text("one\ntotal amount\n")
    (tmp_path / "bad.pdf").write_bytes(b"junk")
    reader = LocalFolders()
    root = reader.check_folder(str(tmp_path))
    assert [f.path for f in reader.files(root)] == ["a.docx", "b.pdf", "bad.pdf", "c.txt"]
    assert all(f.changed > 0 for f in reader.files(root))
    found = reader.search(root, "TOTAL  amount", lambda: False)
    assert [(m.path, m.line) for m in found] == [("a.docx", 1), ("c.txt", 2)]
    assert reader.search(root, "total amount", lambda: True) == []
    for name in ("a.docx", "b.pdf"):
        with pytest.raises(FolderError):
            reader.read_exact(root, name)
        with pytest.raises(FolderError):
            reader.write(root, name, "", "x")


# -- hostile files -------------------------------------------------------------------------------


def longest_silence(work: Callable[[], object]) -> float:
    """How long the other threads had to wait while ``work`` ran on one of its own."""
    worker = threading.Thread(target=work)
    worker.start()
    longest, last = 0.0, time.monotonic()
    while worker.is_alive():
        time.sleep(0.005)
        now = time.monotonic()
        longest, last = max(longest, now - last), now
    return longest


@pytest.mark.parametrize(
    "content",
    [b"BT (" + rb"\(" * 60_000, b"BT (a" + b" " * 300_000 + b"b) Tj ET", b"BT " + b"(" * 200_000],
    ids=["never closed", "spaces", "brackets"],
)
def test_a_hostile_pdf_never_holds_up_the_window(tmp_path: Path, content: bytes) -> None:
    (tmp_path / "evil.pdf").write_bytes(make_pdf(content))
    reader = LocalFolders()
    root = reader.check_folder(str(tmp_path))

    def work() -> None:
        with suppress(FolderError):
            reader.read(root, "evil.pdf")

    began = time.monotonic()
    assert longest_silence(work) < 0.7
    assert time.monotonic() - began < 5


def test_a_reader_that_never_answers_is_ended() -> None:
    with DocumentReader(seconds=0.4, program="import time; time.sleep(60)") as reader:
        began = time.monotonic()
        with pytest.raises(DocumentError, match="too long"):
            reader.read(".pdf", b"%PDF-", lambda: False)
        assert time.monotonic() - began < 5 and not reader.running


def test_a_canceled_reader_is_ended() -> None:
    with DocumentReader(program="import time; time.sleep(60)") as reader:
        with pytest.raises(DocumentError):
            reader.read(".pdf", b"%PDF-", lambda: True)
        assert not reader.running


def test_one_reader_reads_many_files_and_ends_after_them() -> None:
    with DocumentReader() as reader:
        for name in ("Invoice 1", "மொத்தம் 2"):
            assert reader.read(".docx", make_docx(name), lambda: False) == name
        with pytest.raises(DocumentError):
            reader.read(".docx", b"junk", lambda: False)
        assert reader.read(".pdf", make_pdf(b"BT (Last one) Tj ET"), lambda: False) == "Last one"
        assert reader.running
    assert not reader.running


def deep_pdf(levels: int) -> bytes:
    tree = b"".join(
        b"%d 0 obj << /Type /Pages /Kids [%d 0 R] >> endobj\n" % (i, i + 1)
        for i in range(2, levels)
    )
    page = b"%d 0 obj << /Type /Page /Contents 1 0 R >> endobj\n" % levels
    return (
        b"%PDF-1.4\n9999 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        + tree
        + page
        + (b"1 0 obj << /Length 40 >>\nstream\nBT (Deep words here) Tj ET\nendstream endobj")
    )


def test_odd_pdfs_are_read_or_refused_but_never_break() -> None:
    assert pdf_text(make_pdf(rb"BT (total\8\9 amount) Tj ET")) == "total89 amount"
    assert pdf_text(deep_pdf(3000)) == "Deep words here"


def test_one_bad_file_does_not_end_a_search(tmp_path: Path) -> None:
    (tmp_path / "a.pdf").write_bytes(make_pdf(b"BT (" + rb"\(" * 60_000))
    (tmp_path / "b.pdf").write_bytes(b"%PDF-1.4\n" + bytes(range(256)) * 50)
    (tmp_path / "c.pdf").write_bytes(make_pdf(b"BT (Chennai office) Tj ET"))
    reader = LocalFolders()
    root = reader.check_folder(str(tmp_path))
    assert [m.path for m in reader.search(root, "chennai", lambda: False)] == ["c.pdf"]


def nested_docx(xml: str) -> bytes:
    box = io.BytesIO()
    with zipfile.ZipFile(box, "w", zipfile.ZIP_DEFLATED) as out:
        out.writestr("word/document.xml", f"<w:document {_NS}>{xml}</w:document>")
    return box.getvalue()


def test_a_text_box_in_word_is_read_once() -> None:
    inner = "<w:p><w:r><w:t>box text</w:t></w:r></w:p>"
    text = docx_text(nested_docx(
        f"<w:p><w:r><w:t>Outer</w:t></w:r>{inner}<w:r><w:t>after</w:t></w:r></w:p>"
    ))  # fmt: skip
    assert text.split("\n") == ["Outer", "box text", "after"]


def test_paragraphs_inside_each_other_take_no_memory() -> None:
    depth = 3000
    data = nested_docx("<w:p>" * depth + f"<w:t>{'x' * 100_000}</w:t>" + "</w:p>" * depth)
    tracemalloc.start()
    assert len(docx_text(data)) == 100_000
    assert tracemalloc.get_traced_memory()[1] < 20_000_000
    tracemalloc.stop()


def test_a_long_word_document_stops_at_the_limit() -> None:
    assert len(docx_text(make_docx("word " * 100_000, "word " * 200_000))) == 1_000_000


def test_a_document_cannot_fill_the_memory() -> None:
    greedy = "x = bytearray(900_000_000); import time; time.sleep(30)"
    with DocumentReader(program=greedy) as reader:
        began = time.monotonic()
        with pytest.raises(DocumentError, match="damaged"):
            reader.read(".pdf", b"%PDF-", lambda: False)
        assert time.monotonic() - began < 8
