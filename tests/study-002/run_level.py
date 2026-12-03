#!/usr/bin/env python3
"""Study 002 level test with grouping — genre mode (FIRE 001d).

The Test 001b level test (axis fixed at the filed definition,
count of 1-letters; 9 buckets) restricted to groups of books.
NT genres, the standard division of the 27 books:
  gospels    01-Mt 02-Mk 03-Lk 04-Jn
  acts       05-Ac
  letters    06-Ro 07-1Co 08-2Co 09-Ga 10-Eph 11-Php 12-Col
             13-1Th 14-2Th 15-1Ti 16-2Ti 17-Tit 18-Phm 19-Heb
             20-Jas 21-1Pe 22-2Pe 23-1Jn 24-2Jn 25-3Jn 26-Jud
  revelation 27-Re
Per genre, the filed 001b corpus criteria apply unchanged:
buckets_pass >= 7 of populated buckets AND per-book consistency
(Ruling 1: only buckets where a book has >= 10 verses count;
consistent = delta_shuffle > 0 in the majority of qualifying
buckets; books with no qualifying bucket not counted) >= 2/3.
Read-only on Table B + banked summaries. No new shuffles.
Outputs (numbers only): RESULTS.md, level-by-genre.csv,
level-by-bucket.csv, level-by-book.csv.
"""
import argparse
from pathlib import Path
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--test-id", required=True)
ap.add_argument("--corpora", required=True)
ap.add_argument("--group-by", default=None)
ap.add_argument("--genres", default=None)
ap.add_argument("--axis-count", default="fixed")
ap.add_argument("--buckets", type=int, default=9)
ap.add_argument("--use-banked-shuffles", action="store_true")
ap.add_argument("--out", required=True)
A = ap.parse_args()
assert A.corpora == "nt" and A.group_by == "genre" and A.axis_count == "fixed"
GENRES = {
    "gospels": ["01-Mt", "02-Mk", "03-Lk", "04-Jn"],
    "acts": ["05-Ac"],
    "letters": ["06-Ro", "07-1Co", "08-2Co", "09-Ga", "10-Eph", "11-Php", "12-Col",
                "13-1Th", "14-2Th", "15-1Ti", "16-2Ti", "17-Tit", "18-Phm", "19-Heb",
                "20-Jas", "21-1Pe", "22-2Pe", "23-1Jn", "24-2Jn", "25-3Jn", "26-Jud"],
    "revelation": ["27-Re"],
}
ORDER = A.genres.split(",")
CAP = A.buckets - 1
ROOT = Path("tests/study-002")
OUT = Path(A.out)
OUT.mkdir(parents=True, exist_ok=True)

B = pd.read_csv(ROOT / "tables/table-B-verse.csv")
B = B[(B["corpus"] == "nt") & B["distance_from_1"].notna()].copy()
SH = pd.read_csv(ROOT / "baselines/shuffle-200/summary.csv")[
    ["corpus", "book", "ref", "dist_mean"]].rename(columns={"dist_mean": "shuffle_dist"})
SU = pd.read_csv(ROOT / "baselines/surrogate-200/summary.csv")[
    ["corpus", "book", "ref", "dist_mean"]].rename(columns={"dist_mean": "surrogate_dist"})
m = B.merge(SH, on=["corpus", "book", "ref"], how="left").merge(
    SU, on=["corpus", "book", "ref"], how="left")
assert m["shuffle_dist"].notna().all() and m["surrogate_dist"].notna().all()
m["bucket"] = m["axis_count"].clip(upper=CAP).astype(int)
book2genre = {b: g for g, bs in GENRES.items() for b in bs}
assert set(m["book"].unique()) == set(book2genre)
m["genre"] = m["book"].map(book2genre)

genre_rows, bucket_rows, book_rows = [], [], []
for genre in ORDER:
    sub = m[m["genre"] == genre]
    for bkt, g in sub.groupby("bucket"):
        bucket_rows.append({"genre": genre, "bucket": f"{CAP}+" if bkt == CAP else str(bkt),
                            "n_verses": len(g), "real_mean": g["distance_from_1"].mean(),
                            "shuffle_mean": g["shuffle_dist"].mean(),
                            "surrogate_mean": g["surrogate_dist"].mean(),
                            "delta_shuffle": g["shuffle_dist"].mean() - g["distance_from_1"].mean(),
                            "delta_surrogate": g["surrogate_dist"].mean() - g["distance_from_1"].mean()})
    bb = []
    for (book, bkt), g in sub.groupby(["book", "bucket"]):
        row = {"genre": genre, "book": book, "bucket": f"{CAP}+" if bkt == CAP else str(bkt),
               "n_verses": len(g), "real_mean": g["distance_from_1"].mean(),
               "shuffle_mean": g["shuffle_dist"].mean(),
               "delta_shuffle": g["shuffle_dist"].mean() - g["distance_from_1"].mean()}
        book_rows.append(row); bb.append(row)
    bl = pd.DataFrame([r for r in bucket_rows if r["genre"] == genre])
    buckets_pass = int((bl["delta_shuffle"] > 0).sum())
    bb = pd.DataFrame(bb)
    counted = consistent = 0
    for book, bg in bb.groupby("book"):
        qual = bg[bg["n_verses"] >= 10]
        if len(qual) == 0: continue
        counted += 1
        if (qual["delta_shuffle"] > 0).sum() > len(qual) / 2: consistent += 1
    frac = consistent / counted if counted else 0.0
    verdict = "PASS" if buckets_pass >= 7 and frac >= 2 / 3 else "FAIL"
    genre_rows.append({"genre": genre, "n_books": sub["book"].nunique(), "n_verses": len(sub),
                       "buckets_pass": buckets_pass, "total_buckets": len(bl),
                       "books_consistent": f"{frac:.6f}", "books_counted": counted,
                       "verdict": verdict})
    print(genre, "buckets", buckets_pass, "/", len(bl), "books", f"{frac:.6f}", f"({consistent}/{counted})", verdict)

pd.DataFrame(bucket_rows).to_csv(OUT / "level-by-bucket.csv", index=False)
pd.DataFrame(book_rows).to_csv(OUT / "level-by-book.csv", index=False)
G = pd.DataFrame(genre_rows)
G.to_csv(OUT / "level-by-genre.csv", index=False)
lines = [f"# Test {A.test_id} — NT by Genre: RESULTS (numbers only)", "",
         "Reference (filed Test 001b, whole NT, axis = 1): buckets 8/9, books_consistent 0.480000, FAIL.", "",
         "| genre | books | verses | buckets_pass | books_consistent | verdict |",
         "|---|---|---|---|---|---|"]
for _, r in G.iterrows():
    lines.append(f"| {r['genre']} | {r['n_books']} | {r['n_verses']} | {r['buckets_pass']}/{r['total_buckets']} | {r['books_consistent']} | {r['verdict']} |")
lines.append("")
with open(OUT / "RESULTS.md", "w") as f: f.write("\n".join(lines))
print("filed:", OUT)
