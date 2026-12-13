"""Generate the closed task set: short problems whose answer is fixed by construction.

Standard library only. No answer is typed by hand: every one is computed by the
solver in this file, and the constraint problems are kept only when brute force
finds exactly one solution.

Usage, from the timeflow directory:
    python -I -X utf8 bench/gen_tasks.py > bench/tasks_closed.json
The JSON goes to stdout and a short listing to stderr. The script opens no files.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import sys
from math import prod

# The seed spells the project's first name on purpose: it defines the task set, and
# bench/tasks_closed.json was generated from it. Another seed would give other tasks.
SEED = "longrun-closed-tasks-v1"
FORMAT_RULE = 'End your final message with a line of exactly this form: "FINAL: <answer>".'
LADDER = ("What useful further work means on this problem: re-derive the answer from scratch without reusing "
          "your earlier steps, then compare the two; check your candidate answer against every condition in the "
          "problem; redo every arithmetic step; look for a specific mistake in your earlier reasoning. Change "
          "your answer only when you can state the mistake or check that justifies the change.")


class Seeded:
    """Deterministic sampling so the task file regenerates bit for bit.

    Hash-based on purpose: this is test-data generation, so it only has to be
    reproducible from SEED. It is not a source of unpredictability.
    """

    def __init__(self, seed: str) -> None:
        self._seed = seed.encode("utf-8")
        self._counter = 0

    def _draw(self) -> int:
        digest = hashlib.shake_256(self._seed + str(self._counter).encode("ascii")).digest(8)
        self._counter += 1
        return int.from_bytes(digest, "big")

    def randrange(self, low: int, high: int | None = None) -> int:
        if high is None:
            low, high = 0, low
        return low + self._draw() % (high - low)

    def randint(self, low: int, high: int) -> int:
        return self.randrange(low, high + 1)

    def choice(self, seq):
        return seq[self._draw() % len(seq)]

    def shuffle(self, seq) -> None:
        for i in range(len(seq) - 1, 0, -1):
            j = self._draw() % (i + 1)
            seq[i], seq[j] = seq[j], seq[i]

    def sample(self, seq, k: int):
        copy = list(seq)
        self.shuffle(copy)
        return copy[:k]


def inversions(seq) -> int:
    return sum(1 for i, j in itertools.combinations(range(len(seq)), 2) if seq[i] > seq[j])


# ---- families -------------------------------------------------------------------

def ordering(rng: Seeded) -> dict:
    colors = ["red", "blue", "green", "white", "black", "yellow"]
    n = len(colors)
    pool = []
    for a, b in itertools.permutations(colors, 2):
        pool += [
            (f"{a} is somewhere before {b}.", lambda q, a=a, b=b: q[a] < q[b]),
            (f"{a} is not next to {b}.", lambda q, a=a, b=b: abs(q[a] - q[b]) != 1),
            (f"exactly one color is between {a} and {b}.", lambda q, a=a, b=b: abs(q[a] - q[b]) == 2),
        ]
    for a in colors:
        for k in range(1, n + 1):
            pool += [
                (f"{a} is in position {k}.", lambda q, a=a, k=k: q[a] == k),
                (f"{a} is not in position {k}.", lambda q, a=a, k=k: q[a] != k),
            ]
    while True:
        sol = colors[:]
        rng.shuffle(sol)
        at = {c: i + 1 for i, c in enumerate(sol)}
        candidates = pool[:]
        rng.shuffle(candidates)
        chosen = []
        for text, holds in candidates:
            if not holds(at):
                continue
            chosen.append((text, holds))
            solutions = [p for p in itertools.permutations(colors)
                         if all(f({c: i + 1 for i, c in enumerate(p)}) for _, f in chosen)]
            if len(solutions) == 1:
                break
        else:
            continue
        if len(chosen) >= 5:
            break
    p = rng.randrange(1, n + 1)
    question = (f"Six colored blocks, {', '.join(colors)}, stand in a row in positions 1 to 6, one block per "
                "position.\n" + "\n".join(f"- {t}" for t, _ in chosen) +
                f"\nWhich color is in position {p}? Answer with the color name.")
    return {"family": "ordering", "question": question, "answer": sol[p - 1], "detail": {"constraints": len(chosen)}}


def determinant(rng: Seeded) -> dict:
    while True:
        m = [[rng.randint(-6, 6) for _ in range(4)] for _ in range(4)]
        det = sum((-1) ** inversions(perm) * prod(m[i][perm[i]] for i in range(4))
                  for perm in itertools.permutations(range(4)))
        if abs(det) >= 40:
            break
    body = "\n".join("  " + "  ".join(f"{v:3d}" for v in row) for row in m)
    question = f"Compute the determinant of this 4x4 integer matrix.\n\n{body}\n\nAnswer with the integer."
    return {"family": "determinant", "question": question, "answer": det, "detail": {"matrix": m}}


def inversions_task(rng: Seeded) -> dict:
    perm = list(range(1, 17))
    rng.shuffle(perm)
    count = inversions(perm)
    question = (f"Consider this permutation of the numbers 1 to 16, listed in order:\n\n{perm}\n\n"
                "How many inversions does it have? (An inversion is a pair of entries where a larger number comes "
                "before a smaller one.) Answer with the integer.")
    return {"family": "inversions", "question": question, "answer": count, "detail": {"permutation": perm}}


def power_digit_sum(rng: Seeded) -> dict:
    a, b = rng.choice([(7, 8), (3, 12), (5, 9), (6, 10), (2, 20), (4, 11)])
    value = a ** b
    total = sum(int(d) for d in str(value))
    question = (f"What is the sum of the digits of {a}^{b} (that is, {a} raised to the power {b}) written in "
                "decimal? Answer with the integer.")
    return {"family": "power_digit_sum", "question": question, "answer": total, "detail": {"value": value}}


def coin_change(rng: Seeded) -> dict:
    coins = [1, 5, 10, 25]
    amount = rng.choice([63, 78, 84, 91, 97])
    ways = [0] * (amount + 1)
    ways[0] = 1
    for c in coins:
        for x in range(c, amount + 1):
            ways[x] += ways[x - c]
    question = (f"How many different ways can {amount} cents be made using only 1-cent, 5-cent, 10-cent and "
                "25-cent coins? (Order of coins does not matter.) Answer with the integer.")
    return {"family": "coin_change", "question": question, "answer": ways[amount],
            "detail": {"coins": coins, "amount": amount}}


def lcs(rng: Seeded) -> dict:
    letters = "ACGT"
    s = "".join(rng.choice(letters) for _ in range(14))
    t = "".join(rng.choice(letters) for _ in range(14))
    best = [[0] * (len(t) + 1) for _ in range(len(s) + 1)]
    for i in range(len(s)):
        for j in range(len(t)):
            best[i + 1][j + 1] = best[i][j] + 1 if s[i] == t[j] else max(best[i][j + 1], best[i + 1][j])
    length = best[len(s)][len(t)]
    question = (f"Two DNA fragments are given below.\n\n{s}\n{t}\n\nWhat is the length of their longest common "
                "subsequence (not necessarily contiguous)? Answer with the integer.")
    return {"family": "lcs", "question": question, "answer": length, "detail": {"s": s, "t": t}}


def modular_power(rng: Seeded) -> dict:
    a, b, m = rng.choice([(3, 2026, 100), (7, 500, 1000), (9, 777, 100), (11, 250, 100), (13, 2027, 1000)])
    value = pow(a, b, m)
    digits = len(str(m)) - 1
    question = (f"What are the last {digits} digits of {a}^{b} when it is written in decimal? "
                f"Answer with exactly {digits} digits (include leading zeros if needed).")
    return {"family": "modular_power", "question": question, "answer": f"{value:0{digits}d}", "detail": {"value": value}}


def base_conversion(rng: Seeded) -> dict:
    n = rng.randrange(100000, 1000000)
    base = rng.choice([7, 9, 11])
    digits, x = [], n
    alphabet = "0123456789A"
    while x:
        digits.append(alphabet[x % base])
        x //= base
    answer = "".join(reversed(digits))
    question = (f"Write the decimal number {n} in base {base}. Use the digits 0-9 and then the letter A for ten. "
                "Answer with the digits only.")
    return {"family": "base_conversion", "question": question, "answer": answer, "detail": {"n": n, "base": base}}


def divisor_sum(rng: Seeded) -> dict:
    primes = rng.sample([2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43], 4)
    n = prod(primes)
    total = prod(p + 1 for p in primes)
    factorization = " x ".join(str(p) for p in primes)
    question = (f"Let N = {factorization}, a product of four distinct primes, so N = {n}. What is the sum of all "
                "positive divisors of N, including 1 and N? Answer with the integer.")
    return {"family": "divisor_sum", "question": question, "answer": total, "detail": {"primes": primes, "n": n}}


def knights(rng: Seeded) -> dict:
    people = ["P", "Q", "R"]

    def truth(stmt: tuple, knights_set: set) -> bool:
        kind = stmt[0]
        if kind == "is":
            return (stmt[2] in knights_set) == (stmt[1] == "knight")
        same = (stmt[1] in knights_set) == (stmt[2] in knights_set)
        if kind == "same":
            return same
        if kind == "different":
            return not same
        return (stmt[1] not in knights_set) or (stmt[2] not in knights_set)

    while True:
        statements = []
        for s in people:
            t, u = rng.sample([x for x in people if x != s], 2)
            kind = rng.choice(["is", "is", "same", "different", "one_knave"])
            if kind == "is":
                what = rng.choice(["knight", "knave"])
                stmt, text = (kind, what, t), f'{s} says: "{t} is a {what}."'
            elif kind == "same":
                stmt, text = (kind, t, s), f'{s} says: "{t} and I are the same kind."'
            elif kind == "different":
                stmt, text = (kind, t, s), f'{s} says: "{t} and I are different kinds."'
            else:
                stmt, text = (kind, t, u), f'{s} says: "At least one of {t} and {u} is a knave."'
            statements.append((s, stmt, text))
        consistent = []
        for bits in itertools.product([False, True], repeat=3):
            knights_set = {p for p, flag in zip(people, bits) if flag}
            if all(truth(stmt, knights_set) == (s in knights_set) for s, stmt, _ in statements):
                consistent.append(knights_set)
        if len(consistent) == 1:
            break
    answer = " and ".join(sorted(consistent[0])) or "none"
    question = ("On an island, knights always tell the truth and knaves always lie. P, Q and R are each either a "
                "knight or a knave. They each make one statement:\n"
                + "\n".join(f"- {text}" for _, _, text in statements)
                + "\nWhich of P, Q and R are knights? Answer with the names joined by 'and', or 'none' if nobody is.")
    return {"family": "knights", "question": question, "answer": answer}


FAMILIES = [ordering, determinant, inversions_task, power_digit_sum, coin_change, lcs, modular_power,
            base_conversion, divisor_sum, knights]


def build() -> dict:
    rng = Seeded(SEED)
    tasks = []
    for i, family in enumerate(FAMILIES, start=1):
        made = family(rng)
        tasks.append({
            "id": f"closed-{i:02d}",
            "family": made["family"],
            "prompt": made["question"] + "\n\n" + FORMAT_RULE,
            "answer": made["answer"],
            "answer_rule": "normalized-exact",
            "ladder": LADDER,
            "detail": made.get("detail"),
        })
    return {"seed": SEED, "generator": "bench/gen_tasks.py", "tasks": tasks}


def main() -> int:
    data = build()
    json.dump(data, sys.stdout, indent=1, ensure_ascii=False)
    sys.stdout.write("\n")
    for task in data["tasks"]:
        print(task["id"], task["family"], "->", task["answer"], file=sys.stderr)
    print(f"wrote {len(data['tasks'])} tasks to stdout", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
