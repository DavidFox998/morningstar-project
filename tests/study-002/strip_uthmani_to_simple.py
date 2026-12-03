#!/usr/bin/env python3
"""Study 002, Test 001c — strip uthmani -> stripped (FIRE 001c).

STRIP RULE v1 (declared in STUDY-002-RUN-RECORD.md before this
build): the corpus builder's exact Arabic pipeline, EXCEPT the
three superscript letters are promoted to full letters in sequence
position instead of being stripped as marks:
  U+0670 superscript alef -> alif (1)
  U+06E5 small waw        -> waw  (6)
  U+06E6 small yeh        -> ya   (10)
Target-independent: never reads the simple text. Logged per verse
in strip-rule.json; reversible — the uthmani corpus is untouched
and this transformation is a pure function of it under the rule.
Receipt gate: promoted totals must equal the raw census counted
independently from quran-uthmani.json (9838 / 1257 / 995).
Also builds, for the stripped corpus ONLY (signed clause, FIRE
001c): a verse table (axis/left/right/distance/lag1) and a fresh
200-shuffle summary, same generator and seed method as the banked
builder (per-verse rng = default_rng(42 + verse index), halves
split). No other corpus is touched.
"""
import csv, importlib.util, json, re, sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np

spec = importlib.util.spec_from_file_location(
    "bc", "/home/hatch/workspace/gematria-corpus-src/build_corpus.py")
bc = importlib.util.module_from_spec(spec); spec.loader.exec_module(bc)

PROMOTE = {"ٰ": "ا", "ۥ": "و", "ۦ": "ي"}
# Mark set = the builder's AR_MARKS matched set minus exactly the
# three promoted codepoints, built programmatically so nothing else
# changes. (A hand-split regex range silently kept U+0670 stripped:
# 0x670 lies inside the original U+0656-U+06E4 span. Caught by the
# letter-total receipt: +2,252 = only the two small letters.)
_matched = {cp for cp in range(0x110000) if bc.AR_MARKS.match(chr(cp))}
for ch in PROMOTE: _matched.discard(ord(ch))
_rng, _s = [], None
for cp in sorted(_matched):
    if _s is None or cp > _rng[-1][1] + 1: _rng.append([cp, cp])
    else: _rng[-1][1] = cp
_cls = "".join(re.escape(chr(a)) if a == b else
               re.escape(chr(a)) + "-" + re.escape(chr(b)) for a, b in _rng)
bc.AR_MARKS = re.compile("[" + _cls + "]")
for ch in PROMOTE: assert not bc.AR_MARKS.match(ch)
bc.AR_MAP = {**bc.AR_MAP, **PROMOTE}

ROOT = Path("tests/study-002")
OUTD = Path("scripture/quran-uthmani-stripped")
RESD = ROOT / "results/test-001c-strip"
RESD.mkdir(parents=True, exist_ok=True)

raw = json.loads(Path("/home/hatch/workspace/gematria-corpus-src/quran-uthmani.json")
                 .read_text(encoding="utf-8"))["data"]
census, raw_by_ref = {}, {}
for s in raw["surahs"]:
    for a in s["ayahs"]:
        ref = f"{s['number']}:{a['numberInSurah']}"
        raw_by_ref[ref] = {ch: a["text"].count(ch) for ch in PROMOTE}
        for ch in PROMOTE: census[ch] = census.get(ch, 0) + a["text"].count(ch)
print("raw census:", census)
assert census == {"ٰ": 9838, "ۥ": 1257, "ۦ": 995}, census

surahs = bc.arabic_edition("quran-uthmani.json")
tot_letters = tot_words = 0
verse_rows, streams = [], []
for num, ename, verses in surahs:
    norm = [(f"{num}:{n}", rawtext, ws) for n, ws, rawtext in verses]
    r = bc.render_book(OUTD, f"{num:03d}",
                       f"Surah {num} {ename} (Arabic, quran-uthmani-stripped)",
                       "AlQuran Cloud quran-uthmani (Tanzil text), abjad values, "
                       "STRIP RULE v1: superscript letters U+0670/U+06E5/U+06E6 "
                       "promoted to full letters (1/6/10); other marks stripped as in the corpus build",
                       norm, bc.ABJAD_STD, bc.ABJAD_ORD)
    tot_letters += r["letters"]; tot_words += r["words"]
    for n, ws, rawtext in verses:
        ref = f"{num}:{n}"
        flat = [bc.ABJAD_STD[c] for w in ws for c in w]
        streams.append((f"{num:03d}", ref, flat))
        verse_rows.append((f"{num:03d}", ref, ws, flat))
print("stripped totals: letters", tot_letters, "words", tot_words,
      "| uthmani was 313974 letters, 77878 words")
assert tot_letters - 313974 == sum(census.values()), \
    (tot_letters, sum(census.values()))
assert tot_words == 77878
print("receipt gate PASS: letter delta = promoted census =", sum(census.values()))

def f25(v):
    a = b = 0
    while v > 1 and v % 2 == 0: v //= 2; a += 1
    while v > 1 and v % 5 == 0: v //= 5; b += 1
    return a + b

def stats(stream):
    n = len(stream); h = n // 2
    ex = [f25(v) for v in stream]
    left, right = sum(ex[:h]), sum(ex[n - h:])
    dist = abs(left / right - 1) if right else None
    if n >= 3:
        x = np.asarray(stream, dtype=float)
        lag1 = float(np.corrcoef(x[:-1], x[1:])[0, 1]) if x[:-1].std() and x[1:].std() else 0.0
    else: lag1 = 0.0
    return left, right, dist, lag1

with open(RESD / "strip-verse-table.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["corpus", "book", "ref", "n_letters", "n_words", "axis_count",
                "left_sum", "right_sum", "distance_from_1", "lag1"])
    for book, ref, ws, flat in verse_rows:
        left, right, dist, lag1 = stats(flat)
        w.writerow(["quran-uthmani-stripped", book, ref, len(flat), len(ws),
                    flat.count(1), left, right,
                    f"{dist:.6f}" if dist is not None else "", f"{lag1:.6f}"])

def work(args):
    idx, book, ref, stream = args
    rng = np.random.default_rng(42 + idx)
    x = np.asarray(stream)
    dists, lag1s = [], []
    for _ in range(200):
        sh = rng.permutation(x).tolist()
        _, _, d, g = stats(sh)
        if d is not None: dists.append(d)
        lag1s.append(g)
    a = np.array(dists); g = np.array(lag1s)
    return ["quran-uthmani-stripped", book, ref, f"{a.mean():.6f}", f"{a.std():.6f}",
            f"{np.percentile(a, 5):.6f}", f"{np.percentile(a, 95):.6f}",
            f"{g.mean():.6f}", f"{g.std():.6f}"]

tasks = [(i, b, r, s) for i, (b, r, s) in enumerate(streams)]
with Pool(8) as p:
    rows = p.map(work, tasks, chunksize=64)
with open(RESD / "stripped-shuffle-summary.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["corpus", "book", "ref", "dist_mean", "dist_sd", "dist_p05",
                "dist_p95", "lag1_mean", "lag1_sd"])
    w.writerows(rows)

log = {
    "test": "001c-strip",
    "rule": "STRIP RULE v1: corpus builder pipeline with U+0670 -> alif (1), "
            "U+06E5 -> waw (6), U+06E6 -> ya (10) promoted to full letters in "
            "sequence position; all other marks stripped exactly as in the "
            "corpus build. Target-independent; simple text never read.",
    "reversible": True,
    "reversal": "Pure function of scripture/quran-uthmani under the logged rule; "
                "the uthmani corpus is untouched.",
    "raw_census_promoted": {"U+0670": census["ٰ"], "U+06E5": census["ۥ"], "U+06E6": census["ۦ"]},
    "stripped_totals": {"letters": tot_letters, "words": tot_words, "verses": len(streams)},
    "uthmani_totals": {"letters": 313974, "words": 77878, "verses": 6236},
    "not_restored": "Alifs omitted in the rasm with no superscript mark "
                    "(~9k of the 18,963 value-1 gap) are not restored; no "
                    "target-independent rule can place them.",
    "fresh_shuffles": {"corpus": "quran-uthmani-stripped ONLY (signed clause, FIRE 001c)",
                       "draws": 200, "seed_method": "default_rng(42 + verse index in build order)",
                       "summary": "stripped-shuffle-summary.csv"},
    "surrogates_for_stripped": "not built (not authorized); surrogate columns blank for the stripped corpus",
    "per_verse_promotions": {ref: {"U+0670": c["ٰ"], "U+06E5": c["ۥ"], "U+06E6": c["ۦ"]}
                             for ref, c in raw_by_ref.items()},
}
with open(RESD / "strip-rule.json", "w") as f:
    json.dump(log, f, indent=1, ensure_ascii=False)
print("strip-rule.json written; per-verse promotions logged for", len(raw_by_ref), "verses")
print("DONE — strip built. No verdicts.")
