"""اختبارات قواعد التواصل الاجتماعي (نقية؛ لا تحتاج fastapi/sqlalchemy)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import importlib.util
spec = importlib.util.spec_from_file_location("social_rules", os.path.join(os.path.dirname(__file__), "..", "app", "social_rules.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
F = []
def ok(n, c):
    F.append(bool(c)); print(("PASS " if c else "FAIL ") + n)

ok("pair_key مرتّب ومتماثل", R.pair_key(9, 3) == R.pair_key(3, 9) == "3-9")
ok("clamp يرجع الافتراضي للقيم السيئة ويقيّد الحدود", R.clamp("x", 1, 10, 5) == 5 and R.clamp(99, 1, 10, 5) == 10 and R.clamp(-3, 1, 10, 5) == 1 and R.clamp(" 7 ", 1, 10, 5) == 7)
ok("choice يرفض غير المسموح", R.choice("evil", ("a", "b"), "a") == "a" and R.choice("B", ("a", "b"), "a") == "b")
ok("clean_msg يزيل محارف التحكم وانعكاس الاتجاه ويقصّ", R.clean_msg("a\u202eb\x00c\n\n\n\nd   e") == "abc\n\nd e" and len(R.clean_msg("x" * 5000, 100)) == 100)
ok("رسالة فارغة بعد التنظيف", R.clean_msg("  \u202e \x01 ") == "")
ok("اسم مجموعة: قصير مرفوض ومقبول عادي", R.valid_group_name("ab")[1] and R.valid_group_name("  فريق   الحاسوب ")[0] == "فريق الحاسوب")
ok("كشف الروابط", R.has_link("زوروا https://x.com") and R.has_link("www.a.b") and R.has_link("موقع example.com") and not R.has_link("السلام عليكم ورحمة الله"))

# قرار طلب الصداقة
d = R.request_decision
ok("طلب جديد", d(None, True, 0) == "create")
ok("صديق بالفعل", d("accepted", True, 0).startswith("err:"))
ok("طلبي المعلّق: لا تكرار", d("pending", True, 0).startswith("err:"))
ok("طلب متبادل يُدمج بقبول", d("pending", False, 0) == "accept")
ok("رُفض طلبي: انتظار 24 ساعة", d("declined", True, 3600).startswith("err:") and d("declined", True, 90000) == "reopen")
ok("أنا رفضتُ طلبه ثم أرسلت له: مسموح", d("declined", False, 10) == "reopen")
ok("ملغى: يُعاد فتحه", d("canceled", True, 5) == "reopen")
a = R.friend_action_ok
ok("القبول للمستلم فقط", a("pending", True, False, "accept") and not a("pending", False, True, "accept"))
ok("الإلغاء للمرسل فقط", a("pending", False, True, "cancel") and not a("pending", True, False, "cancel"))
ok("لا إجراء على غير المعلّق", not a("accepted", True, False, "accept") and not a("declined", False, True, "cancel"))

# أوقات المعيد
ok("أوقات: داخل/خارج", R.in_hours("09:00-17:00", 9 * 60) and R.in_hours("09:00-17:00", 16 * 60 + 59) and not R.in_hours("09:00-17:00", 17 * 60) and not R.in_hours("09:00-17:00", 8 * 60 + 59))
ok("أوقات متعددة", R.in_hours("09:00-12:00,16:00-20:00", 17 * 60) and not R.in_hours("09:00-12:00,16:00-20:00", 13 * 60))
ok("عبور منتصف الليل", R.in_hours("22:00-02:00", 23 * 60) and R.in_hours("22:00-02:00", 60) and not R.in_hours("22:00-02:00", 12 * 60))
ok("أوقات فارغة/تالفة = مغلق", not R.in_hours("", 600) and not R.in_hours("abc", 600) and not R.in_hours("25:00-26:00", 600) and not R.in_hours("10:00-10:00", 600))
ok("teacher_gate: مفتوح/مغلق/أوقات", R.teacher_gate("open", "", 0)[0] and not R.teacher_gate("closed", "", 0)[0] and R.teacher_gate("hours", "09:00-17:00", 600)[0] and "09:00-17:00" in R.teacher_gate("hours", "09:00-17:00", 100)[1])
ok("حالات محادثة المعيد", R.next_teacher_status("closed", False) == "new" and R.next_teacher_status("new", True) == "answered" and set(R.TEACHER_STATUSES) == {"new", "replying", "answered", "closed"})

# المجموعات
ok("إنشاء مجموعة: none/teachers تمنع الطالب", not R.can_create_group("none", False, 0, 3)[0] and not R.can_create_group("teachers", False, 0, 3)[0])
ok("إنشاء مجموعة: students ضمن الحد فقط", R.can_create_group("students", False, 2, 3)[0] and not R.can_create_group("students", False, 3, 3)[0])
ok("المعيد دائماً يستطيع", R.can_create_group("none", True, 99, 1)[0])
ok("الكتابة: mods للمشرفين والمعيد", not R.can_send_group("mods", "member", False) and R.can_send_group("mods", "mod", False) and R.can_send_group("mods", "member", True) and R.can_send_group("all", "member", False))
ok("تغيير الأدوار: المالك فقط ولا يمس المالك", R.role_change_ok("owner", "member", "mod") and not R.role_change_ok("mod", "member", "mod") and not R.role_change_ok("owner", "owner", "member") and not R.role_change_ok("owner", "member", "owner"))
ok("الإزالة: المشرف للأعضاء فقط، لا أحد للمالك", R.remove_ok("mod", "member") and not R.remove_ok("mod", "mod") and R.remove_ok("owner", "mod") and not R.remove_ok("owner", "owner") and not R.remove_ok("member", "member"))
ok("حذف الرسالة: المرسل دائماً؛ المحادثة الخاصة لا يحذفها غيره", R.delete_msg_ok(True, "member", "dm", False) and not R.delete_msg_ok(False, "owner", "dm", True) and not R.delete_msg_ok(False, "member", "group", False))
ok("حذف الرسالة: مشرف المجموعة والمعيد في المجتمع/محادثته", R.delete_msg_ok(False, "mod", "group", False) and R.delete_msg_ok(False, "", "community", True) and R.delete_msg_ok(False, "", "teacher", True) and not R.delete_msg_ok(False, "", "community", False))
ok("preview يقصّ", R.preview("x" * 200, 20).endswith("…") and len(R.preview("x" * 200, 20)) == 20)

# الجنس والفصل والمرفقات
ok("side_ok: بلا فصل الجميع", R.side_ok(False, "", "") and R.side_ok(False, "m", "f"))
ok("side_ok: فصل = نفس الجنس فقط", R.side_ok(True, "f", "f") and R.side_ok(True, "m", "m") and not R.side_ok(True, "f", "m") and not R.side_ok(True, "m", "f"))
ok("side_ok: غير المحدد معزول (حتى مع مثله)", not R.side_ok(True, "", "") and not R.side_ok(True, "f", "") and not R.side_ok(True, "", "m"))
ok("group_gender_ok: بنات/شباب دائماً بجنسها، المختلطة للجميع", R.group_gender_ok("f", "f") and not R.group_gender_ok("f", "m") and not R.group_gender_ok("f", "") and not R.group_gender_ok("m", "f") and R.group_gender_ok("x", "") and R.group_gender_ok("x", "f"))
ok("group_type_for_student: فصل", R.group_type_for_student(True, "", "f") == ("f", "") and R.group_type_for_student(True, "m", "f")[0] is None and R.group_type_for_student(True, "x", "")[0] is None)
ok("group_type_for_student: بلا فصل", R.group_type_for_student(False, "", "")[0] == "x" and R.group_type_for_student(False, "f", "f")[0] == "f" and R.group_type_for_student(False, "f", "m")[0] is None and R.group_type_for_student(False, "f", "")[0] is None)
ok("community_gender", R.community_gender(False, "") == "x" and R.community_gender(True, "f") == "f" and R.community_gender(True, "") is None)
ok("mixed_hidden: المختلطة تُخفى في الفصل إلا من المعيد", R.mixed_hidden(True, False, "x") and not R.mixed_hidden(True, True, "x") and not R.mixed_hidden(False, False, "x") and not R.mixed_hidden(True, False, "f"))
ok("attach_kind: من المحتوى الفعلي لا الادّعاء", R.attach_kind("jpg", "image")[0] == "image" and R.attach_kind("webm", "audio")[0] == "audio" and R.attach_kind("pdf", "image")[0] is None and R.attach_kind("jpg", "audio")[0] is None and R.attach_kind("webm", "image")[0] is None and R.attach_kind("", "image")[0] is None)
ok("attach_kind: mime صحيح", R.attach_kind("png", "image")[1] == "image/png" and R.attach_kind("mp4", "audio")[1] == "audio/mp4")
ok("clamp_dur", R.clamp_dur(500, 120) == 120 and R.clamp_dur(-5, 120) == 0 and R.clamp_dur("x", 120) == 0 and R.clamp_dur(30, 120) == 30)
ok("norm_gender", R.norm_gender("M") in ("m", "") and R.norm_gender("z") == "")

n = sum(F); print(f"\n{n}/{len(F)} passed"); sys.exit(0 if n == len(F) else 1)
