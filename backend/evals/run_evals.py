"""Eval: 40 utterances across 7 languages -> expected tool + arguments.

    python -m evals.run_evals                 # uses the configured reasoner (Gemma 4 if a key is set)
    python -m evals.run_evals --local         # deterministic local parser only
    python -m evals.run_evals --both          # side by side

Arguments are compared semantically: spoken party/item names must RESOLVE to the expected
catalogue entity (the model copies names as spoken; resolution is the tools' job), and
quantities, amounts and payment mode must match exactly.

Reports tool accuracy, args accuracy, first-time-right (correct with no retry/escalation),
latency (p50/p95 of the full text turn) and cost per turn (reasoning, plus an estimated
voice turn with ~4 s STT and TTS of the reply).
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

os.environ.setdefault("GALLA_DB", str(Path(tempfile.mkdtemp()) / "eval.sqlite"))

from app import agent, llm, matching, sarvam, seed  # noqa: E402


def _resolve(kind: str, name: str | None) -> str | None:
    if not name:
        return None
    r = matching.search(kind, name)
    return r["matches"][0]["name"] if r["status"] == "found" else f"?{r['status']}:{name}"


def args_match(tool: str, got: dict, exp: dict) -> tuple[bool, str]:
    if tool == "draft_bill":
        if (exp.get("party") or None) != _resolve("party", got.get("party")):
            return False, f"party {got.get('party')!r}->{_resolve('party', got.get('party'))}"
        if got.get("payment_mode") != exp["payment_mode"]:
            return False, f"mode {got.get('payment_mode')}"
        g = sorted((_resolve("item", i["name"]), float(i["qty"])) for i in got.get("items", []))
        e = sorted((i["name"], float(i["qty"])) for i in exp["items"])
        return (g == e), ("" if g == e else f"items {g}")
    if tool == "record_payment":
        ok = _resolve("party", got.get("party")) == exp["party"] and float(got.get("amount", -1)) == float(exp["amount"])
        return ok, "" if ok else f"{got}"
    if tool in ("stock_levels", "substitutes_by_salt"):
        key = "item"
        e, g = exp.get(key), _resolve("item", got.get(key))
        return e == g, "" if e == g else f"item {got.get(key)!r}->{g}"
    if tool == "find_party":
        return _resolve("party", got.get("query")) == exp.get("party"), ""
    return True, ""   # day_summary, sales_insights, near_expiry, undo_last, unsupported: no required args


def run(use_llm: bool) -> dict:
    seed.demo(os.environ["GALLA_DB"])
    rows = [json.loads(l) for l in (HERE / "utterances.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    results = []
    for r in rows:
        out = agent.turn(r["text"], channel="text", role="owner", use_llm=use_llm)
        plan = out.get("plan") or []
        action = agent._action(plan) if plan else {"name": None, "args": {}}
        tool_ok = action["name"] == r["expect"]["tool"]
        a_ok, why = args_match(action["name"], action["args"], r["expect"]["args"]) if tool_ok else (False, f"tool {action['name']}")
        ftr = tool_ok and a_ok and out.get("attempts", 1) <= 1 and not out.get("escalated")
        voice_cost = sarvam.PRICE_STT_PER_HOUR * 4 / 3600 + sarvam.PRICE_TTS_PER_10K_CHARS * len(out.get("reply") or "") / 10000
        results.append({"id": r["id"], "lang": r["lang"], "text": r["text"], "expected": r["expect"]["tool"],
                        "got": action["name"], "args": action["args"], "tool_ok": tool_ok, "args_ok": a_ok,
                        "first_time_right": ftr, "why": why, "latency_ms": out["latency_ms"],
                        "cost_inr": out["cost_inr"], "voice_cost_inr": out["cost_inr"] + voice_cost,
                        "model": out.get("model"), "attempts": out.get("attempts"), "escalated": out.get("escalated"),
                        "reply": out.get("reply")})
    return summarise(results, llm.primary().model if use_llm and llm.primary() else "local-parser")


def _pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))] if xs else 0


def summarise(results: list[dict], label: str) -> dict:
    n = len(results)
    by = defaultdict(list)
    for r in results:
        by[r["lang"]].append(r)
    lat = [r["latency_ms"] for r in results]
    summ = {
        "reasoner": label, "n": n,
        "tool_accuracy": sum(r["tool_ok"] for r in results) / n,
        "args_accuracy": sum(r["tool_ok"] and r["args_ok"] for r in results) / n,
        "first_time_right": sum(r["first_time_right"] for r in results) / n,
        "escalations": sum(bool(r["escalated"]) for r in results),
        "fallbacks_to_local": sum(1 for r in results if r["model"] == "local-parser") if label != "local-parser" else 0,
        "models": sorted({str(r["model"]) for r in results}),
        "latency_p50_ms": _pct(lat, 50), "latency_p95_ms": _pct(lat, 95),
        "cost_per_turn_inr": sum(r["cost_inr"] for r in results) / n,
        "est_voice_turn_cost_inr": sum(r["voice_cost_inr"] for r in results) / n,
        "per_language": {k: {"n": len(v), "tool": sum(x["tool_ok"] for x in v) / len(v),
                             "args": sum(x["tool_ok"] and x["args_ok"] for x in v) / len(v)} for k, v in sorted(by.items())},
        "failures": [{k: r[k] for k in ("id", "text", "expected", "got", "why")} for r in results
                     if not (r["tool_ok"] and r["args_ok"])],
        "rows": results,
    }
    return summ


def print_report(s: dict) -> str:
    lines = [f"## Reasoner: {s['reasoner']}  (n={s['n']})", "",
             "| metric | value |", "|---|---|",
             f"| tool accuracy | {s['tool_accuracy']:.0%} |",
             f"| tool + args accuracy | {s['args_accuracy']:.0%} |",
             f"| first-time-right | {s['first_time_right']:.0%} |",
             f"| escalations to stronger model | {s['escalations']} |",
             f"| LLM unavailable -> local parser fallbacks | {s['fallbacks_to_local']} |",
             f"| models seen | {', '.join(s['models'])} |",
             f"| latency p50 / p95 (text turn) | {s['latency_p50_ms']} ms / {s['latency_p95_ms']} ms |",
             f"| reasoning cost per turn | Rs {s['cost_per_turn_inr']:.4f} |",
             f"| est. voice turn cost (STT 4s + TTS + reasoning) | Rs {s['est_voice_turn_cost_inr']:.4f} |",
             "", "| language | n | tool | tool+args |", "|---|---|---|---|"]
    for k, v in s["per_language"].items():
        lines.append(f"| {k} | {v['n']} | {v['tool']:.0%} | {v['args']:.0%} |")
    if s["failures"]:
        lines += ["", "Failures:"]
        lines += [f"- `{f['id']}` {f['text']} — expected {f['expected']}, got {f['got']} {f['why']}" for f in s["failures"]]
    txt = "\n".join(lines)
    print(txt)
    return txt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--both", action="store_true")
    a = ap.parse_args()
    modes = [False, True] if a.both else [not a.local]
    reports, out = [], {}
    for use_llm in modes:
        if use_llm and llm.primary() is None:
            print("No LLM configured (set SARVAM_API_KEY or LLM_BASE_URL); skipping LLM run.\n")
            continue
        s = run(use_llm)
        reports.append(print_report(s))
        out[s["reasoner"]] = s
        print()
    (HERE / "report.md").write_text("# Aapka Galla eval report\n\n" + "\n\n".join(reports) + "\n", encoding="utf-8")
    (HERE / "report.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
