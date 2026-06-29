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


def _diagonality(p_start: Coordinate, p_collision: Coordinate) -> int:
    """
    Dimension-aware diagonality of the displacement between two cells.
      - 2D: abs(delta_x - delta_y)
      - 3D: abs(delta_x - delta_y) + abs(delta_y - delta_z) + abs(delta_z - delta_x)
    """
    dx = abs(p_start[0] - p_collision[0])
    dy = abs(p_start[1] - p_collision[1])
    if len(p_start) == 3:
        dz = abs(p_start[2] - p_collision[2])
        return abs(dx - dy) + abs(dy - dz) + abs(dz - dx)
    return abs(dx - dy)


def get_min_diagonality_gap(
    current_node: Node,
    opp_min_f_nodes: List[Node],
) -> Optional[int]:
    """
    Return the smallest diagonality from ``current_node`` to any node in
    ``opp_min_f_nodes``.

    Used by MXBAE*-DIG as a tie-breaker when multiple nodes share the same
    f-value on the active frontier.

    Args:
        current_node: Node on the frontier being evaluated.
        opp_min_f_nodes: Nodes with the minimum f-value on the opposing open
            list, typically from ``Open_list.get_min_f_nodes()``.

    Returns:
        The minimum diagonality across all opposing candidates, or ``None``
        when ``opp_min_f_nodes`` is empty.
    """
    if not opp_min_f_nodes:
        return None

    current_pos = _node_coordinates(current_node)
    return min(
        _diagonality(current_pos, _node_coordinates(opp_node))
        for opp_node in opp_min_f_nodes
    )
