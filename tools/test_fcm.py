"""اختبار منطق FCM الصرف (بلا شبكة/قاعدة): تحليل حساب الخدمة، توقيع JWT، بناء الرسالة، تصنيف الرموز الميتة، التعطيل الآمن."""
import base64, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
try:
    from cryptography.hazmat.primitives.asymmetric import rsa, padding
    from cryptography.hazmat.primitives import hashes, serialization
except Exception:
    print("SKIP: cryptography غير متوفرة"); sys.exit(0)
import importlib.util
spec = importlib.util.spec_from_file_location("fcm", os.path.join(os.path.dirname(__file__), "..", "app", "fcm.py"))
fcm = importlib.util.module_from_spec(spec); spec.loader.exec_module(fcm)
res = []
def ck(n, ok): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n)
os.environ.pop("FCM_SERVICE_ACCOUNT", None); os.environ.pop("FCM_SERVICE_ACCOUNT_FILE", None)
ck("بلا إعداد: معطّل", not fcm.enabled() and "FCM_SERVICE_ACCOUNT" in fcm.status_text())
ck("send_async بلا إعداد لا يفعل شيئاً", fcm.send_async([(1, "a", "b", "/x", "t")]) is False)
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
acc = {"type": "service_account", "project_id": "demo-proj", "client_email": "x@demo-proj.iam.gserviceaccount.com", "private_key": pem}
os.environ["FCM_SERVICE_ACCOUNT"] = json.dumps(acc)
ck("JSON مباشر يُقبل", fcm.enabled())
os.environ["FCM_SERVICE_ACCOUNT"] = base64.b64encode(json.dumps(acc).encode()).decode()
ck("base64 يُقبل", fcm.enabled())
os.environ["FCM_SERVICE_ACCOUNT"] = "{bad json"
ck("JSON تالف: معطّل بلا استثناء", not fcm.enabled())
os.environ["FCM_SERVICE_ACCOUNT"] = json.dumps({**acc, "type": "user"})
ck("نوع غير service_account مرفوض", not fcm.enabled())
j = fcm._jwt(acc); h, b, s = j.split(".")
pad = lambda x: x + "=" * (-len(x) % 4)
key.public_key().verify(base64.urlsafe_b64decode(pad(s)), f"{h}.{b}".encode(), padding.PKCS1v15(), hashes.SHA256())
claims = json.loads(base64.urlsafe_b64decode(pad(b)))
ck("توقيع JWT صحيح (RS256)", True)
ck("مطالبات JWT: المُصدر والنطاق والجمهور", claims["iss"] == acc["client_email"] and claims["scope"].endswith("firebase.messaging") and claims["aud"] == "https://oauth2.googleapis.com/token" and claims["exp"] > claims["iat"])
m = fcm.build("T" * 30, "عنوان" * 30, "نص" * 200, "/student#mat", "mat-1")["message"]
ck("الرسالة: أولوية عالية وقناة tta_main", m["android"]["priority"] == "HIGH" and m["android"]["notification"]["channel_id"] == "tta_main")
ck("الرسالة: قصّ العنوان والنص", len(m["notification"]["title"]) <= 80 and len(m["notification"]["body"]) <= 180)
ck("الرابط الداخلي يبقى", m["data"]["url"] == "/student#mat")
for bad in ("//evil.com", "https://evil.com", "javascript:1", ""):
    ck(f"رابط خارجي مرفوض ({bad!r})", fcm.build("T" * 30, "a", "b", bad, "")["message"]["data"]["url"] == "/student")
ck("رمز ميت: 404", fcm.dead(404, ""))
ck("رمز ميت: UNREGISTERED", fcm.dead(400, '{"status":"UNREGISTERED"}'))
ck("خطأ مؤقت 500 لا يحذف", not fcm.dead(500, "") and not fcm.dead(0, "URLError") and not fcm.dead(200, ""))
print(f"{sum(res)}/{len(res)}"); sys.exit(0 if all(res) else 1)
