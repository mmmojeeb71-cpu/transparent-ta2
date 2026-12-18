import io, os, sys, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.filetype import fix_name, sniff, mime_of
def z(names):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as f:
        for n in names: f.writestr(n, "x")
    return b.getvalue()
C = [
 (fix_name("منية شبكات", b"%PDF-1.7 x"), "منية شبكات.pdf"),
 (fix_name("a.pdf", b"%PDF-1.4"), "a.pdf"),
 (fix_name("a.txt", b"%PDF-1.4"), "a.pdf"),
 (fix_name("lec", z(["word/document.xml"])), "lec.docx"),
 (fix_name("lec.docx", z(["word/document.xml"])), "lec.docx"),
 (fix_name("s.zip", z(["word/document.xml"])), "s.zip"),
 (fix_name("s", z(["ppt/slides/1.xml"])), "s.pptx"),
 (fix_name("s", z(["xl/workbook.xml"])), "s.xlsx"),
 (fix_name("p", b"\x89PNG\r\n\x1a\n0000"), "p.png"),
 (fix_name("p.jpeg", b"\xff\xd8\xff\xe0"), "p.jpeg"),
 (fix_name("old", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"), "old.doc"),
 (fix_name("old.ppt", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"), "old.ppt"),
 (fix_name("n", "نص عربي".encode()), "n.txt"),
 (fix_name("v.mov", b"\x00\x00\x00\x18ftypqt  "), "v.mov"),
 (fix_name("x.bin", b"\x01\x02\x03"), "x.bin"),
 (sniff(b"\x1aE\xdf\xa3" + b"\x01" * 40), "webm"),
 (mime_of("a.pdf"), "application/pdf"),
 (mime_of("n.txt"), "text/plain; charset=utf-8"),
]
bad = [(a, b) for a, b in C if a != b]
print("FAIL", bad) if bad else print(f"✓ {len(C)} فحصاً نجح"); sys.exit(1 if bad else 0)
