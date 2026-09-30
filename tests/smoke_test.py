"""اختبار دخاني شامل. التشغيل:   pip install httpx pytest   ثم   pytest -q tests/smoke_test.py
يستخدم قاعدة SQLite مؤقتة ولا يمس بياناتك."""
import os, sys, tempfile, json
d = tempfile.mkdtemp()
os.environ.update(APP_MODE="local", DATABASE_URL=f"sqlite:///{d}/t.db", ADMIN_USER="admin", ADMIN_PASS="AdminPass123", SYNC_API_KEY="k")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from fastapi.testclient import TestClient
from app.main import app
from app import syncer

Q = [{"q": f"سؤال {i}", "type": "mcq", "options": ["أ", "ب", "ج", "د"], "answer": 0} for i in range(6)]


def H(t): return {"Authorization": "Bearer " + t}


def test_everything():
    with TestClient(app) as c:
        adm = c.post("/api/login", json={"username": "admin", "password": "AdminPass123"}).json()
        A = H(adm["token"])
        assert adm["role"] == "admin" and "settings.manage" in adm["perms"]
        b = c.post("/api/admin/batches", json={"name": "دفعة 1"}, headers=A).json()["id"]
        r = c.post("/api/admin/students", json={"emails": ["ali@x.com, علي", "sara@x.com, سارة"], "batch_id": b}, headers=A).json()
        assert r["created"] == 2
        st = c.get("/api/admin/students", headers=A).json()
        ali = next(s for s in st if s["username"] == "ali")
        # كلمة سر جديدة لعلي ثم دخوله
        pw = c.post(f"/api/admin/students/{ali['id']}/reset-password", headers=A).json()["password"]
        s1 = c.post("/api/login", json={"username": "ali", "password": pw, "device_id": "dev1"}).json()
        S = H(s1["token"])
        assert not s1["manager"] and "materials.download" in s1["perms"] and "materials.upload" not in s1["perms"]
        # جهاز مختلف => حرج + تنبيه
        assert c.post("/api/login", json={"username": "ali", "password": pw, "device_id": "dev2"}).status_code == 403
        assert c.get("/api/admin/notifications/count", headers=A).json()["critical"] >= 1
        # طالب بلا صلاحية لا يدخل الإدارة
        assert c.get("/api/admin/students", headers=S).status_code == 403
        # محاضرة + تحضير محلي فقط
        sid = c.post("/api/admin/sessions", json={"title": "معمل 1"}, headers=A).json()["id"]
        c.post(f"/api/admin/sessions/{sid}/attendance", json={"minutes": 5, "mode": "online"}, headers=A)
        assert c.post(f"/api/student/attendance/{sid}", headers=S).status_code == 403      # نسخة محلية والتحضير online فقط
        c.post(f"/api/admin/sessions/{sid}/attendance", json={"minutes": 5, "mode": "both"}, headers=A)
        assert c.post(f"/api/student/attendance/{sid}", headers=S).json()["status"] == "present"
        # صلاحية رفع لعلي فقط
        assert c.post("/api/admin/materials", data={"title": "x", "kind": "link", "url": "https://a.b"}, headers=S).status_code == 403
        c.post("/api/admin/permissions", json={"target_type": "user", "target_id": ali["id"], "perms": ["materials.upload"]}, headers=A)
        r = c.post("/api/admin/materials", data={"title": "ملف", "kind": "file"}, files={"file": ("a.txt", b"hello")}, headers=S).json()
        assert r["pending"] is True
        mid = c.get("/api/materials", headers=A).json()[0]["id"]
        c.post(f"/api/admin/materials/{mid}/approve", headers=A)
        assert c.get(f"/api/materials/{mid}/download", headers=S).content == b"hello"
        # كويز كامل
        qid = c.post(f"/api/admin/sessions/{sid}/quizzes", json={"title": "ك1", "duration_min": 5, "questions": Q}, headers=A).json()["id"]
        c.post(f"/api/admin/quizzes/{qid}/start", headers=A)
        q = c.post(f"/api/student/quiz/{qid}/start", json={"tab_id": "t1"}, headers=S).json()
        ans = {str(x["id"]): next(o["k"] for o in x["options"] if o["k"] == 0) for x in q["questions"]}
        for _ in range(3):
            ev = c.post(f"/api/student/quiz/{qid}/event", json={"tab_id": "t1", "type": "leave"}, headers=S).json()
        assert ev["auto_submit"] is True
        res = c.post(f"/api/student/quiz/{qid}/submit", json={"tab_id": "t1", "answers": ans, "reason": "leaves"}, headers=S).json()
        assert res["score"] == 6
        # التقارير بكل الصيغ
        cat = c.get("/api/admin/reports/catalog", headers=A).json()
        for rep in cat["reports"]:
            assert c.get(f"/api/admin/reports/{rep['key']}", headers=A).status_code == 200, rep["key"]
        for fmt in ("pdf", "xlsx", "csv", "docx", "html", "json"):
            r = c.get(f"/api/admin/reports/attendance_matrix/export?fmt={fmt}", headers=A)
            assert r.status_code == 200 and len(r.content) > 100, fmt
        assert c.get("/api/admin/export/all?fmt=xlsx", headers=A).status_code == 200
        assert c.get("/api/admin/backup.json", headers=A).status_code == 200
        # الطالب لا يصدّر
        assert c.get("/api/admin/reports/overview/export?fmt=pdf", headers=S).status_code == 403
        # سجل الأمان يحوي الأحداث
        au = c.get("/api/admin/reports/audit", headers=A).json()
        assert any("مغادرة" in r[2] for r in au["rows"])
        # الحمولة المتزامنة تُبنى
        from app.database import SessionLocal
        with SessionLocal() as db:
            p = syncer.build_payload(db)
            assert p["sessions"][0]["attendance"]
        # قفل الحساب بعد محاولات فاشلة
        for _ in range(5):
            c.post("/api/login", json={"username": "sara", "password": "bad", "device_id": "d3"})
        assert c.post("/api/login", json={"username": "sara", "password": "bad", "device_id": "d3"}).status_code == 429
