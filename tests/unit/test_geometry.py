"""Pure geometry: boundaries, collisions, touching edges, rotation, door zones, floor analysis.

Includes the numeric regression fixture from docs/06-AI-LAYOUT.md.
"""

import pytest

from apps.analyses.domain.geometry import (
    Rect,
    Room,
    against_wall,
    analyse_floor,
    facing_gap,
    opening_zone,
    touching_walls,
    wall_gaps,
)

pytestmark = pytest.mark.unit

ROOM = Room(450, 380)
DOOR_ZONE = opening_zone(ROOM, "bottom", 40, 90, 90)


def test_room_boundaries_include_edges():
    assert ROOM.contains(Rect(0, 0, 450, 380))
    assert ROOM.contains(Rect(230, 290, 220, 90))
    assert not ROOM.contains(Rect(-1, 0, 10, 10))
    assert not ROOM.contains(Rect(0, -0.5, 10, 10))
    assert not ROOM.contains(Rect(340, 0, 120, 60))  # 10 cm past the right wall
    assert not ROOM.contains(Rect(0, 300, 10, 81))


@pytest.mark.parametrize("w,d", [(0, 50), (50, 0), (-10, 50)])
def test_invalid_dimensions_are_never_inside(w, d):
    assert not Rect(10, 10, w, d).is_valid()
    assert not ROOM.contains(Rect(10, 10, w, d))


def test_overlap_requires_positive_area_and_touching_is_allowed():
    sofa = Rect(110, 10, 230, 95)
    assert not sofa.overlaps(Rect(340, 10, 100, 50))  # touches the right edge
    assert not sofa.overlaps(Rect(110, 105, 50, 50))  # touches the bottom edge
    assert not sofa.overlaps(Rect(340, 105, 10, 10))  # corner contact only
    assert sofa.overlaps(Rect(339, 10, 100, 50))
    assert sofa.overlaps(Rect(150, 50, 10, 10))  # fully inside
    assert sofa.intersection(Rect(339, 10, 100, 50)) == Rect(339, 10, 1, 50)
    assert sofa.intersection(Rect(340, 10, 100, 50)) is None


def test_rotation_swaps_extents_and_keeps_corner():
    rect = Rect(20, 30, 220, 90)
    assert rect.rotated() == Rect(20, 30, 90, 220)
    assert rect.rotated().rotated() == rect
    assert ROOM.fits(400, 100) and ROOM.fits(100, 400)  # 400 fits along the length
    assert not ROOM.fits(500, 100)
    assert not ROOM.fits(400, 400)


def test_gap_distance():
    a = Rect(0, 0, 100, 100)
    assert a.gap(Rect(100, 0, 10, 10)) == 0
    assert a.gap(Rect(140, 0, 10, 10)) == 40
    assert a.gap(Rect(130, 140, 10, 10)) == 50  # 30-40-50 triangle


def test_wall_placement_and_opening_zones():
    assert against_wall(ROOM, "top", 10, 220, 90) == Rect(10, 0, 220, 90)
    assert against_wall(ROOM, "bottom", 10, 220, 90) == Rect(10, 290, 220, 90)
    assert against_wall(ROOM, "left", 10, 220, 90) == Rect(0, 10, 90, 220)
    assert against_wall(ROOM, "right", 10, 220, 90) == Rect(360, 10, 90, 220)
    assert DOOR_ZONE == Rect(40, 290, 90, 90)  # x=[40,130], y=[290,380]
    assert touching_walls(ROOM, Rect(0, 290, 50, 90)) == ["bottom", "left"]
    assert touching_walls(ROOM, Rect(10, 10, 5, 5)) == []


def test_regression_fixture_from_layout_guide():
    sofa_ok = Rect(110, 10, 230, 95)
    assert sofa_ok.right == 340 and sofa_ok.bottom == 105
    assert ROOM.contains(sofa_ok) and not sofa_ok.overlaps(DOOR_ZONE)
    assert Rect(40, 285, 230, 95).overlaps(DOOR_ZONE)  # blocks the entrance
    table = Rect(340, 10, 100, 60)
    assert not table.overlaps(sofa_ok) and ROOM.contains(table)
    assert not ROOM.contains(Rect(340, 10, 120, 60))  # exceeds the right wall by 10 cm


def test_floor_analysis_empty_room_and_blocked_room():
    empty = analyse_floor(ROOM, [], [DOOR_ZONE], walkway_width=60)
    assert empty.free_area == 450 * 380
    assert empty.reachable_area == empty.walkable_area > 0
    assert empty.largest_open_square == 380
    # A wall of furniture across the room cuts the far side off from the door.
    barrier = [Rect(0, 150, 450, 40)]
    split = analyse_floor(ROOM, barrier, [DOOR_ZONE], walkway_width=60)
    assert split.free_area == 450 * 380 - 450 * 40
    assert 0 < split.reachable_area < split.walkable_area


def test_facing_gap_is_edge_to_edge_and_only_for_facing_sides():
    a = Rect(0, 0, 100, 50)
    assert facing_gap(a, Rect(0, 95, 100, 50)) == 45  # stacked: vertical clear distance
    assert facing_gap(a, Rect(160, 10, 20, 20)) == 60  # side by side
    assert facing_gap(a, Rect(100, 0, 10, 10)) == 0  # touching
    assert facing_gap(a, Rect(150, 100, 10, 10)) is None  # diagonal neighbours
    assert wall_gaps(ROOM, Rect(10, 20, 100, 50)) == {
        "top": 20,
        "bottom": 310,
        "left": 10,
        "right": 340,
    }


def test_accessible_floor_is_reached_floor_not_unoccupied_floor():
    # A sofa sealing off the room's right end: the floor behind it is unoccupied but
    # unreachable from the door on the left of the bottom wall.
    pocket = [Rect(300, 0, 40, 380)]
    floor = analyse_floor(ROOM, pocket, [DOOR_ZONE], walkway_width=60)
    assert floor.free_area == 450 * 380 - 40 * 380
    assert floor.accessible_area <= floor.free_grid_area
    unreachable = floor.free_grid_area - floor.accessible_area
    assert unreachable == pytest.approx(110 * 380, rel=0.05)  # the 110 cm strip behind it


def test_a_passage_exactly_one_walkway_wide_is_walkable():
    # Two blocks leave a 60 cm corridor in the middle of the room, the only way past.
    blocks = [Rect(0, 150, 195, 40), Rect(255, 150, 195, 40)]
    floor = analyse_floor(ROOM, blocks, [DOOR_ZONE], walkway_width=60)
    assert floor.accessible_area == pytest.approx(floor.free_grid_area, rel=0.02)
    # Grid resolution is half a cell (5 cm), so 50-60 cm may pass; 40 cm never does.
    narrower = [Rect(0, 150, 205, 40), Rect(245, 150, 205, 40)]
    blocked = analyse_floor(ROOM, narrower, [DOOR_ZONE], walkway_width=60)
    assert blocked.free_grid_area - blocked.accessible_area > 450 * 100
