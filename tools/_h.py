import json, sys
def S(h, p=None, steps=None, list=None, tip="", warn="", art="", id="", table=None):
    d = {"h": h}
    if id: d["id"] = id
    if art: d["art"] = art
    if p: d["p"] = p
    if steps: d["steps"] = [{"t": t, "d": x} for t, x in steps]
    if list: d["list"] = list
    if table: d["table"] = {"head": table[0], "rows": table[1:]}
    if tip: d["tip"] = tip
    if warn: d["warn"] = warn
    return d
def P(group, icon, art, title, desc, read, secs, related=()):
    return {"group": group, "icon": icon, "art": art, "title": title, "desc": desc, "read": read, "related": list(related), "sections": secs}
def save(name, obj):
    with open(f"/home/claude/work/transparent-ta/app/content/src/ar/{name}.json", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    print(name, len(json.dumps(obj, ensure_ascii=False)))
