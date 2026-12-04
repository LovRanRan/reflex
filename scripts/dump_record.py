"""Print the non-screenshot actions of a record.jsonl (read-only): python scripts\\dump_record.py <record.jsonl>"""
import json
import sys

for line in open(sys.argv[1], encoding="utf-8"):
    r = json.loads(line)
    if r["name"] in ("screenshot", "wait", "zoom"):
        continue
    b, a = r.get("before") or {}, r.get("after") or {}
    w = b.get("window") or a.get("window") or {}
    into = [(e.get("role"), e.get("label"), (e.get("value") or "")[:80]) for e in a.get("typed_into") or []]
    print(r["seq"], r["name"], json.dumps(r["args"], ensure_ascii=False)[:70], "|", w.get("app"),
          (w.get("title") or "")[:25], "|", (b.get("element") or {}).get("label"), "| typed_into:", into)
