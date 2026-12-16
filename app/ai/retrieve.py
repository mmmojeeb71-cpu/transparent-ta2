"""استرجاع BM25 فوق مقاطع قاعدة المعرفة مع ترشيح الدور (على الخادم) واستبعاد المسودات والمعطّلة."""
import math
from collections import Counter

from .text import tokens

K1, B = 1.4, 0.75


def chunk(body: str, limit: int = 700) -> list:
    parts, cur = [], ""
    for p in (body or "").split("\n\n"):
        p = p.strip()
        if not p:
            continue
        if cur and len(cur) + len(p) > limit:
            parts.append(cur)
            cur = p
        else:
            cur = (cur + "\n\n" + p) if cur else p
    if cur:
        parts.append(cur)
    return parts or [""]


class Index:
    """src: dict(id,title,body,keywords,roles,url,status,kind,version). تُبنى من جديد عند تغيّر المصادر (حجم صغير)."""

    def __init__(self, sources):
        self.docs = []
        for s in sources:
            if s.get("status") != "published":
                continue
            for i, c in enumerate(chunk(s.get("body", ""))):
                toks = tokens(s["title"]) * 3 + tokens(s.get("keywords", "")) * 2 + tokens(c)
                self.docs.append({"src": s, "n": i, "text": c, "tf": Counter(toks), "len": len(toks) or 1})
        N = len(self.docs) or 1
        df = Counter()
        for d in self.docs:
            df.update(d["tf"].keys())
        self.idf = {t: math.log(1 + (N - n + 0.5) / (n + 0.5)) for t, n in df.items()}
        self.avg = sum(d["len"] for d in self.docs) / N

    def search(self, query: str, roles: set, k: int = 4, min_score: float = 1.2):
        q = tokens(query)
        if not q:
            return []
        qc = Counter(q)
        hits = {}
        for d in self.docs:
            allowed = set((d["src"].get("roles") or "all").replace(" ", "").split(","))
            if "all" not in allowed and not (allowed & roles):
                continue
            sc = 0.0
            for t, w in qc.items():
                f = d["tf"].get(t)
                if f:
                    sc += self.idf.get(t, 0) * (f * (K1 + 1)) / (f + K1 * (1 - B + B * d["len"] / self.avg)) * (1 + 0.15 * (w - 1))
            if sc and set(qc) <= set(tokens(d["src"].get("title", ""))):
                sc += 1.5                                    # السؤال كله ضمن عنوان المقال = تطابق قوي (يثبّت النتيجة مع نمو الدليل)
            if sc >= min_score:
                sid = d["src"]["id"]
                if sid not in hits or sc > hits[sid][0]:
                    hits[sid] = (sc, d)
        ranked = sorted(hits.values(), key=lambda x: -x[0])[:k]
        return [{"score": round(sc, 2), "id": d["src"]["id"], "title": d["src"]["title"], "url": d["src"].get("url", ""),
                 "text": d["text"], "version": d["src"].get("version", 1), "kind": d["src"].get("kind", "guide")} for sc, d in ranked]
