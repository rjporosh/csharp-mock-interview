"""Randomly choose topic + angle pairs for an interview."""
from __future__ import annotations

import math
import random

from bank import LEVELS, Angle, Topic
from history import FORMATS, WEAK_THRESHOLD, recent_pairs, topic_accuracy

MIN_COUNT, MAX_COUNT = 5, 30
EXCLUSION_WINDOW = 3
JUDGMENT_SHARE = 0.4
CODE_SHARE = 0.3  # exactly floor(CODE_SHARE * count) code questions; the rest are conceptual

# Mix format: how many questions are open answers (the rest are multiple choice).
# Counts not listed use the level's share of the count, rounded.
MIX_OPEN = {
    "junior": {5: (1,), 10: (3, 4), 15: (5,), 20: (8,)},
    "mid": {5: (1,), 10: (3, 4), 15: (5,), 20: (8,)},
    "senior": {5: (2,), 10: (4,), 15: (7,), 20: (10,)},
}
MIX_OPEN_SHARE = {"junior": 0.37, "mid": 0.37, "senior": 0.47}


def mix_open_target(level: str, count: int, rng: random.Random) -> int:
    options = MIX_OPEN[level].get(count)
    if options:
        return rng.choice(options)
    return min(count - 1, max(1, round(MIX_OPEN_SHARE[level] * count)))


class PickError(ValueError):
    """The requested interview cannot be built."""


def _allowed(topic: Topic, angle: Angle) -> bool:
    return not (angle.needs_runnable and not topic.runnable)


def _kind_ok(angle: Angle, kind: str) -> bool:
    if kind == "judgment":
        return angle.judgment
    if kind == "code":
        return angle.code
    return not angle.code  # "concept"


def _available(topic: Topic, kind: str, pairs: dict[str, list[Angle]],
               recent: set[tuple[str, str]], used_pairs: set[tuple[str, str]],
               skip_used_pairs: bool, mc_only: bool = False) -> list[Angle]:
    return [
        a for a in pairs[topic.id]
        if _kind_ok(a, kind) and (topic.id, a.id) not in recent
        and not (mc_only and not a.mc)
        and not (skip_used_pairs and (topic.id, a.id) in used_pairs)
    ]


def _fill(slots: list[str], el_topics: list[Topic], pairs: dict[str, list[Angle]],
          recent: set[tuple[str, str]], accuracy: dict[str, float],
          rng: random.Random, max_open_only: int | None = None) -> list[tuple[Topic, Angle]]:
    """max_open_only caps angles that can only be asked open (mc: no), for mix format."""
    used_topics: set[str] = set()
    open_only = 0
    used_pairs: set[tuple[str, str]] = set()
    chosen: list[tuple[Topic, Angle]] = []
    for kind in slots:
        mc_only = max_open_only is not None and open_only >= max_open_only
        cands = [(t, _available(t, kind, pairs, recent, used_pairs, False, mc_only))
                 for t in el_topics if t.id not in used_topics]
        cands = [(t, av) for t, av in cands if av]
        if not cands:
            cands = [(t, _available(t, kind, pairs, recent, used_pairs, True, mc_only))
                     for t in el_topics if t.id in used_topics]
            cands = [(t, av) for t, av in cands if av]
        if not cands:
            raise PickError("pool exhausted")
        weights = [2 if accuracy.get(t.id, 1.0) < WEAK_THRESHOLD else 1 for t, _ in cands]
        topic, av = rng.choices(cands, weights=weights, k=1)[0]
        angle = rng.choice(av)
        used_topics.add(topic.id)
        used_pairs.add((topic.id, angle.id))
        open_only += not angle.mc
        chosen.append((topic, angle))
    return chosen


def pick(topics: list[Topic], angles: list[Angle], level: str, count: int,
         fmt: str, sessions: list[dict], rng: random.Random) -> list[dict]:
    if level not in LEVELS:
        raise PickError(f"unknown level {level!r}; expected one of {', '.join(LEVELS)}")
    if fmt not in FORMATS:
        raise PickError(f"unknown format {fmt!r}; expected one of {', '.join(FORMATS)}")
    if not isinstance(count, int) or not MIN_COUNT <= count <= MAX_COUNT:
        raise PickError(f"count must be between {MIN_COUNT} and {MAX_COUNT}, got {count!r}")

    el_topics = [t for t in topics if level in t.levels]
    el_angles = [a for a in angles if level in a.levels and (fmt != "mc" or a.mc)]
    pairs = {t.id: [a for a in el_angles if _allowed(t, a)] for t in el_topics}

    accuracy = topic_accuracy(sessions)
    slots = ["judgment"] * (math.ceil(JUDGMENT_SHARE * count) if level == "senior" else 0)
    slots += ["code"] * math.floor(CODE_SHARE * count)
    slots += ["concept"] * (count - len(slots))
    open_target = mix_open_target(level, count, rng) if fmt == "mix" else None

    # Relax the exclusion window until the slots (not just the topic count) can be filled.
    chosen = None
    for k in range(EXCLUSION_WINDOW, -1, -1):
        recent = recent_pairs(sessions, k)
        if k > 0:
            fresh = sum(1 for t in el_topics
                        if any((t.id, a.id) not in recent for a in pairs[t.id]))
            # Topics may repeat once every eligible topic is used, so never demand more
            # fresh topics than exist (junior has fewer topics than MAX_COUNT). When
            # repeats are unavoidable anyway, keep at least the last session excluded.
            repeats_unavoidable = count > len(el_topics)
            if fresh < min(count, len(el_topics)) and not (k == 1 and repeats_unavoidable):
                continue
        state = rng.getstate()
        try:
            chosen = _fill(slots, el_topics, pairs, recent, accuracy, rng, open_target)
            break
        except PickError:
            rng.setstate(state)
    if chosen is None:
        raise PickError(f"cannot fill {count} {fmt} questions at level {level}: pool exhausted")

    open_idx: set[int] = set()
    if fmt == "mix":
        open_idx = {i for i, (_, a) in enumerate(chosen) if not a.mc}
        flexible = [i for i, (_, a) in enumerate(chosen) if a.mc]
        open_idx |= set(rng.sample(flexible, max(0, open_target - len(open_idx))))
    items = []
    for idx, (topic, angle) in enumerate(chosen):
        if fmt == "mix":
            mode = "open" if idx in open_idx else "mc"
        else:
            mode = fmt
        items.append({"topic": topic.id, "topic_name": topic.name, "angle": angle.id,
                      "angle_name": angle.name, "mode": mode, "runnable": topic.runnable})
    rng.shuffle(items)
    return items
