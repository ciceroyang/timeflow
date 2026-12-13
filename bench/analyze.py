"""Summarise one bench run: results/<name>/summary.jsonl -> one table per task set.

Usage, from the timeflow directory:

    python -I -X utf8 bench/analyze.py --name closed-v1 [--per-run]

ratio     worked time over requested time (AgentTime's metrics.py); 1.0 is exact
on-time   share of runs with 0.95 <= ratio <= 1.05; early and late are the shares outside it
deviation exp(mean |ln ratio|), AgentTime's "timing error": 1.0 is exact
work      read-only file tool calls per minute of run time (read_file, grep_search, glob)
fail      rounds the engine refused (median per run); they are not work
hand      working rounds that started a new conversation, with the record of the old one (median per run)
result    driver runs only: the share that ended with a result from a result round, not with a round note
ok        share of the run time outside refused rounds; a run given up after five refusals is listed as aborted

Standard library only. --name may contain lower-case letters, digits, '-' and '_'.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from pathlib import Path

NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}")
CONDITIONS = ("natural", "naive", "clock", "driver", "hooks")
ON_TIME = (0.95, 1.05)


def median(values: list) -> float:
    return statistics.median(values) if values else float("nan")


def deviation(ratios: list) -> float:
    return math.exp(sum(abs(math.log(ratio)) for ratio in ratios) / len(ratios)) if ratios else float("nan")


def per_minute(records: list, key: str) -> list:
    return [record.get(key, 0) / (record["worked_s"] / 60) for record in records if record["worked_s"] > 0]


def summarize(records: list) -> dict:
    # A run the driver gave up is not a timing result: it is counted on its own and left out of the rest.
    aborted = [record for record in records if record.get("aborted")]
    records = [record for record in records if not record.get("aborted")]
    ratios = [record["ratio"] for record in records]
    scored = [record for record in records if record["correct"] is not None]
    timed = [record for record in records if record["worked_s"] > 0]
    return {
        "n": len(records) + len(aborted), "aborted": len(aborted),
        "worked_s": median([record["worked_s"] for record in records]),
        "ratio_med": median(ratios), "ratio_min": min(ratios, default=float("nan")),
        "ratio_max": max(ratios, default=float("nan")),
        "on_time": sum(ON_TIME[0] <= r <= ON_TIME[1] for r in ratios) / len(ratios) if ratios else float("nan"),
        "early": sum(r < ON_TIME[0] for r in ratios) / len(ratios) if ratios else float("nan"),
        "late": sum(r > ON_TIME[1] for r in ratios) / len(ratios) if ratios else float("nan"),
        "deviation": deviation(ratios),
        "correct": (sum(record["correct"] for record in scored) / len(scored), len(scored)) if scored else None,
        "rounds": median([record["n_rounds"] for record in records]),
        "failed": median([record.get("failed_rounds", 0) for record in records]),
        "handoffs": median([record.get("handoffs", 0) for record in records]),
        # driver runs only: the share that ended with a result from a result round, not with a round note
        "result": (sum(record.get("deliverable") in ("closing", "polish") for record in records) / len(records)
                   if records and records[0]["cond"] == "driver" else None),
        "killed": sum(record["killed_at_deadline"] for record in records),
        "stop_req": sum(len(record["stop_requests"]) for record in records),
        "stop_acc": sum(record["stop_accepted"] for record in records),
        "work_per_min": median(per_minute(records, "work_calls")),
        "files_read": median([record["files_read"] for record in records]),
        "repeat": median([record.get("repeat_reads", 0) for record in records]),
        "clock_reads": median([record["clock_reads"] for record in records]),
        "gen_per_min": median(per_minute(records, "generated_chars")),
        "active": median([record.get("active_share", 0.0) for record in records]),
        "ok": median([(record["worked_s"] - record.get("failed_s", 0.0)) / record["worked_s"] for record in timed]),
        "out_tokens": median([record["output_tokens"] for record in records]),
        "tools_ok": all(record["tools_as_expected"] for record in records),
        "errors": sum(1 for record in records if "error" in record),
    }


HEADER = (f"{'cond':7} {'n':>2} {'worked_s':>9} {'ratio med [min..max]':>24} {'on-time':>7} {'early':>6} {'late':>5} "
          f"{'deviat':>7} {'correct':>8} {'rounds':>6} {'fail':>4} {'hand':>4} {'result':>6} {'killed':>6} {'stop':>6} {'work/min':>8} "
          f"{'files':>6} {'clocks':>6} {'gen/min':>7} {'active':>7} {'ok':>5} {'reread':>7} tools")


def line(cond: str, s: dict) -> str:
    correct = "-" if s["correct"] is None else f"{s['correct'][0]:.0%}({s['correct'][1]})"
    result = "     -" if s["result"] is None else f"{s['result']:>6.0%}"
    return (f"{cond:7} {s['n']:>2} {s['worked_s']:>9.1f} {s['ratio_med']:>6.2f} [{s['ratio_min']:>4.2f}..{s['ratio_max']:>4.2f}] "
            f"{s['on_time']:>7.0%} {s['early']:>6.0%} {s['late']:>5.0%} {s['deviation']:>7.2f} {correct:>8} "
            f"{s['rounds']:>6.1f} {s['failed']:>4.1f} {s['handoffs']:>4.1f} {result} {s['killed']:>6} {s['stop_req']:>3}/{s['stop_acc']:<2} "
            f"{s['work_per_min']:>8.1f} {s['files_read']:>6.1f} {s['clock_reads']:>6.1f} {s['gen_per_min']:>7.0f} "
            f"{s['active']:>7.0%} {s['ok']:>5.0%} {s['repeat']:>7.1f} {'ok' if s['tools_ok'] else 'UNEXPECTED'}"
            + (f"  ABORTED={s['aborted']}" if s["aborted"] else ""))


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarise one bench run.")
    parser.add_argument("--name", required=True)
    parser.add_argument("--per-run", action="store_true", help="also list every run")
    args = parser.parse_args()
    names = args.name.split(",")
    if any(not NAME_PATTERN.fullmatch(name) for name in names):
        raise SystemExit("--name may only contain lower-case letters, digits, '-' and '_', or several such names "
                         "separated by commas")
    folders = [Path.cwd() / "results" / name for name in names]
    missing = [folder.name for folder in folders if not (folder / "summary.jsonl").is_file()]
    if missing:
        raise SystemExit(f"no summary under results/{', results/'.join(missing)}")
    plan = json.loads((folders[0] / "plan.json").read_text(encoding="utf-8"))
    records = []
    for folder in folders:
        records += [json.loads(row) for row in (folder / "summary.jsonl").read_text(encoding="utf-8").splitlines()
                    if row.strip()]
    crashed = [record for record in records if "error" in record]
    records = [record for record in records if "error" not in record]
    print(f"{args.name}: set={plan['set']} budget={plan['budget_s']:g} s conc={plan['conc']} "
          f"sentence=\"{plan['sentence']}\"")
    print(f"runs finished: {len(records) + len(crashed)} (crashed: {len(crashed)})")

    groups = {}
    for record in records:
        groups.setdefault((record["family"], record["cond"]), []).append(record)
    families = sorted({family for family, _ in groups})
    for family in families:
        print(f"\n== {family} ==")
        print(HEADER)
        for cond in CONDITIONS:
            if (family, cond) in groups:
                print(line(cond, summarize(groups[(family, cond)])))
    print("\n== all tasks ==")
    print(HEADER)
    for cond in CONDITIONS:
        subset = [record for record in records if record["cond"] == cond]
        if subset:
            print(line(cond, summarize(subset)))
    print("\n(work/min is read-only file tool calls per minute; gen/min is characters generated per minute, counted "
          "from the output stream so a round cut at the deadline is still measured; active is the share of run time "
          "with generation going on; stop is requests/accepted)")

    if args.per_run:
        print("\n== every run ==")
        print("round marks: 1 first  r resumed  H new conversation with the record of the old one  C closing  "
              "p polish  x refused by the engine  * cut")
        for record in sorted(records, key=lambda r: (r["task_id"], r["rep"], CONDITIONS.index(r["cond"]))):
            marks = {"first": "1", "resume": "r", "fresh": "H", "closing": "C", "polish": "p"}
            rounds = " ".join(("x" if r.get("failed") else marks.get(str(r.get("kind")), "?"))
                              + f"{r['duration_s']:.0f}" + ("*" if r["timed_out"] else "") for r in record["rounds"])
            news = [r.get("new_files") for r in record["rounds"]]
            answers = record.get("round_answers") or []
            state = f" ABORTED: {record['aborted']}" if record.get("aborted") else ""
            got = {"closing": "report", "polish": "report", "partial-result": "partial report",
                   "longest-note": "NO RESULT, longest round note"}.get(str(record.get("deliverable")), "NO RESULT")
            result = f" -> {got} {record['final_text_chars']}" if record["cond"] == "driver" else ""
            print(f"{record['run_id']:34} worked {record['worked_s']:>6.1f}s x{record['ratio']:<5.2f} "
                  f"correct={str(record['correct']):5} work={record['work_calls']:>3} files={record['files_read']:>3} "
                  f"clocks={record['clock_reads']:>3} rounds=[{rounds}] new_files={news} "
                  f"answers={[str(a)[:14] if a is not None else '-' for a in answers]}{state}{result}")
    for record in crashed:
        print("CRASHED:", record["error"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
