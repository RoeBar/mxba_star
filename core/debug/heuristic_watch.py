"""
Temporary debug tool: track every high-level heuristic (h) change for a single
watched grid cell during one search run, and print each change live to the
console as it happens.

Each history entry records the old/new h, why it changed (init / neighbor_gen /
lazy_reeval), and the opposing low-level frontier node that the Oracle hit while
computing the new value (when applicable).

Usage:
    from core.debug.heuristic_watch import HeuristicWatch
    HeuristicWatch.enable((row, col))
    ... run search (live lines print as h changes) ...
    HeuristicWatch.dump()   # end-of-run recap / partial history on interrupt
    HeuristicWatch.disable()

When no cell is being watched, every hook is a cheap no-op, so this adds no
measurable overhead to benchmark runs.
"""
import math
import sys
from typing import List, Optional, Tuple


def _node_summary(node) -> Optional[dict]:
    """Snapshot the interesting fields of a Node (values copied, not referenced)."""
    if node is None:
        return None
    return {
        "position": node.position,
        "g": node.g,
        "f": node.f,
        "h": node.h,
    }


def _fmt_h(value) -> str:
    if value is None:
        return "None"
    if isinstance(value, float) and value == math.inf:
        return "Inf"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _fmt_node(summary: Optional[dict]) -> str:
    if summary is None:
        return "None"
    return (
        f"{summary['position']} g={_fmt_h(summary['g'])} "
        f"f={_fmt_h(summary['f'])} h={_fmt_h(summary['h'])}"
    )


def _format_entry(entry: dict) -> str:
    """Format a single history entry for live print or dump."""
    line = (
        f"#{entry['seq']:<3} {entry['reason']:<13} "
        f"h: {_fmt_h(entry['old_h'])} -> {_fmt_h(entry['new_h'])}"
    )
    ctx = entry["context"]
    if ctx is None:
        return line

    direction = "Fwd" if ctx["direction"] == 0 else "Back"
    line += (
        f"   dir={direction}  walls={ctx['wall_count']}"
        f"  iter_f={ctx['iter_f']} iter_b={ctx['iter_b']}"
    )
    if ctx.get("oracle_result") is not None:
        line += f"  oracle={ctx['oracle_result']}"
    collision = ctx.get("collision")
    if collision is not None:
        line += (
            f"\n      collision@meet={collision.get('meet_pos')}"
            f"  opp={_fmt_node(collision.get('opp_node'))}"
            f"  oracle_g={_fmt_h(collision.get('oracle_g'))}"
        )
    else:
        line += "\n      collision=None"
    line += f"\n      opp_at_watch={_fmt_node(ctx.get('opp_at_watch'))}"
    return line


class HeuristicWatch:
    """Module-level singleton state (all attributes/methods are class-level)."""

    watch_pos: Optional[Tuple[int, ...]] = None
    history: List[dict] = []
    _pending_context: Optional[dict] = None
    # Set when watched h strictly decreases; consumed by the debug GUI.
    h_drop_event: Optional[dict] = None
    h_drop_caption: Optional[str] = None

    @classmethod
    def enable(cls, pos: Optional[Tuple[int, ...]]) -> None:
        cls.watch_pos = pos
        cls.history = []
        cls._pending_context = None
        cls.h_drop_event = None
        cls.h_drop_caption = None
        if pos is not None:
            print(f"[HeuristicWatch] Watching {pos} (live updates on)")
            sys.stdout.flush()

    @classmethod
    def disable(cls) -> None:
        cls.watch_pos = None
        cls._pending_context = None
        cls.h_drop_event = None
        cls.h_drop_caption = None

    @classmethod
    def clear(cls) -> None:
        cls.history = []
        cls._pending_context = None
        cls.h_drop_event = None
        cls.h_drop_caption = None

    @classmethod
    def consume_h_drop(cls) -> Optional[dict]:
        """Return and clear the pending h-drop event (if any)."""
        event = cls.h_drop_event
        cls.h_drop_event = None
        return event

    @classmethod
    def is_watching(cls, pos: Tuple[int, ...]) -> bool:
        return cls.watch_pos is not None and pos == cls.watch_pos

    @classmethod
    def set_calc_context(
        cls,
        *,
        source: str,
        direction: int,
        wall_count: int,
        iter_f: int,
        iter_b: int,
        oracle_result=None,
        collision: Optional[dict] = None,
        opp_at_watch=None,
    ) -> None:
        """Stash the context of the most recent calc_h for the watched cell.

        It is consumed by the next on_h_assigned() call for the watched cell.
        """
        if cls.watch_pos is None:
            return

        collision_summary = None
        if collision is not None:
            collision_summary = {
                "meet_pos": collision.get("meet_pos"),
                "oracle_g": collision.get("oracle_g"),
                "opp_node": _node_summary(collision.get("opp_node")),
            }

        cls._pending_context = {
            "source": source,
            "direction": direction,
            "wall_count": wall_count,
            "iter_f": iter_f,
            "iter_b": iter_b,
            "oracle_result": oracle_result,
            "collision": collision_summary,
            "opp_at_watch": _node_summary(opp_at_watch),
        }

    @classmethod
    def on_h_assigned(cls, node, old_h, new_h, reason: str) -> None:
        """Record a history entry when the watched cell's h changes."""
        if cls.watch_pos is None or node.position != cls.watch_pos:
            return
        if old_h == new_h:
            return

        context = cls._pending_context
        cls._pending_context = None

        entry = {
            "seq": len(cls.history) + 1,
            "reason": reason,
            "old_h": old_h,
            "new_h": new_h,
            "context": context,
        }
        cls.history.append(entry)
        print(_format_entry(entry))
        sys.stdout.flush()

        # Numeric decrease -> teaching moment for open-as-wall demos.
        if (
            old_h is not None
            and new_h is not None
            and old_h != math.inf
            and new_h != math.inf
            and new_h < old_h
        ):
            caption = (
                f"h dropped { _fmt_h(old_h) } -> { _fmt_h(new_h) }: "
                "open cell no longer a wall (g improved)"
            )
            cls.h_drop_event = {
                "pos": cls.watch_pos,
                "old_h": old_h,
                "new_h": new_h,
                "reason": reason,
                "caption": caption,
            }
            cls.h_drop_caption = caption
            print(f"\n*** H-DROP *** {caption}\n")
            sys.stdout.flush()

    @classmethod
    def dump(cls) -> None:
        if cls.watch_pos is None:
            print("[HeuristicWatch] No cell was being watched.")
            return

        print(f"\n=== Heuristic history for {cls.watch_pos} ({len(cls.history)} events) ===")
        if not cls.history:
            print("(no high-level h changes recorded for this cell)")
            return

        for entry in cls.history:
            print(_format_entry(entry))
        print("=" * 40)
        sys.stdout.flush()
