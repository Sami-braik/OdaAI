"""Pure 2-D geometry for a rectangular room, in centimetres.

Coordinate system (same as the frontend FloorPlan): origin at the top-left
corner, +x to the right along ``lengthCm``, +y downwards along ``widthCm``.
Door/window ``offsetCm`` is measured from the left corner on the top and bottom
walls and from the top corner on the left and right walls.

Footprints are axis-aligned rectangles. A 90-degree rotation swaps the x and y
extents (the renderer has no rotation property).
"""

from dataclasses import dataclass

EPS = 1e-6
WALLS = ("top", "bottom", "left", "right")


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float  # extent along x
    d: float  # extent along y

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.d

    @property
    def area(self) -> float:
        return self.w * self.d

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.w / 2, self.y + self.d / 2)

    def is_valid(self) -> bool:
        return self.w > 0 and self.d > 0

    def rotated(self) -> "Rect":
        """Same top-left corner, extents swapped (90-degree turn)."""
        return Rect(self.x, self.y, self.d, self.w)

    def overlaps(self, other: "Rect") -> bool:
        """True only for a positive-length overlap on both axes; touching edges do not overlap."""
        return (
            self.x < other.right - EPS
            and other.x < self.right - EPS
            and self.y < other.bottom - EPS
            and other.y < self.bottom - EPS
        )

    def intersection(self, other: "Rect") -> "Rect | None":
        x1, y1 = max(self.x, other.x), max(self.y, other.y)
        x2, y2 = min(self.right, other.right), min(self.bottom, other.bottom)
        if x2 - x1 <= EPS or y2 - y1 <= EPS:
            return None
        return Rect(x1, y1, x2 - x1, y2 - y1)

    def gap(self, other: "Rect") -> float:
        """Shortest distance between the two rectangles (0 when touching or overlapping)."""
        dx = max(other.x - self.right, self.x - other.right, 0.0)
        dy = max(other.y - self.bottom, self.y - other.bottom, 0.0)
        return (dx * dx + dy * dy) ** 0.5

    def expanded(self, margin: float) -> "Rect":
        return Rect(self.x - margin, self.y - margin, self.w + 2 * margin, self.d + 2 * margin)

    def contains_point(self, px: float, py: float) -> bool:
        return self.x <= px <= self.right and self.y <= py <= self.bottom


@dataclass(frozen=True)
class Room:
    length: float  # x extent
    width: float  # y extent

    @property
    def area(self) -> float:
        return self.length * self.width

    @property
    def bounds(self) -> Rect:
        return Rect(0, 0, self.length, self.width)

    def contains(self, rect: Rect) -> bool:
        """Inside the room, edges included (x, y >= 0, x + w <= L, y + d <= W)."""
        return (
            rect.is_valid()
            and rect.x >= -EPS
            and rect.y >= -EPS
            and rect.right <= self.length + EPS
            and rect.bottom <= self.width + EPS
        )

    def wall_length(self, wall: str) -> float:
        return self.length if wall in ("top", "bottom") else self.width

    def fits(self, w: float, d: float) -> bool:
        """The footprint fits the empty room at 0 or 90 degrees."""
        return (w <= self.length + EPS and d <= self.width + EPS) or (
            d <= self.length + EPS and w <= self.width + EPS
        )


def against_wall(room: Room, wall: str, along: float, width: float, depth: float) -> Rect:
    """A piece with its back to ``wall``: ``width`` runs along the wall, ``depth`` into the room.

    ``along`` is the offset of the piece's start from the wall's starting corner
    (left for top/bottom, top for left/right), like an opening offset.
    """
    if wall == "top":
        return Rect(along, 0, width, depth)
    if wall == "bottom":
        return Rect(along, room.width - depth, width, depth)
    if wall == "left":
        return Rect(0, along, depth, width)
    return Rect(room.length - depth, along, depth, width)


def opening_zone(room: Room, wall: str, offset: float, width: float, depth: float) -> Rect:
    """The rectangle in front of an opening, ``depth`` deep into the room."""
    return against_wall(room, wall, offset, width, depth)


def touching_walls(room: Room, rect: Rect) -> list[str]:
    walls = []
    if rect.y <= EPS:
        walls.append("top")
    if rect.bottom >= room.width - EPS:
        walls.append("bottom")
    if rect.x <= EPS:
        walls.append("left")
    if rect.right >= room.length - EPS:
        walls.append("right")
    return walls


def facing_wall(wall: str) -> str:
    return {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}[wall]


def distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


# ---------- grid analysis of free floor ----------


@dataclass(frozen=True)
class FloorAnalysis:
    cell: float
    free_area: float  # unoccupied floor: room minus solid footprints (cm^2), exact
    walkable_area: float  # floor where the centre of a walkway-wide person can stand (cm^2)
    reachable_area: float  # walkable centre positions connected to an entrance (cm^2)
    accessible_area: float  # unoccupied floor that such a person, entering at a door, can cover
    free_grid_area: float  # unoccupied floor counted on the same grid (compare with accessible)
    largest_open_square: float  # side (cm) of the largest square of unoccupied floor


def analyse_floor(
    room: Room,
    solids: list[Rect],
    entrances: list[Rect],
    *,
    walkway_width: float,
    cell: float = 10.0,
) -> FloorAnalysis:
    """Rasterise the floor into ``cell``-sized squares and measure free and accessible space.

    A cell is free only when no solid footprint covers any part of it (conservative:
    areas are never overstated). A position is walkable when a person of
    ``walkway_width`` centred there touches no solid and no wall. Walkable positions
    connected to an entrance zone are reachable; the floor their body covers (a square
    of the walkway width around each reachable position, so wall corners count) is
    accessible. accessible <= free grid area: unoccupied floor behind furniture or in
    narrow slivers is not accessible. Compare accessible_area with free_grid_area,
    not with the exact free_area, so grid rounding does not look like lost floor.
    """
    cols, rows = int(room.length // cell), int(room.width // cell)
    half = walkway_width / 2
    # Cell centres are ``cell`` apart, so a passage exactly one walkway wide may have
    # no centre on its midline; half a cell of tolerance keeps such passages walkable.
    clear = half - cell / 2
    inflated = [r.expanded(clear) for r in solids]
    free = [[True] * cols for _ in range(rows)]
    walkable = [[False] * cols for _ in range(rows)]
    for j in range(rows):
        y1 = j * cell
        cy = (j + 0.5) * cell
        for i in range(cols):
            x1 = i * cell
            cell_rect = Rect(x1, y1, cell, cell)
            if any(cell_rect.overlaps(r) for r in solids):
                free[j][i] = False
                continue
            cx = (i + 0.5) * cell
            near_wall = (
                cx < clear or cy < clear or cx > room.length - clear or cy > room.width - clear
            )
            walkable[j][i] = not near_wall and not any(
                r.x < cx < r.right and r.y < cy < r.bottom for r in inflated
            )

    seeds = [
        (i, j)
        for j in range(rows)
        for i in range(cols)
        if free[j][i]
        and any(z.contains_point((i + 0.5) * cell, (j + 0.5) * cell) for z in entrances)
    ]
    seed_set = frozenset(seeds)
    seen = set(seeds)
    stack = list(seeds)
    reached = []
    while stack:
        i, j = stack.pop()
        if walkable[j][i]:
            reached.append((i, j))
        for ni, nj in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= ni < cols and 0 <= nj < rows and (ni, nj) not in seen:
                # Entrance cells near the wall connect to the walkable interior.
                if walkable[nj][ni] or (ni, nj) in seed_set:
                    seen.add((ni, nj))
                    stack.append((ni, nj))

    # Floor covered by the body of a person standing at any reachable position
    # (the entrance zone itself is also covered when entering).
    radius = int(half // cell)
    covered = set(seeds)
    for i, j in reached:
        for di, dj in (
            (di, dj) for di in range(-radius, radius + 1) for dj in range(-radius, radius + 1)
        ):
            ni, nj = i + di, j + dj
            if 0 <= ni < cols and 0 <= nj < rows and free[nj][ni]:
                covered.add((ni, nj))

    # Largest empty square of free floor (classic dynamic programme).
    best = 0
    prev = [0] * (cols + 1)
    for j in range(rows):
        cur = [0] * (cols + 1)
        for i in range(cols):
            if free[j][i]:
                cur[i + 1] = 1 + min(prev[i], prev[i + 1], cur[i])
                best = max(best, cur[i + 1])
        prev = cur

    area = cell * cell
    return FloorAnalysis(
        cell=cell,
        # Exact: solid footprints never overlap each other in a valid layout.
        free_area=room.area - sum(r.area for r in solids),
        walkable_area=sum(map(sum, walkable)) * area,
        reachable_area=len(reached) * area,
        accessible_area=len(covered) * area,
        free_grid_area=sum(map(sum, free)) * area,
        largest_open_square=best * cell,
    )


# ---------- clearances ----------


def facing_gap(a: Rect, b: Rect) -> float | None:
    """Clear distance between the facing sides of two rectangles (edge to edge).

    Defined only when they share an x or a y projection, i.e. when a straight
    passage runs between them; None for diagonal neighbours. 0 means touching.
    """
    if a.x < b.right - EPS and b.x < a.right - EPS:
        return max(b.y - a.bottom, a.y - b.bottom, 0.0)
    if a.y < b.bottom - EPS and b.y < a.bottom - EPS:
        return max(b.x - a.right, a.x - b.right, 0.0)
    return None


def wall_gaps(room: Room, rect: Rect) -> dict[str, float]:
    """Clear distance from each side of ``rect`` to the wall it faces."""
    return {
        "top": rect.y,
        "bottom": room.width - rect.bottom,
        "left": rect.x,
        "right": room.length - rect.right,
    }
