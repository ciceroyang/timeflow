"""timeflow as harness hooks: keep an agent working for a requested duration without restarting it.

qwen-code and Claude Code run a command before each tool call (PreToolUse) and again whenever the
agent tries to end its turn (Stop). A hook that exits with code 2 blocks the action and its stderr is
handed to the model as the reason. timeflow uses only those two points:

  tool   counts the tool calls of a round and blocks them once the round has used its step budget,
         so the round ends by itself with the model's own closing message;
  stop   refuses to let the session end while requested time remains, tells the model how much that
         is and how many steps the next round may have, and near the end asks for the full result
         instead of more work.

Nothing is restarted, so there is no resume latency and no closing message is lost at a cut.

It does not carry a long request, though: qwen-code ends the turn once a Stop hook has blocked continuation
`stopHookBlockingCap` times in a row, 8 by default and 10 at most ("Stop hook blocked continuation N consecutive
times; overriding and ending the turn."). A 300 s request on 2026-12-13 held for eight rounds and then ended at
200 s. Requests longer than about ten rounds need the driver in bench/run_bench.py, which starts a new round
itself and hands the record on to a new conversation.
Configuration comes from the environment of the hook command:
  TIMEFLOW_STATE_DIR    a directory for this run's state file (one run per directory)
  TIMEFLOW_BUDGET_S     the requested duration in seconds
  TIMEFLOW_LADDER       what useful further work means on this task (optional)
Usage inside a hook command: hooks.py tool | stop   (the hook event JSON arrives on stdin).
Standard library only.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

STEPS_PER_ROUND = 4  # tool calls a full round may take
TAIL_FRACTION = 0.05  # the session may end once less than this share of the budget remains
HOLD_FOR_RESULT_S = 60.0  # kept free for the round that writes the result
NOTE_S = 20.0  # time to write the short note that ends a working round
DEFAULT_STEP_S = 20.0
MIN_STEP_S = 8.0
NOTE = ("End your message with a short round note: two to four sentences on what you did in this round and "
        "what you found. Do not write out the full result yet.")


def budget() -> float:
    return float(os.environ["TIMEFLOW_BUDGET_S"])


def state_path() -> Path:
    return Path(os.environ["TIMEFLOW_STATE_DIR"]) / "state.json"


def load() -> dict:
    path = state_path()
    if not path.exists():
        return {"t0": time.time(), "round": 1, "round_start": time.time(), "steps": 0,
                "allowed": STEPS_PER_ROUND, "marks": [], "est_step": DEFAULT_STEP_S, "closing": False,
                "blocked_stops": 0, "blocked_tools": 0}
    return json.loads(path.read_text(encoding="utf-8"))


def save(state: dict) -> None:
    state_path().write_text(json.dumps(state), encoding="utf-8")


def refuse(reason: str) -> int:
    sys.stderr.write(reason)
    return 2


def tool(_event: dict) -> int:
    """PreToolUse: count the call, and block it when the round's step budget is used."""
    state = load()
    if state["closing"]:
        state["blocked_tools"] += 1
        save(state)
        return refuse("[timeflow] No new steps: the remaining time is for the result. Write it now and end your "
                      "message.")
    state["steps"] += 1
    state["marks"].append(time.time())
    if state["steps"] > state["allowed"]:
        state["blocked_tools"] += 1
        save(state)
        return refuse(f"[timeflow] This round's step budget of {state['allowed']} is used. Take no more tool calls "
                      "now. " + NOTE)
    save(state)
    return 0


def next_allowed(state: dict, remaining: float) -> int:
    """Steps the next round may take, from the time per step seen so far and the time that remains."""
    usable = remaining - HOLD_FOR_RESULT_S - NOTE_S - 8.0
    return min(STEPS_PER_ROUND, int(usable // state["est_step"]))


def stop(event: dict) -> int:
    """Stop: keep the session open while requested time remains."""
    state = load()
    total = budget()
    remaining = state["t0"] + total - time.time()
    if remaining <= TAIL_FRACTION * total:
        return 0  # the request is met: the session may end
    if state["steps"]:
        seen = (state["marks"][-1] - state["round_start"]) / state["steps"]
        state["est_step"] = max(MIN_STEP_S, 0.5 * state["est_step"] + 0.5 * seen)
    allowed = 0 if state["closing"] else max(0, next_allowed(state, remaining))
    if allowed == 0:
        state["closing"] = True
    state.update(round=state["round"] + 1, round_start=time.time(), steps=0, allowed=allowed, marks=[])
    state["blocked_stops"] += 1
    save(state)
    clock = f"[timeflow] {total - remaining:.0f} s of the requested {total:.0f} s are used and {remaining:.0f} s remain. "
    if state["closing"]:
        return refuse(clock + "That is not enough for new work. Take no more tool calls. Write your complete final "
                         "result now, in the format the task asked for, and end your message with it.")
    ladder = os.environ.get("TIMEFLOW_LADDER", "")
    return refuse(clock + f"The session may not end yet. This round, take at most {allowed} new steps "
                         f"(file reads or searches); after them take no more. {ladder} " + NOTE)


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in ("tool", "stop") or not os.environ.get("TIMEFLOW_STATE_DIR") \
            or not os.environ.get("TIMEFLOW_BUDGET_S"):
        sys.stderr.write("usage: hooks.py tool|stop, with TIMEFLOW_STATE_DIR and TIMEFLOW_BUDGET_S set\n")
        return 1
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        event = {}
    return tool(event) if argv[0] == "tool" else stop(event)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
