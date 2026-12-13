"""Score the reports of finished runs against the repository they describe.

Usage, from the timeflow directory:

    python -I -X utf8 bench/score_report.py --name repo-c30-nn,repo-c30-driver4 [--per-run]

No judge reads the reports. What code can check is whether what a report points at exists:
  refs     backticked names counted: identifiers, paths, flags, citations (median per run). A span with
           operators, brackets or quotes is a description of code, not a name, and is not counted.
  ground   share of them that exist in the repository: a file or directory, by its path or by a shorthand of
           it, or a string that occurs in one of the files. A member that file does not define, and a
           citation of a line past the end of a file, do not exist.
  files    distinct repository files the references point to
  packages directories under packages/ that the report names, and how many there are
  cited     references of the form path:line
  valid    ... whose lines exist
  backed   ... with an identifier named in the same sentence within four lines of it, of those that name one

A report can be grounded and still be shallow, or wrong in what it says about the code. The score is a
floor, not a verdict. Standard library only. The script reads and prints; it writes nothing.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from pathlib import Path

NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}")
REPO_PATTERN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*")
CONDITIONS = ("natural", "naive", "clock", "driver", "hooks")
CJK = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")
CITATION = re.compile(r"^(.*?):(\d+(?:\s*[-,]\s*\d+)*)(?:\s.*)?$")
MEMBER = re.compile(r"^(.*?):([A-Za-z_$][\w$]*(?:/[A-Za-z_$][\w$]*)*)$")
IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]*$")
SPANS = re.compile(r"`([^`\n]+)`")
NAME_CHARS = re.compile(r"^[A-Za-z0-9_$@./:' -]+$")
NEAR = 4  # lines around a cited line in which an identifier named with it may stand


class Repo:
    """The repository a report describes, indexed: its paths, its lines, and all its text as one string."""

    def __init__(self, root: Path):
        self.paths = sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                            if p.is_file() and ".git" not in p.parts)
        folders = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_dir() and ".git" not in p.parts}
        self.entries = self.paths + sorted(folders)
        self.lines: dict[str, list[str]] = {}
        self.corpus = ""
        for rel in self.paths:
            data = (root / rel).read_bytes()
            if b"\x00" in data[:4096]:
                continue  # not text
            text = data.decode("utf-8", "replace")
            self.lines[rel] = text.splitlines()
            self.corpus += text + "\n"
        self.packages = sorted(folder.split("/")[1] for folder in folders
                               if folder.startswith("packages/") and folder.count("/") == 1)

    def locate(self, name: str) -> list[str]:
        """Files and directories a reference names: by its path, by the end of a path, by a shorthand of one
        (policy/evaluate.mjs for packages/policy/src/evaluate.mjs), or by a file name alone."""
        parts = [part for part in name.strip().strip("`'\"").rstrip("/.,;:").split("/") if part]
        if not parts or ".." in parts:
            return []
        exact = [p for p in self.entries if p.split("/")[-len(parts):] == parts]
        if exact:
            return exact
        if len(parts) == 1:
            return [p for p in self.entries if p.rsplit("/", 1)[-1] == parts[0]]
        found = []
        for entry in self.entries:
            segments = entry.split("/")
            at = 0
            for segment in segments:
                if at < len(parts) and segment == parts[at]:
                    at += 1
            if at == len(parts) and segments[-1] == parts[-1]:
                found.append(entry)
        return found


def countable(span: str) -> bool:
    """Whether a span is a name code can look for, rather than a description of code."""
    return len(span) >= 3 and not span.isdigit() and not CJK.search(span) and bool(NAME_CHARS.fullmatch(span))


def judge(repo: Repo, span: str) -> dict:
    """What one reference is: whether it exists, which file it names, and what kind it is."""
    out = {"grounded": False, "file": None, "kind": "name"}
    span = span.strip().strip("`'\"").rstrip(".,;:").removesuffix("()")
    citation, member = CITATION.match(span), MEMBER.match(span)
    if citation and ("://" in citation.group(1) or not re.search(r"/|\w\.\w+$", citation.group(1))):
        citation = None  # code:0 and http://host:3000 are not a file and a line
    if citation:
        out["kind"] = "cited"
        last = int(re.findall(r"\d+", citation.group(2))[-1])
        for path in [p for p in repo.locate(citation.group(1)) if p in repo.lines]:
            if last <= len(repo.lines[path]):
                out.update(grounded=True, file=path)
                break
        return out
    if member:
        found = [p for p in repo.locate(member.group(1)) if p in repo.lines]
        if found:
            out["kind"] = "member"
            text = "\n".join(line for path in found for line in repo.lines[path])
            if all(name in text for name in member.group(2).split("/")):
                out.update(grounded=True, file=found[0])
            return out
    found = repo.locate(span)
    if found:
        out.update(grounded=True, file=found[0] if found[0] in repo.lines else None, kind="path")
    elif span in repo.corpus or any(span in path for path in repo.paths):
        out["grounded"] = True
    elif "/" in span and all(part in repo.corpus or repo.locate(part) for part in span.split("/")):
        out["grounded"] = True  # a list of names, such as guard/policy/gateway
    return out


def is_backed(repo: Repo, text: str, start: int, span: str, path: str) -> bool | None:
    """Whether an identifier named in the same sentence stands within NEAR lines of a citation."""
    numbers = [int(n) for n in re.findall(r"\d+", CITATION.match(span.strip("`'\"")).group(2))]
    before = max(text.rfind(mark, 0, start) for mark in "。\n；") + 1
    ends = [pos for pos in (text.find(mark, start) for mark in "。\n；") if pos != -1]
    chunk = text[before:min(ends) if ends else len(text)]  # the whole sentence, on both sides of the citation
    names = [s for s in SPANS.findall(chunk) if IDENTIFIER.fullmatch(s) and len(s) >= 4]
    if not names:
        return None  # the sentence names nothing the citation could be checked against
    lines = repo.lines[path]
    window = "\n".join(lines[max(0, numbers[0] - 1 - NEAR):numbers[-1] + NEAR])
    return any(name in window for name in names)


def score(repo: Repo, text: str) -> dict:
    refs = cited = valid = testable = supported = 0
    files, packages = set(), set()
    misses = []
    for match in SPANS.finditer(text or ""):
        span = match.group(1).strip()
        if not countable(span):
            continue
        refs += 1
        verdict = judge(repo, span)
        if not verdict["grounded"]:
            misses.append(span.strip("`'\""))
        if verdict["file"]:
            files.add(verdict["file"])
        if verdict["kind"] == "cited":
            cited += 1
            if verdict["grounded"]:
                valid += 1
                check = is_backed(repo, text, match.start(), span, verdict["file"])
                if check is not None:
                    testable += 1
                    supported += bool(check)
    for name in repo.packages:
        if re.search(rf"(?<![A-Za-z]){name}(?![A-Za-z])", text or "") or any(
                f"/packages/{name}/" in path for path in files):
            packages.add(name)
    return {"chars": len(text or ""), "refs": refs, "grounded": refs - len(misses), "files": len(files),
            "packages": len(packages), "cited": cited, "valid": valid, "testable": testable,
            "backed": supported, "misses": misses}


def median(values: list) -> float:
    return statistics.median(values) if values else float("nan")


def main() -> int:
    parser = argparse.ArgumentParser(description="Score the reports of finished runs against the repository.")
    parser.add_argument("--name", required=True, help="results/<name>, or several separated by commas")
    parser.add_argument("--repo", default="_ref/repos/agentgate", help="the repository the reports describe")
    parser.add_argument("--per-run", action="store_true", help="also list every run and the names it got wrong")
    args = parser.parse_args()
    names = args.name.split(",")
    if any(not NAME_PATTERN.fullmatch(name) for name in names) or not REPO_PATTERN.fullmatch(args.repo) \
            or ".." in Path(args.repo).parts:
        raise SystemExit("check --name (lower-case letters, digits, '-' and '_') and --repo (a relative path)")
    here = Path.cwd()
    folders = [here / "results" / name for name in names]
    missing = [folder.name for folder in folders if not (folder / "summary.jsonl").is_file()]
    if missing:
        raise SystemExit(f"no summary under results/{', results/'.join(missing)}")
    repo = Repo(here / args.repo)
    print(f"repository {args.repo}: {len(repo.paths)} files, {len(repo.packages)} packages under packages/")

    rows = []
    for folder in folders:
        for path in sorted((folder / "runs").glob("*/run.json")):
            record = json.loads(path.read_text(encoding="utf-8"))
            if record["cond"] == "hooks" or record.get("aborted"):
                continue
            rows.append((record, score(repo, record.get("final_text") or "")))

    header = (f"{'cond':7} {'n':>2} {'worked_s':>9} {'chars':>6} {'refs':>5} {'ground':>7} {'files':>6} "
              f"{'packages':>9} {'cited':>6} {'valid':>6} {'backed':>7}")
    print("\n== medians per run ==")
    print(header)
    for cond in CONDITIONS:
        subset = [pair for pair in rows if pair[0]["cond"] == cond]
        if not subset:
            continue
        scores = [pair[1] for pair in subset]
        grounded = median([s["grounded"] / s["refs"] if s["refs"] else 0.0 for s in scores])
        backed = median([s["backed"] / s["testable"] if s["testable"] else 0.0 for s in scores])
        print(f"{cond:7} {len(subset):>2} {median([r['worked_s'] for r, _ in subset]):>9.0f} "
              f"{median([s['chars'] for s in scores]):>6.0f} {median([s['refs'] for s in scores]):>5.0f} "
              f"{grounded:>7.1%} {median([s['files'] for s in scores]):>6.0f} "
              f"{median([s['packages'] for s in scores]):>7.0f}/{len(repo.packages):<3} "
              f"{median([s['cited'] for s in scores]):>6.0f} {median([s['valid'] for s in scores]):>6.0f} "
              f"{backed:>7.0%}")

    if args.per_run:
        print("\n== every run ==")
        for record, s in sorted(rows, key=lambda pair: (CONDITIONS.index(pair[0]["cond"]), pair[0]["budget_s"],
                                                        pair[0]["run_id"])):
            share = f"{s['grounded'] / s['refs']:.0%}" if s["refs"] else "-"
            backed = f"{s['backed']}/{s['testable']}" if s["testable"] else "-"
            print(f"{record['run_id']:34} asked {record['budget_s']:>5.0f} s, worked {record['worked_s']:>6.0f} s | "
                  f"refs {s['refs']:>3}, grounded {share:>4} | files {s['files']:>2} | packages {s['packages']:>2} | "
                  f"cited {s['cited']:>2}, valid {s['valid']:>2}, backed {backed:>5} | not found: {s['misses'][:5]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
