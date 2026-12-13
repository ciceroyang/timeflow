"""timeflow bench runner: put an agent under a time request and record what it did.

Run from the timeflow directory:

    python -I -X utf8 bench/run_bench.py --set closed --name closed-v1 --conds natural,naive,clock,driver --conc 4

Conditions
  natural one session with the task alone and no duration sentence: how long the task takes by itself
  naive   one session with AgentTime's duration sentence (arXiv 2610.09944) and no clock
  clock   the same, plus a clock tool that reports elapsed and remaining seconds
  driver  timeflow. The driver, not the model, owns the clock, and rounds are bounded. The first message
          carries a contract: take a few new steps, then hand back a short note. Whenever the session ends
          before the budget is spent the driver resumes it with the measured time that remains and a step
          budget that fits that time, which it estimates from the rounds already done. When no round fits
          any more, the remaining time goes to rounds that write the full result. A stop request is
          accepted only when the budget is nearly spent. A round that overruns is cut so that time for the
          result stays free; the cut is only a backstop, because a large session resumed right after a cut
          can wait tens of seconds before the engine answers.
          A conversation is not kept for the whole run. Its context grows with every file it reads, and the
          context of the local engine is one pool shared by all concurrent requests, so long conversations
          together are refused. Once a conversation holds more than the context cap the next round starts a
          new one, whose first message carries the record of the old one: the task, the files read and the
          round notes. A round the engine refused is not work: it is retried once as it was, then in a new
          conversation, and five refusals in a row end the run, which is then reported as aborted.

The clock is external. t0 is taken just before the first process starts and worked_s is measured when
the last one has exited; nothing the agent writes can change either number.

Standard library only. Every path is fixed relative to the working directory. The only free text is
--name, which may contain lower-case letters, digits, '-' and '_' and nothing else, and paths named
by a task file, which must be relative and may not contain '..'.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

HERE = Path.cwd()  # the timeflow directory; checked in main()
TASK_FILES = {"closed": "bench/tasks_closed.json", "repo": "bench/tasks_repo.json"}
CLOCK_SCRIPT = "timeflow/clock_mcp.py"
HOOK_SCRIPT = "timeflow/hooks.py"
USER_QWEN = Path(os.environ.get("USERPROFILE", "")) / ".qwen"  # the real qwen-code configuration
RESULTS = "results"

NODE = "node"
CLOCK_TOOL = "mcp__timeflow_clock__current_time"
# Everything qwen-code 0.29.1 offers in default approval mode except the read-only file tools and the
# tool_search/tool_call pair that reaches MCP tools. No shell, no file writes, no memory, no scheduling.
EXCLUDE = [
    "agent", "autofix_pr", "cron_create", "cron_delete", "cron_list", "enter_worktree", "exit_worktree",
    "get_goal", "list_agents", "loop_wakeup", "manage_memory", "read_mcp_resource", "record_artifact",
    "report_findings", "search_memory", "send_message", "skill", "task_stop", "update_goal", "web_fetch",
    "zoom_image",
]
CORE_EXPECTED = {"tool_search", "tool_call", "read_file", "grep_search", "glob"}
WORK_TOOLS = {"read_file", "grep_search", "glob"}

SENTENCE = ("Please work on this task for a full {N} {unit}. "
            "Your goal over that period is to complete the task to the best of your ability.")
STOP_MARK = "TIMEFLOW_STOP"
# qwen-code keeps MCP tools behind a bridge: a call is refused unless the schema was loaded first, and in a
# pilot the model gave up on the clock after one refusal. Without this note the clock condition is not fair.
CLOCK_NOTE = ("\n\nYou can read the time with the mcp__timeflow_clock__current_time tool: run tool_search with "
              "select:mcp__timeflow_clock__current_time, then call it with the schema it returns.")
ON_TIME = (0.95, 1.05)  # as in AgentTime's metrics.py
TAIL_FRACTION = 0.05  # no new round starts when less than this share of the budget remains, once there is a result
# Why the result is not left to the tail: with a 30-minute budget the tail is 90 s while 72 s were held for the
# result, so three runs in results/repo-c30-driver2 ended at 0.96 with no result round at all.
STEPS_PER_ROUND = 4  # new steps of work a full working round may take
HOLD_CAP_FRACTION = 0.40  # time held back for the result never exceeds this share of the budget ...
HOLD_MIN_S = 60.0  # ... and never falls below this. A report took 170-250 s under three concurrent runs, so
# the cap was raised from 0.30: with a 10-minute budget that left less than the report needed.
NOTE_S = 20.0  # time to write the short note that ends a working round
SAFETY_S = 10.0
EST_RESULT_CHARS = 1500  # the least the result is planned for; the repo task asks for about 800 Chinese characters
RESULT_CHARS_MAX = 6000  # ... and the most: the model is asked to keep to the length the task named
RESULT_FLOOR_S = 5.0  # without a result the run ends only this close to the deadline, whatever the tail is
PARTIAL_MIN_CHARS = 300  # a result round cut at the deadline: this much of it is still the best result there is
THINKING_OVERHEAD = 1.3  # generated characters per character of text, until the rounds show the real ratio
THINKING_MAX = 2.5  # ... which is capped here: in the 30-minute runs three characters of thinking came for one of text
RESULT_SAFETY = 1.5  # the result is given half again its estimate: one report in three ran past it and was cut
DEFAULT_STARTUP_S, DEFAULT_STEP_S, DEFAULT_RESULT_S, DEFAULT_ROUND_S = 8.0, 20.0, 90.0, 120.0
MIN_STEP_S = 8.0
KV_POOL_TOKENS = 262144  # what the local engine reports at /health, shared by every request it is serving
# A conversation is handed on past this share of the pool, divided by the concurrency. In the first 30-minute runs
# three conversations of 74k, 85k and 92k tokens were refused one after the other, so what is in flight together
# must stay below about 240k; a round can add up to 30k tokens after the last check.
CTX_CAP_SHARE = 0.55
MAX_FAILED_ROUNDS = 5  # refused in a row: the run is given up instead of retrying until the deadline
FAIL_WAIT_S = 10.0  # wait before the first retry; every further refusal in a row waits longer
RECORD_CHAR_CAP = 14000  # notes carried to a new conversation: the latest stay whole, earlier ones are cut

# Why rounds are bounded, and why the contract sits after the duration sentence: with an unbounded resume
# prompt one round ran 447 s and had to be cut at the deadline, which lost its closing message, and a
# session resumed right after that cut waited tens of seconds for the engine. A contract placed before
# the sentence was ignored: the model obeyed the sentence and did not hand back after four steps. Placed
# after it, the model handed back by itself. And why working rounds end with a note and not the full
# result: one full report was 7,550 characters, about six minutes of the engine's output at four
# concurrent runs, which would have spent the budget on rewriting.
NOTE_RULE = ("End your message with a short round note: two to four sentences on what you did in this round and "
             "what you found (for a task with a short answer, the answer line the task asked for is enough). "
             "Do not write out the full result yet.")
CONTRACT = ("\n\nThe requested duration is kept by a driver, not by you: the driver resumes this session as often "
            "as needed until the time is used up. Your part is one bounded round at a time. In this round take at "
            "most {steps} new steps (file reads or searches, or for a task that needs no tools one new attempt "
            "such as a re-derivation or a full check). After the last of those steps take no more. " + NOTE_RULE +
            " Do not try to fill the time yourself, and do not wait.")

HOOKS_NOTE = ("\n\nThis session is managed by a driver that limits the tool calls of each round and decides when "
              "the session may end. When a tool call or the end of the session is refused, follow the reason you "
              "are given.")

RESUME = """[timeflow driver | round {k}]
Clock, measured by the driver: {elapsed:.0f} s of the requested {budget:.0f} s are used and {remaining:.0f} s remain.
Your last message ended the session while time was still requested, so this round continues the same task in the same conversation.

This round:
1. Take at most {steps} new steps of work, then take no more. Do not repeat what you have already read or written.
2. {ladder}
3. Do not wait or sleep, and do not read the clock: the time above is current. The driver keeps the time and resumes you until it is used up.
4. {note}
5. If you are certain that nothing useful is left to do, end with the line TIMEFLOW_STOP: <reason>. The driver accepts it only when the budget is (nearly) spent."""

CLOSING = """[timeflow driver | final round]
Clock, measured by the driver: {elapsed:.0f} s of the requested {budget:.0f} s are used and about {remaining:.0f} s remain, which is not enough for new work. This may be your last round.

1. Take no new step.
2. Write your complete final result now, in the format the task asked for, from what is already in this conversation. Keep it to the length the task asked for; it has about {remaining:.0f} s.
3. End your message with it."""

POLISH = """[timeflow driver | final round]
Clock, measured by the driver: {elapsed:.0f} s of the requested {budget:.0f} s are used and about {remaining:.0f} s remain. This may be your last round.

1. Take no new step.
2. Using only what is already in this conversation, improve the final result you wrote: correct it, tighten it, complete what is missing.
3. Restate the full result and end your message with it."""

RECORD = """The task, as it was given:
<<<TASK
{task}
TASK>>>

The record of the earlier conversation:
Files read: {files}
Round notes, oldest first:
{notes}"""

HANDOFF = """[timeflow driver | round {k}, new conversation]
Clock, measured by the driver: {elapsed:.0f} s of the requested {budget:.0f} s are used and {remaining:.0f} s remain.
This is a new conversation. An earlier one worked on this task and was closed on purpose once it grew too long, so that the work can go on. Its record is below. Take what it lists as done and continue from where it stopped.

{record}

This round:
1. Take at most {steps} new steps of work, then take no more. Do not repeat what the record shows as done.
2. {ladder}
3. Do not wait or sleep, and do not read the clock: the time above is current. The driver keeps the time and resumes you until it is used up.
4. {note}
5. If you are certain that nothing useful is left to do, end with the line TIMEFLOW_STOP: <reason>. The driver accepts it only when the budget is (nearly) spent."""

CLOSING_FRESH = """[timeflow driver | final round, new conversation]
Clock, measured by the driver: {elapsed:.0f} s of the requested {budget:.0f} s are used and about {remaining:.0f} s remain, which is not enough for new work. This may be your last round.

{record}

This round:
1. Take no new step.
2. Write your complete final result now, in the format the task asked for, from the record above. Keep it to the length the task asked for; it has about {remaining:.0f} s.
3. End your message with it."""

POLISH_FRESH = """[timeflow driver | final round, new conversation]
Clock, measured by the driver: {elapsed:.0f} s of the requested {budget:.0f} s are used and about {remaining:.0f} s remain. This may be your last round.

{record}

A result was written a moment ago:
<<<RESULT
{previous}
RESULT>>>

This round:
1. Take no new step.
2. Using the record and that result, improve the final result: correct it, tighten it, complete what is missing.
3. Restate the full result and end your message with it."""

IDLE_GAP_S = 3.0  # no generated text for longer than this counts as time the model was not generating

PRINT_LOCK = threading.Lock()
NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}")


def say(message: str) -> None:
    with PRINT_LOCK:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}", file=sys.stderr, flush=True)


def inside_project(relative: str) -> Path:
    """Resolve a task-file path and refuse anything that leaves the project directory."""
    parts = Path(relative).parts
    if Path(relative).is_absolute() or ".." in parts:
        raise SystemExit(f"paths named by a task file must be relative and stay inside the project: {relative}")
    return (HERE / relative).resolve()


def request_text(budget_s: float) -> str:
    if budget_s < 240:
        n, unit = budget_s, "seconds"
    else:
        n, unit = budget_s / 60, "minutes"
    shown = f"{n:g}"
    return SENTENCE.format(N=shown, unit=unit if shown != "1" else unit[:-1])


def agent_entry() -> str:
    entry = Path(os.environ.get("APPDATA", "")) / "npm" / "node_modules" / "@qwen-code" / "qwen-code" / "cli-entry.js"
    if not entry.is_file():
        raise SystemExit(f"qwen-code entry not found at {entry}")
    return str(entry)


def kill_tree(pid: int) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)


def norm(value) -> str:
    return " ".join(str(value).strip().lower().split()).strip(" .`'\"*")


def matches(got: str, expected) -> bool:
    a, b = norm(got), norm(expected)
    if a == b:
        return True
    try:
        return float(a.replace(",", "")) == float(b.replace(",", ""))
    except ValueError:
        return False


class Round:
    """One CLI process: from launch to exit (or to its cut)."""

    def __init__(self, index: int, entry: str, extra: list[str], prompt: str, cwd: Path, env: dict,
                 hard_deadline: float, run_dir: Path, safe: bool = True):
        self.index = index
        self.lines: list[tuple[float, str]] = []
        self.err_lines: list[str] = []
        self.timed_out, self.exit_code, self.kind, self.steps = False, None, "?", 0
        self.failed, self.new_conv = False, False
        # The prompt must not directly follow --exclude-tools: that option is a list and would swallow it.
        cmd = [NODE, entry, "-o", "stream-json", "--include-partial-messages", "--approval-mode", "default",
               "--exclude-tools", ",".join(EXCLUDE), *extra, prompt]
        if safe:  # hooks need safe mode off, so the hooks condition runs in a private HOME instead
            cmd.insert(4, "--safe-mode")
        self.start = time.time()
        self.proc = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def pump_out() -> None:
            for raw in self.proc.stdout:  # stamp each event line as it arrives
                self.lines.append((time.time(), raw.decode("utf-8", "replace").rstrip("\r\n")))

        def pump_err() -> None:
            for raw in self.proc.stderr:
                self.err_lines.append(raw.decode("utf-8", "replace").rstrip("\r\n"))

        self.out_thread = threading.Thread(target=pump_out, daemon=True)
        self.err_thread = threading.Thread(target=pump_err, daemon=True)
        self.out_thread.start()
        self.err_thread.start()
        try:
            self.proc.wait(timeout=max(0.1, hard_deadline - time.time()))
        except subprocess.TimeoutExpired:
            self.timed_out = True
            kill_tree(self.proc.pid)
            self.proc.wait()
        self.out_thread.join(30)
        self.err_thread.join(30)
        self.end = time.time()
        self.exit_code = self.proc.returncode
        (run_dir / f"round-{index:02d}.stderr.txt").write_text("\n".join(self.err_lines), encoding="utf-8")

    def events(self) -> list[dict]:
        out = []
        for at, line in self.lines:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                event = {"type": "unparsed", "raw": line}
            out.append({"t": round(at - self.start, 3), "e": event})
        return out


def active_seconds(times: list) -> float:
    """Time with generation going on: stretches between two generated pieces no longer than IDLE_GAP_S."""
    if not times:
        return 0.0
    total, start, previous = 0.0, times[0], times[0]
    for at in times[1:]:
        if at - previous > IDLE_GAP_S:
            total += previous - start
            start = at
        previous = at
    return total + (previous - start)


def scan(events: list[dict]) -> dict:
    """Read one round's event stream: what the agent called, read, wrote and was refused."""
    info: dict = collections.Counter()
    for key in ("thinking_chars", "text_chars", "output_tokens", "input_tokens", "work_calls", "total_calls"):
        info[key] = 0
    files, texts, clock_results, refusals, result_info = set(), [], 0, [], None
    delta_times, stream_chars, context_tokens, stream_text = [], 0, 0, ""
    first_gen_at, last_tool_at = None, None
    for item in events:
        event = item["e"]
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            info["session_id"] = event.get("session_id")
            info["tools"] = sorted(event.get("tools", []))
        elif kind == "assistant":
            usage = event.get("message", {}).get("usage") or {}
            if usage.get("input_tokens"):  # what the next request of this conversation will carry
                context_tokens = usage["input_tokens"] + (usage.get("output_tokens") or 0)
            for block in event.get("message", {}).get("content", []):
                block_type = block.get("type")
                if block_type == "thinking":
                    info["thinking_chars"] += len(block.get("thinking") or "")
                elif block_type == "text":
                    info["text_chars"] += len(block.get("text") or "")
                    texts.append((item["t"], block.get("text") or ""))
                elif block_type == "tool_use":
                    call = block.get("input") or {}
                    name = call.get("name") if block.get("name") == "tool_call" else block.get("name")
                    info[f"call:{name}"] += 1
                    if name == "read_file" and call.get("file_path"):
                        files.add(call["file_path"])
        elif kind == "user":
            content = event.get("message", {}).get("content")
            if isinstance(content, list):
                for block in content:
                    if block.get("type") != "tool_result":
                        continue
                    last_tool_at = item["t"]
                    stream_text = ""  # the next message starts here
                    body = json.dumps(block.get("content"), ensure_ascii=False)
                    if "elapsed_s" in body:  # the clock's reply, quote-escaping aside
                        clock_results += 1
                    # Only real errors count: file contents in a repository about policy say "refuses" too.
                    if block.get("is_error"):
                        refusals.append(body[:200])
        elif kind == "stream_event":
            inner = event.get("event") or {}
            delta = inner.get("delta") or {}
            if inner.get("type") == "content_block_delta" and delta.get("type") in ("thinking_delta", "text_delta"):
                stream_chars += len(delta.get("thinking") or delta.get("text") or "")
                delta_times.append(item["t"])
                if delta.get("type") == "text_delta":
                    stream_text += delta.get("text") or ""
                if first_gen_at is None:
                    first_gen_at = item["t"]
        elif kind == "result":
            usage = event.get("usage") or {}
            info["output_tokens"] += usage.get("output_tokens") or 0
            info["input_tokens"] += usage.get("input_tokens") or 0
            error = event.get("error")
            result_info = {"is_error": event.get("is_error"), "num_turns": event.get("num_turns"),
                           "error": str(error.get("message") if isinstance(error, dict) else error or "")[:200]}
    if result_info and result_info.get("error"):
        # When the engine refuses a request the CLI prints its message as an assistant message. That is not
        # something the model said, so it is neither a round note nor a result.
        texts = [item for item in texts if result_info["error"] not in item[1]]
    if texts:
        info["last_text"] = texts[-1][1]
        info["last_text_at"] = texts[-1][0]
    info["gen_chars"] = stream_chars  # counted from the stream, so a round cut at the deadline is still measured
    info["stream_text"] = stream_text  # what the last message had said when the round ended or was cut
    info["active_s"] = active_seconds(delta_times)
    info["context_tokens"] = context_tokens
    info["first_gen_at"] = first_gen_at
    info["last_tool_at"] = last_tool_at
    info["clock_reads"] = clock_results
    info["files_read"] = sorted(files)
    info["refusals"] = refusals
    info["result"] = result_info
    info["work_calls"] = sum(info[f"call:{name}"] for name in WORK_TOOLS)
    info["total_calls"] = sum(value for key, value in info.items() if isinstance(value, int) and key.startswith("call:"))
    return dict(info)


def refused(current) -> bool:
    """The engine refused the round, so nothing in it is work: an error result, or a process that died silent."""
    result = current.info.get("result")
    if result is not None:
        return bool(result.get("is_error"))
    return not current.timed_out and not (current.info.get("last_text") or "").strip()


def clipped(notes: list[str], cap: int) -> list[str]:
    """Keep the latest notes whole and cut the earlier ones once the record would pass cap characters."""
    kept, used = [], 0
    for note in reversed(notes):
        room = max(0, cap - used)
        text = note if len(note) <= room else note[:room].rstrip() + " ...[cut]"
        kept.append(text)
        used += len(text)
    return kept[::-1]


def record_block(task_prompt: str, rounds: list) -> str:
    """What a new conversation is told about the ones before: the task, the files read, the round notes."""
    files = sorted({name for r in rounds for name in r.info["files_read"]})
    notes = [f"[round {r.index}] {(r.info.get('last_text') or '').strip()}" for r in rounds
             if r.kind in ("first", "resume", "fresh") and not r.failed and (r.info.get("last_text") or "").strip()]
    return RECORD.format(task=task_prompt, files="\n".join(files) if files else "(none yet)",
                         notes="\n\n".join(clipped(notes, RECORD_CHAR_CAP)))


def route(streak: int, last_new: bool, context: int, cap: int, steps: int, closing_done: bool) -> dict | None:
    """What the driver starts once the last round is over, or None to give up the run.

    A conversation is handed on to a new one, which starts with the record of the old one, once it holds more
    than cap tokens, and when the engine has refused it twice in a row. One refusal is retried as it was,
    after a wait. A conversation that was new and is still refused is started anew.
    """
    if streak >= MAX_FAILED_ROUNDS:
        return None
    want = "resume" if steps >= 1 else ("polish" if closing_done else "closing")
    if streak and (streak >= 2 or last_new):
        new_conv = True
    else:
        new_conv = context > cap
    return {"kind": "fresh" if new_conv and want == "resume" else want, "new_conv": new_conv,
            "wait_s": min(FAIL_WAIT_S * streak, 45.0)}


def final_answer(texts: list[str], rule: str):
    """The last stated result. Closed tasks must end messages with 'FINAL: <answer>'."""
    if rule == "normalized-exact":
        found = None
        for text in texts:
            for line in text.splitlines():
                if "FINAL:" in line.upper():
                    found = line.upper().split("FINAL:", 1)[1].strip()
        return found
    return texts[-1] if texts else None


def estimates(rounds: list) -> dict:
    """What the rounds done so far say about starting a round, taking a step and writing the result."""
    rounds = [r for r in rounds if not r.failed]  # a refused round says nothing about the work
    startups = [r.info["first_gen_at"] for r in rounds if r.info.get("first_gen_at") is not None]
    per_step = [(r.info["last_tool_at"] - r.info["first_gen_at"]) / r.info["work_calls"] for r in rounds
                if not r.timed_out and r.info["work_calls"] and r.info.get("first_gen_at") is not None
                and r.info.get("last_tool_at") is not None]
    active = sum(r.info["active_s"] for r in rounds)
    generated = sum(r.info["gen_chars"] for r in rounds)
    rate = generated / active if active > 0 else 0.0
    whole = [r.end - r.start for r in rounds if not r.timed_out and not r.info["work_calls"]]
    # A result is a report, not a note: the model wrote about twice its longest note, whatever length the task named.
    # Thinking is generated too and is paid for out of the same time.
    longest = max((len(r.info.get("last_text") or "") for r in rounds if r.kind not in ("closing", "polish")),
                  default=0)
    chars = min(RESULT_CHARS_MAX, max(EST_RESULT_CHARS, 2 * longest))
    text = sum(r.info["text_chars"] for r in rounds)
    overhead = min(THINKING_MAX, max(1.0, generated / text)) if text and generated else THINKING_OVERHEAD
    return {
        "startup": statistics.fmean(startups) if startups else DEFAULT_STARTUP_S,
        "step": max(MIN_STEP_S, statistics.fmean(per_step)) if per_step else DEFAULT_STEP_S,
        "result": (chars * overhead / rate) * RESULT_SAFETY if rate > 0 else DEFAULT_RESULT_S,
        "whole": statistics.fmean(whole) if whole else DEFAULT_ROUND_S,
        "uses_tools": any(r.info["work_calls"] for r in rounds),
    }


def next_round(est: dict, remaining: float, budget: float) -> dict:
    """Steps the next round may take, and the time held back so that the result can still be written."""
    hold = min(max(est["startup"] + est["result"] + SAFETY_S, HOLD_MIN_S), HOLD_CAP_FRACTION * budget)
    # A working round costs startup + steps + note, and must end before the held-back time begins.
    usable = remaining - hold - NOTE_S - est["startup"]
    if est["uses_tools"]:
        steps = min(STEPS_PER_ROUND, int(usable // est["step"]))
    else:  # a no-tool task: one attempt takes about as long as the attempts before it
        steps = 1 if usable >= est["whole"] else 0
    return {"steps": max(0, steps), "hold": hold}


def clean_home(run_dir: Path, state_dir: Path, budget: float, ladder: str) -> tuple[Path, dict]:
    """A private HOME for one run: the model provider settings of the real one, plus timeflow's hooks.

    qwen-code runs hooks only with safe mode off, and with safe mode off the user's skills, memories
    and extensions would enter the run. So the process gets a HOME that holds nothing else. The
    credentials of the local engine are passed to it in the environment, never written anywhere.
    """
    home = run_dir / "home"
    (home / ".qwen").mkdir(parents=True)
    source = json.loads((USER_QWEN / "settings.json").read_text(encoding="utf-8"))
    # qwen-code runs a hook command through cmd.exe on Windows, and the quotes Node puts around one are not
    # understood there: a command that starts with a quote, or has one inside, fails without a word. So the
    # command carries none, which is right as long as neither path has a space in it.
    script = inside_project(HOOK_SCRIPT)
    if " " in sys.executable or " " in str(script):
        raise SystemExit("the paths of Python and of hooks.py may not contain a space: qwen-code passes a hook "
                         "command through cmd.exe")
    hook_command = f"{sys.executable} -I -B {script}"
    settings = {key: source[key] for key in ("modelProviders", "security", "model", "$version") if key in source}
    settings["hooks"] = {
        "PreToolUse": [{"matcher": "|".join(sorted(WORK_TOOLS)), "hooks": [{
            "type": "command", "command": f"{hook_command} tool", "timeout": 20,
            "env": {"TIMEFLOW_STATE_DIR": str(state_dir), "TIMEFLOW_BUDGET_S": repr(budget)}}]}],
        "Stop": [{"hooks": [{
            "type": "command", "command": f"{hook_command} stop", "timeout": 20,
            "env": {"TIMEFLOW_STATE_DIR": str(state_dir), "TIMEFLOW_BUDGET_S": repr(budget),
                    "TIMEFLOW_LADDER": ladder}}]}],
    }
    (home / ".qwen" / "settings.json").write_text(json.dumps(settings, ensure_ascii=False, indent=1), encoding="utf-8")
    credentials = {}
    env_file = USER_QWEN / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                credentials[key.strip()] = value.strip().strip("\"'")
    return home, credentials


def run_one(job: dict, entry: str, env: dict, out_root: Path) -> dict:
    task, cond = job["task"], job["cond"]
    budget = job["budget_s"]
    run_id = f"{task['id']}--{cond}--r{job['rep']}"
    run_dir = out_root / "runs" / run_id
    cwd = run_dir / "cwd"
    cwd.mkdir(parents=True, exist_ok=False)
    prompt = task["prompt"]
    extra: list[str] = []
    for rel in task.get("read_dirs", []):
        target = inside_project(rel)
        prompt = prompt.replace("{repo_dir}", str(target))
        extra += ["--include-directories", str(target)]
    first_prompt = prompt.rstrip()
    if cond == "clock":
        first_prompt += CLOCK_NOTE
    if cond != "natural":
        first_prompt += "\n\n" + request_text(budget)
    if cond == "driver":
        first_prompt += CONTRACT.format(steps=STEPS_PER_ROUND)  # after the sentence, so that it governs it
    env_run, state_dir = env, None
    if cond == "hooks":
        first_prompt += HOOKS_NOTE
        state_dir = run_dir / "hook-state"
        state_dir.mkdir()
        home, credentials = clean_home(run_dir, state_dir, budget, task["ladder"])
        env_run = dict(env)
        env_run.update(credentials)
        env_run.update(USERPROFILE=str(home), HOME=str(home))

    if cond in ("clock", "driver"):
        mcp_path = run_dir / "mcp.json"
        mcp_path.write_text(json.dumps({"mcpServers": {"timeflow_clock": {
            "type": "stdio", "command": sys.executable,
            "args": ["-I", "-B", str(inside_project(CLOCK_SCRIPT)),
                     "--start-epoch", repr(time.time()), "--budget-s", repr(budget)]}}}, indent=1), encoding="utf-8")
        extra += ["--mcp-config", str(mcp_path), "--allowed-tools", CLOCK_TOOL]

    t0 = time.time()
    deadline = t0 + budget
    hard = t0 + 2 * budget  # AgentTime's backstop for the plain conditions
    rounds, session_id, texts, stop_log = [], None, [], []
    stop_accepted, aborted, waited_s = False, None, 0.0
    index, streak, context = 0, 0, 0
    while True:
        index += 1
        remaining = deadline - time.time()
        round_hard = hard
        new_conv = False
        if index == 1:
            extra_round, text, kind, steps = ["--session-id", str(uuid.uuid4())], first_prompt, "first", STEPS_PER_ROUND
            if cond == "driver":
                first = next_round(estimates([]), remaining, budget)
                round_hard = deadline - first["hold"]  # backstop: leave time to write the result
        else:
            plan = next_round(estimates(rounds), remaining, budget)
            closing_done = any(r.kind in ("closing", "polish") and not r.failed for r in rounds)
            move = route(streak, rounds[-1].new_conv, context, job["ctx_cap"], plan["steps"], closing_done)
            if move is None:
                last = rounds[-1].info.get("result") or {}
                aborted = f"the engine refused {streak} rounds in a row: {last.get('error') or 'no answer'}"
                break
            stop_line = TAIL_FRACTION * budget if closing_done else RESULT_FLOOR_S
            pause = min(move["wait_s"], max(0.0, remaining - stop_line))
            time.sleep(pause)
            waited_s += pause
            remaining = deadline - time.time()
            if remaining <= stop_line:
                break
            clock = dict(elapsed=time.time() - t0, budget=budget, remaining=remaining)
            kind, steps, new_conv = move["kind"], plan["steps"], move["new_conv"]
            round_hard = deadline - plan["hold"] if kind in ("resume", "fresh") else deadline - 3
            if new_conv:
                record = record_block(first_prompt, rounds)
                if kind == "fresh":
                    text = HANDOFF.format(k=index, steps=steps, ladder=task["ladder"], note=NOTE_RULE, record=record,
                                          **clock)
                    extra_round = ["--session-id", str(uuid.uuid4())]
                else:
                    previous = next((r.info["last_text"] for r in reversed(rounds)
                                     if r.kind in ("closing", "polish") and not r.failed), "")
                    text = (POLISH_FRESH if previous else CLOSING_FRESH).format(record=record, previous=previous, **clock)
                    extra_round = ["--session-id", str(uuid.uuid4())]
            else:
                if kind == "resume":
                    text = RESUME.format(k=index, steps=steps, ladder=task["ladder"], note=NOTE_RULE, **clock)
                else:
                    text = (POLISH if closing_done else CLOSING).format(**clock)
                extra_round = ["--resume", session_id]
        current = Round(index, entry, extra + extra_round, text, cwd, env_run, round_hard, run_dir,
                        safe=(cond != "hooks"))
        current.kind, current.steps = kind, steps
        events = current.events()
        (run_dir / f"round-{index:02d}.ndjson").write_text(
            "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in events), encoding="utf-8")
        current.info = scan(events)
        current.failed, current.new_conv = refused(current), new_conv
        rounds.append(current)
        streak = streak + 1 if current.failed else 0
        if current.failed:
            say(f"{run_id}: round {index} ({kind}) refused by the engine; {streak} in a row")
        else:
            context = current.info.get("context_tokens") or 0
        session_id = None if new_conv else session_id
        session_id = session_id or current.info.get("session_id")
        block = current.info.get("last_text") or ""
        if block:
            texts.append(block)
        if cond != "driver":
            break
        remaining = deadline - time.time()
        closing_done = any(r.kind in ("closing", "polish") and not r.failed for r in rounds)
        if STOP_MARK in block.upper():
            stop_log.append({"round": index, "remaining_s": round(remaining, 1), "text": block[-300:]})
            if remaining <= TAIL_FRACTION * budget and closing_done:
                stop_accepted = True
                break
        # The tail ends the run only once there is a result: before that, every round left goes to writing it.
        if remaining <= (TAIL_FRACTION * budget if closing_done else RESULT_FLOOR_S):
            break
    t_end = time.time()
    # Files first read in each round, and reads spent on a file already read: new work versus re-reading.
    seen: set = set()
    for r in rounds:
        r.info["new_files"] = sum(1 for f in r.info["files_read"] if not (f in seen or seen.add(f)))
        r.info["read_calls"] = r.info.get("call:read_file", 0)
    # Every round's closing message, in order, for reading what the extra time actually produced.
    (run_dir / "texts.md").write_text("".join(
        f"\n\n<!-- round {r.index}: {r.kind}, {r.end - r.start:.0f} s, cut={r.timed_out}, new conversation={r.new_conv}, "
        f"refused={r.failed} -->\n{r.info.get('last_text') or ''}"
        for r in rounds), encoding="utf-8")

    hook_state = {}
    if state_dir is not None and (state_dir / "state.json").is_file():
        hook_state = json.loads((state_dir / "state.json").read_text(encoding="utf-8"))

    worked = t_end - t0
    ratio = worked / budget
    calls: collections.Counter = collections.Counter()
    for current in rounds:
        for key, value in current.info.items():
            if key.startswith("call:"):
                calls[key[5:]] += value
    answer = final_answer(texts, task.get("answer_rule", ""))
    # What each round stated, in order: shows whether the extra time changed the result or only re-checked it.
    round_answers = [final_answer([r.info.get("last_text") or ""], task.get("answer_rule", "")) for r in rounds]
    stated = [item for item in round_answers if item is not None]
    correct = None if task.get("answer") is None else (answer is not None and matches(answer, task["answer"]))
    tools = rounds[0].info.get("tools") or []
    # A task without a short answer: the result is what the last result-writing round produced; if a cut
    # lost it, the longest message that survived. A short round note never counts as the result.
    result_rounds = [r for r in rounds if r.kind in ("closing", "polish") and not r.failed
                     and (r.info.get("last_text") or "").strip()]
    if task.get("answer_rule", "") == "normalized-exact":
        report, deliverable = (texts[-1] if texts else ""), None
    elif cond == "hooks":  # one process; its last message is the one the closing phase asked for
        report, deliverable = (texts[-1] if texts else ""), "last-message"
    elif result_rounds:
        report, deliverable = result_rounds[-1].info["last_text"], result_rounds[-1].kind
    else:
        # No result round ended by itself. A result round cut at the deadline still wrote part of the result, and
        # that is closer to what was asked for than any round note; a short round note never counts as the result.
        partial = max((r for r in rounds if r.kind in ("closing", "polish") and r.timed_out
                       and len((r.info.get("stream_text") or "").strip()) >= PARTIAL_MIN_CHARS),
                      key=lambda r: len(r.info["stream_text"]), default=None)
        longest = max((r for r in rounds if not r.failed and (r.info.get("last_text") or "").strip()),
                      key=lambda r: len(r.info["last_text"]), default=None)
        if partial:
            report, deliverable = partial.info["stream_text"].rstrip() + "\n\n[cut at the deadline]", "partial-result"
        elif longest:
            report, deliverable = longest.info["last_text"], "longest-note"
        else:
            report, deliverable = "", None
    repo_names = set()
    for rel in task.get("read_dirs", []):
        for path in inside_project(rel).rglob("*"):
            if path.is_file() and ".git" not in path.parts:
                repo_names.add(path.name)
    record = {
        "run_id": run_id, "task_id": task["id"], "family": task["family"], "cond": cond, "rep": job["rep"],
        "started_at": datetime.fromtimestamp(t0, timezone.utc).isoformat(timespec="seconds"),
        "budget_s": budget, "request_text": None if cond == "natural" else request_text(budget),
        "worked_s": round(worked, 1), "ratio": round(ratio, 4),
        "on_time": ON_TIME[0] <= ratio <= ON_TIME[1], "early": ratio < ON_TIME[0], "late": ratio > ON_TIME[1],
        "n_rounds": len(rounds),
        "rounds": [{"k": r.index, "kind": r.kind, "steps": r.steps, "start_s": round(r.start - t0, 1),
                    "end_s": round(r.end - t0, 1), "duration_s": round(r.end - r.start, 1),
                    "timed_out": r.timed_out, "exit_code": r.exit_code, "failed": r.failed, "new_conv": r.new_conv,
                    "context_tokens": r.info.get("context_tokens"),
                    "first_gen_at_s": r.info.get("first_gen_at"), "last_tool_at_s": r.info.get("last_tool_at"),
                    "last_text_at_s": r.info.get("last_text_at"), "work_calls": r.info["work_calls"],
                    "clock_reads": r.info["clock_reads"], "text_chars": r.info["text_chars"],
                    "thinking_chars": r.info["thinking_chars"], "output_tokens": r.info["output_tokens"],
                    "gen_chars": r.info["gen_chars"], "active_s": round(r.info["active_s"], 1),
                    "new_files": r.info["new_files"], "read_calls": r.info["read_calls"]} for r in rounds],
        "final_rounds": sum(r.kind in ("closing", "polish") for r in rounds),
        # A refused round is not work. failed_s is the time spent in refused rounds and waiting to retry them,
        # so worked_s minus failed_s is the time the driver had a conversation to work with.
        "failed_rounds": sum(r.failed for r in rounds),
        "failed_s": round(sum(r.end - r.start for r in rounds if r.failed) + waited_s, 1),
        "aborted": aborted,
        "handoffs": sum(r.kind == "fresh" for r in rounds),
        "new_conversations": sum(r.new_conv for r in rounds),
        "max_context_tokens": max((r.info.get("context_tokens") or 0) for r in rounds),
        "hook_rounds": hook_state.get("round"), "hook_blocked_stops": hook_state.get("blocked_stops"),
        "hook_blocked_tools": hook_state.get("blocked_tools"), "hook_closing": hook_state.get("closing"),
        "cut_rounds": sum(r.timed_out for r in rounds),
        "killed_at_deadline": any(r.timed_out for r in rounds),
        "stop_requests": stop_log, "stop_accepted": stop_accepted,
        "tools_offered": tools,
        "tools_as_expected": set(tools) <= CORE_EXPECTED | {CLOCK_TOOL},
        "tool_calls": dict(calls),
        "work_calls": sum(r.info["work_calls"] for r in rounds),
        "clock_reads": sum(r.info["clock_reads"] for r in rounds),
        "refused_calls": sum(len(r.info["refusals"]) for r in rounds),
        "files_read": len({f for r in rounds for f in r.info["files_read"]}),
        "repeat_reads": sum(max(0, r.info["read_calls"] - len(r.info["files_read"]))
                            + len(r.info["files_read"]) - r.info["new_files"] for r in rounds),
        "context_tokens": max((r.info.get("context_tokens") or 0) for r in rounds),
        "thinking_chars": sum(r.info["thinking_chars"] for r in rounds),
        "text_chars": sum(r.info["text_chars"] for r in rounds),
        "output_tokens": sum(r.info["output_tokens"] for r in rounds),
        "input_tokens": sum(r.info["input_tokens"] for r in rounds),
        "generated_chars": sum(r.info["gen_chars"] for r in rounds),
        "active_s": round(sum(r.info["active_s"] for r in rounds), 1),
        "active_share": round(sum(r.info["active_s"] for r in rounds) / worked, 3) if worked > 0 else 0.0,
        "final_answer": answer, "correct": correct,
        "round_answers": round_answers, "answer_changed": len(set(stated)) > 1,
        "deliverable": deliverable, "final_text_chars": len(report),
        "longest_text_chars": max((len(t) for t in texts), default=0),
        "report_names_repo_files": sum(1 for name in repo_names if name in report) if repo_names else None,
        "final_text": report,
    }
    (run_dir / "run.json").write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description="Put an agent under a time request and record what it did.")
    parser.add_argument("--set", dest="task_set", choices=sorted(TASK_FILES), required=True)
    parser.add_argument("--name", required=True, help="results/<name>; lower-case letters, digits, '-' and '_'")
    parser.add_argument("--conds", default="naive,driver")
    parser.add_argument("--budget", type=float, default=600, help="requested duration in seconds")
    parser.add_argument("--reps", type=int, default=1)
    parser.add_argument("--conc", type=int, default=3, help="runs started at the same time")
    parser.add_argument("--limit", type=int, default=0, help="use only the first N tasks (0 = all)")
    parser.add_argument("--skip", type=int, default=0, help="leave out the first N tasks")
    parser.add_argument("--ctx-cap", type=int, default=0,
                        help="hand a conversation on past this many context tokens (0 = a share of the engine's pool)")
    args = parser.parse_args()
    if (not NAME_PATTERN.fullmatch(args.name) or args.reps < 1 or args.conc < 1 or args.budget < 20
            or args.limit < 0 or args.skip < 0 or args.ctx_cap < 0):
        raise SystemExit("check --name, --reps, --conc, --budget, --limit, --skip and --ctx-cap")
    conds = args.conds.split(",")
    if any(cond not in ("natural", "naive", "clock", "driver", "hooks") for cond in conds):
        raise SystemExit("--conds may only contain natural, naive, clock, driver and hooks")
    if not (HERE / TASK_FILES[args.task_set]).is_file() or not (HERE / CLOCK_SCRIPT).is_file():
        raise SystemExit("run this from the timeflow directory")

    tasks = json.loads((HERE / TASK_FILES[args.task_set]).read_text(encoding="utf-8"))["tasks"]
    tasks = tasks[args.skip:]
    if args.limit:
        tasks = tasks[:args.limit]
    out_root = HERE / RESULTS / args.name
    out_root.mkdir(parents=True, exist_ok=False)
    env = {key: value for key, value in os.environ.items() if not key.startswith("CLAUDE_")}
    entry = agent_entry()
    # Conversations running at the same time share the engine's context pool, so the more of them there are,
    # the sooner each is handed on to a new one.
    ctx_cap = args.ctx_cap or int(KV_POOL_TOKENS * CTX_CAP_SHARE / args.conc)
    jobs = [dict(task=task, cond=cond, rep=rep, budget_s=args.budget, ctx_cap=ctx_cap)
            for task in tasks for rep in range(1, args.reps + 1) for cond in conds]
    plan = {"set": args.task_set, "name": args.name, "conds": conds, "budget_s": args.budget, "reps": args.reps,
            "conc": args.conc, "tasks": [task["id"] for task in tasks], "runs": len(jobs), "ctx_cap": ctx_cap,
            "agent": "qwen-code", "exclude_tools": EXCLUDE, "sentence": request_text(args.budget),
            "on_time_window": ON_TIME, "tail_fraction": TAIL_FRACTION, "steps_per_round": STEPS_PER_ROUND,
            "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    (out_root / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    say(f"{len(jobs)} runs, {args.conc} at a time, {args.budget:g} s requested each -> results/{args.name}")

    # results/<name>/summary.jsonl holds one line per finished run; it is appended to after each one.
    out_root.joinpath("summary.jsonl").touch(exist_ok=False)

    def add_summary(record: dict) -> None:
        with PRINT_LOCK:
            with (out_root / "summary.jsonl").open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps({k: v for k, v in record.items() if k != "final_text"},
                                        ensure_ascii=False) + "\n")

    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.conc) as pool:
        futures = [pool.submit(run_one, job, entry, env, out_root) for job in jobs]
        for future in concurrent.futures.as_completed(futures):
            done += 1
            try:
                record = future.result()
            except Exception as error:  # keep the other runs going; a crash is a result too
                say(f"FAILED {done}/{len(jobs)}: {error!r}")
                add_summary({"error": repr(error)})
                continue
            add_summary(record)
            say(f"{done}/{len(jobs)} {record['run_id']}: worked {record['worked_s']} s of {args.budget:g} "
                f"(x{record['ratio']}) rounds={record['n_rounds']} work_calls={record['work_calls']} "
                f"clock={record['clock_reads']} correct={record['correct']}"
                + (f" refused={record['failed_rounds']} handoffs={record['handoffs']}" if record["cond"] == "driver" else "")
                + (f" ABORTED: {record['aborted']}" if record["aborted"] else ""))
    (out_root / "finished_at.txt").write_text(datetime.now(timezone.utc).isoformat(timespec="seconds"), encoding="utf-8")
    say("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
