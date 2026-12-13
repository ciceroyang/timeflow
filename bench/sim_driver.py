"""Run the timeflow driver against a simulated engine, without the real agent.

The driver's loop lives in run_one, which starts one process per round. Here Round and the clock are replaced:
a round takes simulated time and its event stream has the shape the real CLI prints. The simulated engine
keeps a context per conversation, grows it with what a round reads, and refuses a request the way the local
one does once a conversation is too long.

Run from the timeflow directory:

    python -I -X utf8 bench/sim_driver.py

Standard library only.
"""
from __future__ import annotations

import itertools
import json
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_bench  # noqa: E402

REFUSE_ABOVE = 70_000  # the simulated engine refuses a request whose conversation holds more tokens
ERROR = ("[API Error: 400 the engine rejected this request. Check /health for what this build supports, and that "
         "the prompt fits the context; the context is shared by concurrent requests, so it may also be full right "
         "now (retry later).]")
STEP_S, NOTE_S, RESULT_S = 20.0, 30.0, 60.0


class Clock:
    """A clock the simulation moves itself: sleeping advances it and nothing waits."""

    def __init__(self, start: float):
        self.now = start

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += max(0.0, seconds)


class Engine:
    """What the conversations hold, and which requests are refused."""

    def __init__(self, refuse_at: frozenset = frozenset(), always: bool = False, flat: float = 0.0,
                 slow_result: float = 0.0):
        self.context: dict[str, int] = {}  # conversation -> tokens its next request carries
        self.refuse_at, self.always, self.files = refuse_at, always, 0
        self.flat = flat  # if set, every working round takes this long whatever its step budget
        self.slow_result = slow_result  # if set, a result round takes this long and overruns its time

    def ask(self, session: str, growth: int, index: int) -> bool:
        held = self.context.get(session, 1000)
        if self.always or index in self.refuse_at or held > REFUSE_ABOVE:
            return False
        self.context[session] = held + growth
        return True


def simulate(task: dict, budget: float, cap: int, engine: Engine) -> dict:
    """One driver run on the simulated engine; returns its record."""

    class FakeRound:
        def __init__(self, index, entry, extra, prompt, cwd, env, hard_deadline, run_dir, safe=True):
            self.index, self.kind, self.steps = index, "?", 0
            self.failed, self.new_conv, self.timed_out, self.exit_code = False, False, False, 0
            self.start = clock.time()
            key = "--session-id" if "--session-id" in extra else "--resume"
            session = extra[extra.index(key) + 1]
            final = prompt.startswith("[timeflow driver | final round")
            found = re.search(r"at most (\d+) new steps", prompt.split("\n{record}")[0])
            closed_task = task.get("answer_rule") == "normalized-exact"
            attempts = 0 if final else int(found.group(1)) if found else 0
            reads = 0 if closed_task else attempts  # a closed task has no file to read
            self.items = []

            def at(seconds: float, event: dict) -> None:
                self.items.append({"t": round(seconds, 3), "e": event})

            def delta(at_s: float, text: str) -> None:
                at(at_s, {"type": "stream_event", "event": {"type": "content_block_delta", "index": 0,
                                                            "delta": {"type": "text_delta", "text": text}}})

            def assistant(at_s: float, blocks: list, held: int) -> None:
                at(at_s, {"type": "assistant", "message": {"role": "assistant", "content": blocks,
                                                           "usage": {"input_tokens": held, "output_tokens": 40}}})

            def result(error: bool, at_s: float) -> dict:
                event = {"type": "result", "subtype": "error_during_execution" if error else "success",
                         "is_error": error, "num_turns": attempts + 1, "permission_denials": [],
                         "usage": {"input_tokens": 500 * attempts, "output_tokens": 300 * attempts}}
                if error:
                    event["error"] = {"message": ERROR}
                    event["usage"] = {}
                return {"t": round(at_s, 3), "e": event}

            at(3.4, {"type": "system", "subtype": "init", "session_id": session,
                     "tools": sorted(run_bench.CORE_EXPECTED), "mcp_servers": []})
            held = engine.context.get(session, 1000)
            closing = []
            if not engine.ask(session, 500 + (2000 if reads else 3000) * attempts + len(prompt) // 3, index):
                delta(4.2, ERROR)
                at(4.2, {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": ERROR}],
                                                           "usage": {"input_tokens": 0, "output_tokens": 0}}})
                self.duration, closing = 5.0, [result(True, 4.2)]
            else:
                now, names = 8.0, []
                for _ in range(reads):
                    delta(now, "thinking " * 20)
                    engine.files += 1
                    names.append(f"src/file_{engine.files:02d}.mjs" if engine.files % 5 else "src/file_01.mjs")
                    now += STEP_S / 2
                    assistant(now, [{"type": "tool_use", "name": "read_file", "input": {"file_path": names[-1]}}], held)
                    now += STEP_S / 2
                    at(now, {"type": "user", "message": {"role": "user", "content": [
                        {"type": "tool_result", "content": "export const x = 1;", "is_error": False}]}})
                length = RESULT_S if final else NOTE_S
                note = f"FINAL: {task['answer']}" if closed_task else (
                    f"**Round note**: read {', '.join(names) or 'nothing new'}. "
                    + "The gateway decides before the call is made. " * 16)
                delta(now + 1.0, note[: len(note) // 2])
                self.duration = now + length
                if final and engine.slow_result:
                    self.duration = engine.slow_result
                if engine.flat and not final:
                    self.duration = engine.flat
                delta(self.duration - 2.0, note[len(note) // 2:])
                closing = [result(False, self.duration)]
                final_text = {"t": round(self.duration - 1.0, 3), "e": {
                    "type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": note}],
                                                     "usage": {"input_tokens": held + 2000 * reads, "output_tokens": 40}}}}
                closing.insert(0, final_text)
            if self.start + self.duration > hard_deadline:  # cut at the backstop: the closing message is lost
                self.timed_out, self.duration = True, hard_deadline - self.start
                self.items = [item for item in self.items if item["t"] <= self.duration]
                delta(self.duration, "...")
            else:
                self.items += closing
            self.end = clock.time() + self.duration
            clock.sleep(self.duration)

        def events(self) -> list:
            return self.items

    clock = Clock(time.time() + 1e6)
    run_bench.Round, run_bench.time = FakeRound, clock
    with tempfile.TemporaryDirectory() as folder:
        return run_bench.run_one(dict(task=task, cond="driver", rep=1, budget_s=budget, ctx_cap=cap), "", {}, Path(folder))


def check(label: str, ok: bool, record: dict) -> bool:
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        print("    rounds:", [(r["kind"], r["duration_s"], "refused" if r["failed"] else "") for r in record["rounds"]])
        print("    worked", record["worked_s"], "ratio", record["ratio"], "aborted", record["aborted"],
              "deliverable", record["deliverable"], "max context", record["max_context_tokens"])
    return ok


def main() -> int:
    repo = json.loads((Path.cwd() / "bench/tasks_repo.json").read_text(encoding="utf-8"))["tasks"][0]
    closed = json.loads((Path.cwd() / "bench/tasks_closed.json").read_text(encoding="utf-8"))["tasks"][0]
    cap = int(run_bench.KV_POOL_TOKENS * run_bench.CTX_CAP_SHARE / 3)
    on_time = lambda record: 0.95 <= record["ratio"] <= 1.05
    from_result = lambda record: record["deliverable"] in ("closing", "polish")
    good = []
    print(f"context cap for three concurrent runs: {cap} tokens; the simulated engine refuses above {REFUSE_ABOVE}")

    print("1. the cap hands the conversation on before the engine refuses")
    record = simulate(repo, 1800, cap, Engine())
    good += [check("no round refused", record["failed_rounds"] == 0, record),
             check("handed on at least once", record["handoffs"] >= 1, record),
             check("never near the refusal threshold", record["max_context_tokens"] <= REFUSE_ABOVE, record),
             check("on time", on_time(record), record),
             check("the result comes from a result round", from_result(record), record)]

    print("2. without a cap the engine refuses; the driver retries once, then hands on")
    record = simulate(repo, 1800, 10 ** 9, Engine())
    streak = max((len(list(group)) for refused, group in itertools.groupby(
        (r["failed"] for r in record["rounds"])) if refused), default=0)
    good += [check("the engine refused", record["failed_rounds"] >= 2, record),
             check("never more than two refusals in a row", streak <= 2, record),
             check("handed on", record["handoffs"] >= 1, record),
             check("not aborted", record["aborted"] is None, record),
             check("on time", on_time(record), record),
             check("refusals cost under 5% of the run", record["failed_s"] / record["worked_s"] < 0.05, record),
             check("the result comes from a result round", from_result(record), record)]

    print("3. a refusal that is not about size is retried as it was")
    record = simulate(repo, 600, cap, Engine(refuse_at=frozenset({3, 5})))
    good += [check("two refusals, both retried", record["failed_rounds"] == 2, record),
             check("no hand-off for them", record["handoffs"] == 0, record),
             check("not aborted", record["aborted"] is None, record),
             check("on time", on_time(record), record)]

    print("4. an engine that refuses everything: the run is given up, not spun to the deadline")
    record = simulate(repo, 1800, cap, Engine(always=True))
    good += [check("aborted", record["aborted"] is not None, record),
             check("after five refusals", record["failed_rounds"] == 5, record),
             check("stopped right there", abs(record["worked_s"] - 125.0) < 2, record),
             check("no result claimed", record["deliverable"] is None, record)]

    print("5. a task without tools: the answer survives hand-offs")
    record = simulate(closed, 900, 9000, Engine())
    good += [check("no round refused", record["failed_rounds"] == 0, record),
             check("handed on at least once", record["handoffs"] >= 1, record),
             check("on time", on_time(record), record),
             check("the answer is right", record["correct"] is True, record)]

    def began_inside_tail(record: dict) -> bool:
        """Whether the first result round started with less than the tail left, where the run used to be ended."""
        first = next(r for r in record["rounds"] if r["kind"] in ("closing", "polish"))
        return record["budget_s"] - first["start_s"] <= run_bench.TAIL_FRACTION * record["budget_s"]

    print("6. a long budget: the tail is larger than the time held for the result, and the result is still written")
    record = simulate(repo, 2400, cap, Engine())
    good += [check("the result round began inside the tail", began_inside_tail(record), record),
             check("a result round took place", record["final_rounds"] >= 1, record),
             check("the result comes from a result round", from_result(record), record),
             check("on time", on_time(record), record)]

    print("7. a model that overruns every round: rounds are cut, and the result is still written")
    record = simulate(repo, 3000, cap, Engine(flat=200.0))
    good += [check("rounds were cut at the hold line", record["cut_rounds"] >= 1, record),
             check("the result round began inside the tail", began_inside_tail(record), record),
             check("a result round took place", record["final_rounds"] >= 1, record),
             check("the result comes from a result round", from_result(record), record),
             check("the result round was not cut", record["rounds"][-1]["kind"] in ("closing", "polish")
                   and not record["rounds"][-1]["timed_out"], record),
             check("on time", on_time(record), record)]

    print("8. a result round that overruns and is cut: what it had written is kept")
    record = simulate(repo, 1800, cap, Engine(slow_result=400.0))
    good += [check("the result round was cut", record["cut_rounds"] >= 1
                   and record["rounds"][-1]["timed_out"], record),
             check("the deliverable is the partial result", record["deliverable"] == "partial-result", record),
             check("it carries the first half of the result", record["final_text"].startswith(
                 "**Round note**: read"), record),
             check("on time", on_time(record), record)]

    print(f"\n{sum(good)}/{len(good)} checks passed")
    return 0 if all(good) else 1


if __name__ == "__main__":
    raise SystemExit(main())
