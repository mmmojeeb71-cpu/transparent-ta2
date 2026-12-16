#!/usr/bin/env python3
"""يولّد مفتاحي VAPID لإشعارات الجوال (يتطلب حزمة cryptography الموجودة في requirements). شغّله مرة واحدة وانسخ القيمتين إلى Render."""
import base64
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()
k = ec.generate_private_key(ec.SECP256R1())
pub = k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
prv = k.private_numbers().private_value.to_bytes(32, "big")
print("VAPID_PUBLIC_KEY=" + b(pub))
print("VAPID_PRIVATE_KEY=" + b(prv))
print("VAPID_SUBJECT=mailto:بريدك@example.com   # استبدله ببريد حقيقي لك")
print("\nاحفظ المفتاح الخاص سراً؛ لا تضعه في GitHub ولا في الواجهة.")
