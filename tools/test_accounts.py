import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import datetime, timedelta
from app import accounts_rules as A
ok = bad = 0
def t(n, c):
    global ok, bad
    if c: ok += 1
    else: bad += 1; print("FAIL", n)
now = datetime(2026, 12, 19, 12, 0, 0)
t("email ok", A.valid_email("a.b@example.com")); t("email no tld", not A.valid_email("a@b")); t("email double dot", not A.valid_email("a..b@x.com"))
t("email spaces", not A.valid_email("a b@x.com")); t("norm", A.norm_email("  A@X.COM ") == "a@x.com")
c = A.new_code(); t("code 4 digits", len(c) == 4 and c.isdigit())
t("codes vary", len({A.new_code() for _ in range(60)}) > 20)
h = A.code_hash("sec", 7, "0042")
t("code verifies", A.code_ok(h, "sec", 7, "0042")); t("code with spaces/arabic digits stripped", A.code_ok(h, "sec", 7, " 0042 "))
t("wrong code", not A.code_ok(h, "sec", 7, "0043")); t("other user", not A.code_ok(h, "sec", 8, "0042")); t("other secret", not A.code_ok(h, "x", 7, "0042"))
t("empty hash", not A.code_ok("", "sec", 7, "0042")); t("short code", not A.code_ok(h, "sec", 7, "42"))
t("state valid", A.attempt_state(0, now + timedelta(minutes=5), now) == "valid")
t("state expired", A.attempt_state(0, now - timedelta(seconds=1), now) == "expired"); t("state none exp", A.attempt_state(0, None, now) == "expired")
t("state locked", A.attempt_state(5, now + timedelta(minutes=5), now) == "locked"); t("4 attempts still valid", A.attempt_state(4, now + timedelta(minutes=5), now) == "valid")
t("cooldown", A.cooldown_left(now - timedelta(seconds=20), now) == 40); t("cooldown over", A.cooldown_left(now - timedelta(seconds=61), now) == 0); t("cooldown none", A.cooldown_left(None, now) == 0)
t("mode default", A.mode_of("x") == "code" and A.mode_of("both") == "both" and A.mode_of("link") == "link")
t("mask", A.mask_email("sara@gmail.com") == "sa***@gmail.com" and A.mask_email("ab@x.com").startswith("a***"))
t("remember 30d", A.remember_expiry(now) == now + timedelta(days=30))
t("status none", A.status_of("", "", None) == "none"); t("status needs_update", A.status_of("old@x.com", "", None) == "needs_update")
t("status pending", A.status_of("", "n@x.com", None) == "pending"); t("status verified", A.status_of("v@x.com", "", "v@x.com") == "verified")
t("status change pending keeps old verified", A.status_of("v@x.com", "n@x.com", "v@x.com") == "pending")
t("tok hash stable/different", A.tok_hash("a") == A.tok_hash("a") and A.tok_hash("a") != A.tok_hash("b") and len(A.tok_hash("a")) == 64)
print(f"{ok}/{ok + bad} passed"); sys.exit(1 if bad else 0)
