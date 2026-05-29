from typing import List, Optional, Tuple, Union

from core.data_structures.Node import Node

Coordinate = Union[Tuple[int, ...], Tuple[int, int], Tuple[int, int, int]]


def _node_coordinates(node: Node) -> Tuple[int, ...]:
    position = getattr(node, "position", None)
    if position is not None:
        return position

    if hasattr(node, "z"):
        return node.x, node.y, node.z
    return node.x, node.y


def _manhattan_distance(pos_a: Coordinate, pos_b: Coordinate) -> int:
    return sum(abs(a - b) for a, b in zip(pos_a, pos_b))


def get_min_manhattan_gap(
    current_node: Node,
    opp_min_f_nodes: List[Node],
) -> Optional[int]:
    """
    Return the smallest Manhattan distance from ``current_node`` to any node in
    ``opp_min_f_nodes``.

    Used by MXBAE*-MHT as a tie-breaker when multiple nodes share the same
    f-value on the active frontier.

    Args:
        current_node: Node on the frontier being evaluated.
        opp_min_f_nodes: Nodes with the minimum f-value on the opposing open
            list, typically from ``Open_list.get_min_f_nodes()``.

    Returns:
        The minimum Manhattan distance across all opposing candidates, or
        ``None`` when ``opp_min_f_nodes`` is empty.
    """
    if not opp_min_f_nodes:
        return None

    current_pos = _node_coordinates(current_node)
    return min(
        _manhattan_distance(current_pos, _node_coordinates(opp_node))
        for opp_node in opp_min_f_nodes
    )
