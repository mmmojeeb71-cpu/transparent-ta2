"""اختبار فحص مرفقات الدردشة بالبصمة الثنائية (نقي):  python3 tools/test_chatfiles.py"""
import re
from pathlib import Path

src = (Path(__file__).resolve().parent.parent / "app" / "chat.py").read_text(encoding="utf-8")
a, b = src.index("OFFICE = "), src.index('@router.post("/rooms/{rid}/upload")')
ns = {"re": re}
exec(src[a:b], ns)
sn = ns["sniff"]
n = 0
def t(name, cond):
    global n; assert cond, "فشل: " + name; n += 1; print("✓", name)
t("png", sn(b"\x89PNG\r\n\x1a\n" + b"0" * 20, "a.png", False)[:2] == ("image", "png"))
t("jpg بامتداد مزوّر .pdf يُعرف صورة", sn(b"\xff\xd8\xff\xe0" + b"0" * 20, "x.pdf", False)[0] == "image")
t("pdf", sn(b"%PDF-1.7 ...", "d.pdf", False)[1] == "pdf")
t("docx", sn(b"PK\x03\x04" + b"0" * 20, "d.docx", False)[1] == "docx")
t("zip عادي مرفوض", sn(b"PK\x03\x04" + b"0" * 20, "a.zip", False) is None)
t("exe مرفوض", sn(b"MZ\x90\x00" + b"0" * 20, "a.exe", False) is None)
t("exe متنكر كـ png مرفوض", sn(b"MZ\x90\x00" + b"0" * 20, "a.png", False) is None)
t("html مرفوض", sn(b"<script>alert(1)</script>", "a.html", False) is None)
t("txt", sn("مرحبا".encode(), "n.txt", False)[1] == "txt")
t("txt ثنائي مرفوض", sn(b"abc\x00\x01", "n.txt", False) is None)
t("صوت webm", sn(b"\x1aE\xdf\xa3" + b"0" * 12, "voice.webm", True)[0] == "voice")
t("صوت: ملف pdf مرفوض كصوت", sn(b"%PDF-1.7", "v.webm", True) is None)
t("صوت m4a", sn(b"\x00\x00\x00\x18ftypM4A ", "v.m4a", True)[1] == "m4a")
print(f"✓ {n} فحصاً نجح")
