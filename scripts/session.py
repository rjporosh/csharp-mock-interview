"""Files that carry one browser interview between the page and Claude.

All live in the session folder:
  setup.json      page -> Claude   level, count, format, language
  plan.json       Claude only      the picked topics, one per question; never served
  questions.json  Claude -> page   published in batches from questions.draft.json after validation;
                                   "total" is how many there will be
  key.json        Claude only      correct letters of mc questions, drawn at publishing; never served
  review.json     Claude only      explanations prepared while the user answers; never served (grade.py)
  draft.json      page             in-progress answers, so a reload loses nothing
  answers.json    page -> Claude   final answers (null = skipped)
  verdicts.json   Claude only      verdicts for typed answers; never served (grade.py)
  results.json    Claude -> page   published by grade.py
  listen.json     Claude           {"until": epoch}: Claude is waiting for a New interview click
  closed.json     page             Exit clicked: the server shuts down and the listening wait ends
  rounds/<k>/     archive          files of finished rounds, moved there by start_over
"""
from __future__ import annotations

import json
import os
import random
import shutil
import tempfile
import time
from pathlib import Path

LEVELS = ("junior", "mid", "senior")
FORMATS = ("open", "mc", "mix")
KINDS = ("mc", "open", "code")
LETTERS = ("A", "B", "C", "D")
VERDICTS = ("right", "partial", "wrong", "skipped")
BANDS = ("not-ready", "close", "ready")
MIN_COUNT, MAX_COUNT = 5, 30
MAX_TEXT = 20_000
LISTEN = "listen.json"
KEEP = {"server.json", LISTEN, "rounds"}  # never archived
CLOSED = "closed.json"
SETUP_GRACE = 600  # after a New interview click, keep listening at least this long for the setup
NOT_LISTENING = "Claude is no longer waiting for a new interview. Type /csharp-mock-interview in Claude to start one."


class UiError(ValueError):
    """The document is malformed; the message names the field."""


class UiConflict(UiError):
    """The action is not allowed in the current phase."""


class Closed(Exception):
    """The user clicked Exit in the page."""


def _retry(action):
    """On Windows a file being replaced or read by the other process is briefly locked."""
    for pause in (0.01, 0.03, 0.1, 0.3):
        try:
            return action()
        except PermissionError:
            time.sleep(pause)
    return action()


def _read(path: Path):
    try:
        return json.loads(_retry(lambda: path.read_text(encoding="utf-8-sig")))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise UiError(f"{path.name} is not valid JSON: {e}") from e


def _write(path: Path, doc) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        _retry(lambda: os.replace(tmp, path))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _text(value, field: str, *, allow_empty: bool = False, limit: int = MAX_TEXT) -> str:
    if not isinstance(value, str) or (not allow_empty and not value.strip()) or len(value) > limit:
        raise UiError(f"{field} must be a {'' if allow_empty else 'non-empty '}string of at most {limit} characters")
    return value


def phase(d: Path) -> str:
    d = Path(d)
    for name, ph in (("results.json", "results"), ("answers.json", "grading"),
                     ("questions.json", "answering"), ("setup.json", "preparing")):
        if (d / name).exists():
            return ph
    return "setup"


def finished_rounds(d: Path) -> int:
    r = Path(d) / "rounds"
    return sum(1 for p in r.iterdir() if p.is_dir()) if r.is_dir() else 0


def listening(d: Path) -> bool:
    """True while a `wait --listen` is running (its marker hasn't expired)."""
    try:
        doc = _read(Path(d) / LISTEN)
    except UiError:
        return False
    return isinstance(doc, dict) and isinstance(doc.get("until"), (int, float)) and doc["until"] > time.time()


# ---------- page -> Claude ----------

def save_setup(d: Path, body) -> dict:
    d = Path(d)
    if phase(d) != "setup":
        raise UiConflict("setup was already chosen")
    if finished_rounds(d) and not listening(d):
        raise UiConflict(NOT_LISTENING)
    if not isinstance(body, dict):
        raise UiError("setup must be an object")
    level, count, fmt = body.get("level"), body.get("count"), body.get("format")
    if level not in LEVELS:
        raise UiError(f"level must be one of {', '.join(LEVELS)}")
    if type(count) is not int or not MIN_COUNT <= count <= MAX_COUNT:
        raise UiError(f"count must be a whole number from {MIN_COUNT} to {MAX_COUNT}")
    if fmt not in FORMATS:
        raise UiError(f"format must be one of {', '.join(FORMATS)}")
    language = _text(body.get("language"), "language", limit=60).strip()
    doc = {"level": level, "count": count, "format": fmt, "language": language}
    _write(d / "setup.json", doc)
    return doc


def save_draft(d: Path, body) -> None:
    d = Path(d)
    if phase(d) != "answering":
        raise UiConflict("drafts are only kept while answering")
    if not isinstance(body, dict) or not isinstance(body.get("answers", {}), dict):
        raise UiError("draft must be an object with an answers object")
    if len(json.dumps(body)) > 40 * MAX_TEXT:
        raise UiError("draft is too large")
    _write(d / "draft.json", body)


def save_answers(d: Path, body) -> dict:
    d = Path(d)
    if phase(d) != "answering":
        raise UiConflict("answers were already submitted" if phase(d) in ("grading", "results")
                         else "there are no questions yet")
    published = _read(d / "questions.json")
    questions = {q["n"]: q for q in published["questions"]}
    if len(questions) < published.get("total", len(questions)):
        raise UiConflict("Claude is still writing the last questions")
    if not isinstance(body, dict) or not isinstance(body.get("answers"), list):
        raise UiError("answers must be a list")
    seen, out = set(), []
    for a in body["answers"]:
        if not isinstance(a, dict) or a.get("n") not in questions or a["n"] in seen:
            raise UiError("each answer needs the number of a question, once")
        n, value = a["n"], a.get("value")
        seen.add(n)
        if value is not None:
            _text(value, f"answer {n}", allow_empty=True)
            value = value if value.strip() else None
        if value is not None and questions[n]["kind"] == "mc" and value not in LETTERS:
            raise UiError(f"answer {n} must be one of A, B, C, D or empty")
        out.append({"n": n, "value": value, "flagged": bool(a.get("flagged"))})
    if seen != set(questions):
        raise UiError("every question needs an entry (use null for skipped)")
    elapsed = body.get("elapsed_sec")
    doc = {"answers": sorted(out, key=lambda a: a["n"]),
           "elapsed_sec": elapsed if type(elapsed) is int and elapsed >= 0 else None}
    _write(d / "answers.json", doc)
    return doc


def start_over(d: Path, body=None) -> int:
    """New interview: move this round's files to rounds/<k>/ so the page is back at setup."""
    d = Path(d)
    if phase(d) != "results":
        raise UiConflict("an interview is still in progress")
    if not listening(d):
        raise UiConflict(NOT_LISTENING)
    k = finished_rounds(d) + 1
    dest = d / "rounds" / str(k)
    dest.mkdir(parents=True, exist_ok=False)
    for p in d.iterdir():
        if p.name not in KEEP and not p.name.endswith(".tmp"):
            shutil.move(str(p), str(dest / p.name))
    return k


def close(d: Path, body=None) -> None:
    """Exit: the page is done; the server stops and any listening wait ends."""
    d = Path(d)
    if phase(d) != "results":
        raise UiConflict("Exit is available once the results are shown")
    _write(d / CLOSED, {"at": time.time()})


# ---------- Claude -> page ----------

def plan_items(d: Path) -> list[dict] | None:
    doc = _read(Path(d) / "plan.json")
    items = doc.get("items") if isinstance(doc, dict) else None
    return items if isinstance(items, list) else None


def _code(d: Path, c, where: str) -> dict:
    """{"text": ...}, or {"from": "q3.cs"}: the very file that was run, so the page shows what was checked."""
    if not isinstance(c, dict):
        raise UiError(f"{where}.code must be an object with text or from")
    text = c.get("text")
    if "from" in c:
        name = c["from"]
        if not isinstance(name, str) or Path(name).name != name or not name.endswith(".cs"):
            raise UiError(f"{where}.code.from must be the name of a .cs file in the session folder")
        try:
            text = (d / name).read_text(encoding="utf-8-sig").strip()
        except OSError as e:
            raise UiError(f"{where}.code.from: cannot read {name}") from e
    return {"file": _text(c.get("file", "Program.cs"), f"{where}.code.file", limit=80),
            "text": _text(text, f"{where}.code.text")}


def _public_questions(d: Path, doc, first: int, rng: random.Random) -> tuple[list[dict], dict[str, str]]:
    """Check a draft whose numbering starts at `first`; return the page's questions and the mc letters."""
    if not isinstance(doc, dict) or not isinstance(doc.get("questions"), list) or not doc["questions"]:
        raise UiError("questions must be a non-empty list")
    _text(doc.get("language", "English"), "language", limit=60)
    plan = plan_items(d)
    out, key = [], {}
    for i, q in enumerate(doc["questions"], first):
        where = f"question {i}"
        if not isinstance(q, dict):
            raise UiError(f"{where} must be an object")
        if q.get("n") != i:
            raise UiError(f"{where}: n must be {i} (numbered in order, continuing after the published ones)")
        if q.get("kind") not in KINDS:
            raise UiError(f"{where}: kind must be one of {', '.join(KINDS)}")
        if plan and i <= len(plan) and (plan[i - 1].get("mode") == "mc") != (q["kind"] == "mc"):
            raise UiError(f"{where}: kind {q['kind']} doesn't match the picked mode {plan[i - 1].get('mode')}")
        pub = {"n": i, "kind": q["kind"], "title": _text(q.get("title"), f"{where}.title", limit=600)}
        if "body" in q:
            pub["body"] = _text(q["body"], f"{where}.body", allow_empty=True)
        if "code" in q:
            pub["code"] = _code(d, q["code"], where)
        if "starter" in q:
            pub["starter"] = _text(q["starter"], f"{where}.starter", allow_empty=True)
        if "options" in q:
            raise UiError(f"{where}: give right and wrong instead of options; the letters are drawn here")
        if q["kind"] == "mc":
            right, wrong = q.get("right"), q.get("wrong")
            _text(right, f"{where}.right", limit=2000)
            if not isinstance(wrong, list) or len(wrong) != 3:
                raise UiError(f"{where}: wrong must list exactly three options")
            for j, o in enumerate(wrong):
                _text(o, f"{where}.wrong[{j}]", limit=2000)
            if len({right, *wrong}) != 4:
                raise UiError(f"{where}: the four options must all be different")
            if not isinstance(q.get("options_code", False), bool):
                raise UiError(f"{where}.options_code must be true or false")
            at = rng.randrange(4)
            pub["options"] = [*wrong[:at], right, *wrong[at:]]
            pub["options_code"] = q.get("options_code", False)
            key[str(i)] = LETTERS[at]
        elif "right" in q or "wrong" in q:
            raise UiError(f"{where}: only mc questions have right and wrong options")
        out.append(pub)
    return out, key


def publish_questions(d: Path, rng: random.Random | None = None) -> dict:
    """Show the questions in questions.draft.json, after any already published ones."""
    d = Path(d)
    if phase(d) not in ("setup", "preparing", "answering"):
        raise UiConflict("the answers are already in")
    old = _read(d / "questions.json")
    have = old["questions"] if old else []
    if old and len(have) >= old["total"]:
        raise UiConflict("every question was already published")
    doc = _read(d / "questions.draft.json")
    if doc is None:
        raise UiError("questions.draft.json not found")
    new, letters = _public_questions(d, doc, len(have) + 1, rng or random.SystemRandom())
    total = old["total"] if old else (_read(d / "setup.json") or {}).get("count", len(new))
    if len(have) + len(new) > total:
        raise UiError(f"{len(have) + len(new)} questions, but the user chose {total}")
    key = (_read(d / "key.json") or {}).get("answers", {}) if old else {}
    _write(d / "key.json", {"answers": {**key, **letters}})
    _write(d / "questions.json", {"language": old["language"] if old else doc.get("language", "English"),
                                  "total": total, "questions": have + new})
    _retry((d / "questions.draft.json").unlink)
    return {"published": len(have) + len(new), "total": total}


def _check_results(doc, n_questions: int) -> None:
    if not isinstance(doc, dict):
        raise UiError("results must be an object")
    if doc.get("no_score") is True:
        return
    for f in ("score", "percent", "answered"):
        if not isinstance(doc.get(f), (int, float)) or isinstance(doc.get(f), bool):
            raise UiError(f"results.{f} must be a number")
    if doc.get("band") not in BANDS:
        raise UiError(f"results.band must be one of {', '.join(BANDS)}")
    items = doc.get("items")
    if not isinstance(items, list) or [i.get("n") if isinstance(i, dict) else None for i in items] != list(range(1, n_questions + 1)):
        raise UiError(f"results.items must list questions 1..{n_questions} in order")
    for it in items:
        if it.get("verdict") not in VERDICTS:
            raise UiError(f"item {it['n']}: verdict must be one of {', '.join(VERDICTS)}")
        _text(it.get("model_answer"), f"item {it['n']}.model_answer")
        _text(it.get("why"), f"item {it['n']}.why")
        if "follow_up" in it:
            _text(it["follow_up"], f"item {it['n']}.follow_up", allow_empty=True)
    for t in doc.get("topics", []):
        if not isinstance(t, dict) or not isinstance(t.get("name"), str) \
                or not isinstance(t.get("points"), (int, float)) or not isinstance(t.get("asked"), int):
            raise UiError("results.topics entries need name, points, asked")
    for s in doc.get("study", []):
        if not isinstance(s, dict) or not isinstance(s.get("topic"), str) or not isinstance(s.get("tip"), str):
            raise UiError("results.study entries need topic and tip")


def publish_results(d: Path, doc: dict) -> None:
    d = Path(d)
    if phase(d) != "grading":
        raise UiConflict("results can only be published after answers are submitted")
    _check_results(doc, len(_read(d / "questions.json")["questions"]))
    _write(d / "results.json", doc)


# ---------- shared ----------

def state(d: Path) -> dict:
    d = Path(d)
    out = {"phase": phase(d), "round": finished_rounds(d) + 1, "listening": listening(d),
           "closed": (d / CLOSED).exists()}
    for key in ("setup", "questions", "draft", "answers", "results"):
        try:
            out[key] = _read(d / f"{key}.json")
        except UiError:
            out[key] = None
    return out


_READY = {"setup": "preparing", "answers": "grading"}


def _mark(d: Path, seconds: float) -> None:
    _write(d / LISTEN, {"until": time.time() + seconds})


def wait_for(d: Path, what: str, timeout: float, poll: float = 0.2, listen: bool = False):
    """Block until the page sends setup / answers for the current round; return it, or None on timeout.
    Raises Closed if the user clicked Exit.

    listen=True (after results): mark the folder so the page offers New interview, and keep waiting
    at least SETUP_GRACE seconds after the click so the user has time to choose the setup.
    """
    d = Path(d)
    path = d / f"{what}.json"
    end = time.monotonic() + timeout
    graced = False
    rounds_at_start = finished_rounds(d)
    if listen:
        _mark(d, timeout)
    try:
        while True:
            if (d / CLOSED).exists():
                raise Closed()
            if phase(d) == _READY[what]:
                try:
                    return _read(path)
                except UiError:
                    pass  # half-written by another process: try again
            if listen and not graced and finished_rounds(d) > rounds_at_start:  # New interview clicked
                graced = True
                end = max(end, time.monotonic() + SETUP_GRACE)
                _mark(d, end - time.monotonic())
            if time.monotonic() >= end:
                return None
            time.sleep(poll)
    finally:
        if listen:
            try:
                (d / LISTEN).unlink()
            except OSError:
                pass
