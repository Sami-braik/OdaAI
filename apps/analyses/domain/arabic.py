"""Arabic customer-facing vocabulary shared by the understanding and result builders.

Labels match the frontend (src/labels.ts) so choice options read the same as the UI.
"""

WALL_LABELS = {
    "top": "الجدار العلوي",
    "bottom": "الجدار السفلي",
    "right": "الجدار الأيمن",
    "left": "الجدار الأيسر",
}

GOAL_LABELS = {
    "more_space": "مساحة أكبر للحركة",
    "more_seating": "أماكن جلوس أكثر",
    "family_guests": "غرفة للعائلة والضيوف",
    "tv_focus": "ترتيب الغرفة حول التلفاز",
    "reading_storage": "ركن للقراءة أو التخزين",
}

STYLE_LABELS = {"modern": "عصري", "simple": "بسيط", "classic": "كلاسيكي", "warm": "دافئ وخشبي"}

# (one, two, plural for 3-10, singular accusative for 11+)
DOORS = ("باب واحد", "بابان", "أبواب", "بابًا")
WINDOWS = ("نافذة واحدة", "نافذتان", "نوافذ", "نافذة")
# Object of a verb ("أدخلت ..."): accusative dual.
PIECES_ACC = ("قطعة أثاث واحدة", "قطعتي أثاث", "قطع أثاث", "قطعة أثاث")
ITEMS = ("قطعة واحدة", "قطعتان", "قطع", "قطعة")
PHOTOS_ACC = ("صورة واحدة", "صورتين", "صور", "صورة")
# After a preposition ("لـ ..."): genitive dual.
PEOPLE_GEN = ("شخص واحد", "شخصين", "أشخاص", "شخصًا")
FIXED = ("عنصر ثابت واحد", "عنصران ثابتان", "عناصر ثابتة", "عنصرًا ثابتًا")
SEATS_ACC = ("مقعدًا واحدًا", "مقعدين", "مقاعد", "مقعدًا")
PRODUCTS_ACC = ("منتجًا واحدًا", "منتجين", "منتجات", "منتجًا")


def count(n: int, forms: tuple[str, str, str, str]) -> str:
    """Arabic counted noun: 1 -> "باب واحد", 2 -> "بابان", 5 -> "5 أبواب", 12 -> "12 بابًا"."""
    one, two, plural, many = forms
    if n == 1:
        return one
    if n == 2:
        return two
    if 3 <= n <= 10:
        return f"{n} {plural}"
    return f"{n} {many}"


def num(value: int | float) -> str:
    """Centimetres as written in the UI: 450, 452.5."""
    return f"{value:g}" if isinstance(value, float) else str(value)


def ils(value: int | float) -> str:
    text = f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"₪{text}"


def quoted(labels: list[str]) -> str:
    """«كنبة» و«كرسي» و«خزانة»"""
    return join_and([f"«{label}»" for label in labels])


def join_and(parts: list[str]) -> str:
    """Arabic chains every item with "و": "أ وب وج"."""
    return " و".join(parts)
