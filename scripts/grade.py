"""Grade a finished browser interview from what Claude prepared while the user was answering.

Claude writes, in the session folder (neither file is ever served to the page):
  review.json    {"items": [{n, why, tip, model_answer, follow_up?, unverified?}]}
                 model_answer is required for typed questions; for mc it is built from the right option
  verdicts.json  {"2": {"verdict": "right|partial|wrong", "why"?}}   typed answers only, after they arrive
Multiple choice is marked here, from key.json.
"""
from __future__ import annotations

import datetime
from pathlib import Path

import session as S
from history import RESULT_POINTS, HistoryError, record_session

TYPED_VERDICTS = ("right", "partial", "wrong")
STUDY_MAX = 3
_STUDY_ORDER = {"wrong": 0, "skipped": 1, "partial": 2}


def _load_review(d: Path, questions: list[dict]) -> list[dict]:
    doc = S._read(d / "review.json")
    if doc is None:
        raise S.UiError("review.json not found")
    items = doc.get("items") if isinstance(doc, dict) else None
    n = len(questions)
    if not isinstance(items, list) or [i.get("n") if isinstance(i, dict) else None for i in items] != list(range(1, n + 1)):
        raise S.UiError(f"review.items must list questions 1..{n} in order")
    for q, it in zip(questions, items):
        where = f"review item {q['n']}"
        S._text(it.get("why"), f"{where}.why")
        S._text(it.get("tip"), f"{where}.tip", limit=600)
        if q["kind"] != "mc" or "model_answer" in it:
            S._text(it.get("model_answer"), f"{where}.model_answer")
        if "follow_up" in it:
            S._text(it["follow_up"], f"{where}.follow_up", allow_empty=True)
    return items


def _load_plan(d: Path, n: int) -> list[dict]:
    items = S.plan_items(d)
    if items is None or len(items) != n:
        raise S.UiError(f"plan.json must list the {n} picked items")
    return items


def _load_verdicts(d: Path, typed: set[int]) -> dict[int, dict]:
    doc = S._read(d / "verdicts.json")
    if doc is None:
        return {}
    if not isinstance(doc, dict):
        raise S.UiError("verdicts.json must be an object keyed by question number")
    out = {}
    for k, v in doc.items():
        if not k.isdigit() or int(k) not in typed:
            raise S.UiError(f"verdicts.json: {k} is not a typed question with an answer")
        if not isinstance(v, dict) or v.get("verdict") not in TYPED_VERDICTS:
            raise S.UiError(f"verdicts.json: {k}.verdict must be one of {', '.join(TYPED_VERDICTS)}")
        if "why" in v:
            S._text(v["why"], f"verdicts.json: {k}.why")
        out[int(k)] = v
    return out


def _number(x: float):
    return int(x) if x == int(x) else x


def _band(percent: int) -> str:
    return "not-ready" if percent < 50 else "close" if percent <= 75 else "ready"


def grade(d: Path, history_path: Path, *, timeout: float, today: str | None = None) -> dict | None:
    """Wait for the answers, then publish the results and save the session.

    Returns None on timeout, {"needs_verdict": [...]} while typed answers have no verdict yet,
    {"no_score": True} when nothing was answered, else the score summary.
    """
    d = Path(d)
    if S.phase(d) not in ("answering", "grading"):
        raise S.UiConflict("there is nothing to grade: no questions yet, or the results are already out")
    qdoc = S._read(d / "questions.json")
    questions = qdoc["questions"]
    if len(questions) < qdoc.get("total", len(questions)):
        raise S.UiConflict(f"only {len(questions)} of {qdoc['total']} questions are published")
    # Check Claude's files before waiting, so a mistake is fixed while the user is still answering.
    review, plan = _load_review(d, questions), _load_plan(d, len(questions))
    key = (S._read(d / "key.json") or {}).get("answers", {})

    doc = S.wait_for(d, "answers", timeout=timeout)
    if doc is None:
        return None
    values = {a["n"]: a["value"] for a in doc["answers"]}
    if all(v is None for v in values.values()):
        S.publish_results(d, {"no_score": True})
        return {"no_score": True}

    typed = [q for q in questions if q["kind"] != "mc" and values[q["n"]] is not None]
    verdicts = _load_verdicts(d, {q["n"] for q in typed})
    missing = [q for q in typed if q["n"] not in verdicts]
    if missing:
        return {"needs_verdict": [{"n": q["n"], "kind": q["kind"], "answer": values[q["n"]]} for q in missing]}

    items, topics = [], {}
    for q, r, p in zip(questions, review, plan):
        n, value = q["n"], values[q["n"]]
        why, model = r["why"], r.get("model_answer")
        if q["kind"] == "mc":
            letter = key[str(n)]
            model = model or f"{letter}. {q['options'][S.LETTERS.index(letter)]}"
            verdict = "skipped" if value is None else "right" if value == letter else "wrong"
        elif value is None:
            verdict = "skipped"
        else:
            verdict, why = verdicts[n]["verdict"], verdicts[n].get("why", why)
        item = {"n": n, "verdict": verdict, "unverified": bool(r.get("unverified")), "model_answer": model, "why": why}
        if verdict == "right" and r.get("follow_up"):
            item["follow_up"] = r["follow_up"]
        items.append(item)
        t = topics.setdefault(p["topic"], {"name": p["topic_name"], "points": 0, "asked": 0})
        t["points"] = _number(t["points"] + RESULT_POINTS[verdict])
        t["asked"] += 1

    score = _number(sum(RESULT_POINTS[i["verdict"]] for i in items))
    percent = round(100 * score / len(items))
    study, seen = [], set()
    for i in sorted((i for i in items if i["verdict"] != "right"), key=lambda i: _STUDY_ORDER[i["verdict"]]):
        p = plan[i["n"] - 1]
        if p["topic"] not in seen and len(study) < STUDY_MAX:
            seen.add(p["topic"])
            study.append({"topic": p["topic_name"], "tip": review[i["n"] - 1]["tip"]})

    setup = S._read(d / "setup.json") or {}
    record = {"date": today or datetime.date.today().isoformat(), "level": setup.get("level"),
              "format": setup.get("format"), "language": setup.get("language"), "requested": setup.get("count"),
              "questions": [{"topic": p["topic"], "angle": p["angle"], "mode": p["mode"], "result": i["verdict"]}
                            for p, i in zip(plan, items)]}
    S.publish_results(d, {"score": score, "answered": len(items), "percent": percent, "band": _band(percent),
                          "items": items, "topics": list(topics.values()), "study": study})
    out = {"score": score, "answered": len(items), "percent": percent, "band": _band(percent),
           "weakest": [s["topic"] for s in study], "saved": True}
    S._write(d / "session.json", record)  # kept so `record --file` can retry if saving fails
    try:
        record_session(history_path, record)
    except (HistoryError, OSError) as e:
        out.update(saved=False, save_error=str(e))
    return out
