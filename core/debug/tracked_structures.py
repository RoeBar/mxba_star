"""
Transparent proxies that record mutations to a `DebugTracker`.

The DebugController swaps `algo.open_f`, `algo.open_b`, `algo.closed_f`,
`algo.closed_b`, `algo.wall_list`, `algo.sensing` for these proxies after
`init_stats()` has built the underlying structures. All read paths used
by the algorithms and the visualization remain identical (delegated /
inherited), and write paths emit deltas to the tracker.
"""

from typing import Tuple

from core.data_structures.Node import Node
from core.data_structures.Open_list import Open_list
from core.debug.debug_tracker import (
    ClosedDel,
    ClosedSet,
    DebugTracker,
    OpenAdd,
    OpenPop,
    SensingAdd,
    WallAdd,
    capture_fields,
)


class TrackedOpenList:
    """
    Composition wrapper around `Open_list`. Forwards every read to the
    wrapped instance via `__getattr__`. Push and pop are intercepted to
    record deltas. Exposes `_real` so the controller can unwrap.
    """

    __slots__ = ("_real", "_direction", "_tracker")

    def __init__(self, real: Open_list, direction: int, tracker: DebugTracker):
        self._real = real
        self._direction = direction
        self._tracker = tracker

    # Forward unknown attribute reads (peek, get, is_empty, is_open, _hash, _heap, name, ...)
    def __getattr__(self, item):
        return getattr(self._real, item)

    def __len__(self) -> int:
        return len(self._real)

    def __contains__(self, position) -> bool:
        return position in self._real

    def push(self, vn: Node) -> None:
        prev_node = self._real._hash.get(vn.position)
        prev_fields = capture_fields(prev_node) if prev_node is not None else None
        new_fields_before = capture_fields(vn)
        self._real.push(vn)
        if self._tracker.recording:
            self._tracker.record(OpenAdd(
                self._direction, vn.position,
                prev_node, prev_fields,
                vn, new_fields_before,
            ))

    def pop(self) -> Node:
        # Snapshot the top of the heap BEFORE popping so popped_fields
        # reflect the state at pop time (in case the algorithm later mutates).
        peeked = self._real.peek()
        peeked_fields = capture_fields(peeked) if peeked is not None else None

        vn = self._real.pop()
        if vn is not None and self._tracker.recording:
            # peek and pop should agree on the same Node ref.
            fields = peeked_fields if peeked is vn else capture_fields(vn)
            self._tracker.record(OpenPop(self._direction, vn, fields))
        return vn


class TrackedDict(dict):
    """
    Subclass of dict that records assignment deltas. The algorithm uses
    closed_f / closed_b as plain dicts (`d[pos] = node`, `pos in d`,
    `d.get(pos)`, iteration). All read paths remain inherited.
    """

    def __init__(self, direction: int, tracker: DebugTracker, initial=None):
        super().__init__(initial or {})
        self._direction = direction
        self._tracker = tracker

    @property
    def _real(self):  # for symmetry with TrackedOpenList
        return self

    def __setitem__(self, key, value) -> None:
        if self._tracker.recording:
            prev = super().get(key)
            prev_fields = capture_fields(prev) if prev is not None else None
            new_fields = capture_fields(value)
            super().__setitem__(key, value)
            self._tracker.record(ClosedSet(
                self._direction, key,
                prev, prev_fields,
                value, new_fields,
            ))
        else:
            super().__setitem__(key, value)

    def __delitem__(self, key) -> None:
        if self._tracker.recording:
            prev = super().get(key)
            prev_fields = capture_fields(prev) if prev is not None else None
            super().__delitem__(key)
            if prev is not None:
                self._tracker.record(ClosedDel(self._direction, key, prev, prev_fields))
        else:
            super().__delitem__(key)


class TrackedSet(set):
    """
    Subclass of set that records add deltas. Used for `wall_list` and
    `sensing`. The algorithm only calls `add`, `__contains__`, `__iter__`,
    `__len__`, and set-union (`|`) — all of which remain inherited.
    """

    def __init__(self, kind: str, tracker: DebugTracker, initial=()):
        super().__init__(initial)
        self._kind = kind  # "wall" or "sensing"
        self._tracker = tracker

    @property
    def _real(self):
        return self

    def add(self, value) -> None:
        is_new = value not in self
        super().add(value)
        if is_new and self._tracker.recording:
            if self._kind == "wall":
                self._tracker.record(WallAdd(value))
            else:
                self._tracker.record(SensingAdd(value))


def attach_trackers(algo, tracker: DebugTracker) -> None:
    """
    Replace the algorithm's mutable state surfaces with tracked proxies.
    Must be called AFTER `init_stats()` has constructed the originals
    (i.e. after the first `next()` of search reaches the initial yield,
    OR right after a manual init).

    Supports bidirectional (`open_f`/`open_b`/`closed_f`/`closed_b`) and
    unidirectional (`open_list`/`closed_list`) algorithms.
    """
    if getattr(algo, "open_f", None) is not None:
        # Bidirectional
        if not isinstance(algo.open_f, TrackedOpenList):
            algo.open_f = TrackedOpenList(algo.open_f, direction=0, tracker=tracker)
        if not isinstance(algo.open_b, TrackedOpenList):
            algo.open_b = TrackedOpenList(algo.open_b, direction=1, tracker=tracker)

        if not isinstance(algo.closed_f, TrackedDict):
            algo.closed_f = TrackedDict(direction=0, tracker=tracker, initial=algo.closed_f)
        if not isinstance(algo.closed_b, TrackedDict):
            algo.closed_b = TrackedDict(direction=1, tracker=tracker, initial=algo.closed_b)
    elif getattr(algo, "open_list", None) is not None:
        # Unidirectional (A*, MXA*, ...)
        if not isinstance(algo.open_list, TrackedOpenList):
            algo.open_list = TrackedOpenList(algo.open_list, direction=0, tracker=tracker)
        if not isinstance(algo.closed_list, TrackedDict):
            algo.closed_list = TrackedDict(
                direction=0, tracker=tracker, initial=algo.closed_list
            )

    if hasattr(algo, "wall_list") and not isinstance(algo.wall_list, TrackedSet):
        algo.wall_list = TrackedSet(kind="wall", tracker=tracker, initial=algo.wall_list)
    if hasattr(algo, "sensing") and not isinstance(algo.sensing, TrackedSet):
        algo.sensing = TrackedSet(kind="sensing", tracker=tracker, initial=algo.sensing)
