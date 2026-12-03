#!/usr/bin/env python3
"""Study 002 level sweep — axis-count mode (FIRE 1, Test 002-axis).

Sweeps the AXIS DEFINITION: axis_v = count of letters whose standard
value is exactly v. Distance_from_1 and the banked shuffle/surrogate
per-verse means do not depend on the axis definition, so the banked
summaries (seed 42, 200 draws) stay valid — only the bucket grouping
changes. Axis counts are recomputed from the scripture TSV streams.
Read-only on Table B + banked summaries. No new shuffles.

Per corpus x axis value, the Test 001b corpus criteria apply
unchanged (filed text governs):
- buckets_pass = buckets (of 9) with delta_shuffle > 0
- per-book consistency, Ruling 1: only buckets where a book has
  >= 10 verses in the bucket count; a book is consistent if
  delta_shuffle > 0 in the majority of its qualifying buckets;
  books with no qualifying bucket are not counted
- corpus verdict at that axis: PASS if buckets_pass >= 7 AND
  books_consistent >= 2/3, else FAIL
Outputs (numbers only): RESULTS.md, level-by-axis.csv,
level-by-bucket.csv, level-by-book.csv.
"""
import argparse, csv
from pathlib import Path
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--test-id", required=True)
ap.add_argument("--corpora", required=True)
ap.add_argument("--axis-counts", required=True)
ap.add_argument("--buckets", type=int, default=9)
ap.add_argument("--use-banked-shuffles", action="store_true")
ap.add_argument("--out", required=True)
A = ap.parse_args()
CORPORA = A.corpora.split(",")
AXES = [int(x) for x in A.axis_counts.split(",")]
CAP = A.buckets - 1
ROOT = Path("tests/study-002")
OUT = Path(A.out)
OUT.mkdir(parents=True, exist_ok=True)

B = pd.read_csv(ROOT / "tables/table-B-verse.csv")
B = B[B["distance_from_1"].notna()].copy()
SH = pd.read_csv(ROOT / "baselines/shuffle-200/summary.csv")[
    ["corpus", "book", "ref", "dist_mean"]].rename(columns={"dist_mean": "shuffle_dist"})
SU = pd.read_csv(ROOT / "baselines/surrogate-200/summary.csv")[
    ["corpus", "book", "ref", "dist_mean"]].rename(columns={"dist_mean": "surrogate_dist"})
m = B.merge(SH, on=["corpus", "book", "ref"], how="left").merge(
    SU, on=["corpus", "book", "ref"], how="left")
assert m["shuffle_dist"].notna().all() and m["surrogate_dist"].notna().all()

def load_streams(corpus):
    streams = {}
    for tsv in sorted(Path("scripture", corpus).glob("*.tsv")):
        with open(tsv, encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                streams[(tsv.stem, r["ref"])] = [int(t) for t in r["std_stream"].split()]
    return streams

axis_rows, bucket_rows, book_rows = [], [], []
for corpus in CORPORA:
    streams = load_streams(corpus)
    sub = m[m["corpus"] == corpus].copy()
    sub["stream"] = [streams[(b, r)] for b, r in zip(sub["book"], sub["ref"])]
    for v in AXES:
        sub["axis_v"] = [s.count(v) for s in sub["stream"]]
        sub["bucket"] = sub["axis_v"].clip(upper=CAP).astype(int)
        for bkt, g in sub.groupby("bucket"):
            bucket_rows.append({"corpus": corpus, "axis_value": v,
                                "bucket": f"{CAP}+" if bkt == CAP else str(bkt),
                                "n_verses": len(g), "n_books": g["book"].nunique(),
                                "real_mean": g["distance_from_1"].mean(),
                                "shuffle_mean": g["shuffle_dist"].mean(),
                                "surrogate_mean": g["surrogate_dist"].mean(),
                                "delta_shuffle": g["shuffle_dist"].mean() - g["distance_from_1"].mean(),
                                "delta_surrogate": g["surrogate_dist"].mean() - g["distance_from_1"].mean()})
        bb_all = []
        for (book, bkt), g in sub.groupby(["book", "bucket"]):
            row = {"corpus": corpus, "axis_value": v, "book": book,
                   "bucket": f"{CAP}+" if bkt == CAP else str(bkt),
                   "n_verses": len(g), "real_mean": g["distance_from_1"].mean(),
                   "shuffle_mean": g["shuffle_dist"].mean(),
                   "delta_shuffle": g["shuffle_dist"].mean() - g["distance_from_1"].mean()}
            book_rows.append(row); bb_all.append(row)
        bl = pd.DataFrame([r for r in bucket_rows if r["corpus"] == corpus and r["axis_value"] == v])
        buckets_pass = int((bl["delta_shuffle"] > 0).sum())
        bb = pd.DataFrame(bb_all)
        counted = consistent = 0
        for book, bg in bb.groupby("book"):
            qual = bg[bg["n_verses"] >= 10]
            if len(qual) == 0: continue
            counted += 1
            if (qual["delta_shuffle"] > 0).sum() > len(qual) / 2: consistent += 1
        frac = consistent / counted if counted else 0.0
        verdict = "PASS" if buckets_pass >= 7 and frac >= 2 / 3 else "FAIL"
        axis_rows.append({"corpus": corpus, "axis_value": v, "buckets_pass": buckets_pass,
                          "total_buckets": len(bl), "books_consistent": f"{frac:.6f}",
                          "verdict": verdict})
        print(corpus, "axis", v, "buckets", buckets_pass, "books", f"{frac:.6f}", verdict)

pd.DataFrame(bucket_rows).to_csv(OUT / "level-by-bucket.csv", index=False)
pd.DataFrame(book_rows).to_csv(OUT / "level-by-book.csv", index=False)
AX = pd.DataFrame(axis_rows)
AX.to_csv(OUT / "level-by-axis.csv", index=False)
lines = [f"# Test {A.test_id} — Axis Sweep: RESULTS (numbers only)", "",
         "Reference (filed Test 001b, axis = 1): tanakh 9/9 books 0.944444 PASS; nt 8/9 books 0.480000 FAIL; quran-simple 9/9 books 0.701299 PASS; quran-uthmani 9/9 books 0.628571 FAIL.", "",
         "| corpus | axis | buckets_pass | books_consistent | verdict |",
         "|---|---|---|---|---|"]
for _, r in AX.iterrows():
    lines.append(f"| {r['corpus']} | {r['axis_value']} | {r['buckets_pass']}/{r['total_buckets']} | {r['books_consistent']} | {r['verdict']} |")
lines.append("")
with open(OUT / "RESULTS.md", "w") as f: f.write("\n".join(lines))
print("filed:", OUT)
