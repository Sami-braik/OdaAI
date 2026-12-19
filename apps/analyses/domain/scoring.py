"""Layout scoring. Every component is in [0, 1]; the total is their weighted sum
multiplied by the share of pieces that were placed, so dropping furniture is never
rewarded.

Components (default weights in LayoutConfig.weights):
- movement (30%): (accessible floor + designed legroom) / unoccupied floor, both on
  the same grid. Unoccupied floor is the same for every arrangement of the same
  pieces, so it is never scored by itself; what changes is how much of it a person
  entering at the door can actually reach.
- goal (25%): depends on the selected goal (see ``_goal``).
- usable (20%): largest open square (relative to the room's short side), no dead
  slivers (gaps narrower than the walkway between facing sides of pieces or walls;
  designed gaps such as sofa-to-coffee-table legroom excluded) and no isolated
  pockets (unoccupied floor that is neither accessible nor legroom).
- relations (15%): coffee table in front of the sofa, TV facing and centred on the
  sofa, armchairs forming one seating group, side tables at a seat's side, no
  free-standing pieces pushed into corners (1.0 when nothing applies).
- balance (10%): footprint centroid near the room centre, wall pieces on walls.

Distances: clearances and gaps are edge to edge (facing sides); the sofa-to-TV
viewing distance is the clear distance from the front of the sofa to the front of
the TV unit; only the seating-group spread uses centre-to-centre distances.
"""

from dataclasses import dataclass

from apps.analyses.domain.geometry import (
    FloorAnalysis,
    Rect,
    Room,
    analyse_floor,
    distance,
    facing_gap,
    facing_wall,
    touching_walls,
    wall_gaps,
)

SEATS = ("sofa", "armchair")
FREE_STANDING = ("armchair", "coffee_table", "dining_table")  # odd when pushed into a corner


@dataclass(frozen=True)
class Gap:
    width: float  # cm, edge to edge
    first: str  # piece id
    second: str  # piece id, or a wall name prefixed with "wall:"


@dataclass(frozen=True)
class Score:
    total: float
    components: dict
    placed_share: float
    floor: FloorAnalysis
    legroom_area: float  # designed seat-to-table gaps narrower than a walkway (cm^2)
    isolated_area: float  # unoccupied grid floor neither accessible nor legroom (cm^2)
    narrow_gaps: tuple[Gap, ...]  # gaps narrower than the walkway
    narrowest: Gap | None  # narrowest non-zero gap of any width


def score_layout(room: Room, placements, unplaced, doors, windows, confirmed, config) -> Score:
    solids = [p.rect for p in placements if p.piece.solid]
    floor = analyse_floor(room, solids, doors, walkway_width=config.walkway_cm, cell=config.cell_cm)
    gaps = clearances(placements, room)
    narrow = tuple(g for g in gaps if g.width < config.walkway_cm)
    legroom = legroom_area(placements, config)
    free = floor.free_grid_area
    isolated = max(0.0, free - floor.accessible_area - legroom)
    movement = min(1.0, (floor.accessible_area + legroom) / free) if free else 0.0
    open_square = min(1.0, floor.largest_open_square / min(room.length, room.width))
    usable = (
        0.4 * open_square
        + 0.3 * max(0.0, 1 - len(narrow) / 3)
        + 0.3 * (max(0.0, 1 - isolated / (0.1 * free)) if free else 0.0)
    )
    relations = _relations(placements, room, config)
    balance = _balance(placements, room)
    goal = _goal(confirmed, placements, windows, room, movement, usable, relations, config)
    components = {
        "movement": movement,
        "goal": goal,
        "usable": usable,
        "relations": relations,
        "balance": balance,
    }
    weights = config.weights
    weighted = sum(weights[k] * components[k] for k in weights) / sum(weights.values())
    total_pieces = len(placements) + len(unplaced)
    placed_share = len(placements) / total_pieces if total_pieces else 1.0
    narrowest = min(gaps, key=lambda g: (g.width, g.first, g.second), default=None)
    return Score(
        weighted * placed_share,
        components,
        placed_share,
        floor,
        legroom,
        isolated,
        narrow,
        narrowest,
    )


# ---------- clearances ----------


def legroom_area(placements, config) -> float:
    """Floor between a seat and its coffee table that is narrower than a walkway.

    It is used while seated, not walked through, so it is neither lost floor nor
    an isolated pocket.
    """
    seats = [p for p in placements if p.piece.type in SEATS]
    total = 0.0
    for table in (p for p in placements if p.piece.type == "coffee_table"):
        for seat in seats:
            gap = facing_gap(seat.rect, table.rect)
            if gap is None or not 0 < gap < config.walkway_cm:
                continue
            a, b = seat.rect, table.rect
            if a.x < b.right and b.x < a.right:  # stacked vertically
                overlap = min(a.right, b.right) - max(a.x, b.x)
            else:
                overlap = min(a.bottom, b.bottom) - max(a.y, b.y)
            total += overlap * gap
    return total


def _designed(a, b) -> bool:
    """Gaps that are intentional and not meant as walkways."""
    types = {a.piece.type, b.piece.type}
    if "coffee_table" in types and types & set(SEATS):
        return True  # legroom in front of a seat
    return "side_table" in types and bool(types & set(SEATS))


def clearances(placements, room: Room) -> list[Gap]:
    """Non-zero edge-to-edge gaps between facing sides of solid pieces and walls."""
    solids = [p for p in placements if p.piece.solid]
    gaps = []
    for i, a in enumerate(solids):
        for b in solids[i + 1 :]:
            width = facing_gap(a.rect, b.rect)
            if width is not None and width > 0 and not _designed(a, b):
                # Only the nearest obstacle bounds a passage: skip if a third piece sits between.
                if not any(_between(a.rect, b.rect, c.rect) for c in solids if c not in (a, b)):
                    gaps.append(Gap(round(width, 1), a.piece.id, b.piece.id))
        for wall, width in wall_gaps(room, a.rect).items():
            if 0 < width and not any(
                _between_wall(room, a.rect, wall, c.rect) for c in solids if c is not a
            ):
                gaps.append(Gap(round(width, 1), a.piece.id, f"wall:{wall}"))
    return gaps


def _passage(a: Rect, b: Rect) -> Rect | None:
    """The open rectangle between the facing sides of ``a`` and ``b``."""
    if a.x < b.right and b.x < a.right:
        x1, x2 = max(a.x, b.x), min(a.right, b.right)
        y1, y2 = (a.bottom, b.y) if a.y < b.y else (b.bottom, a.y)
    elif a.y < b.bottom and b.y < a.bottom:
        y1, y2 = max(a.y, b.y), min(a.bottom, b.bottom)
        x1, x2 = (a.right, b.x) if a.x < b.x else (b.right, a.x)
    else:
        return None
    return Rect(x1, y1, x2 - x1, y2 - y1) if x2 > x1 and y2 > y1 else None


def _between(a: Rect, b: Rect, c: Rect) -> bool:
    passage = _passage(a, b)
    return passage is not None and passage.overlaps(c)


def _between_wall(room: Room, a: Rect, wall: str, c: Rect) -> bool:
    passage = {
        "top": Rect(a.x, 0, a.w, a.y),
        "bottom": Rect(a.x, a.bottom, a.w, room.width - a.bottom),
        "left": Rect(0, a.y, a.x, a.d),
        "right": Rect(a.right, a.y, room.length - a.right, a.d),
    }[wall]
    return passage.is_valid() and passage.overlaps(c)


def sliver_penalty(piece, rect: Rect, placed, room: Room, config) -> int:
    """Number of new dead slivers (0 < gap < walkway) a candidate would create."""
    count = sum(1 for width in wall_gaps(room, rect).values() if 0 < width < config.walkway_cm)
    for p in placed:
        if not (piece.solid and p.piece.solid):
            continue
        width = facing_gap(rect, p.rect)
        if width is None or not 0 < width < config.walkway_cm:
            continue
        types = {piece.type, p.piece.type}
        designed = ("coffee_table" in types or "side_table" in types) and types & set(SEATS)
        if not designed:
            count += 1
    return count


# ---------- relationships ----------


def relation_bonus(piece, rect: Rect, wall, placed, room: Room, config) -> float:
    """Local ranking bonus for one candidate against pieces already placed."""
    sofa = _first(placed, "sofa")
    table = _first(placed, "coffee_table")
    if piece.type == "coffee_table" and sofa:
        return 2.0 * _coffee_fit(sofa, rect, config)
    if piece.type == "tv_unit" and sofa:
        return 2.0 * _tv_fit(sofa, rect, wall, config)
    if piece.type == "sofa":
        tv = _first(placed, "tv_unit")
        return 2.0 * _tv_fit_from_sofa(rect, wall, tv, config) if tv else 0.0
    if piece.type == "armchair" and (table or sofa):
        return 1.5 * _chair_fit(rect, table, sofa, config) - _corner(piece.type, rect, room)
    if piece.type == "side_table":
        seats = [p for p in placed if p.piece.type in SEATS]
        return 1.5 * _side_fit(rect, seats) if seats else 0.0
    if piece.type == "rug":
        anchors = [p.rect for p in placed if p.piece.type in ("coffee_table", "sofa", "armchair")]
        if anchors:
            covered = sum(1 for a in anchors if rect.contains_point(*a.center))
            return 2.0 * covered / len(anchors)
    return -_corner(piece.type, rect, room)


def _first(placements, ptype):
    return next((p for p in placements if p.piece.type == ptype), None)


def _corner(ptype: str, rect: Rect, room: Room) -> float:
    return 0.5 if ptype in FREE_STANDING and len(touching_walls(room, rect)) >= 2 else 0.0


def front_gap(sofa, rect: Rect) -> float | None:
    """Clear distance from the front of a sofa against a wall to ``rect``."""
    s = sofa.rect
    return {
        "top": rect.y - s.bottom,
        "bottom": s.y - rect.bottom,
        "left": rect.x - s.right,
        "right": s.x - rect.right,
    }.get(sofa.wall)


def coffee_in_front(sofa, rect: Rect) -> bool:
    """The table's centre lies in front of the sofa's seat span (not beside or behind it)."""
    gap = front_gap(sofa, rect)
    if gap is None or gap < 0:
        return False
    s = sofa.rect
    axis = 0 if sofa.wall in ("top", "bottom") else 1
    start, end = (s.x, s.right) if axis == 0 else (s.y, s.bottom)
    return start <= rect.center[axis] <= end


def chair_out_in_room(sofa, rect: Rect) -> bool:
    """The chair's centre is in front of the sofa's front line (not in a row with it)."""
    depth = rect.d if sofa.wall in ("top", "bottom") else rect.w
    return front_gap(sofa, rect) + depth / 2 > 0


def side_seat(rect: Rect, seats):
    """The seat a side table stands beside (touching or within 10 cm of its arm), if any."""
    ordered = sorted(seats, key=lambda p: p.piece.type != "sofa")
    return next((seat for seat in ordered if _side_fit(rect, [seat]) >= 0.9), None)


def _coffee_fit(sofa, rect: Rect, config) -> float:
    """1.0 when the table is centred in front of the sofa within the comfortable gap."""
    lo, hi = config.coffee_gap_cm
    gap = front_gap(sofa, rect)
    if gap is None:
        return 1.0 if (facing_gap(sofa.rect, rect) or 0) <= hi else 0.0
    s = sofa.rect
    axis = 0 if sofa.wall in ("top", "bottom") else 1
    start, end = (s.x, s.right) if axis == 0 else (s.y, s.bottom)
    centre = rect.center[axis]
    if gap < 0 or not start <= centre <= end:
        return 0.0  # beside or behind the sofa, not in front of it
    half = (end - start) / 2
    centred = 1 - abs(centre - (start + half)) / half
    gap_fit = 1.0 if lo <= gap <= hi else max(0.0, 1 - min(abs(gap - lo), abs(gap - hi)) / 40)
    along, across = (rect.w, rect.d) if axis == 0 else (rect.d, rect.w)
    parallel = 1.0 if along >= across else 0.0  # long side parallel to the sofa
    return 0.6 * gap_fit + 0.25 * centred + 0.15 * parallel


def viewing_distance(sofa, tv) -> float | None:
    """Clear distance from the front of the sofa to the front of a TV unit facing it."""
    if not sofa.wall or tv.wall != facing_wall(sofa.wall):
        return None
    return front_gap(sofa, tv.rect)


def _tv_fit(sofa, rect: Rect, wall, config) -> float:
    if not sofa.wall or wall != facing_wall(sofa.wall):
        return 0.0
    return _viewing(sofa.rect, rect, sofa.wall, front_gap(sofa, rect), config)


def _tv_fit_from_sofa(rect: Rect, wall, tv, config) -> float:
    if not wall or not tv.wall or wall != facing_wall(tv.wall):
        return 0.0
    gap = {
        "top": tv.rect.y - rect.bottom,
        "bottom": rect.y - tv.rect.bottom,
        "left": tv.rect.x - rect.right,
        "right": rect.x - tv.rect.right,
    }[wall]
    return _viewing(rect, tv.rect, wall, gap, config)


def _viewing(sofa: Rect, tv: Rect, sofa_wall: str, gap: float, config) -> float:
    lo, hi = config.tv_distance_cm
    in_range = 1.0 if lo <= gap <= hi else max(0.0, 1 - min(abs(gap - lo), abs(gap - hi)) / 150)
    axis = 0 if sofa_wall in ("top", "bottom") else 1
    offset = abs(sofa.center[axis] - tv.center[axis])
    aligned = max(0.0, 1 - offset / config.tv_align_cm)
    return 0.5 * in_range + 0.5 * aligned


def _chair_fit(rect: Rect, table, sofa, config) -> float:
    """Near the coffee table and out in the room relative to the sofa (both when present)."""
    fits = [_seat_fit(rect, anchor, config) for anchor in (table, sofa) if anchor]
    return sum(fits) / len(fits)


def _seat_fit(rect: Rect, anchor, config) -> float:
    """Armchair within reach of the coffee table, or in the sofa's seating area."""
    if anchor.piece.type != "sofa" or not anchor.wall:
        lo, hi = config.seat_table_gap_cm
        gap = facing_gap(rect, anchor.rect)
        if gap is None:
            gap = rect.gap(anchor.rect) * 1.2  # diagonal: a little less convenient
        if lo <= gap <= hi:
            return 1.0
        return max(0.0, 1 - (gap - hi) / 80) if gap > hi else 0.6
    # Relative to a sofa against a wall: the chair should sit out in the room
    # (beside the sofa's front area or across from it), not in a row on the same wall.
    if not chair_out_in_room(anchor, rect):
        return 0.2  # lined up with the sofa: no conversation group
    lo, hi = config.seat_group_cm
    dist = distance(rect.center, anchor.rect.center)
    return 1.0 if lo <= dist <= hi else max(0.0, 1 - min(abs(dist - lo), abs(dist - hi)) / 100)


def _side_fit(rect: Rect, seats) -> float:
    """1.0 at the side (arm) of a seat, touching or within 10 cm."""
    best = 0.0
    for seat in seats:
        gap = facing_gap(rect, seat.rect)
        if gap is None:
            continue
        s = seat.rect
        if seat.wall in ("top", "bottom"):  # arms are the left and right ends
            beside = rect.right <= s.x or rect.x >= s.right
            at_arm = rect.y < s.bottom and s.y < rect.bottom and beside
        elif seat.wall in ("left", "right"):  # arms are the top and bottom ends
            beside = rect.bottom <= s.y or rect.y >= s.bottom
            at_arm = rect.x < s.right and s.x < rect.right and beside
        else:
            at_arm = True  # free-standing seat: any side
        if not at_arm:
            continue  # in front of or behind the seat
        fit = 1.0 if gap <= 10 else max(0.0, 1 - (gap - 10) / 60)
        best = max(best, fit if seat.piece.type == "sofa" else 0.9 * fit)
    return best


def _relations(placements, room: Room, config) -> float:
    sofa = _first(placements, "sofa")
    table = _first(placements, "coffee_table")
    tv = _first(placements, "tv_unit")
    seats = [p for p in placements if p.piece.type in SEATS]
    checks = []
    if sofa and table:
        checks.append(_coffee_fit(sofa, table.rect, config))
    if sofa and tv:
        checks.append(_tv_fit(sofa, tv.rect, tv.wall, config))
    for chair in (p for p in placements if p.piece.type == "armchair"):
        if table or sofa:
            checks.append(_chair_fit(chair.rect, table, sofa, config))
    for side in (p for p in placements if p.piece.type == "side_table"):
        if seats:
            checks.append(_side_fit(side.rect, seats))
    for p in placements:
        if p.piece.type in FREE_STANDING:
            checks.append(1.0 - 2 * _corner(p.piece.type, p.rect, room))
    return sum(checks) / len(checks) if checks else 1.0


def _balance(placements, room: Room) -> float:
    solids = [p for p in placements if p.piece.solid]
    if not solids:
        return 1.0
    total = sum(p.rect.area for p in solids)
    cx = sum(p.rect.center[0] * p.rect.area for p in solids) / total
    cy = sum(p.rect.center[1] * p.rect.area for p in solids) / total
    half_diagonal = distance((0, 0), (room.length / 2, room.width / 2))
    centred = 1 - distance((cx, cy), (room.length / 2, room.width / 2)) / half_diagonal
    wall_pieces = [p for p in solids if p.piece.type in ("sofa", "tv_unit", "cabinet", "bookshelf")]
    on_walls = sum(1 for p in wall_pieces if p.wall) / len(wall_pieces) if wall_pieces else 1.0
    return 0.5 * centred + 0.5 * on_walls


def seating_group(placements, config) -> float:
    """How well the seats form one conversation group (1.0 for a single seat)."""
    sofa = _first(placements, "sofa")
    table = _first(placements, "coffee_table")
    chairs = [p for p in placements if p.piece.type == "armchair"]
    seats = [p for p in placements if p.piece.type in SEATS]
    if len(seats) < 2:
        return 1.0 if seats else 0.0
    fits = [_chair_fit(c.rect, table, sofa, config) for c in chairs if table or sofa]
    pairs = [
        distance(a.rect.center, b.rect.center) for i, a in enumerate(seats) for b in seats[i + 1 :]
    ]
    spread = sum(1.0 if d <= 320 else max(0.0, 1 - (d - 320) / 150) for d in pairs) / len(pairs)
    return 0.6 * (sum(fits) / len(fits) if fits else 1.0) + 0.4 * spread


# ---------- goals ----------


def _goal(confirmed, placements, windows, room: Room, movement, usable, relations, config) -> float:
    goal = confirmed["goal"]
    seats = [p for p in placements if p.piece.type in SEATS]
    all_seating = [f for f in confirmed["furniture"] if f["type"] in SEATS]
    seats_placed = len(seats) / len(all_seating) if all_seating else 1.0
    if goal == "more_space":
        # Connected accessible floor, no dead slivers, and pieces still usable together.
        return 0.4 * movement + 0.35 * usable + 0.25 * relations
    if goal == "more_seating":
        return 0.6 * seats_placed + 0.4 * seating_group(placements, config)
    if goal == "family_guests":
        return 0.5 * seating_group(placements, config) + 0.25 * seats_placed + 0.25 * movement
    if goal == "tv_focus":
        sofa, tv = _first(placements, "sofa"), _first(placements, "tv_unit")
        if sofa and tv:
            return 0.8 * _tv_fit(sofa, tv.rect, tv.wall, config) + 0.2 * movement
        preferred = confirmed.get("answers", {}).get("preferredTvWall")
        if sofa and preferred and sofa.wall == facing_wall(preferred):
            return 0.8
        return 0.4
    # reading_storage: storage on walls and clear of windows, a reading seat near a
    # window with a side table at hand, usable access.
    storage = [p for p in placements if p.piece.type in ("cabinet", "bookshelf", "other")]
    on_walls = (
        sum(
            (1.0 if p.wall else 0.0) - (0.5 if any(p.rect.overlaps(z) for _, z in windows) else 0)
            for p in storage
        )
        / len(storage)
        if storage
        else 0.5
    )
    chairs = [p for p in placements if p.piece.type == "armchair"] or [
        p for p in placements if p.piece.type == "sofa"
    ]
    near_window = max(
        (1.0 if any(c.rect.gap(z) <= 100 for _, z in windows) else 0.3 for c in chairs),
        default=0.5,
    )
    sides = [p for p in placements if p.piece.type == "side_table"]
    at_hand = max((_side_fit(s.rect, chairs) for s in sides), default=0.5) if chairs else 0.5
    return 0.3 * max(0.0, on_walls) + 0.3 * near_window + 0.15 * at_hand + 0.25 * movement
