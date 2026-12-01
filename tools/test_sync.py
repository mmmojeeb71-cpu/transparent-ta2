"""اختبار شامل للمزامنة الثنائية (لابتوب ↔ سحابة) بخادمين حقيقيين وقاعدتين منفصلتين:  python3 tools/test_sync.py
يشغّل السحابة (uvicorn) بقاعدة SQLite خاصة بها، ويعمل هذا السكربت كاللابتوب بقاعدته. السيناريو:
 1) بيانات مختلفة على الجهتين قبل أول مزامنة (بما فيها تعارض تعديل) ⇒ اتحاد كامل دون فقد.
 2) حذف محلي + تعديل سحابي + حضور جديد سحابي ⇒ ينتقل كل شيء بدقة.
 3) تفريغ قاعدة اللابتوب (جهاز جديد/عطل) ⇒ يُستعاد كل شيء من السحابة ولا تُحذف السحابة (حارس الحذف الجماعي).
 4) تعديل محلي ثم سحابي لنفس السجل ⇒ لا يضيع أحدهما، ويتقاربان.
ملاحظة: كُتب دون إمكانية تشغيله في بيئة التطوير (لا حزم هناك)؛ إن فشل شيء فالرسالة تحدد الخطوة."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())
KEY = "test-sync-key-1234567890"


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


PORT = free_port()
CLOUD_DB = "sqlite:///" + str(TMP / "cloud.db")
LOCAL_DB = "sqlite:///" + str(TMP / "local.db")
BASE_ENV = dict(os.environ, SYNC_API_KEY=KEY, ADMIN_USER="admin", ADMIN_PASS="Admin#Pass12345", RUN_WORKER="0",
                SUPER_PASS="", PYTHONPATH=str(ROOT))

SEED = r'''
import sys, json
from datetime import timedelta
from app.main import init
from app.database import *
from app.security import hash_pw
init()
who = sys.argv[1]
with SessionLocal() as db:
    pid = db.query(User).filter(User.role == "admin").order_by(User.id).first().id
    db.tenant = pid
    b = Batch(name="دفعة-1"); db.add(b); db.flush()
    def st(u, name):
        x = User(username=u, name=name, role="student", pw_hash=hash_pw("Passw0rd!x"), batch_id=b.id, status="active"); db.add(x); db.flush(); return x
    if who == "local":
        s1, s2 = st("s1", "أحمد"), st("s2", "سالم")
        ses = LabSession(uid="S1", title="محاضرة محلية", att_mode="local", batch_id=b.id); db.add(ses); db.flush()
        for i in range(30):                                    # >20 ليُفعَّل حارس الحذف الجماعي لاحقاً
            u = st(f"bulk{i}", f"طالب {i}")
            db.add(Attendance(session_id=ses.id, user_id=u.id, status="present", method="local", source="local"))
        db.add(Attendance(session_id=ses.id, user_id=s1.id, status="present", method="local", source="local"))
        q = Quiz(uid="Q1", session_id=ses.id, title="كويز", duration=60, questions="[]"); db.add(q); db.flush()
        db.add(Attempt(quiz_id=q.id, user_id=s1.id, submitted_at=now(), score=3, total=5))
        db.add(Subject(name="شبكات", code="N1", batch_id=b.id))
        db.add(Link(platform="telegram", title="قروب", url="https://t.me/x", batch_id=b.id))
    else:
        s1, s3 = st("s1", "أحمد (سحابي)"), st("s3", "ناصر")
        ses = LabSession(uid="S2", title="محاضرة سحابية", att_mode="online", batch_id=b.id); db.add(ses); db.flush()
        db.add(Attendance(session_id=ses.id, user_id=s3.id, status="present", method="online", source="cloud"))
    db.commit()
'''


def run_py(code, *args, env=None):
    r = subprocess.run([sys.executable, "-c", code, *args], env=env, capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr


def http(path, data=None):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", json.dumps(data).encode() if data is not None else None,
                                 headers={"X-API-Key": KEY, "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


n = 0


def check(name, cond, extra=""):
    global n
    assert cond, f"فشل: {name} {extra}"
    n += 1
    print("✓", name)


def main():
    cloud_env = dict(BASE_ENV, APP_MODE="cloud", DATABASE_URL=CLOUD_DB, SITE_URL="https://example.org")
    run_py(SEED, "cloud", env=cloud_env)
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT), "--log-level", "warning"],
                            env=cloud_env, cwd=ROOT)
    try:
        for _ in range(60):
            try:
                if http("/api/health").get("sync") == 2:
                    break
            except Exception:                                  # noqa: BLE001
                time.sleep(0.5)
        else:
            raise SystemExit("لم تبدأ السحابة")
        os.environ.update(BASE_ENV, APP_MODE="local", DATABASE_URL=LOCAL_DB, CLOUD_URL=f"http://127.0.0.1:{PORT}")
        sys.path.insert(0, str(ROOT))
        run_py(SEED, "local", env=dict(os.environ))
        from app import syncv2 as V2
        from app.database import (Attendance, LabSession, SessionLocal, User)
        from app.routers import sync as S

        def sync():
            with SessionLocal() as db:
                ok, res = S.push_now(db, force=True)
                assert ok, res
                return res

        def same(msg):
            with SessionLocal() as db:
                S._scope(db)
                for k in V2.KINDS:
                    if k in ("event",):
                        continue
                    L = V2.digest(db, k)
                    R = http(f"/api/sync/v2/digest?kind={k}")["items"]
                    check(f"{msg}: {k} متطابق", L == R, f"\nلابتوب={sorted(L)[:5]}\nسحابة={sorted(R)[:5]}")

        # 1) أول مزامنة
        sync(); sync()
        same("بعد أول مزامنة")
        with SessionLocal() as db:
            S._scope(db)
            names = {u.username for u in db.query(User).filter(User.role == "student")}
            check("اتحاد الطلاب (محلي+سحابي)", {"s1", "s2", "s3"} <= names)
            check("محاضرتان", {s.uid for s in db.query(LabSession)} == {"S1", "S2"})
        # 2) حذف محلي + تعديل سحابي + حضور جديد سحابي
        with SessionLocal() as db:
            S._scope(db)
            u = db.query(User).filter_by(username="s2").first()
            db.query(Attendance).filter_by(user_id=u.id).delete()
            db.delete(u)
            db.commit()
        http("/api/sync/v2/apply", {"ops": [{"kind": "session", "key": "S2", "op": "put",
             "rec": dict(http("/api/sync/v2/fetch", {"kind": "session", "keys": ["S2"]})["records"]["S2"], title="عُدِّلت في السحابة")}]})
        sync(); sync()
        same("بعد حذف/تعديل")
        with SessionLocal() as db:
            S._scope(db)
            check("حُذف s2 محلياً وسحابياً", db.query(User).filter_by(username="s2").first() is None
                  and "s2" not in http("/api/sync/v2/digest?kind=student")["items"])
            check("وصل تعديل السحابة للابتوب", db.query(LabSession).filter_by(uid="S2").first().title == "عُدِّلت في السحابة")
        # 3) جهاز لابتوب جديد (قاعدة مُفرَّغة) ⇒ الاستعادة لا الحذف
        with SessionLocal() as db:
            S._scope(db)
            db.query(Attendance).delete()
            db.query(User).filter(User.role == "student").delete()
            db.commit()
        res = sync(); sync()
        check("حارس الحذف الجماعي فُعِّل", bool(res["warn"]), str(res))
        same("بعد استعادة اللابتوب")
        with SessionLocal() as db:
            S._scope(db)
            check("استُعيد الطلاب", db.query(User).filter(User.role == "student").count() >= 30)
        # 4) تعديلان على السجل نفسه
        with SessionLocal() as db:
            S._scope(db)
            db.query(LabSession).filter_by(uid="S1").first().title = "عنوان محلي جديد"
            db.commit()
        http("/api/sync/v2/apply", {"ops": [{"kind": "session", "key": "S1", "op": "put",
             "rec": dict(http("/api/sync/v2/fetch", {"kind": "session", "keys": ["S1"]})["records"]["S1"], title="عنوان سحابي جديد")}]})
        sync(); sync()
        same("بعد تعارض")
        print(f"\n✓ {n} فحصاً نجح: المزامنة الثنائية دقيقة")
    finally:
        proc.terminate()


if __name__ == "__main__":
    main()
