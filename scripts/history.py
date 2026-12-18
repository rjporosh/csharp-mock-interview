"""Interview history: load, validate, record, and per-topic statistics."""
import json
import os
import re
import tempfile
from pathlib import Path

from bank import LEVELS

DEFAULT_DIR = Path.home() / ".claude" / "csharp-interview"
DEFAULT_HISTORY = DEFAULT_DIR / "history.json"

RESULT_POINTS = {"right": 1.0, "partial": 0.5, "wrong": 0.0, "skipped": 0.0}
FORMATS = ("open", "mc", "mix")
MODES = ("open", "mc")
WEAK_THRESHOLD = 0.6
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class HistoryError(Exception):
    """History file unreadable, damaged, or unwritable."""


class SessionError(HistoryError):
    """The session to record is invalid."""


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_questions(questions, err, *, check_mode: bool) -> None:
    if not isinstance(questions, list) or not questions:
        raise err("questions must be a non-empty list")
    for i, qn in enumerate(questions):
        if not isinstance(qn, dict):
            raise err(f"questions[{i}] must be an object")
        for key in ("topic", "angle"):
            if not isinstance(qn.get(key), str) or not qn[key]:
                raise err(f"questions[{i}].{key} must be a non-empty string")
        if check_mode and qn.get("mode") not in MODES:
            raise err(f"questions[{i}].mode must be one of {', '.join(MODES)}")
        if qn.get("result") not in RESULT_POINTS:
            raise err(f"questions[{i}].result must be one of {', '.join(RESULT_POINTS)}")


def _check_stored(path: Path, i: int, s) -> None:
    def err(msg: str) -> HistoryError:
        return HistoryError(f"history file {path}: sessions[{i}]: {msg}")
    if not isinstance(s, dict):
        raise err("must be an object")
    for key in ("date", "level"):
        if key not in s:
            raise err(f"missing {key}")
    for key in ("score", "percent"):
        if not _is_number(s.get(key)):
            raise err(f"{key} must be a number")
    _check_questions(s.get("questions"), err, check_mode=False)


def load_history(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:  # UnicodeDecodeError is a ValueError
        raise HistoryError(f"cannot read history file {path}: {e}") from e
    if not isinstance(data, dict) or not isinstance(data.get("sessions"), list):
        raise HistoryError(f'history file {path} must be an object with a "sessions" list')
    for i, s in enumerate(data["sessions"]):
        _check_stored(path, i, s)
    return data["sessions"]


def validate_session(session: dict) -> None:
    """Raise SessionError if `session` (not yet scored) is malformed."""
    if not isinstance(session, dict):
        raise SessionError("session must be an object")
    date = session.get("date")
    if not isinstance(date, str) or not _DATE_RE.match(date):
        raise SessionError("date must be a YYYY-MM-DD string")
    if session.get("level") not in LEVELS:
        raise SessionError(f"level must be one of {', '.join(LEVELS)}")
    if session.get("format") not in FORMATS:
        raise SessionError(f"format must be one of {', '.join(FORMATS)}")
    if not isinstance(session.get("language"), str):
        raise SessionError("language must be a string")
    requested = session.get("requested")
    if not isinstance(requested, int) or isinstance(requested, bool):
        raise SessionError("requested must be an integer")
    _check_questions(session.get("questions"), SessionError, check_mode=True)


def record_session(path: Path, session: dict) -> dict:
    path = Path(path)
    validate_session(session)
    sessions = load_history(path)
    score = sum(RESULT_POINTS[qn["result"]] for qn in session["questions"])
    if score == int(score):
        score = int(score)  # "7/10", not "7.0/10"
    stored = dict(session)
    stored["score"] = score
    stored["percent"] = round(100 * score / len(session["questions"]))
    sessions.append(stored)

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"sessions": sessions}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return stored


def topic_accuracy(sessions: list[dict]) -> dict[str, float]:
    totals: dict[str, list[float]] = {}
    for s in sessions:
        for qn in s["questions"]:
            totals.setdefault(qn["topic"], []).append(RESULT_POINTS[qn["result"]])
    return {t: sum(v) / len(v) for t, v in totals.items()}


def recent_pairs(sessions: list[dict], n: int) -> set[tuple[str, str]]:
    if n <= 0:
        return set()
    return {(qn["topic"], qn["angle"]) for s in sessions[-n:] for qn in s["questions"]}


def summary(sessions: list[dict]) -> dict:
    last = None
    if sessions:
        s = sessions[-1]
        last = {
            "date": s["date"],
            "level": s["level"],
            "score": s["score"],
            "answered": len(s["questions"]),
            "percent": s["percent"],
        }
    weak = sorted(
        (t for t, a in topic_accuracy(sessions).items() if a < WEAK_THRESHOLD),
        key=lambda t: (topic_accuracy(sessions)[t], t),
    )
    return {"sessions": len(sessions), "last": last, "weakest": weak[:3]}
