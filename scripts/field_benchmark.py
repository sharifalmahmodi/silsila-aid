"""Field-canonicalisation benchmark (0.3.0).

Same-person pairs: real Arabic names (names.json from scripts/fetch_data.py
workdir, passed as argv[1]) with equivalent-but-differently-encoded fields
(sex M/male/ذكر, district case/article variants, birth_year int vs string).
Before 0.3.0 these scored as mismatches or crashed; see
docs/field-canonicalisation.json for the pre-fix measurement.
"""
import json, sys
sys.path.insert(0, "src")
from silsila.linkage import Record, score_pair

SEX = [("M", "male"), ("F", "female"), ("M", "ذكر"), ("F", "أنثى"),
       ("male", "ذكر"), ("m", "M")]
DIST = [("Sanaa", " sanaa "), ("صنعاء", "الصنعاء"), ("Aden", "ADEN"),
        ("تعز", "التعز")]

def main(path):
    names = [n for n in json.load(open(path)) if len(n.split()) >= 3][:2000]
    bands, crashes = {}, 0
    for i, n in enumerate(names):
        s1, s2 = SEX[i % len(SEX)]; d1, d2 = DIST[i % len(DIST)]
        try:
            r = score_pair(Record(n, 1990, s1, d1),
                           Record(n, "1990" if i % 3 == 0 else 1990, s2, d2))
            bands[r.band] = bands.get(r.band, 0) + 1
        except Exception:
            crashes += 1
    print(json.dumps({"pairs": len(names), "bands": bands,
                      "crashes": crashes}, ensure_ascii=False))

if __name__ == "__main__":
    main(sys.argv[1])
