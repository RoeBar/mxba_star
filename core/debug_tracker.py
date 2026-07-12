"""
Delta records for the time-travel debugger.

A `DebugTracker` collects per-iteration mutations (deltas) emitted by the
tracked data-structure proxies. Each iteration's deltas are stored as a
list; undo/redo simply walks that list in reverse / forward order.

The grid is never copied. Only changes to the small mutable state surfaces
of bidirectional (open_f/open_b) or unidirectional (open_list) algorithms
are recorded.

Node-field handling
-------------------
Algorithms mutate Node instances in place (e.g. `vn.h = new_h` during the
lazy heuristic update path of MXBAE*). To make undo/redo restore the
exact field values that existed at iteration K, we:

1. Capture the relevant Node's field snapshot at the moment a delta is
   recorded (push time, pop time, or dict-set time).
2. Run a boundary node-field diff at iteration end over every Node still
   present in the four frontier structures. Any Node whose g/h/f/parent/
   generation_iteration changed during the iteration produces a
   `NodeFieldChange` delta. This catches mutations that don't go through
   any tracked operation (e.g. LE_V2's closed-rediscovery in-place
   `existing_closed.g = ...`).
"""

from typing import Any, List, Optional, Tuple

from core.data_structures.Node import Node


# A Node-field tuple snapshot: (g, h, f, parent, generation_iteration).
NodeFields = Tuple[Any, Any, Any, Any, Any]


def capture_fields(node: Node) -> NodeFields:
    return (node.g, node.h, node.f, node.parent, node.generation_iteration)


def restore_fields(node: Node, fields: NodeFields) -> None:
    node.g = fields[0]
    node.h = fields[1]
    node.f = fields[2]
    node.parent = fields[3]
    node.generation_iteration = fields[4]


class Delta:
    """Marker base class for delta records."""
    __slots__ = ()


class OpenAdd(Delta):
    """A node was pushed to open_f (direction=0) or open_b (direction=1).

    `prev_node` is whatever was at `position` before this push (or None).
    `prev_fields` snapshots its g/h/f/parent/gen_iter at push time so undo
    can restore both identity AND field values.
    `new_node` and `new_fields` are likewise captured at push time so redo
    inserts the Node with its original push-time field values.
    """
    __slots__ = ("direction", "position", "prev_node", "prev_fields",
                 "new_node", "new_fields")

    def __init__(self, direction: int, position: Tuple,
                 prev_node: Optional[Node], prev_fields: Optional[NodeFields],
                 new_node: Node, new_fields: NodeFields):
        self.direction = direction
        self.position = position
        self.prev_node = prev_node
        self.prev_fields = prev_fields
        self.new_node = new_node
        self.new_fields = new_fields


class OpenPop(Delta):
    """A node was removed from open_f / open_b via Open_list.pop()."""
    __slots__ = ("direction", "popped_node", "popped_fields")

    def __init__(self, direction: int, popped_node: Node, popped_fields: NodeFields):
        self.direction = direction
        self.popped_node = popped_node
        self.popped_fields = popped_fields


class ClosedSet(Delta):
    """closed_f or closed_b dict was assigned at `position`."""
    __slots__ = ("direction", "position", "prev_node", "prev_fields",
                 "new_node", "new_fields")

    def __init__(self, direction: int, position: Tuple,
                 prev_node: Optional[Node], prev_fields: Optional[NodeFields],
                 new_node: Node, new_fields: NodeFields):
        self.direction = direction
        self.position = position
        self.prev_node = prev_node
        self.prev_fields = prev_fields
        self.new_node = new_node
        self.new_fields = new_fields


class ClosedDel(Delta):
    """closed_f / closed_b had an entry deleted (rare)."""
    __slots__ = ("direction", "position", "prev_node", "prev_fields")

    def __init__(self, direction: int, position: Tuple,
                 prev_node: Node, prev_fields: NodeFields):
        self.direction = direction
        self.position = position
        self.prev_node = prev_node
        self.prev_fields = prev_fields


class NodeFieldChange(Delta):
    """A Node's mutable fields changed during an iteration without going
    through any tracked container operation. Captured by boundary diff."""
    __slots__ = ("node", "prev_fields", "new_fields")

    def __init__(self, node: Node, prev_fields: NodeFields, new_fields: NodeFields):
        self.node = node
        self.prev_fields = prev_fields
        self.new_fields = new_fields


class WallAdd(Delta):
    __slots__ = ("position",)

    def __init__(self, position: Tuple):
        self.position = position


class SensingAdd(Delta):
    __slots__ = ("position",)

    def __init__(self, position: Tuple):
        self.position = position


class ScalarChange(Delta):
    """A simple algorithm-level scalar attribute changed value."""
    __slots__ = ("name", "prev_value", "new_value")

    def __init__(self, name: str, prev_value: Any, new_value: Any):
        self.name = name
        self.prev_value = prev_value
        self.new_value = new_value


# Scalars whose changes are captured by snapshot diff at iteration boundaries.
TRACKED_SCALARS: Tuple[str, ...] = (
    "UP",
    "LB",
    "direction",
    "direction_flip_count",
    "meeting_node",
    "last_iteration_f",
    "last_iteration_b",
    "lazy_switch",
    "nodes_expanded",
    "nodes_generated",
    "expanded_f",
    "expanded_b",
    "generated_f",
    "generated_b",
    "local_generated",
    "local_expanded",
    "local_walls",
    "latest_oracle_path",
)


class DebugTracker:
    """
    Collects deltas during a single EXP iteration. The DebugController
    commits the in-flight list to `iterations` after each step.
    """

    def __init__(self):
        self.iterations: List[List[Delta]] = []
        self.current_iter_deltas: List[Delta] = []
        self.recording: bool = True

    def record(self, delta: Delta) -> None:
        if self.recording:
            self.current_iter_deltas.append(delta)

    def commit(self) -> List[Delta]:
        """Finalize current_iter_deltas into a new iteration entry."""
        deltas = self.current_iter_deltas
        self.iterations.append(deltas)
        self.current_iter_deltas = []
        return deltas

    def discard_current(self) -> None:
        self.current_iter_deltas = []


def snapshot_scalars(algo) -> dict:
    """Capture the current values of every tracked scalar attribute."""
    snap = {}
    for name in TRACKED_SCALARS:
        snap[name] = getattr(algo, name, None)
    return snap


def diff_scalars(before: dict, after: dict) -> List[ScalarChange]:
    """Produce one ScalarChange per scalar that differs between before/after."""
    changes: List[ScalarChange] = []
    for name in TRACKED_SCALARS:
        prev_v = before.get(name)
        new_v = after.get(name)
        if prev_v is not new_v and prev_v != new_v:
            changes.append(ScalarChange(name, prev_v, new_v))
    return changes


def _resolve_open(algo, direction: int):
    """Open list for a direction: bi open_f/open_b, or uni open_list."""
    if getattr(algo, "open_f", None) is not None:
        return algo.open_f if direction == 0 else algo.open_b
    return getattr(algo, "open_list", None)


def _resolve_closed(algo, direction: int):
    """Closed dict for a direction: bi closed_f/closed_b, or uni closed_list."""
    if getattr(algo, "closed_f", None) is not None:
        return algo.closed_f if direction == 0 else algo.closed_b
    return getattr(algo, "closed_list", None)


def snapshot_node_fields(algo) -> dict:
    """Map id(node) -> (node, fields_tuple) for every Node currently
    referenced by the frontier structures (bi or uni)."""
    snap: dict = {}

    def _add_open(ol) -> None:
        if ol is None:
            return
        real = _unwrap(ol)
        for n in real._hash.values():
            snap[id(n)] = (n, capture_fields(n))

    def _add_closed(cd) -> None:
        if cd is None:
            return
        real = _unwrap(cd)
        for n in real.values():
            snap[id(n)] = (n, capture_fields(n))

    if getattr(algo, "open_f", None) is not None:
        _add_open(algo.open_f)
        _add_open(algo.open_b)
        _add_closed(algo.closed_f)
        _add_closed(algo.closed_b)
    else:
        _add_open(getattr(algo, "open_list", None))
        _add_closed(getattr(algo, "closed_list", None))
    return snap


def diff_node_fields(before: dict, after: dict) -> List[NodeFieldChange]:
    """Emit one NodeFieldChange per Node present in both before and after
    whose tracked fields differ. Catches in-place mutations that bypass
    every container hook."""
    changes: List[NodeFieldChange] = []
    for nid, (node, before_fields) in before.items():
        after_entry = after.get(nid)
        if after_entry is None:
            continue
        _, after_fields = after_entry
        if before_fields != after_fields:
            changes.append(NodeFieldChange(node, before_fields, after_fields))
    return changes


def apply_undo(algo, delta: Delta) -> None:
    """Reverse a single delta. Algorithm state is mutated in place."""
    if isinstance(delta, OpenAdd):
        open_list = _resolve_open(algo, delta.direction)
        real = _unwrap(open_list)
        if delta.prev_node is None:
            real._hash.pop(delta.position, None)
        else:
            restore_fields(delta.prev_node, delta.prev_fields)
            real._hash[delta.position] = delta.prev_node
            real._heap.insert(delta.prev_node)
        return

    if isinstance(delta, OpenPop):
        open_list = _resolve_open(algo, delta.direction)
        real = _unwrap(open_list)
        restore_fields(delta.popped_node, delta.popped_fields)
        real._hash[delta.popped_node.position] = delta.popped_node
        real._heap.insert(delta.popped_node)
        return

    if isinstance(delta, ClosedSet):
        closed = _resolve_closed(algo, delta.direction)
        real = _unwrap(closed)
        if delta.prev_node is None:
            real.pop(delta.position, None)
        else:
            restore_fields(delta.prev_node, delta.prev_fields)
            real[delta.position] = delta.prev_node
        return

    if isinstance(delta, ClosedDel):
        closed = _resolve_closed(algo, delta.direction)
        real = _unwrap(closed)
        restore_fields(delta.prev_node, delta.prev_fields)
        real[delta.position] = delta.prev_node
        return

    if isinstance(delta, WallAdd):
        _unwrap(algo.wall_list).discard(delta.position)
        return

    if isinstance(delta, SensingAdd):
        _unwrap(algo.sensing).discard(delta.position)
        return

    if isinstance(delta, ScalarChange):
        setattr(algo, delta.name, delta.prev_value)
        return

    if isinstance(delta, NodeFieldChange):
        restore_fields(delta.node, delta.prev_fields)
        return


def apply_redo(algo, delta: Delta) -> None:
    """Re-apply a single delta. Algorithm state is mutated in place."""
    if isinstance(delta, OpenAdd):
        open_list = _resolve_open(algo, delta.direction)
        real = _unwrap(open_list)
        restore_fields(delta.new_node, delta.new_fields)
        real._hash[delta.position] = delta.new_node
        real._heap.insert(delta.new_node)
        return

    if isinstance(delta, OpenPop):
        open_list = _resolve_open(algo, delta.direction)
        real = _unwrap(open_list)
        real._hash.pop(delta.popped_node.position, None)
        return

    if isinstance(delta, ClosedSet):
        closed = _resolve_closed(algo, delta.direction)
        real = _unwrap(closed)
        restore_fields(delta.new_node, delta.new_fields)
        real[delta.position] = delta.new_node
        return

    if isinstance(delta, ClosedDel):
        closed = _resolve_closed(algo, delta.direction)
        real = _unwrap(closed)
        real.pop(delta.position, None)
        return

    if isinstance(delta, WallAdd):
        _unwrap(algo.wall_list).add(delta.position)
        return

    if isinstance(delta, SensingAdd):
        _unwrap(algo.sensing).add(delta.position)
        return

    if isinstance(delta, ScalarChange):
        setattr(algo, delta.name, delta.new_value)
        return

    if isinstance(delta, NodeFieldChange):
        restore_fields(delta.node, delta.new_fields)
        return


def _unwrap(obj):
    """Return the underlying real structure, peeling tracked-proxy wrappers if present."""
    real = getattr(obj, "_real", None)
    return real if real is not None else obj
