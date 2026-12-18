"""CLI entry point: version / summary / pick / record, plus serve / wait / publish / grade for the browser
interview. Every command prints one JSON document."""
import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bank import BankError, LEVELS, load_bank  # noqa: E402
from history import (DEFAULT_HISTORY, HistoryError, SessionError, load_history,  # noqa: E402
                     record_session, summary)
from picker import PickError, pick  # noqa: E402
import session as S  # noqa: E402
from version import DEFAULT_CACHE, get_version_info  # noqa: E402

_VERSION_KEYS = ("dotnet_latest", "dotnet_lts", "csharp_latest", "csharp_confirmed",
                 "local_sdk_max", "checked_at")


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"error: {message}\n")


def _emit(doc: dict) -> None:
    print(json.dumps(doc, ensure_ascii=False))


def _fail(code: int, message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return code


def _history_or_warn(path: Path) -> tuple[list[dict], str | None]:
    try:
        return load_history(path), None
    except HistoryError as e:
        return [], f"{e}; continuing without history"


def _cmd_version(args) -> int:
    try:
        info = get_version_info(cache_path=args.cache, refresh=args.refresh)
    except Exception as e:  # never a traceback
        info = dict.fromkeys(_VERSION_KEYS)
        info.update(source="none", warning=f"version check failed: {e}")
    _emit(info)
    return 0


def _cmd_summary(args) -> int:
    sessions, warning = _history_or_warn(args.history)
    out = summary(sessions)
    try:
        names = {t.id: t.name for t in load_bank()[0]}
    except (BankError, OSError):
        names = {}
    out["weakest_names"] = [names.get(t, t) for t in out["weakest"]]
    if warning:
        out["warning"] = warning
    _emit(out)
    return 0


def _cmd_pick(args) -> int:
    sessions, warning = _history_or_warn(args.history)
    try:
        topics, angles = load_bank(args.bank)
        items = pick(topics, angles, args.level, args.count, args.format, sessions, random.Random())
    except (PickError, BankError) as e:
        return _fail(2, str(e))
    out = {"items": items}
    if warning:
        out["warning"] = warning
    _emit(out)
    return 0


def _cmd_record(args) -> int:
    try:
        session = json.loads(args.file.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        return _fail(2, f"cannot read session file {args.file}: {e}")
    try:
        stored = record_session(args.history, session)
    except SessionError as e:  # the session JSON is wrong: fix the named field
        return _fail(4, str(e))
    except (HistoryError, OSError) as e:  # history damaged or unwritable: left untouched
        return _fail(3, str(e))
    _emit(stored)
    return 0


def _version_or_none() -> dict:
    try:
        return get_version_info()
    except Exception:  # never a traceback: the page falls back to "couldn't check"
        return {"source": "none"}


def _context(history_path: Path, info: dict | None = None) -> dict:
    info = info if info is not None else _version_or_none()
    sessions, warning = _history_or_warn(history_path)
    out = summary(sessions)
    try:
        names = {t.id: t.name for t in load_bank()[0]}
    except (BankError, OSError):
        names = {}
    return {"csharp_latest": info.get("csharp_latest"), "dotnet_latest": info.get("dotnet_latest"),
            "source": info.get("source"), "last": out["last"],
            "weakest_names": [names.get(t, t) for t in out["weakest"]], "history_warning": warning}


def _cmd_serve(args) -> int:
    from server import serve  # imported here: the other commands never need http.server
    try:
        info = _version_or_none()  # checked once; history is read again for every new round
        serve(args.dir, port=args.port, context=lambda: _context(args.history, info), history_path=args.history,
              open_browser=not args.no_open)
    except OSError as e:
        return _fail(3, f"cannot start the local server: {e}")
    except KeyboardInterrupt:
        pass
    return 0


def _pick_for(folder: Path, setup: dict, history: Path) -> list[dict]:
    """Pick this round's items and keep them in plan.json. Question 1 is shown while the rest is still
    being written, so it is one that needs no code run and no web page."""
    sessions, _ = _history_or_warn(history)
    topics, angles = load_bank()
    items = pick(topics, angles, setup["level"], setup["count"], setup["format"], sessions, random.Random())
    quick = next((i for i, it in enumerate(items) if it["angle"] not in ("predict-output", "spot-bug")
                  and it["topic"] != "recent-csharp"), 0)
    items[0], items[quick] = items[quick], items[0]
    S._write(folder / "plan.json", {"items": items})
    return items


def _cmd_wait(args) -> int:
    try:
        doc = S.wait_for(args.dir, args.what, timeout=args.timeout, listen=args.listen)
    except S.Closed:
        _emit({"closed": True})
        return 7
    if doc is None:
        return _fail(5, f"no {args.what} yet after {args.timeout:g}s; run wait again")
    if args.pick and args.what == "setup":
        try:
            doc = {**doc, "items": _pick_for(args.dir, doc, args.history)}
        except (PickError, BankError) as e:
            return _fail(2, str(e))
    _emit(doc)
    return 0


def _cmd_publish(args) -> int:
    try:
        _emit(S.publish_questions(args.dir))
    except S.UiConflict as e:
        return _fail(6, str(e))
    except S.UiError as e:  # the draft is wrong: the message names the field
        return _fail(4, str(e))
    return 0


def _cmd_grade(args) -> int:
    from grade import grade
    try:
        out = grade(args.dir, args.history, timeout=args.timeout)
    except S.UiConflict as e:
        return _fail(6, str(e))
    except S.UiError as e:  # review.json or verdicts.json is wrong: the message names the field
        return _fail(4, str(e))
    if out is None:
        return _fail(5, f"no answers yet after {args.timeout:g}s; run grade again")
    _emit(out)
    return 0


def _build_parser() -> argparse.ArgumentParser:
    p = _Parser(prog="interview.py")
    sub = p.add_subparsers(dest="command", required=True, parser_class=_Parser)

    v = sub.add_parser("version", help="latest C#/.NET version info")
    v.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    v.add_argument("--refresh", action="store_true")
    v.set_defaults(func=_cmd_version)

    s = sub.add_parser("summary", help="history summary")
    s.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    s.set_defaults(func=_cmd_summary)

    k = sub.add_parser("pick", help="pick randomized questions")
    k.add_argument("--level", required=True, choices=LEVELS)
    k.add_argument("--count", required=True, type=int)
    k.add_argument("--format", required=True, choices=("open", "mc", "mix"))
    k.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    k.add_argument("--bank", type=Path, default=None)
    k.set_defaults(func=_cmd_pick)

    r = sub.add_parser("record", help="record a finished session")
    r.add_argument("--file", required=True, type=Path, help="UTF-8 JSON session file")
    r.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    r.set_defaults(func=_cmd_record)

    sv = sub.add_parser("serve", help="run the browser interview server (blocks; run in background)")
    sv.add_argument("--dir", required=True, type=Path)
    sv.add_argument("--port", type=int, default=None)
    sv.add_argument("--no-open", action="store_true", help="don't open the browser")
    sv.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    sv.set_defaults(func=_cmd_serve)

    w = sub.add_parser("wait", help="wait for the page to send setup or answers")
    w.add_argument("--dir", required=True, type=Path)
    w.add_argument("--for", dest="what", required=True, choices=("setup", "answers"))
    w.add_argument("--timeout", type=float, default=540)
    w.add_argument("--listen", action="store_true",
                   help="after results: offer New interview in the page while waiting for the next setup")
    w.add_argument("--pick", action="store_true", help="with --for setup: also pick the topics (plan.json)")
    w.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    w.set_defaults(func=_cmd_wait)

    pb = sub.add_parser("publish", help="check questions.draft.json and show its questions in the page")
    pb.add_argument("--dir", required=True, type=Path)
    pb.set_defaults(func=_cmd_publish)

    g = sub.add_parser("grade", help="wait for the answers, then show the results and save the session")
    g.add_argument("--dir", required=True, type=Path)
    g.add_argument("--timeout", type=float, default=540)
    g.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    g.set_defaults(func=_cmd_grade)
    return p


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        args = _build_parser().parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
