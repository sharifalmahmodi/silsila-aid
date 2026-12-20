"""Fetch real Arabic person names from Arabic Wikipedia category pages.

Titles only (CC BY-SA 4.0); no raw corpus is bundled in this repo.
Usage: python scripts/fetch_data.py --out names.json --limit 12000
"""
import argparse
import collections
import json
import re
import time
import urllib.parse
import urllib.request

SEEDS = ["يمنيون", "سعوديون", "مصريون", "سوريون", "عراقيون", "أردنيون",
         "فلسطينيون", "لبنانيون", "مغاربة", "جزائريون", "تونسيون",
         "سودانيون", "كويتيون", "عمانيون", "قطريون", "إماراتيون",
         "بحرينيون", "ليبيون"]


def get(params):
    url = "https://ar.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url, headers={"User-Agent": "SilsilaAidBenchmark/0.1 (open source)"})
    return json.load(urllib.request.urlopen(req, timeout=30))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="names.json")
    ap.add_argument("--limit", type=int, default=12000)
    args = ap.parse_args()
    names, seen = {}, set()
    queue = collections.deque("تصنيف:" + s for s in SEEDS)
    while queue and len(names) < args.limit:
        cat = queue.popleft()
        if cat in seen:
            continue
        seen.add(cat)
        cont = None
        for _ in range(4):
            p = {"action": "query", "list": "categorymembers",
                 "cmtitle": cat, "cmlimit": "500", "format": "json"}
            if cont:
                p["cmcontinue"] = cont
            d = get(p)
            for m in d["query"]["categorymembers"]:
                if m["ns"] == 0:
                    t = m["title"]
                    if (2 <= len(t.split()) <= 5
                            and re.fullmatch(r"[\u0600-\u06FF\s\-]+", t)):
                        names[t] = cat.replace("تصنيف:", "")
                elif m["ns"] == 14 and len(seen) + len(queue) < 900:
                    if not any(x in m["title"] for x in
                               ["حسب", "قوائم", "وفيات", "مواليد", "تصنيفات"]):
                        queue.append(m["title"])
            cont = d.get("continue", {}).get("cmcontinue")
            if not cont:
                break
        time.sleep(0.05)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(names, fh, ensure_ascii=False)
    print(f"{len(names)} real Arabic person names -> {args.out}")


if __name__ == "__main__":
    main()
