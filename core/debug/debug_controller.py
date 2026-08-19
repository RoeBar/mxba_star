"""
Time-travel debug controller.

Drives a search algorithm (bidirectional MXBA* or unidirectional MXA*/A*)
one EXP iteration at a time and records each iteration's mutations as deltas.
Supports forward and backward stepping. The algorithm's grid is never copied;
only delta records of frontier and scalar mutations are stored.
"""

from typing import Optional, Tuple
import traceback

from core.data_structures.Node import Node
from core.debug.debug_tracker import (
    DebugTracker,
    apply_redo,
    apply_undo,
    diff_node_fields,
    diff_scalars,
    snapshot_node_fields,
    snapshot_scalars,
)
from core.debug.tracked_structures import attach_trackers


class DebugController:
    """
    Wraps an algorithm instance and exposes step_forward / step_back.

    Attributes (read-only outputs for the GUI):
        algorithm: the underlying algorithm instance (with tracked structures).
        iter_idx: number of EXP iterations currently applied.
        head_idx: max iter_idx ever advanced into (== len(tracker.iterations)).
        current_node: Node popped+expanded in the most recent iteration (or None).
        final_path / final_cost: populated once the generator finishes.
        done: True once the generator is exhausted or hit a fatal error.
        error: str message if the algorithm raised (e.g. reopen); None otherwise.
    """

    def __init__(self, algorithm_class, grid, start_pos: Tuple, goal_pos: Tuple,
                 dimensions: Optional[Tuple] = None):
        self.algorithm_class = algorithm_class

        if dimensions is not None:
            self.algorithm = algorithm_class(grid, start_pos, goal_pos, dimensions)
        else:
            self.algorithm = algorithm_class(grid, start_pos, goal_pos)

        self.algorithm.visualize = True

        self.tracker = DebugTracker()

        self.start_pos = start_pos
        self.goal_pos = goal_pos

        self.iter_idx: int = 0
        self.current_node: Optional[Node] = None
        self.final_path: list = []
        self.final_cost = None
        self.done: bool = False
        self.error: Optional[str] = None

        # Last yielded payload from the generator (kept for inspection)
        self._last_yield: dict = {}

        # Build the generator and run until the first (initial-state) yield.
        vs = Node(start_pos)
        vg = Node(goal_pos)
        self._generator = self.algorithm.search(vs, vg)
        try:
            self._last_yield = next(self._generator)
        except StopIteration as e:
            # Search terminated immediately (degenerate case).
            self.done = True
            if e.value:
                self.final_cost = e.value.get('cost', -1)
                self.final_path = e.value.get('path', []) or []
            return
        except Exception as e:
            self._fail_with_error(e)
            return

        # Attach tracking proxies AFTER init_stats has built the originals
        # and the start nodes have been seeded. Recording starts now, so
        # only iteration mutations are captured (the initial state is the
        # baseline at iter_idx == 0).
        attach_trackers(self.algorithm, self.tracker)

        # Capture the baseline scalar snapshot for the first iteration's
        # boundary diff.
        self._scalar_snapshot = snapshot_scalars(self.algorithm)

    def _fail_with_error(self, exc: Exception) -> None:
        """Record a fatal algorithm error without crashing the GUI."""
        traceback.print_exc()
        self.error = f"{type(exc).__name__}: {exc}"
        self.done = True
        print(f"[DebugController] Search error (GUI stays open): {self.error}")

    @property
    def head_idx(self) -> int:
        return len(self.tracker.iterations)

    @property
    def can_step_forward(self) -> bool:
        return (self.iter_idx < self.head_idx) or (not self.done)

    @property
    def can_step_back(self) -> bool:
        return self.iter_idx > 0

    def step_forward(self) -> bool:
        """Advance one EXP iteration. Returns True if state changed."""
        if self.iter_idx < self.head_idx:
            return self._redo_iteration()
        if self.done:
            return False
        return self._advance_generator()

    def step_back(self) -> bool:
        """Undo one EXP iteration. Returns True if state changed."""
        if self.iter_idx == 0:
            return False
        deltas = self.tracker.iterations[self.iter_idx - 1]
        self.tracker.recording = False
        try:
            for d in reversed(deltas):
                apply_undo(self.algorithm, d)
        finally:
            self.tracker.recording = True

        self.iter_idx -= 1
        # Refresh the visible "current node" pointer from the new head iteration.
        self.current_node = self._current_node_for(self.iter_idx)
        # If the search had finished and we step back, keep `done` flag but
        # let the GUI show the path-less state again.
        return True

    def _redo_iteration(self) -> bool:
        deltas = self.tracker.iterations[self.iter_idx]
        self.tracker.recording = False
        try:
            for d in deltas:
                apply_redo(self.algorithm, d)
        finally:
            self.tracker.recording = True
        self.iter_idx += 1
        self.current_node = self._current_node_for(self.iter_idx)
        return True

    def _advance_generator(self) -> bool:
        before_scalars = snapshot_scalars(self.algorithm)
        before_nodes = snapshot_node_fields(self.algorithm)
        try:
            payload = next(self._generator)
            self._last_yield = payload or {}
        except StopIteration as e:
            # Algorithm finished. Commit any in-flight deltas + boundary diffs
            # as the final iteration so step_back can undo them cleanly.
            self._commit_boundary_diffs(before_scalars, before_nodes)
            if self.tracker.current_iter_deltas:
                self.tracker.commit()
                self.iter_idx += 1
            self.done = True
            if e.value:
                self.final_cost = e.value.get('cost', -1)
                self.final_path = e.value.get('path', []) or []
            return True
        except Exception as e:
            # Fatal algorithm error (e.g. reopen assert). Keep the board and
            # timeline so the user can step back and inspect.
            try:
                self._commit_boundary_diffs(before_scalars, before_nodes)
                if self.tracker.current_iter_deltas:
                    self.tracker.commit()
                    self.iter_idx += 1
                    self.current_node = self._current_node_for(self.iter_idx)
            except Exception:
                self.tracker.discard_current()
            self._fail_with_error(e)
            return True

        # The generator may yield a "final state" payload (with non-None
        # 'path') instead of an EXP iteration. Treat the in-flight mutations
        # as a final iteration just like the StopIteration case.
        if payload and payload.get('path') is not None:
            self._commit_boundary_diffs(before_scalars, before_nodes)
            if self.tracker.current_iter_deltas:
                self.tracker.commit()
                self.iter_idx += 1
            self.final_path = payload.get('path') or []
            self.final_cost = payload.get('cost', -1)
            self.done = True
            return True

        # Boundary diffs for a normal EXP iteration.
        self._commit_boundary_diffs(before_scalars, before_nodes)
        self.tracker.commit()
        self.iter_idx += 1

        # Track the popped/expanded node for the iteration we just produced.
        self.current_node = payload.get('current_node') if payload else None
        return True

    def _commit_boundary_diffs(self, before_scalars: dict, before_nodes: dict) -> None:
        """Append per-iteration scalar and node-field diffs to the in-flight
        delta list. Called once per real EXP iteration (or once at the
        terminating yield)."""
        after_scalars = snapshot_scalars(self.algorithm)
        for sc in diff_scalars(before_scalars, after_scalars):
            self.tracker.record(sc)

        after_nodes = snapshot_node_fields(self.algorithm)
        for nfc in diff_node_fields(before_nodes, after_nodes):
            self.tracker.record(nfc)

    def _current_node_for(self, idx: int) -> Optional[Node]:
        """Best-effort: look up the popped node for the given iter_idx by
        scanning the iteration's deltas for the most-recent OpenPop.
        Returns None for iter_idx == 0 (initial state)."""
        if idx == 0:
            return None
        from core.debug.debug_tracker import OpenPop
        for d in reversed(self.tracker.iterations[idx - 1]):
            if isinstance(d, OpenPop):
                return d.popped_node
        return None

    # Convenience accessors for the metrics panel
    @property
    def up(self):
        return getattr(self.algorithm, 'UP', float('inf'))

    @property
    def lb(self):
        return getattr(self.algorithm, 'LB', 0)

    @property
    def is_bidirectional(self) -> bool:
        return getattr(self.algorithm, 'open_f', None) is not None

    @property
    def forward_f_min(self):
        op = getattr(self.algorithm, 'open_f', None)
        if op is None:
            op = getattr(self.algorithm, 'open_list', None)
        if op is None or op.is_empty():
            return None
        peeked = op.peek()
        return peeked.f if peeked is not None else None

    @property
    def backward_f_min(self):
        op = getattr(self.algorithm, 'open_b', None)
        if op is None or op.is_empty():
            return None
        peeked = op.peek()
        return peeked.f if peeked is not None else None
