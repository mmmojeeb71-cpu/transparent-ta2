"""ترحيلات المخطط بإصدارات: كل خطوة تُنفَّذ مرة واحدة وتُسجَّل في schema_migrations.
تضيف الفهارس المركّبة التي تُسرّع الاستعلامات الأكثر تكراراً عند الأحمال الكبيرة. لا حذف ولا تعديل لبيانات.
لإضافة خطوة: أضف عنصراً جديداً في STEPS بإصدار أكبر (لا تغيّر خطوة سبق نشرها)."""
from __future__ import annotations

from sqlalchemy import inspect, text

from .database import SchemaMigration, engine

# (الإصدار، الاسم، [(جدول، اسم الفهرس، الأعمدة)])
STEPS: list[tuple[int, str, list[tuple[str, str, str]]]] = [
    (1, "فهارس الأداء الأساسية", [
        ("attempts", "ix_attempts_quiz_user", "quiz_id, user_id"),
        ("attempts", "ix_attempts_owner_quiz", "owner_id, quiz_id"),
        ("attendance", "ix_attendance_owner_session", "owner_id, session_id"),
        ("events", "ix_events_owner_at", "owner_id, at"),
        ("events", "ix_events_owner_sev_read", "owner_id, severity, is_read"),
        ("users", "ix_users_owner_role", "owner_id, role"),
        ("users", "ix_users_owner_batch", "owner_id, batch_id"),
        ("outbox", "ix_outbox_pending", "sent_at, tries"),
    ]),
    (2, "فهارس الإشعارات والدعم", [
        ("notifications", "ix_notif_user_read", "user_id, read_at"),
        ("notifications", "ix_notif_user_created", "user_id, created_at"),
        ("support_replies", "ix_reply_ticket_created", "ticket_id, created_at"),
        ("support_tickets", "ix_ticket_user_status", "user_id, status"),
    ]),
    (3, "فهارس المؤسسات", [
        ("users", "ix_users_inst_role", "institution_id, inst_role"),
        ("inst_applications", "ix_instapp_status_created", "status, created_at"),
        ("app_documents", "ix_appdoc_scope_app", "scope, app_id"),
        ("invitations", "ix_inv_user_accepted", "user_id, accepted_at"),
    ]),
    (4, "فهارس الهيكل والصلاحيات المؤسسية", [
        ("org_units", "ix_unit_inst_parent", "institution_id, parent_id"),
        ("org_units", "ix_unit_inst_path", "institution_id, path"),
        ("user_units", "ix_uu_inst_user", "institution_id, user_id"),
        ("org_grants", "ix_og_user_perm", "user_id, perm"),
    ]),
    (5, "فهارس القبول والفصول والحفظ", [
        ("student_applications", "ix_sapp_inst_status", "institution_id, status, created_at"),
        ("student_applications", "ix_sapp_inst_unit", "institution_id, unit_id"),
        ("academic_terms", "ix_term_inst", "institution_id, is_current"),
        ("quran_logs", "ix_quran_student_date", "student_id, on_date"),
        ("quran_logs", "ix_quran_inst_unit", "institution_id, unit_id"),
    ]),
    (6, "فهارس الاشتراكات والفوترة", [
        ("subscriptions", "ix_sub_owner", "owner_type, owner_id, status"),
        ("subscriptions", "ix_sub_ends", "status, ends_at"),
        ("invoices", "ix_inv_owner_status", "owner_type, owner_id, status"),
        ("invoices", "ix_inv_status_due", "status, due_at"),
        ("payments", "ix_pay_invoice_status", "invoice_id, status"),
    ]),
    (7, "فهارس النسخ الاحتياطي للمستأجرين", [
        ("tenant_backups", "ix_tbk_owner_created", "owner_id, created_at"),
        ("tenant_backups", "ix_tbk_owner_kind", "owner_id, kind, status"),
    ]),
    (8, "فهارس الدردشة", [
        ("chat_messages", "ix_chat_room_id", "room_id, id"),
    ]),
    (9, "فهارس التدريس داخل المؤسسة + البريد", [
        ("inst_attendance", "ix_instatt_unit_day", "unit_id, day"),
        ("grades", "ix_grades_assess", "assessment_id, student_id"),
        ("assessments", "ix_assess_unit", "unit_id, created_at"),
        ("unit_posts", "ix_post_unit_created", "unit_id, created_at"),
        ("outbox", "ix_outbox_to_created", "to_addr, created_at"),
        ("user_units", "ix_uu_unit", "unit_id, user_id"),
    ]),
    (10, "فهرس حصص المؤسسات عبر الإنترنت", [
        ("lab_sessions", "ix_labsess_unit", "unit_id, id"),
    ]),
    (11, "فهارس وحدة المدرسة والإشراف الوطني", [
        ("result_entries", "ix_res_unit_year", "unit_id, year, term"),
        ("result_entries", "ix_res_subj_year", "subject_id, year, term"),
        ("timetable_slots", "ix_tt_teacher_slot", "teacher_id, day, period"),
        ("school_subjects", "ix_subj_unit", "unit_id, status"),
        ("behavior_records", "ix_beh_student", "student_id, id"),
        ("staff_attendance", "ix_satt_inst_day", "institution_id, day"),
        ("inst_attendance", "ix_iatt_inst_day", "institution_id, day"),
        ("institutions", "ix_inst_geo", "governorate, district"),
    ]),
    (12, "فهرس استعادة كلمة السر", [
        ("users", "ix_users_reset_hash", "reset_hash"),
    ]),
]


def run() -> list[int]:
    """ينفّذ الخطوات غير المنفَّذة. يرجع أرقام ما نُفِّذ الآن. أي فشل في فهرس لا يوقف التشغيل."""
    done_now: list[int] = []
    SchemaMigration.__table__.create(engine, checkfirst=True)
    insp = inspect(engine)
    with engine.connect() as con:
        applied = {r[0] for r in con.execute(text("SELECT version FROM schema_migrations"))}
    for ver, name, idx in STEPS:
        if ver in applied:
            continue
        for table, iname, cols in idx:
            if not insp.has_table(table):
                continue
            try:
                with engine.begin() as con:
                    con.execute(text(f"CREATE INDEX IF NOT EXISTS {iname} ON {table} ({cols})"))
            except Exception as e:                                      # noqa: BLE001
                print(f"[ترحيل {ver}] تعذّر {iname}: {str(e)[:120]}")
        with engine.begin() as con:
            con.execute(text("INSERT INTO schema_migrations (version, name, applied_at) VALUES (:v, :n, CURRENT_TIMESTAMP)"),
                        {"v": ver, "n": name})
        done_now.append(ver)
    return done_now


def current_version() -> int:
    try:
        with engine.connect() as con:
            return int(con.execute(text("SELECT COALESCE(MAX(version),0) FROM schema_migrations")).scalar() or 0)
    except Exception:                                                   # noqa: BLE001
        return 0
