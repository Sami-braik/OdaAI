"""Deterministic furniture layout for a rectangular room (pure Python, no I/O).

Pipeline
1. ``prepare_pieces`` turns confirmed furniture into footprints. Sizes come from
   the user (entered or answered); a missing side falls back to the typical
   size the frontend shows as a hint, and the piece is marked approximate.
   Pieces that cannot fit the empty room in any orientation are excluded.
2. ``generate_layout`` places pieces one at a time in a fixed priority order
   (pieces kept in place first, then seating, focal and storage pieces, rugs
   last) with a small beam search. Candidates come from the walls, from
   relationships with pieces already placed (table in front of the sofa,
   TV opposite it, ...) and from a coarse grid, in both orientations.
   Hard constraints reject a candidate; soft preferences rank it.
3. The final beam states are scored in full (``scoring.score_layout``) and the
   best complete-as-possible layout wins. Ties break on stable coordinates.

Hard constraints: inside the room, no positive-area overlap between solid
pieces (touching is allowed), nothing on a door access zone (rugs included),
a piece kept in place stays on its confirmed wall. Rugs may lie under furniture.
A piece without a valid candidate is reported as unplaced, never dropped silently.
"""

from dataclasses import dataclass, field

from apps.analyses.domain import scoring
from apps.analyses.domain.geometry import (
    EPS,
    WALLS,
    Rect,
    Room,
    against_wall,
    facing_wall,
    opening_zone,
    touching_walls,
)

# Typical footprints [width, depth] in cm per type: the same values the frontend
# shows as hints (src/labels.ts DEFAULT_SIZE). Used only for a missing side and
# always reported as approximate.
DEFAULT_SIZE = {
    "sofa": (220, 90),
    "armchair": (80, 80),
    "coffee_table": (110, 60),
    "side_table": (50, 50),
    "tv_unit": (180, 45),
    "cabinet": (100, 45),
    "bookshelf": (90, 35),
    "dining_table": (160, 90),
    "rug": (240, 170),
    "other": (80, 60),
}

# Placement order: lower first. Within a rank, larger footprints first.
PRIORITY = {
    "sofa": 0,
    "tv_unit": 1,
    "dining_table": 2,
    "coffee_table": 3,
    "armchair": 4,
    "cabinet": 5,
    "bookshelf": 5,
    "side_table": 6,
    "other": 7,
    "rug": 9,
}
WALL_TYPES = {"sofa", "tv_unit", "cabinet", "bookshelf"}  # belong against a wall
TALL_TYPES = {"cabinet", "bookshelf"}  # may block a window
SEATING_TYPES = {"sofa", "armchair"}


@dataclass(frozen=True)
class LayoutConfig:
    door_clearance_cm: float = 90  # minimum depth of the reserved zone in front of a door
    tall_cm: float = 100  # proposed products at least this tall never stand in front of a window
    window_clearance_cm: float = 40  # zone in front of a window kept free of tall pieces
    walkway_cm: float = 60  # clear width a person needs to walk (design preference)
    # Soft relationship preferences; all distances edge to edge except seat_group_cm.
    coffee_gap_cm: tuple[float, float] = (40, 50)  # sofa front to coffee table
    seat_table_gap_cm: tuple[float, float] = (30, 60)  # armchair to coffee table
    seat_group_cm: tuple[float, float] = (100, 230)  # armchair centre to sofa centre
    tv_distance_cm: tuple[float, float] = (150, 300)  # sofa front to TV unit front
    tv_align_cm: float = 100  # sofa/TV centre offset at which alignment scores 0
    sliver_penalty: float = 0.4  # per gap narrower than the walkway a candidate creates
    wall_step_cm: float = 20
    grid_step_cm: float = 25
    beam_width: int = 8
    candidates_per_state: int = 5
    cell_cm: float = 10
    weights: dict = field(
        default_factory=lambda: {
            "movement": 0.30,
            "goal": 0.25,
            "usable": 0.20,
            "relations": 0.15,
            "balance": 0.10,
        }
    )


@dataclass(frozen=True)
class Piece:
    id: str
    label: str
    type: str
    decision: str
    width: float
    depth: float
    approximate: bool
    size_source: str  # "entered", "answered", "default" or "catalog"
    anchor: str | None  # confirmed wall, "center", or None when unknown
    product_id: str | None = None  # catalog product proposed as a new piece
    height: float | None = None  # known only for catalog products

    @property
    def is_new(self) -> bool:
        return self.product_id is not None

    @property
    def solid(self) -> bool:
        return self.type != "rug"

    @property
    def area(self) -> float:
        return self.width * self.depth


@dataclass(frozen=True)
class Placement:
    piece: Piece
    rect: Rect
    wall: str | None  # the wall the piece's back is against, if any


@dataclass(frozen=True)
class Unplaced:
    piece: Piece
    reason: str  # "oversize", "no_space" or "anchor_conflict"


@dataclass
class LayoutResult:
    room: Room
    placements: list[Placement]
    unplaced: list[Unplaced]
    door_zones: list[Rect]
    window_zones: list[tuple[str, Rect]]
    score: scoring.Score | None
    evaluated_candidates: int

    def placement(self, piece_id: str) -> Placement | None:
        return next((p for p in self.placements if p.piece.id == piece_id), None)


# ---------- pieces ----------


def prepare_pieces(confirmed: dict, room: Room) -> tuple[list[Piece], list[Unplaced]]:
    """Footprints for the user's furniture plus any proposed catalog products.

    A proposed product is a furniture item with ``decision == "new"``, a
    ``productId`` and exact catalog dimensions (``widthCm``, ``depthCm``, ``heightCm``).
    """
    pieces, excluded = [], []
    for item in confirmed["furniture"]:
        if item["decision"] == "new":
            piece = Piece(
                id=item["id"],
                label=item["label"],
                type=item["type"],
                decision="new",
                width=item["widthCm"],
                depth=item["depthCm"],
                approximate=False,
                size_source="catalog",
                anchor=None,
                product_id=item["productId"],
                height=item.get("heightCm"),
            )
            if room.fits(piece.width, piece.depth):
                pieces.append(piece)
            else:
                excluded.append(Unplaced(piece, "oversize"))
            continue
        default_w, default_d = DEFAULT_SIZE[item["type"]]
        width = item["widthCm"] if item["widthCm"] is not None else default_w
        depth = item["depthCm"] if item["depthCm"] is not None else default_d
        sources = {item.get("widthSource", "entered"), item.get("depthSource", "entered")}
        if item["widthCm"] is None or item["depthCm"] is None:
            source = "default"
        elif "answered" in sources:
            source = "answered"
        else:
            source = "entered"
        anchor = item.get("currentWall") if item["decision"] == "keep" else None
        piece = Piece(
            id=item["id"],
            label=item["label"],
            type=item["type"],
            decision=item["decision"],
            width=width,
            depth=depth,
            approximate=source != "entered",
            size_source=source,
            anchor=anchor,
        )
        if width <= 0 or depth <= 0 or not room.fits(width, depth):
            excluded.append(Unplaced(piece, "oversize"))
        else:
            pieces.append(piece)
    order = sorted(
        pieces,
        key=lambda p: (
            0 if p.anchor else 1,  # pieces kept on a confirmed wall first
            PRIORITY[p.type],
            p.is_new,  # the user's own furniture before proposed products
            -p.area,
            p.id,
        ),
    )
    return order, excluded


def door_zones(room: Room, openings: list[dict], config: LayoutConfig) -> list[Rect]:
    return [
        opening_zone(
            room,
            o["wall"],
            o["offsetCm"],
            o["widthCm"],
            max(o["widthCm"], config.door_clearance_cm),
        )
        for o in openings
        if o["kind"] == "door"
    ]


def window_zones(room: Room, openings: list[dict], config: LayoutConfig) -> list[tuple[str, Rect]]:
    return [
        (
            o["wall"],
            opening_zone(room, o["wall"], o["offsetCm"], o["widthCm"], config.window_clearance_cm),
        )
        for o in openings
        if o["kind"] == "window"
    ]


# ---------- search ----------


@dataclass(frozen=True)
class _State:
    placements: tuple[Placement, ...]
    unplaced: tuple[Unplaced, ...]
    local: float

    def rank(self) -> tuple:
        return (-len(self.placements), -self.local, _signature(self.placements))


def generate_layout(confirmed: dict, config: LayoutConfig | None = None) -> LayoutResult:
    config = config or LayoutConfig()
    room = Room(confirmed["room"]["lengthCm"], confirmed["room"]["widthCm"])
    openings = confirmed["room"]["openings"]
    doors = door_zones(room, openings, config)
    windows = window_zones(room, openings, config)
    pieces, excluded = prepare_pieces(confirmed, room)

    ctx = _Context(room, doors, windows, confirmed["goal"], config)
    beam = [_State((), (), 0.0)]
    for index, piece in enumerate(pieces):
        next_states: list[_State] = []
        for state in beam:
            scored = ctx.ranked_candidates(piece, state.placements)
            chosen = _diverse(scored, config.candidates_per_state, first=index == 0)
            if not chosen:
                reason = "anchor_conflict" if piece.anchor else "no_space"
                next_states.append(
                    _State(
                        state.placements, (*state.unplaced, Unplaced(piece, reason)), state.local
                    )
                )
                continue
            for local, placement in chosen:
                next_states.append(
                    _State((*state.placements, placement), state.unplaced, state.local + local)
                )
        beam = _dedupe(sorted(next_states, key=_State.rank))[: config.beam_width]

    best, best_score = None, None
    for state in beam:
        score = scoring.score_layout(
            room, list(state.placements), [*state.unplaced, *excluded], doors, windows,
            confirmed, config,
        )  # fmt: skip
        key = (len(state.placements), round(score.total, 6))
        if best is None or key > (len(best.placements), round(best_score.total, 6)):
            best, best_score = state, score

    placements = list(best.placements) if best else []
    unplaced = [*excluded, *(best.unplaced if best else ())]
    # Keep the user's furniture order in the output for a stable, readable plan.
    order = {item["id"]: i for i, item in enumerate(confirmed["furniture"])}
    placements.sort(key=lambda p: order[p.piece.id])
    unplaced.sort(key=lambda u: order[u.piece.id])
    return LayoutResult(room, placements, unplaced, doors, windows, best_score, ctx.evaluated)


def _signature(placements) -> tuple:
    return tuple((p.piece.id, p.rect.x, p.rect.y, p.rect.w) for p in placements)


def _dedupe(states: list[_State]) -> list[_State]:
    seen, unique = set(), []
    for state in states:
        key = frozenset((p.piece.id, p.rect) for p in state.placements)
        if key not in seen:
            seen.add(key)
            unique.append(state)
    return unique


def _diverse(scored: list[tuple[float, Placement]], limit: int, *, first: bool) -> list:
    """Best candidates, spread over different walls/areas so alternatives survive."""
    chosen, used = [], set()
    if first:  # one option per wall for the first (anchor) piece: alternative arrangements
        for local, placement in scored:
            if placement.wall not in used:
                used.add(placement.wall)
                chosen.append((local, placement))
        return chosen[: max(limit, len(chosen))]
    for local, placement in scored:
        cx, cy = placement.rect.center
        key = (placement.wall, round(cx / 60), round(cy / 60))
        if key not in used:
            used.add(key)
            chosen.append((local, placement))
        if len(chosen) == limit:
            break
    return chosen


class _Context:
    def __init__(self, room: Room, doors, windows, goal: str, config: LayoutConfig):
        self.room, self.doors, self.windows, self.goal, self.config = (
            room,
            doors,
            windows,
            goal,
            config,
        )
        self.evaluated = 0

    # -- candidates --

    def ranked_candidates(self, piece: Piece, placed: tuple[Placement, ...]):
        valid = []
        for placement in self._candidates(piece, placed):
            self.evaluated += 1
            if self._valid(placement, placed):
                valid.append((self._local_score(placement, placed), placement))
        if not valid and piece.anchor is None:  # fall back to the full grid
            for placement in self._grid(piece, step=self.config.grid_step_cm / 2.5):
                self.evaluated += 1
                if self._valid(placement, placed):
                    valid.append((self._local_score(placement, placed), placement))
        valid.sort(key=lambda sp: (-round(sp[0], 6), sp[1].rect.y, sp[1].rect.x, sp[1].rect.w))
        return valid

    def _candidates(self, piece: Piece, placed):
        if piece.anchor in WALLS:
            yield from self._along_wall(piece, piece.anchor, placed)
            return
        if piece.anchor == "center":
            for p in self._grid(piece, self.config.grid_step_cm):
                if not touching_walls(self.room, p.rect):
                    yield p
            return
        yield from self._related(piece, placed)
        if piece.type in WALL_TYPES or piece.type in (
            "dining_table",
            "side_table",
            "armchair",
            "other",
        ):
            for wall in WALLS:
                yield from self._along_wall(piece, wall, placed)
        if piece.type not in WALL_TYPES:
            yield from self._grid(piece, self.config.grid_step_cm)

    def _along_wall(self, piece: Piece, wall: str, placed):
        length = self.room.wall_length(wall)
        if piece.width > length + EPS:
            return
        span = length - piece.width
        stops = {0.0, span, span / 2}
        step = self.config.wall_step_cm
        stops.update(i * step for i in range(int(span // step) + 1))
        # Snap next to doors and to pieces already on this wall.
        for zone in self.doors:
            for edge in self._projection(zone, wall):
                stops.update({edge, edge - piece.width})
        for p in placed:
            for edge in self._projection(p.rect, wall):
                stops.update({edge, edge - piece.width})
        for along in sorted(s for s in stops if -EPS <= s <= span + EPS):
            rect = against_wall(self.room, wall, round(along, 1), piece.width, piece.depth)
            yield Placement(piece, rect, wall)

    def _projection(self, rect: Rect, wall: str) -> tuple[float, float]:
        return (rect.x, rect.right) if wall in ("top", "bottom") else (rect.y, rect.bottom)

    def _grid(self, piece: Piece, step: float):
        for w, d in {(piece.width, piece.depth), (piece.depth, piece.width)}:
            xs = _stops(self.room.length - w, step)
            ys = _stops(self.room.width - d, step)
            for y in ys:
                for x in xs:
                    rect = Rect(round(x, 1), round(y, 1), w, d)
                    walls = touching_walls(self.room, rect)
                    yield Placement(piece, rect, walls[0] if len(walls) == 1 else None)

    def _related(self, piece: Piece, placed):
        """Candidates derived from relationships with pieces already placed."""
        sofa = next((p for p in placed if p.piece.type == "sofa" and p.wall), None)
        table = next((p for p in placed if p.piece.type == "coffee_table"), None)
        lo, hi = self.config.coffee_gap_cm
        gap = (lo + hi) / 2
        if piece.type == "coffee_table" and sofa:
            yield from self._in_front_of(piece, sofa, gap)
        elif piece.type == "tv_unit" and sofa:
            wall = facing_wall(sofa.wall)
            sofa_mid = self._along_of(sofa.rect, wall)
            along = sofa_mid - piece.width / 2
            yield Placement(
                piece,
                against_wall(self.room, wall, round(along, 1), piece.width, piece.depth),
                wall,
            )
        elif piece.type == "armchair" and (table or sofa):
            if table:
                yield from self._beside(piece, table.rect, sum(self.config.seat_table_gap_cm) / 2)
            if sofa:
                yield from self._facing_seats(piece, sofa)
        elif piece.type == "side_table":
            for seat in (p for p in placed if p.piece.type in ("sofa", "armchair")):
                yield from self._at_side(piece, seat)
        elif piece.type == "rug":
            centre_of = table or sofa
            cx, cy = (
                centre_of.rect.center if centre_of else (self.room.length / 2, self.room.width / 2)
            )
            if sofa and table:
                cx, cy = _midpoint(sofa.rect.center, table.rect.center)
            for w, d in {(piece.width, piece.depth), (piece.depth, piece.width)}:
                x = min(max(cx - w / 2, 0), self.room.length - w)
                y = min(max(cy - d / 2, 0), self.room.width - d)
                yield Placement(piece, Rect(round(x, 1), round(y, 1), w, d), None)

    def _in_front_of(self, piece: Piece, anchor: Placement, gap: float):
        a = anchor.rect
        for w, d in {(piece.width, piece.depth), (piece.depth, piece.width)}:
            if anchor.wall == "top":
                rect = Rect(a.center[0] - w / 2, a.bottom + gap, w, d)
            elif anchor.wall == "bottom":
                rect = Rect(a.center[0] - w / 2, a.y - gap - d, w, d)
            elif anchor.wall == "left":
                rect = Rect(a.right + gap, a.center[1] - d / 2, w, d)
            else:
                rect = Rect(a.x - gap - w, a.center[1] - d / 2, w, d)
            yield Placement(piece, Rect(round(rect.x, 1), round(rect.y, 1), w, d), None)

    def _facing_seats(self, piece: Piece, sofa: Placement):
        """Chairs forming an L at either end of the sofa, or across from it."""
        s, wall = sofa.rect, sofa.wall
        out = 20  # step out from the sofa's front edge
        for w, d in {(piece.width, piece.depth), (piece.depth, piece.width)}:
            if wall in ("top", "bottom"):
                y = s.bottom + out if wall == "top" else s.y - out - d
                across = s.bottom + 150 if wall == "top" else s.y - 150 - d
                spots = [
                    (s.x - w, y),
                    (s.right, y),
                    (s.center[0] - w - 10, across),
                    (s.center[0] + 10, across),
                ]
            else:
                x = s.right + out if wall == "left" else s.x - out - w
                across = s.right + 150 if wall == "left" else s.x - 150 - w
                spots = [
                    (x, s.y - d),
                    (x, s.bottom),
                    (across, s.center[1] - d - 10),
                    (across, s.center[1] + 10),
                ]
            for x, y in spots:
                rect = Rect(round(x, 1), round(y, 1), w, d)
                walls = touching_walls(self.room, rect)
                yield Placement(piece, rect, walls[0] if len(walls) == 1 else None)

    def _at_side(self, piece: Piece, seat: Placement):
        """Touching either side (arm) of a seat, aligned with its back, middle or front."""
        s = seat.rect
        along_x = seat.wall in ("top", "bottom")
        sides = ("x",) if along_x else ("y",) if seat.wall in ("left", "right") else ("x", "y")
        for w, d in {(piece.width, piece.depth), (piece.depth, piece.width)}:
            for axis in sides:
                if axis == "x":  # left / right of the seat
                    ys = {s.y, s.center[1] - d / 2, s.bottom - d}
                    spots = [(x, y) for x in (s.x - w, s.right) for y in ys]
                else:  # above / below the seat
                    xs = {s.x, s.center[0] - w / 2, s.right - w}
                    spots = [(x, y) for y in (s.y - d, s.bottom) for x in xs]
                for x, y in spots:
                    rect = Rect(round(x, 1), round(y, 1), w, d)
                    walls = touching_walls(self.room, rect)
                    yield Placement(piece, rect, walls[0] if len(walls) == 1 else None)

    def _beside(self, piece: Piece, a: Rect, gap: float):
        for w, d in {(piece.width, piece.depth), (piece.depth, piece.width)}:
            cx, cy = a.center
            for rect in (
                Rect(a.x - gap - w, cy - d / 2, w, d),  # left
                Rect(a.right + gap, cy - d / 2, w, d),  # right
                Rect(cx - w / 2, a.y - gap - d, w, d),  # above
                Rect(cx - w / 2, a.bottom + gap, w, d),  # below
            ):
                rect = Rect(round(rect.x, 1), round(rect.y, 1), w, d)
                walls = touching_walls(self.room, rect)
                yield Placement(piece, rect, walls[0] if len(walls) == 1 else None)

    def _along_of(self, rect: Rect, wall: str) -> float:
        return rect.center[0] if wall in ("top", "bottom") else rect.center[1]

    # -- hard constraints --

    def _valid(self, placement: Placement, placed) -> bool:
        rect, piece = placement.rect, placement.piece
        if not self.room.contains(rect):
            return False
        if any(rect.overlaps(zone) for zone in self.doors):
            return False
        if piece.anchor in WALLS and piece.anchor not in touching_walls(self.room, rect):
            return False
        # A proposed product's height is known: a tall one must not cover a window.
        if (
            piece.height is not None
            and piece.height >= self.config.tall_cm
            and any(rect.overlaps(zone) for _, zone in self.windows)
        ):
            return False
        if piece.solid:
            return not any(p.piece.solid and rect.overlaps(p.rect) for p in placed)
        # A rug may lie under furniture but not under another rug.
        return not any(not p.piece.solid and rect.overlaps(p.rect) for p in placed)

    # -- soft preferences for one candidate (ranking inside the beam) --

    def _local_score(self, placement: Placement, placed) -> float:
        piece, rect, cfg = placement.piece, placement.rect, self.config
        score = 0.0
        if piece.type in WALL_TYPES:
            score += 1.0 if placement.wall else -1.0
            if placement.wall:  # centred along its wall reads better
                along = self._along_of(rect, placement.wall)
                half = self.room.wall_length(placement.wall) / 2
                score += 0.5 * (1 - abs(along - half) / half)
        if piece.solid:
            slivers = scoring.sliver_penalty(piece, rect, placed, self.room, cfg)
            score -= cfg.sliver_penalty * slivers
        if piece.solid and any(rect.gap(zone) < cfg.walkway_cm / 2 for zone in self.doors):
            score -= 0.5  # crowding the entrance
        if piece.type in TALL_TYPES and any(rect.overlaps(z) for _, z in self.windows):
            score -= 1.0  # tall piece in front of a window
        score += scoring.relation_bonus(piece, rect, placement.wall, placed, self.room, cfg)
        return score


def _stops(span: float, step: float) -> list[float]:
    if span < -EPS:
        return []
    span = max(span, 0.0)
    stops = {0.0, span, span / 2}
    stops.update(i * step for i in range(int(span // step) + 1))
    return sorted(stops)


def _midpoint(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
