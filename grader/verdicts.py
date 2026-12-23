"""The person's verdicts, and how far the grader may decide without them.

A verdict file has one JSON object per line. Keep it out of the public repository, it quotes a person.

    verdicts.py FILE ask  SUBJECT WHAT GUESS [--measure detail=48]   write down the grader's guess BEFORE asking
    verdicts.py FILE tell NUMBER ANSWER [--reason TEXT] [--about M]  the person's answer to that question
    verdicts.py FILE state                                           where it may stop asking, what limits it learned

GUESS and ANSWER are "good", "bad", or the name of the version preferred. A verdict given without being asked for
is an `ask` with the guess "none" and a `tell`; it teaches the limits but says nothing about how well the grader guesses.
Something can be refused for a reason that a measure does not see. --about names the measures the reason is about;
the others are kept as "unrelated" and do not move the limits.
"""
import argparse
import json
import os
import random

SUBJECTS = ("surfaces", "sprites", "moves", "layout", "difficulty", "fun")
LAST, RIGHT = 10, 9         # trusted when 9 of its last 10 guesses on a subject were right
CHECK = 5                   # even then, one question in five is still asked
# measure: (limit before anyone judged, whether a high value is the bad one)
LIMITS = {"detail": (25, False), "tones": (20, False), "shadow": (30, False), "apart": (100, True), "clash": (4, True), "gap": (3, True)}


def load(path):
    if not path or not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def save(path, all_):
    with open(path + ".new", "w") as f:
        f.writelines(json.dumps(v, ensure_ascii=False) + "\n" for v in all_)
    os.replace(path + ".new", path)


def limits(all_):
    """Halfway between the worst that was accepted and the best that was refused; {measure: (limit, clear)}.
    Not clear: something refused measures better than something accepted, so the measure alone does not tell."""
    out = {}
    for m, (start, high) in LIMITS.items():
        s = 1 if high else -1               # from here on, more is worse
        val = {a: [s * v["measure"][m] for v in all_ if m in v["measure"] and v.get("answer") == a] for a in ("good", "bad")}
        good, bad = max(val["good"], default=None), min(val["bad"], default=None)
        limit = s * start
        if good is not None and bad is not None:
            limit = (good + bad) / 2
        elif good is not None:
            limit = max(limit, good)
        elif bad is not None:
            limit = min(limit, bad - 1e-6)
        out[m] = (s * limit, good is None or bad is None or good < bad)
    return out


def trust(all_, subject):
    """(guesses that were right, guesses that count, whether it may decide by itself)"""
    asked = [v["guess"] == v["answer"] for v in all_ if v["subject"] == subject and v["guess"] != "none" and v.get("answer")][-LAST:]
    return sum(asked), len(asked), len(asked) == LAST and sum(asked) >= RIGHT


def must_ask(all_, subject, unsure=False, rng=random):
    return unsure or not trust(all_, subject)[2] or rng.randrange(CHECK) == 0


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("file")
    c = a.add_subparsers(dest="do", required=True)
    k = c.add_parser("ask")
    k.add_argument("subject", choices=SUBJECTS)
    k.add_argument("what")
    k.add_argument("guess")
    k.add_argument("--measure", nargs="*", default=[])
    k.add_argument("--pictures", nargs="*", default=[])
    k = c.add_parser("tell")
    k.add_argument("number", type=int)
    k.add_argument("answer")
    k.add_argument("--reason", default="")
    k.add_argument("--about", nargs="*", help="measures that the answer is about (default: all that were given)")
    c.add_parser("state")
    o = a.parse_args()
    all_ = load(o.file)
    if o.do == "ask":
        measure = {n: float(x) for n, x in (m.split("=") for m in o.measure)}
        if set(measure) - set(LIMITS):
            a.error(f"known measures: {', '.join(LIMITS)}")
        all_.append(dict(number=len(all_) + 1, subject=o.subject, what=o.what, guess=o.guess, measure=measure, pictures=o.pictures))
        save(o.file, all_)
        print("question", len(all_))
    elif o.do == "tell":
        v = next((v for v in all_ if v["number"] == o.number), None)
        if v is None or v.get("answer"):
            a.error("no such open question")
        v.update(answer=o.answer, reason=o.reason)
        if o.about is not None:
            v["unrelated"] = {m: x for m, x in v["measure"].items() if m not in o.about}
            v["measure"] = {m: x for m, x in v["measure"].items() if m in o.about}
        save(o.file, all_)
    else:
        for s in SUBJECTS:
            right, of, free = trust(all_, s)
            print(f"{s:11}{sum(v['subject'] == s and bool(v.get('answer')) for v in all_):3} verdicts, {right} of {of} guesses right:",
                  f"asks one in {CHECK}" if free else "asks")
        for m, (limit, clear) in limits(all_).items():
            print(f"{m:11}limit {limit:.0f}" + ("" if clear else ", verdicts overlap"))
