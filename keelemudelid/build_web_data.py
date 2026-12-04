# -*- coding: utf-8 -*-
"""
Loob veebirakenduse jaoks kompaktse, 100% täpse andmefaili `data.js`
failist `dokmeta.txt` (koondab 12 724 rida 893 unikaalseks metaandmete kombinatsiooniks).
"""

import collections
import csv
import json
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(SCRIPT_DIR, "dokmeta.txt")
OUT_JS = os.path.join(SCRIPT_DIR, "veeb", "data.js")


def main() -> None:
    with open(DATA_PATH, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        cols = [c for c in reader.fieldnames if c != "kood"]
        rows = list(reader)

    counts = collections.Counter(tuple(r[c] if r[c] != "" else "" for c in cols) for r in rows)

    # Sõnastikukodeering korduvate stringide jaoks -> ülikompaktne data.js
    vocab_lists = {}
    vocab_maps = {}
    for c in cols:
        vals = sorted(set(k[idx] for k in counts for idx, col in enumerate(cols) if col == c))
        vocab_lists[c] = vals
        vocab_maps[c] = {v: i for i, v in enumerate(vals)}

    records = []
    for tup, cnt in counts.most_common():
        rec = [vocab_maps[cols[i]][tup[i]] for i in range(len(cols))]
        rec.append(cnt)
        records.append(rec)

    payload = {
        "totalRows": len(rows),
        "cols": cols,
        "vocab": vocab_lists,
        "records": records,
    }

    os.makedirs(os.path.dirname(OUT_JS), exist_ok=True)
    with open(OUT_JS, "w", encoding="utf-8") as f:
        f.write("// Automaatselt genereeritud failist dokmeta.txt\n")
        f.write("window.KORPUS_DATA = ")
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")

    print(f"Kirjutatud {OUT_JS}: {len(records)} kirjet, maht {os.path.getsize(OUT_JS)} baiti")


if __name__ == "__main__":
    main()
