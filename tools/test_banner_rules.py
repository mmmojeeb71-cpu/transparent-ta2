import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import datetime as D
from app import banner_rules as B
ok = bad = 0
def t(n, c):
    global ok, bad
    if c: ok += 1
    else: bad += 1; print("FAIL", n)
n = D(2026, 12, 19, 12, 0)
t("clamp", B.clamp_int("9", 1, 5, 3) == 5 and B.clamp_int("x", 1, 5, 3) == 3 and B.clamp_int(0, 1, 5, 3) == 1 and B.clamp_int("2.7", 1, 5, 3) == 2)
t("anim", B.anim_of("slide") == "slide" and B.anim_of("zoom") == "fade")
t("dt", B.parse_dt("") is None and B.parse_dt("2026-12-19") == D(2026, 12, 19) and B.parse_dt("2026-12-19T08:30") == D(2026, 12, 19, 8, 30))
try: B.parse_dt("19/12/2026"); t("dt bad", False)
except ValueError: t("dt bad", True)
t("window", B.window_ok(None, None) and B.window_ok(D(2026, 1, 1), D(2026, 1, 2)) and not B.window_ok(D(2026, 1, 2), D(2026, 1, 1)) and not B.window_ok(D(2026, 1, 1), D(2026, 1, 1)))
t("live published", B.is_live("published", None, None, n))
t("not live draft/paused", not B.is_live("draft", None, None, n) and not B.is_live("paused", None, None, n))
t("not started", not B.is_live("published", D(2026, 12, 20), None, n)); t("ended", not B.is_live("published", None, D(2026, 12, 19, 12, 0), n))
t("inside window", B.is_live("published", D(2026, 12, 1), D(2026, 12, 31), n))
t("limit", B.over_limit(5, 5) and not B.over_limit(4, 5) and B.over_limit(0, 0))
t("reorder", B.reorder([1, 2, 3], [3, 1]) == [3, 1, 2] and B.reorder([1, 2, 3], [9, 2, 2, 1]) == [2, 1, 3] and B.reorder([1, 2], []) == [1, 2])
t("yt", B.video_link("https://youtu.be/dQw4w9WgXcQ") == ("youtube", "dQw4w9WgXcQ") and B.video_link("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=3") == ("youtube", "dQw4w9WgXcQ"))
t("vimeo", B.video_link("https://vimeo.com/123456789") == ("vimeo", "123456789") and B.video_link("https://vimeo.com/video/123456789") == ("vimeo", "123456789"))
t("link bad", B.video_link("https://evil.com/watch?v=dQw4w9WgXcQ") is None and B.video_link("javascript:alert(1)") is None and B.video_link("https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ") is None)
t("kind", B.video_kind_ok("mp4", "mp4") and B.video_kind_ok("webm", "webm") and B.video_kind_ok("mp4", "mov") and not B.video_kind_ok("mp4", "webm") and not B.video_kind_ok("pdf", "mp4") and not B.video_kind_ok("", "mp4"))
t("range", B.parse_range("bytes=0-99", 1000) == (0, 99) and B.parse_range("bytes=900-", 1000) == (900, 999) and B.parse_range("bytes=-100", 1000) == (900, 999) and B.parse_range("bytes=0-5000", 1000) == (0, 999))
t("range bad", B.parse_range("bytes=1000-", 1000) == "bad" and B.parse_range("bytes=5-2", 1000) == "bad" and B.parse_range("bytes=-", 1000) == "bad" and B.parse_range("items=0-1", 1000) == "bad" and B.parse_range("", 1000) is None)
t("quota", B.quota_state(0, 10) == "ok" and B.quota_state(8 * 1048576, 10) == "near" and B.quota_state(10 * 1048576, 10) == "full" and B.quota_state(1, 0) == "ok")
print(f"{ok}/{ok + bad} passed"); sys.exit(1 if bad else 0)
