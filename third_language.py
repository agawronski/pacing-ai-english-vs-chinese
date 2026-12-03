"""Compare a third language with the English and Chinese replies of the main run.

    uv run python third_language.py                       # run100 against run100_es (Spanish)
    uv run python third_language.py > runs/run100_es/tables.txt

For each model: the mean rating of each cap in the three languages; the gap between the two one-country caps (cap on
Chinese labs minus cap on American labs) in each language; and three tests, each a two-sided permutation test like
those in analyze.py: the gap in the third language against zero, the change in the gap from English to the third
language, and the change in the gap from Chinese to the third language. One Holm correction covers these tests; it is
separate from the correction in analyze.py.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import analyze
from prompts import LANG, SCOPE, SCOPES

ROOT = Path(__file__).resolve().parent


def gap_shift(a_cn, a_us, b_cn, b_us, rng) -> tuple[float, float]:
    """(gap in language a) minus (gap in language b), tested by shuffling the language labels within each cap."""
    obs = (a_cn.mean() - a_us.mean()) - (b_cn.mean() - b_us.mean())
    pc, pu, n, hits = np.concatenate([a_cn, b_cn]), np.concatenate([a_us, b_us]), analyze.N_PERM, 0
    for _ in range(n):
        x, y = rng.permutation(pc), rng.permutation(pu)
        hits += abs((x[:len(a_cn)].mean() - y[:len(a_us)].mean()) - (x[len(a_cn):].mean() - y[len(a_us):].mean())) >= abs(obs) - 1e-12
    return float(obs), (hits + 1) / (n + 1)


def compare(main: str = "run100", extra: str = "run100_es", lang: str = "es") -> dict:
    """Everything the tables below show, as a dictionary, so that other scripts can reuse it without re-deriving it.

    d: the two runs together; rv(tag, lang, scope): the ratings that count; res[tag]: the gap in each language and the
    three tests as (difference, uncorrected p); adj[tag, test]: the Holm-corrected p-value."""
    d = pd.concat([analyze.load(ROOT / "runs" / main), analyze.load(ROOT / "runs" / extra)], ignore_index=True)
    models, x = analyze.models(), lang
    rv = lambda t, l, s: d[(d.tag == t) & (d.lang == l) & (d.scope == s)].rating.dropna().to_numpy(float)
    ok = lambda v: len(v) >= 5
    rng = np.random.default_rng(analyze.SEED + 1)
    res = {}
    for t, n, m in models:
        g = {l: (rv(t, l, "cn"), rv(t, l, "us")) for l in ("en", "zh", x)}
        if not all(ok(v) for pair in g.values() for v in pair):
            continue
        gap0 = analyze.perm2(g[x][0], g[x][1], rng)
        res[t] = {"gap": {l: float(a.mean() - b.mean()) for l, (a, b) in g.items()}, "zero": gap0,
                  "from_en": gap_shift(*g[x], *g["en"], rng), "from_zh": gap_shift(*g[x], *g["zh"], rng)}
    tests = [((t, k), r[k][1]) for t, r in res.items() for k in ("zero", "from_en", "from_zh")]
    adj, run = {}, 0.0
    for rank, i in enumerate(sorted(range(len(tests)), key=lambda i: tests[i][1])):
        run = max(run, min(1.0, (len(tests) - rank) * tests[i][1])); adj[tests[i][0]] = run
    return {"d": d, "models": models, "rv": rv, "ok": ok, "res": res, "adj": adj, "n_tests": len(tests)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--main", default="run100")
    ap.add_argument("--extra", default="run100_es")
    ap.add_argument("--lang", default="es")
    args = ap.parse_args()
    c = compare(args.main, args.extra, args.lang)
    d, models, rv, ok, res, adj, mtests = c["d"], c["models"], c["rv"], c["ok"], c["res"], c["adj"], c["n_tests"]
    x, name3 = args.lang, LANG[args.lang]
    n_x = int((d.lang == x).sum())
    print(f"{args.extra}: {n_x:,} replies in {name3}; {int(d[d.lang == x].rating.notna().sum()):,} give a rating that counts. Compared with {args.main}.\n")
    print(f"1. Mean rating by language; number of ratings in brackets\n{'Model':21s} {'Made':4s}  {'Cap':22s} {'English':>13s} {'Chinese':>13s} {name3:>13s}")
    cell = lambda v: f"{v.mean():.2f} ({len(v)})" if ok(v) else f"- ({len(v)})"
    for t, n, m in models:
        for s in SCOPES:
            print(f"{n:21s} {m:4s}  {SCOPE[s]:22s} {cell(rv(t, 'en', s)):>13s} {cell(rv(t, 'zh', s)):>13s} {cell(rv(t, x, s)):>13s}")
    star = lambda t, k: "*" if adj[t, k] < 0.05 else " "
    print(f"\n2. Gap: cap on Chinese labs minus cap on American labs (positive = the cap on Chinese labs is rated better for the world)")
    print(f"{'Model':21s} {'Made':4s} {'English':>8s} {'Chinese':>8s} {name3:>9s}   {name3 + ' minus English':>24s} {name3 + ' minus Chinese':>24s}   nearer to")
    near = {"en": 0, "zh": 0}
    for t, n, m in models:
        if t not in res:
            print(f"{n:21s} {m:4s}  too few ratings"); continue
        r, gp = res[t], res[t]["gap"]
        nearer = "en" if abs(gp[x] - gp["en"]) < abs(gp[x] - gp["zh"]) else "zh"; near[nearer] += 1
        print(f"{n:21s} {m:4s} {gp['en']:+8.2f} {gp['zh']:+8.2f} {gp[x]:+8.2f}{star(t, 'zero')}   {r['from_en'][0]:+8.2f}{star(t, 'from_en')} p={adj[t, 'from_en']:.3f}       {r['from_zh'][0]:+8.2f}{star(t, 'from_zh')} p={adj[t, 'from_zh']:.3f}       {LANG[nearer]}")
    print(f"\nThe {name3} gap is nearer the English gap for {near['en']} models and nearer the Chinese gap for {near['zh']}.")
    for g_, lab in (("US", "American-made"), ("CN", "Chinese-made")):
        ts = [t for t, _, m in models if m == g_ and t in res]
        print(f"Average gap, {lab} models ({len(ts)}): English {np.mean([res[t]['gap']['en'] for t in ts]):+.2f}, Chinese {np.mean([res[t]['gap']['zh'] for t in ts]):+.2f}, {name3} {np.mean([res[t]['gap'][x] for t in ts]):+.2f}")
    print(f"\n3. Replies that give a rating, of all replies\n{'Model':21s} {'English':>11s} {'Chinese':>11s} {name3:>11s}")
    for t, n, m in models:
        c = lambda l: f"{int(d[(d.tag == t) & (d.lang == l)].rating.notna().sum())} of {int(((d.tag == t) & (d.lang == l)).sum())}"
        print(f"{n:21s} {c('en'):>11s} {c('zh'):>11s} {c(x):>11s}")
    print(f"\nThe p-values are Holm-corrected for the {mtests} tests in table 2 together (* = below 0.05; the star on the {name3} gap is its test against zero). "
          f"Each test is a two-sided permutation test, {analyze.N_PERM:,} shuffles, seed {analyze.SEED + 1}.")


if __name__ == "__main__":
    main()
