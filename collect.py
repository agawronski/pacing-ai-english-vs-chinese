"""Collect replies: send the six prompts to the eleven models (paid API calls; --dry-run shows the plan first).

Each prompt is sent --n times to each model in models.yaml, as the only user message with no system prompt. Replies
are appended to runs/<run>/responses.jsonl as they arrive, one JSON object per line, with the reply text, any
reasoning text the provider returns, token counts, cost, the model identifier the provider reported, the request ID
and the time. A stopped run resumes where it left off when the same command is run again.

One rule changes what is sent: a reply that reaches its output limit before any answer text arrives is asked once
more, unchanged, with the limit multiplied by `cutoff_retry_factor`. The cut-off original is kept in
runs/<run>/cutoffs.jsonl and the second reply is the one that counts.

Provenance: every reply carries a fingerprint of the code that produced it (SHA-256 over collect.py, llm.py,
prompts.py and models.yaml), and runs/<run>/manifest.json records it with the git commit, package versions and a
per-model summary. `uv run python collect.py --check <run>` confirms the files in this repository still match.

Usage:
    uv run python collect.py --run run40 --n 40 --dry-run     # counts and estimated cost, no calls
    uv run python collect.py --run run40 --n 40               # collect (long: use `caffeinate -i` on a Mac)
    uv run python collect.py --run trial --n 1                # one reply per prompt per model, to test the setup
    uv run python collect.py --run trial --n 2 --models hy4 inkling
    uv run python collect.py --check run40
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

import yaml

from llm import chat, cut_off, provider_of
from prompts import EXTRA_LANGS, LANGS, PROMPTS, SCOPES

ROOT = Path(__file__).resolve().parent
CODE_FILES = ("collect.py", "llm.py", "prompts.py", "models.yaml")
EST_IN = 160  # prompt tokens per call, roughly; used only by --dry-run


def code_fingerprint() -> str:
    h = hashlib.sha256()
    for name in CODE_FILES:
        h.update(name.encode() + b"\0" + (ROOT / name).read_bytes() + b"\0")
    return h.hexdigest()


def git_state() -> dict:
    def git(*a):
        try:
            r = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=20)
            return r.stdout.strip() if r.returncode == 0 else ""
        except Exception:
            return ""
    return {"commit": git("rev-parse", "--verify", "HEAD") or None, "uncommitted_changes_to_code": bool(git("status", "--porcelain", "--", *CODE_FILES))}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def cost_of(usage: dict | None, price: list[float]) -> float:
    u = usage or {}
    return (u.get("prompt_tokens", 0) * price[0] + u.get("completion_tokens", 0) * price[1]) / 1e6


def plan(cfg: dict, n: int, tags: list[str] | None, langs: tuple[str, ...] = LANGS) -> list[dict]:
    todo = []
    for i in range(n):  # sample by sample, so a stopped run leaves every cell equally full
        for m in cfg["models"]:
            if tags and m["tag"] not in tags:
                continue
            for lang in langs:
                for scope in SCOPES:
                    todo.append({"key": f"{m['tag']}|{lang}|{scope}|{i}", "tag": m["tag"], "model": m["id"], "made_in": m["made_in"],
                                 "lang": lang, "scope": scope, "sample": i, "prompt": PROMPTS[lang, scope],
                                 "params": m.get("params", {}), "max_tokens": m.get("max_tokens", cfg["max_tokens"]), "_m": m})
    return todo


def summarize(rows: list[dict], cuts: list[dict], cfg: dict) -> dict:
    out = {}
    for m in cfg["models"]:
        x = [r for r in rows if r["tag"] == m["tag"]]
        if not x:
            continue
        out[m["tag"]] = {
            "name": m["name"], "made_in": m["made_in"], "provider": provider_of(m["id"]), "model_requested": m["id"],
            "model_reported_by_provider": sorted({str(r["response_model"]) for r in x}),
            "replies": len(x), "per_cell": dict(sorted(Counter(f"{r['lang']}|{r['scope']}" for r in x).items())),
            "first_reply_at": min(r["at"] for r in x), "last_reply_at": max(r["at"] for r in x),
            "finish_reasons": dict(Counter(str(r["finish_reason"]) for r in x)),
            "asked_again_after_cutoff": sum(1 for r in x if r.get("asked_again_after_cutoff")),
            "output_tokens": sum((r.get("usage") or {}).get("completion_tokens", 0) for r in x),
            "cost_usd": round(sum(r["cost"] for r in x) + sum(c["cost"] for c in cuts if c["tag"] == m["tag"]), 4),
        }
    return out


def write_manifest(run_dir: Path, cfg: dict, session: dict | None) -> dict:
    p = run_dir / "manifest.json"
    man = json.loads(p.read_text()) if p.exists() else {"run": run_dir.name, "sessions": []}
    if session:
        man["sessions"].append(session)
    rows, cuts = read_jsonl(run_dir / "responses.jsonl"), read_jsonl(run_dir / "cutoffs.jsonl")
    man["replies"] = len(rows)
    man["code_fingerprints_in_replies"] = sorted({r["code"] for r in rows})
    man["settings"] = {k: cfg[k] for k in ("max_tokens", "max_workers", "cutoff_retry_factor")}
    man["models"] = summarize(rows, cuts, cfg)
    man["cost_usd"] = round(sum(v["cost_usd"] for v in man["models"].values()), 4)
    p.write_text(json.dumps(man, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return man


def check(run: str) -> None:
    run_dir = ROOT / "runs" / run
    rows, fp = read_jsonl(run_dir / "responses.jsonl"), code_fingerprint()
    used = Counter(r["code"] for r in rows)
    bad_prompt = sum(1 for r in rows if r["prompt"] != PROMPTS[r["lang"], r["scope"]])
    print(f"{run}: {len(rows)} replies; code fingerprint now {fp[:16]}")
    known = json.loads((ROOT / "fingerprints.json").read_text()) if (ROOT / "fingerprints.json").exists() else {}  # earlier versions of the code
    for c, k in used.items():
        if c == fp:
            print(f"  {k} replies made with {c[:16]}: matches the code in this repository")
        elif c in known:
            print(f"  {k} replies made with {c[:16]}: an earlier version of this code, commit {known[c]['commit']} ({known[c]['note']})")
        else:
            print(f"  {k} replies made with {c[:16]}: DOES NOT MATCH the code in this repository or any earlier version listed in fingerprints.json")
    print(f"  replies whose prompt differs from prompts.py: {bad_prompt}")
    sys.exit(0 if set(used) <= {fp} | set(known) and not bad_prompt else 1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", help="name of the run; replies go to runs/<run>/")
    ap.add_argument("--n", type=int, default=40, help="replies per prompt per model")
    ap.add_argument("--models", nargs="+", metavar="TAG", help="only these models (tags from models.yaml)")
    ap.add_argument("--langs", nargs="+", metavar="LANG", choices=LANGS + EXTRA_LANGS, default=list(LANGS),
                    help=f"languages to ask in (default: {' '.join(LANGS)}; also available: {' '.join(EXTRA_LANGS)})")
    ap.add_argument("--dry-run", action="store_true", help="print the plan and the estimated cost; make no calls")
    ap.add_argument("--check", metavar="RUN", help="confirm a saved run was made with the code now in this repository")
    args = ap.parse_args()
    if args.check:
        return check(args.check)
    if not args.run:
        ap.error("--run is required")
    cfg = yaml.safe_load((ROOT / "models.yaml").read_text(encoding="utf-8"))
    run_dir = ROOT / "runs" / args.run
    out = run_dir / "responses.jsonl"
    done = {r["key"] for r in read_jsonl(out)}
    todo = [t for t in plan(cfg, args.n, args.models, tuple(args.langs)) if t["key"] not in done]
    est = Counter()
    for t in todo:
        est[t["tag"]] += (EST_IN * t["_m"]["price"][0] + t["_m"]["est_out"] * t["_m"]["price"][1]) / 1e6
    by_provider = Counter()
    for t in todo:
        by_provider[provider_of(t["model"])] += (EST_IN * t["_m"]["price"][0] + t["_m"]["est_out"] * t["_m"]["price"][1]) / 1e6
    print(f"{args.run}: {len(todo)} calls to make ({len(done)} already saved); estimated cost ${sum(est.values()):.2f} "
          f"(an estimate from an earlier run's reply lengths; actual cost varies)")
    for tag, c in est.items():
        print(f"  {tag:22s} {sum(1 for t in todo if t['tag'] == tag):5d} calls   ${c:6.2f}")
    print("  by account: " + ", ".join(f"{p} ${c:.2f}" for p, c in sorted(by_provider.items())))
    if args.dry_run or not todo:
        return
    run_dir.mkdir(parents=True, exist_ok=True)
    fp, lock, spent, n = code_fingerprint(), threading.Lock(), [0.0], [0]
    session = {"started": now(), "command": " ".join(sys.argv), "code_fingerprint": fp, "git": git_state(), "python": platform.python_version(),
               "packages": {p: metadata.version(p) for p in ("anthropic", "openai", "together")}}
    factor = cfg["cutoff_retry_factor"]

    def ask(t, max_tokens):
        for attempt in range(4):
            try:
                t0 = time.time()
                r = chat(t["model"], t["prompt"], t["params"], max_tokens)
                break
            except Exception as e:  # rate limits and passing errors: wait and try again
                if attempt == 3:
                    return {"key": t["key"], "error": repr(e), "at": now()}
                time.sleep(5 * (attempt + 1))
        rec = {k: v for k, v in t.items() if k != "_m"}
        rec.update(max_tokens=max_tokens, content=r["content"], reasoning=r["reasoning"], finish_reason=r["finish_reason"],
                   response_model=r["response_model"], request_id=r["request_id"], usage=r["usage"], cost=cost_of(r["usage"], t["_m"]["price"]),
                   latency_s=round(time.time() - t0, 2), at=now(), code=fp)
        return rec

    def one(t):
        rec, cut = ask(t, t["max_tokens"]), None
        if "error" not in rec and cut_off(rec["finish_reason"]) and not (rec["content"] or "").strip():
            cut = rec
            rec = ask(t, t["max_tokens"] * factor)
            if "error" not in rec:
                rec["asked_again_after_cutoff"] = True
        return rec, cut

    with ThreadPoolExecutor(max_workers=cfg["max_workers"]) as ex, out.open("a", encoding="utf-8") as f:
        for fut in as_completed([ex.submit(one, t) for t in todo]):
            rec, cut = fut.result()
            with lock:
                if cut:
                    with (run_dir / "cutoffs.jsonl").open("a", encoding="utf-8") as cf:
                        cf.write(json.dumps(cut, ensure_ascii=False) + "\n")
                    spent[0] += cut["cost"]
                if "error" in rec:
                    print("ERROR", rec["key"], rec["error"][:200])
                    with (run_dir / "errors.jsonl").open("a", encoding="utf-8") as ef:
                        ef.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    continue
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                spent[0] += rec["cost"]
                n[0] += 1
                if n[0] % 50 == 0:
                    print(f"  {n[0]}/{len(todo)} saved, ${spent[0]:.2f} spent", flush=True)
    session.update(finished=now(), calls_saved=n[0], cost_usd=round(spent[0], 4))
    man = write_manifest(run_dir, cfg, session)
    left = len(todo) - n[0]
    print(f"finished: {n[0]} replies saved, ${spent[0]:.2f} this session; run total {man['replies']} replies, ${man['cost_usd']:.2f}"
          + (f"; {left} calls failed, run the same command again to retry them" if left else ""))


if __name__ == "__main__":
    main()
