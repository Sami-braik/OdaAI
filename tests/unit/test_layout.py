"""Layout engine: hard constraints, sizes, partial layouts, goals, determinism, time bound."""

import copy
import time

import pytest

from apps.analyses.domain import scoring
from apps.analyses.domain.geometry import Rect, Room, distance, facing_gap, touching_walls
from apps.analyses.domain.layout import LayoutConfig, Placement, generate_layout, prepare_pieces

pytestmark = pytest.mark.unit

DOOR = {"id": "d1", "kind": "door", "wall": "bottom", "offsetCm": 40, "widthCm": 90}
WINDOW = {"id": "w1", "kind": "window", "wall": "left", "offsetCm": 110, "widthCm": 140}


def piece(pid, ptype, w, d, decision="move", *, label=None, wall=None, source="entered"):
    unknown = w is None or d is None
    return {
        "id": pid, "type": ptype, "label": label or pid, "widthCm": w, "depthCm": d,
        "dimsUnknown": unknown, "decision": decision,
        "widthSource": "unknown" if w is None else source,
        "depthSource": "unknown" if d is None else source,
        "currentWall": wall,
    }  # fmt: skip


def confirmed(furniture, *, length=450, width=380, goal="more_space", openings=(DOOR, WINDOW)):
    return {
        "room": {"lengthCm": length, "widthCm": width, "heightCm": None,
                 "openings": [dict(o) for o in openings], "fixedElements": []},
        "furniture": furniture, "goal": goal,
        "usage": {"hasKids": False, "receivesGuests": False, "keepWalkway": True, "notes": ""},
        "answers": {"windowReported": None, "preferredTvWall": None, "seatsTarget": None,
                    "storageNeeds": None},
    }  # fmt: skip


LIVING = [
    piece("sofa", "sofa", 220, 90),
    piece("table", "coffee_table", 100, 50),
    piece("tv", "tv_unit", 150, 40),
]


def assert_valid(result):
    room = result.room
    solids = [p.rect for p in result.placements if p.piece.solid]
    for p in result.placements:
        assert room.contains(p.rect), p
        assert not any(p.rect.overlaps(z) for z in result.door_zones), p
        assert {p.rect.w, p.rect.d} == {p.piece.width, p.piece.depth}  # only rotated, never resized
    for i, a in enumerate(solids):
        for b in solids[i + 1 :]:
            assert not a.overlaps(b), (a, b)


def test_scenario_living_room_places_everything_validly():
    result = generate_layout(confirmed(LIVING))
    assert_valid(result)
    assert [p.piece.id for p in result.placements] == ["sofa", "table", "tv"]
    assert result.unplaced == []
    by_id = {p.piece.id: p for p in result.placements}
    assert by_id["sofa"].wall and by_id["tv"].wall
    assert by_id["tv"].wall == {"top": "bottom", "bottom": "top", "left": "right",
                                "right": "left"}[by_id["sofa"].wall]  # fmt: skip
    assert 35 <= by_id["sofa"].rect.gap(by_id["table"].rect) <= 50  # comfortable gap


def test_empty_room():
    result = generate_layout(confirmed([]))
    assert result.placements == [] and result.unplaced == []
    assert result.score is not None and result.score.placed_share == 1.0


def test_unknown_dims_use_documented_default_and_are_approximate():
    pieces, excluded = prepare_pieces(
        confirmed([piece("a", "armchair", None, None), piece("b", "sofa", 200, None)]),
        Room(450, 380),
    )
    by_id = {p.id: p for p in pieces}
    assert excluded == []
    assert (by_id["a"].width, by_id["a"].depth, by_id["a"].approximate) == (80, 80, True)
    assert (by_id["b"].width, by_id["b"].depth, by_id["b"].size_source) == (200, 90, "default")


def test_answered_dims_are_approximate_and_entered_are_exact():
    pieces, _ = prepare_pieces(
        confirmed([piece("a", "armchair", 70, 75, source="answered"), piece("b", "sofa", 200, 90)]),
        Room(450, 380),
    )
    by_id = {p.id: p for p in pieces}
    assert by_id["a"].approximate and by_id["a"].size_source == "answered"
    assert not by_id["b"].approximate


def test_oversized_piece_is_reported_and_the_rest_still_placed():
    result = generate_layout(
        confirmed([piece("big", "sofa", 320, 100), piece("chair", "armchair", 80, 80)],
                  length=300, width=250, openings=(DOOR,))
    )  # fmt: skip
    assert_valid(result)
    assert [p.piece.id for p in result.placements] == ["chair"]
    assert [(u.piece.id, u.reason) for u in result.unplaced] == [("big", "oversize")]


def test_piece_that_fits_empty_room_but_not_beside_the_door_is_no_space():
    # 260 x 240 fits a 300 x 250 room, but every position overlaps the door zone.
    result = generate_layout(
        confirmed([piece("cab", "cabinet", 260, 240)], length=300, width=250,
                  openings=({**DOOR, "offsetCm": 20, "widthCm": 80},))
    )  # fmt: skip
    assert result.placements == []
    assert [(u.piece.id, u.reason) for u in result.unplaced] == [("cab", "no_space")]


def test_impossible_arrangement_returns_best_partial_layout():
    many = [piece(f"s{i}", "sofa", 220, 90) for i in range(8)]
    result = generate_layout(confirmed(many, length=300, width=250, openings=(DOOR,)))
    assert_valid(result)
    assert 0 < len(result.placements) < 8
    assert len(result.placements) + len(result.unplaced) == 8  # nothing silently dropped
    assert {u.reason for u in result.unplaced} == {"no_space"}


def test_multiple_pieces_and_rug_under_furniture():
    furniture = [
        *LIVING,
        piece("chair", "armchair", 80, 80),
        piece("side", "side_table", 50, 50),
        piece("shelf", "bookshelf", 90, 35),
        piece("rug", "rug", 200, 140, label="سجادة"),
    ]
    result = generate_layout(confirmed(furniture, goal="family_guests"))
    assert_valid(result)
    assert len(result.placements) == 7 and result.unplaced == []
    rug = result.placement("rug")
    assert any(rug.rect.overlaps(p.rect) for p in result.placements if p.piece.solid)


def test_keep_on_confirmed_wall_and_conflict():
    result = generate_layout(confirmed([piece("tv", "tv_unit", 150, 40, "keep", wall="right")]))
    tv = result.placement("tv")
    assert tv.rect.right == 450 and tv.wall == "right"
    # The bottom wall of a 200-wide room is all door zone for a 150 cm piece.
    blocked = generate_layout(
        confirmed([piece("tv", "tv_unit", 150, 40, "keep", wall="bottom")], length=200, width=300,
                  openings=({**DOOR, "offsetCm": 30, "widthCm": 90},))
    )  # fmt: skip
    assert [(u.piece.id, u.reason) for u in blocked.unplaced] == [("tv", "anchor_conflict")]


def test_door_zone_depth_is_configurable():
    config = LayoutConfig(door_clearance_cm=120)
    result = generate_layout(confirmed(LIVING), config)
    assert result.door_zones == [Rect(40, 260, 90, 120)]
    assert_valid(result)


@pytest.mark.parametrize(
    "goal", ["more_space", "more_seating", "family_guests", "tv_focus", "reading_storage"]
)
def test_every_goal_produces_a_valid_scored_layout(goal):
    furniture = [*LIVING, piece("chair", "armchair", 80, 80), piece("shelf", "bookshelf", 90, 35)]
    result = generate_layout(confirmed(furniture, goal=goal))
    assert_valid(result)
    assert result.unplaced == []
    assert 0 < result.score.total <= 1
    assert set(result.score.components) == {"movement", "goal", "usable", "relations", "balance"}


def test_goal_changes_the_goal_component():
    furniture = [*LIVING, piece("chair", "armchair", 80, 80)]
    space = generate_layout(confirmed(furniture, goal="more_space")).score.components["goal"]
    tv = generate_layout(confirmed(furniture, goal="tv_focus")).score.components["goal"]
    assert space != tv


def test_dropping_furniture_is_not_rewarded():
    full = generate_layout(confirmed(LIVING))
    partial = generate_layout(
        confirmed([*LIVING, piece("huge", "sofa", 440, 370)], openings=(DOOR,))
    )
    assert partial.score.placed_share < 1
    assert partial.score.total < full.score.total


def test_free_floor_is_the_same_for_any_arrangement_of_the_same_pieces():
    a = generate_layout(confirmed(LIVING, goal="more_space")).score.floor.free_area
    b = generate_layout(confirmed(LIVING, goal="tv_focus")).score.floor.free_area
    assert a == b == 450 * 380 - (220 * 90 + 100 * 50 + 150 * 40)


def test_deterministic():
    furniture = [*LIVING, piece("chair", "armchair", None, None), piece("rug", "rug", 200, 140)]
    first = generate_layout(confirmed(furniture, goal="family_guests"))
    for _ in range(3):
        again = generate_layout(confirmed(copy.deepcopy(furniture), goal="family_guests"))
        assert [(p.piece.id, p.rect) for p in again.placements] == [
            (p.piece.id, p.rect) for p in first.placements
        ]


def test_execution_time_is_bounded():
    furniture = [
        piece("sofa", "sofa", 220, 90), piece("sofa2", "sofa", 180, 85),
        piece("table", "coffee_table", 100, 50), piece("tv", "tv_unit", 150, 40),
        piece("a1", "armchair", 80, 80), piece("a2", "armchair", 80, 80),
        piece("side", "side_table", 50, 50), piece("shelf", "bookshelf", 90, 35),
        piece("cab", "cabinet", 100, 45), piece("dining", "dining_table", 160, 90),
        piece("other", "other", 60, 60), piece("rug", "rug", 240, 170),
    ]  # fmt: skip
    start = time.perf_counter()
    result = generate_layout(confirmed(furniture, length=600, width=500, goal="family_guests"))
    elapsed = time.perf_counter() - start
    assert_valid(result)
    assert len(result.placements) + len(result.unplaced) == 12
    assert elapsed < 5.0, elapsed


# ---------- focused quality pass: relationships and metrics ----------

WINDOW_LEFT = {"id": "w1", "kind": "window", "wall": "left", "offsetCm": 110, "widthCm": 140}
QUALITY_BASE = [
    piece("sofa", "sofa", 220, 90),
    piece("chair", "armchair", 75, 75),
    piece("tv", "tv_unit", 150, 40),
]


def quality_layout(table_type, size, goal="more_space"):
    furniture = [*QUALITY_BASE[:2], piece("table", table_type, *size), QUALITY_BASE[2]]
    return generate_layout(confirmed(furniture, goal=goal, openings=(DOOR, WINDOW_LEFT)))


def test_coffee_table_is_centred_in_front_of_the_sofa_at_40_to_50_cm():
    result = quality_layout("coffee_table", (100, 50))
    assert_valid(result)
    assert result.unplaced == []
    sofa, table = result.placement("sofa"), result.placement("table")
    assert sofa.wall is not None
    assert 40 <= scoring.front_gap(sofa, table.rect) <= 50  # edge to edge
    axis = 0 if sofa.wall in ("top", "bottom") else 1
    assert abs(sofa.rect.center[axis] - table.rect.center[axis]) <= 20  # centred on the sofa
    along = table.rect.w if axis == 0 else table.rect.d
    assert along == 100  # long side parallel to the sofa


def test_tv_faces_and_aligns_with_the_sofa():
    for table_type, size in (("coffee_table", (100, 50)), ("side_table", (50, 50))):
        result = quality_layout(table_type, size, goal="tv_focus")
        sofa, tv = result.placement("sofa"), result.placement("tv")
        assert tv.wall == {"top": "bottom", "bottom": "top", "left": "right",
                           "right": "left"}[sofa.wall]  # fmt: skip
        axis = 0 if sofa.wall in ("top", "bottom") else 1
        assert abs(sofa.rect.center[axis] - tv.rect.center[axis]) <= 20
        assert 150 <= scoring.viewing_distance(sofa, tv) <= 300


def test_armchair_joins_the_seating_area_not_a_corner_or_the_sofa_wall():
    for table_type, size in (("coffee_table", (100, 50)), ("side_table", (50, 50))):
        result = quality_layout(table_type, size)
        sofa, chair = result.placement("sofa"), result.placement("chair")
        assert len(touching_walls(result.room, chair.rect)) < 2  # not in a corner
        assert scoring.chair_out_in_room(sofa, chair.rect)  # not in a row with the sofa
        assert distance(chair.rect.center, sofa.rect.center) <= 240


def test_side_table_stands_at_the_sofa_arm_not_in_front():
    result = quality_layout("side_table", (50, 50))
    assert_valid(result)
    sofa, side = result.placement("sofa"), result.placement("table")
    assert facing_gap(sofa.rect, side.rect) <= 10
    assert not scoring.coffee_in_front(sofa, side.rect)
    assert scoring.side_seat(side.rect, [sofa]) is sofa


def test_side_table_beside_an_armchair_when_there_is_no_sofa():
    furniture = [piece("chair", "armchair", 75, 75), piece("side", "side_table", 45, 45)]
    result = generate_layout(confirmed(furniture, goal="reading_storage"))
    assert_valid(result)
    chair, side = result.placement("chair"), result.placement("side")
    assert facing_gap(chair.rect, side.rect) <= 10


def test_relationship_pass_keeps_layouts_valid_and_deterministic_and_fast():
    for table_type, size in (("coffee_table", (100, 50)), ("side_table", (50, 50))):
        for goal in ("more_space", "family_guests", "tv_focus", "reading_storage"):
            start = time.perf_counter()
            first = quality_layout(table_type, size, goal)
            assert time.perf_counter() - start < 2.0
            assert_valid(first)
            assert first.unplaced == []
            again = quality_layout(table_type, size, goal)
            assert [(p.piece.id, p.rect) for p in again.placements] == [
                (p.piece.id, p.rect) for p in first.placements
            ]


def test_side_table_is_beside_and_coffee_table_is_in_front_scores_differ():
    """A side table in front of the sofa must not count as 'beside' it."""
    sofa = Placement(prepare_pieces(confirmed([piece("s", "sofa", 220, 90)]), Room(450, 380))[0][0],
                     Rect(115, 0, 220, 90), "top")  # fmt: skip
    at_arm, in_front = Rect(65, 0, 50, 50), Rect(200, 135, 50, 50)
    assert scoring.side_seat(at_arm, [sofa]) is sofa
    assert scoring.side_seat(in_front, [sofa]) is None
    assert scoring.coffee_in_front(sofa, in_front) and not scoring.coffee_in_front(sofa, at_arm)


def test_clearances_find_slivers_and_ignore_designed_gaps():
    def place(pid, ptype, rect):
        walls = touching_walls(Room(450, 380), rect)
        p = prepare_pieces(confirmed([piece(pid, ptype, rect.w, rect.d)]), Room(450, 380))[0][0]
        return Placement(p, rect, walls[0] if len(walls) == 1 else None)

    sofa = place("sofa", "sofa", Rect(115, 0, 220, 90))
    side = place("side", "side_table", Rect(65, 0, 50, 50))
    chair = place("chair", "armchair", Rect(0, 60, 75, 75))  # 40 cm from the sofa's end
    table = place("table", "coffee_table", Rect(175, 135, 100, 50))  # 45 cm legroom
    gaps = {(g.first, g.second): g.width for g in scoring.clearances([sofa, side, chair, table],
                                                                      Room(450, 380))}  # fmt: skip
    assert gaps[("sofa", "chair")] == 40  # the side table is not inside that passage
    assert ("sofa", "side") not in gaps and ("sofa", "table") not in gaps  # designed
    assert ("chair", "wall:left") not in gaps  # touching the wall is not a gap
