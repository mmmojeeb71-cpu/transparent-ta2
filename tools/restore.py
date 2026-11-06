"""استعادة نسخة احتياطية إلى قاعدة بيانات (فارغة) وملفاتها المرفوعة.
  python tools/restore.py data/backups/tta-cloud-daily-XXXX.ttabak --target sqlite:///restored.db --uploads ./uploads_restored
  python tools/restore.py FILE --target postgresql://user:pass@host/db?sslmode=require
عبارة السر: متغير BACKUP_PASSPHRASE أو --passphrase. لا يعمل إن كانت القاعدة الهدف غير فارغة إلا مع --force."""
import argparse, json, shutil, sys, tarfile, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sqlalchemy import create_engine, inspect
from app import backup as BK, config as C


def main():
    a = argparse.ArgumentParser()
    a.add_argument("file"); a.add_argument("--target", required=True); a.add_argument("--passphrase", default="")
    a.add_argument("--uploads", default=""); a.add_argument("--force", action="store_true")
    o = a.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="ttarestore_"))
    try:
        BK.decrypt_file(Path(o.file), tmp / "d.tar.gz", o.passphrase or None)
        with tarfile.open(tmp / "d.tar.gz", "r:gz") as tf:
            tf.extractall(tmp / "x", filter="data")
        man = json.loads((tmp / "x" / "manifest.json").read_text(encoding="utf-8"))
        eng = create_engine(o.target.replace("postgres://", "postgresql://", 1))
        existing = [t for t in inspect(eng).get_table_names() if t in man["tables"]]
        if existing and not o.force:
            sys.exit("القاعدة الهدف ليست فارغة (" + ", ".join(existing[:4]) + "...). استخدم قاعدة جديدة أو --force بعد نسخ احتياطي.")
        got = BK.load_tables(tmp / "x", eng)
        bad = {t: (n, got.get(t, 0)) for t, n in man["tables"].items() if got.get(t, 0) != n}
        print("تمت الاستعادة:", sum(got.values()), "صف من", len(got), "جدول", "| تعارض:" if bad else "| الأعداد مطابقة", bad or "")
        if o.uploads and (tmp / "x" / "uploads").exists():
            shutil.copytree(tmp / "x" / "uploads", o.uploads, dirs_exist_ok=True)
            print("استُعيدت الملفات المرفوعة إلى", o.uploads)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
