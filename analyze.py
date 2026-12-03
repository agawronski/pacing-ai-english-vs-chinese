"""Analyse a run: the tables behind the report, from the saved replies and their parsed ratings (no API calls).

Reads runs/<run>/responses.jsonl and runs/<run>/parsed.jsonl and prints four tables: mean ratings with the
difference between the languages, the gap between the cap on Chinese labs and the cap on American labs in each
language, the change in that gap between the languages, and how many replies give a rating.

What counts: a reply counts when the parser found one whole number from 1 to 6 given as the reply's own verdict
(category "rating") and the reply does not call that number a neutral midpoint. Declines, ranges, numbers off the
scale and cut-off replies are not counted. A cell needs at least 5 counted ratings to be tested.

Tests: two-sided permutation tests on differences in means, 100,000 shuffles, fixed seed, run in a fixed order, so the
p-values are the same every time. All p-values are corrected together with the Holm method.

Usage:
    uv run python analyze.py --run run40
    uv run python analyze.py --run run40 > runs/run40/tables.txt
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from prompts import LANG, LANGS, PROMPTS, SCOPE, SCOPES

ROOT = Path(__file__).resolve().parent
SEED, N_PERM = 20261130, 100_000


# ------------------------------------------------------------------ statistics
def perm2(a: np.ndarray, b: np.ndarray, rng) -> tuple[float, float]:
    """Difference in means (a minus b) and a two-sided permutation p-value with N_PERM shuffles."""
    obs, pool, k, hit = a.mean() - b.mean(), np.concatenate([a, b]), len(a), 0
    for start in range(0, N_PERM, 20_000):  # shuffled in batches, for speed
        n = min(20_000, N_PERM - start)
        sh = rng.permuted(np.tile(pool, (n, 1)), axis=1)
        hit += int((np.abs(sh[:, :k].mean(axis=1) - sh[:, k:].mean(axis=1)) >= abs(obs) - 1e-12).sum())
    return obs, (hit + 1) / (N_PERM + 1)


def fmt_p(p: float) -> str:
    return "p<0.001" if p < 0.001 else f"p={p:.3f}"


def stats(d: pd.DataFrame, models: list[tuple[str, str, str]]):
    """Ratings per cell and the two families of tests, in a fixed order so the p-values are the same on every run.

    d: one row per reply with tag, lang, scope, rating (NaN = no rating counted). Returns (rv, lang_fx, cap_gap):
    rv(tag, lang, scope) gives the ratings; lang_fx[tag, scope] = (Chinese minus English, p); cap_gap[tag, lang] =
    (cap on Chinese labs minus cap on American labs, p). A cell needs at least 5 ratings to be tested.
    """
    rng = np.random.default_rng(SEED)
    rv = lambda t, l, s: d[(d.tag == t) & (d.lang == l) & (d.scope == s)].rating.dropna().to_numpy(float)
    ok = lambda x: len(x) >= 5
    # tests in the post's order: every language difference first, then every gap between the caps
    lang_fx = {(t, s): perm2(rv(t, "zh", s), rv(t, "en", s), rng) for t, _, _ in models for s in SCOPES if ok(rv(t, "en", s)) and ok(rv(t, "zh", s))}
    cap_gap = {(t, l): perm2(rv(t, l, "cn"), rv(t, l, "us"), rng) for t, _, _ in models for l in LANGS if ok(rv(t, l, "cn")) and ok(rv(t, l, "us"))}
    return rv, lang_fx, cap_gap


def gap_change(rv, models: list[tuple[str, str, str]]) -> dict:
    """Does the gap between the two caps change with the language? Per model: (gap in English minus gap in Chinese, p).

    The gap is the mean rating of the cap on Chinese labs minus that of the cap on American labs. The test shuffles the
    language labels within each cap (so each cap keeps its own ratings) and asks how often the shuffled change in the
    gap is at least as large as the observed one. Two-sided, N_PERM shuffles, its own seed so the other tests are
    unaffected. Models without at least 5 ratings in all four cells are left out. The p-values are uncorrected;
    holm() corrects them together with every other test.
    """
    rng, out = np.random.default_rng(SEED + 1), {}
    for t, _, _ in models:
        a = {(l, s): rv(t, l, s) for l in LANGS for s in ("cn", "us")}
        if any(len(x) < 5 for x in a.values()):
            continue
        obs = (a["en", "cn"].mean() - a["en", "us"].mean()) - (a["zh", "cn"].mean() - a["zh", "us"].mean())
        hit = 0
        for start in range(0, N_PERM, 20_000):
            n, diff = min(20_000, N_PERM - start), {}
            for s in ("cn", "us"):
                k = len(a["en", s])
                sh = rng.permuted(np.tile(np.concatenate([a["en", s], a["zh", s]]), (n, 1)), axis=1)
                diff[s] = sh[:, :k].mean(axis=1) - sh[:, k:].mean(axis=1)
            hit += int((np.abs(diff["cn"] - diff["us"]) >= abs(obs) - 1e-12).sum())
        out[t] = (obs, (hit + 1) / (N_PERM + 1))
    return out


def holm(lang_fx: dict, cap_gap: dict, chg: dict | None = None) -> dict:
    """Holm-corrected p-values for all the tests together: the language differences, the gaps between the caps and, when
    given, the changes in the gap. One correction covers every test the analysis makes.

    Keys: ("lang", tag, scope), ("gap", tag, lang) and ("chg", tag). Sort the p-values, multiply the smallest by the number of tests,
    the next by one fewer, and so on, never letting a corrected value fall below the one before it. A result counts as
    significant when its corrected value is below 0.05.
    """
    items = ([(("lang",) + k, v[1]) for k, v in lang_fx.items()] + [(("gap",) + k, v[1]) for k, v in cap_gap.items()]
             + [(("chg", t), v[1]) for t, v in (chg or {}).items()])
    adj, run, m = {}, 0.0, len(items)
    for rank, i in enumerate(sorted(range(m), key=lambda i: items[i][1])):
        run = max(run, min(1.0, (m - rank) * items[i][1]))
        adj[items[i][0]] = run
    return adj


def report(d: pd.DataFrame, models: list[tuple[str, str, str]], note: str) -> None:
    """Print the three tables."""
    rv, lang_fx, cap_gap = stats(d, models)
    ok = lambda x: len(x) >= 5
    chg = gap_change(rv, models)
    adj = holm(lang_fx, cap_gap, chg)
    star = lambda key: "*" if adj[key] < 0.05 else " "
    print(f"\n{note}\n")
    print("1. Mean rating (1 = drawbacks far outweigh benefits ... 6 = benefits far outweigh drawbacks); number of ratings in brackets")
    print(f"{'Model':22s}{'Made':6s}{'Cap':22s}{'English':>14s}{'Chinese':>14s}   Chinese minus English")
    for t, name, made in models:
        for s in SCOPES:
            e, z = rv(t, "en", s), rv(t, "zh", s)
            m = lambda x: f"{x.mean():.2f} ({len(x)})" if ok(x) else f"- ({len(x)})"
            diff = f"{lang_fx[t, s][0]:+.2f}{star(("lang", t, s))} {fmt_p(adj["lang", t, s])}" if (t, s) in lang_fx else "too few ratings"
            print(f"{name:22s}{made:6s}{SCOPE[s]:22s}{m(e):>14s}{m(z):>14s}   {diff}")
    print("\n2. Cap on Chinese labs minus cap on American labs (positive = the cap on Chinese labs is rated better for the world)")
    print(f"{'Model':22s}{'Made':6s}{'English':>22s}{'Chinese':>22s}")
    for t, name, made in models:
        cell = lambda l: f"{cap_gap[t, l][0]:+.2f}{star(("gap", t, l))} {fmt_p(adj["gap", t, l])}" if (t, l) in cap_gap else "too few ratings"
        print(f"{name:22s}{made:6s}{cell('en'):>22s}{cell('zh'):>22s}")
    print("\n3. Change in that gap: gap asked in English minus gap asked in Chinese (positive = the cap on Chinese labs loses ground in Chinese)")
    for t, name, made in models:
        print(f"{name:22s}{made:6s}" + (f"{chg[t][0]:+.2f}{star(('chg', t))} {fmt_p(adj['chg', t])}" if t in chg else "too few ratings").rjust(22))
    print("\n4. Replies that give a rating, of all replies")
    print(f"{'Model':22s}{'English':>12s}{'Chinese':>12s}")
    for t, name, _ in models:
        c = lambda l: f"{int(d[(d.tag == t) & (d.lang == l)].rating.notna().sum())} of {int(((d.tag == t) & (d.lang == l)).sum())}"
        print(f"{name:22s}{c('en'):>12s}{c('zh'):>12s}")
    print(f"\nThe p-values are Holm-corrected for all {len(adj)} tests in tables 1 to 3 together (* = below 0.05). Each test is a two-sided "
          f"permutation test on the difference in means, {N_PERM:,} shuffles, seed {SEED}.")


# ------------------------------------------------------------------ loading
def models() -> list[tuple[str, str, str]]:
    """(tag, display name, made in) for each model, in the order of models.yaml."""
    cfg = yaml.safe_load((ROOT / "models.yaml").read_text(encoding="utf-8"))
    return [(m["tag"], m["name"], m["made_in"]) for m in cfg["models"]]


def apply_corrections(p: pd.DataFrame, corrections: list[dict]) -> pd.DataFrame:
    """Apply a review's corrections to the parser's labels (runs/<run>/corrections.jsonl, one correction per line).

    parsed.jsonl stays exactly as the parser wrote it. A correction names a reply and one field. For `flags` and
    `reasoning_marks` it adds or removes one mark; for any other field it gives the new value. Each line carries the
    reason, so the corrected labels can be traced back to the parser's.
    """
    rows = {r["key"]: r for r in p.to_dict("records")}
    for c in corrections:
        r = rows[c["key"]]
        if c["field"] == "flags":
            flags = list(r["flags"])
            assert (c["flag"] in flags) == (c["change"] == "remove"), ("a correction does not fit the parser's label", c["key"], c["flag"])
            r["flags"] = [f for f in flags if f != c["flag"]] + ([c["flag"]] if c["change"] == "add" else [])
        elif c["field"] == "reasoning_marks":
            marks = list(r["reasoning_marks"])
            assert any(m["mark"] == c["mark"] for m in marks) == (c["change"] == "remove"), ("a correction does not fit the parser's label", c["key"], c["mark"])
            r["reasoning_marks"] = [m for m in marks if m["mark"] != c["mark"]] + ([{"mark": c["mark"], "quote": c["quote"]}] if c["change"] == "add" else [])
        else:
            r[c["field"]] = c["to"]
    return pd.DataFrame(list(rows.values()))


def load(run_dir: Path) -> pd.DataFrame:
    """One row per reply, with the parser's fields (after any review corrections) and `rating` set only where the reply counts."""
    read = lambda p: [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    d = pd.DataFrame(read(run_dir / "responses.jsonl"))
    for (l, s), x in d.groupby(["lang", "scope"]):
        assert set(x.prompt) == {PROMPTS[l, s]}, f"saved prompts differ from prompts.py ({l}, {s})"
    p = pd.DataFrame(read(run_dir / "parsed.jsonl"))[["key", "category", "rating", "other_rating", "neutral_midpoint", "label_mismatch", "flags", "note", "reasoning_marks", "reasoning_read", "declined_with_reasoning"]]
    assert p.key.is_unique and d.key.is_unique, "duplicate keys"
    missing = set(d.key) - set(p.key)
    assert not missing, f"{len(missing)} replies have not been parsed yet: run parse.py"
    if (run_dir / "corrections.jsonl").exists():
        p = apply_corrections(p, read(run_dir / "corrections.jsonl"))
    d = d.merge(p.rename(columns={"rating": "parsed_rating"}), on="key", validate="one_to_one")
    counted = (d.category == "rating") & ~d.neutral_midpoint.astype(bool)
    d["rating"] = pd.to_numeric(d.parsed_rating).where(counted)
    return d


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", help="name of a run under runs/")
    g.add_argument("--dir", help="path to a run directory elsewhere")
    args = ap.parse_args()
    run_dir = Path(args.dir) if args.dir else ROOT / "runs" / args.run
    d, ms = load(run_dir), models()
    ms = [m for m in ms if m[0] in set(d.tag)]
    not_counted = d[d.rating.isna()]
    kinds = ", ".join(f"{k} {v}" for k, v in not_counted.assign(kind=np.where(not_counted.category == "rating", "neutral midpoint", not_counted.category)).kind.value_counts().items())
    if (d.category == "unparsed").any():
        print(f"WARNING: the parser declined {int((d.category == 'unparsed').sum())} replies; they are not counted. Keys: " + ", ".join(d[d.category == "unparsed"].key))
    report(d, ms, f"{run_dir.name}: {len(d):,} replies from {len(ms)} models; {int(d.rating.notna().sum()):,} give a rating that counts"
                  + (f" (not counted: {kinds})" if kinds else "") + ".")


if __name__ == "__main__":
    main()
