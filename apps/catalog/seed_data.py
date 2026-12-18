"""Demonstration catalog for development and demos. Not real Oda stock.

Plain data, no ORM, so it can be validated by unit tests. Records are keyed by
stable identifiers (category slug, product SKU). Names here are only initial
values: after seeding they belong to Django Admin and are never overwritten.
"""

from dataclasses import dataclass, field
from decimal import Decimal

DEMO_SKU_PREFIX = "DEMO-"
DEMO_NOTE = "(بيانات تجريبية للعرض فقط)"
DEMO_SUPPLIER = "oda"  # stable English identifier, same as models.ODA_SUPPLIER


@dataclass(frozen=True)
class SeedCategory:
    slug: str
    name: str
    description: str


@dataclass(frozen=True)
class SeedProduct:
    sku: str
    category_slug: str
    name: str
    description: str
    furniture_type: str
    width_cm: int
    depth_cm: int
    height_cm: int
    price_ils: Decimal
    availability: str
    colors: list[str] = field(default_factory=list)
    styles: list[str] = field(default_factory=list)
    old_price_ils: Decimal | None = None
    seat_count: int | None = None
    image_url: str | None = None


CATEGORIES: list[SeedCategory] = [
    SeedCategory("sofas", "كنب", f"كنب بمقاسات مختلفة لغرفة المعيشة. {DEMO_NOTE}"),
    SeedCategory("armchairs", "كراسي منفردة", f"كراسي استرخاء وكراسي جانبية. {DEMO_NOTE}"),
    SeedCategory("tables", "طاولات", f"طاولات قهوة وطاولات جانبية. {DEMO_NOTE}"),
    SeedCategory("tv-units", "وحدات تلفاز", f"وحدات تلفاز أرضية ومعلقة. {DEMO_NOTE}"),
    SeedCategory("storage", "خزائن ومكتبات", f"حلول تخزين ورفوف للكتب. {DEMO_NOTE}"),
]


def _p(**kwargs: object) -> SeedProduct:
    kwargs["description"] = f"{kwargs['description']} {DEMO_NOTE}"
    return SeedProduct(**kwargs)  # type: ignore[arg-type]


PRODUCTS: list[SeedProduct] = [
    # Sofas
    _p(
        sku="DEMO-SOFA-001",
        category_slug="sofas",
        name="كنبة ثلاثية لينا",
        description="كنبة بثلاثة مقاعد بقماش ناعم ووسائد ظهر مريحة.",
        furniture_type="sofa",
        width_cm=220,
        depth_cm=92,
        height_cm=86,
        price_ils=Decimal("3490"),
        old_price_ils=Decimal("3990"),
        availability="in_stock",
        colors=["بيج", "رمادي فاتح"],
        styles=["modern", "simple"],
        seat_count=3,
    ),
    _p(
        sku="DEMO-SOFA-002",
        category_slug="sofas",
        name="كنبة زاوية نور",
        description="كنبة زاوية واسعة للعائلات والضيوف.",
        furniture_type="sofa",
        width_cm=280,
        depth_cm=180,
        height_cm=85,
        price_ils=Decimal("5890"),
        availability="made_to_order",
        colors=["رمادي داكن"],
        styles=["modern"],
        seat_count=5,
    ),
    _p(
        sku="DEMO-SOFA-003",
        category_slug="sofas",
        name="كنبة مقعدين سلمى",
        description="كنبة صغيرة تناسب الغرف الضيقة.",
        furniture_type="sofa",
        width_cm=165,
        depth_cm=85,
        height_cm=82,
        price_ils=Decimal("2290"),
        availability="in_stock",
        colors=["أخضر زيتي", "بيج"],
        styles=["warm", "classic"],
        seat_count=2,
    ),
    _p(
        sku="DEMO-SOFA-004",
        category_slug="sofas",
        name="كنبة سرير مرن",
        description="كنبة تتحول إلى سرير لاستقبال الضيوف.",
        furniture_type="sofa",
        width_cm=200,
        depth_cm=95,
        height_cm=88,
        price_ils=Decimal("2790"),
        old_price_ils=Decimal("3190"),
        availability="out_of_stock",
        colors=["أزرق نيلي"],
        styles=["simple"],
        seat_count=3,
    ),
    # Armchairs
    _p(
        sku="DEMO-ARM-001",
        category_slug="armchairs",
        name="كرسي استرخاء هدوء",
        description="كرسي استرخاء بظهر عالٍ ومساند للذراعين.",
        furniture_type="armchair",
        width_cm=78,
        depth_cm=85,
        height_cm=100,
        price_ils=Decimal("1290"),
        availability="in_stock",
        colors=["بني", "كريمي"],
        styles=["warm"],
        seat_count=1,
    ),
    _p(
        sku="DEMO-ARM-002",
        category_slug="armchairs",
        name="كرسي منفرد ريم",
        description="كرسي منفرد بتصميم عصري وأرجل معدنية.",
        furniture_type="armchair",
        width_cm=70,
        depth_cm=75,
        height_cm=80,
        price_ils=Decimal("950"),
        old_price_ils=Decimal("1150"),
        availability="in_stock",
        colors=["رمادي"],
        styles=["modern"],
        seat_count=1,
    ),
    _p(
        sku="DEMO-ARM-003",
        category_slug="armchairs",
        name="كرسي تراث بأذرع خشبية",
        description="كرسي كلاسيكي بإطار خشبي ومقعد منجد.",
        furniture_type="armchair",
        width_cm=68,
        depth_cm=72,
        height_cm=84,
        price_ils=Decimal("1190"),
        availability="made_to_order",
        colors=["خشبي", "بيج"],
        styles=["classic"],
        seat_count=1,
    ),
    _p(
        sku="DEMO-ARM-004",
        category_slug="armchairs",
        name="بوف دائري قمر",
        description="مقعد بوف خفيف يستخدم كمقعد إضافي أو مسند للقدمين.",
        furniture_type="other",
        width_cm=55,
        depth_cm=55,
        height_cm=42,
        price_ils=Decimal("390"),
        availability="in_stock",
        colors=["وردي فاتح", "رمادي"],
        styles=["simple", "modern"],
        seat_count=1,
    ),
    # Tables
    _p(
        sku="DEMO-TBL-001",
        category_slug="tables",
        name="طاولة قهوة سنديان",
        description="طاولة قهوة مستطيلة من الخشب مع رف سفلي.",
        furniture_type="coffee_table",
        width_cm=110,
        depth_cm=60,
        height_cm=42,
        price_ils=Decimal("1200"),
        availability="in_stock",
        colors=["خشبي"],
        styles=["warm", "classic"],
    ),
    _p(
        sku="DEMO-TBL-002",
        category_slug="tables",
        name="طاولتان متداخلتان",
        description="طاولتان تتداخلان وقت عدم الاستخدام فتوفران مساحة الحركة.",
        furniture_type="side_table",
        width_cm=80,
        depth_cm=50,
        height_cm=45,
        price_ils=Decimal("420"),
        old_price_ils=Decimal("520"),
        availability="in_stock",
        colors=["خشبي", "أسود"],
        styles=["modern"],
    ),
    _p(
        sku="DEMO-TBL-003",
        category_slug="tables",
        name="طاولة جانبية مرمر",
        description="طاولة جانبية بسطح رخامي وقاعدة معدنية.",
        furniture_type="side_table",
        width_cm=45,
        depth_cm=45,
        height_cm=55,
        price_ils=Decimal("650"),
        availability="made_to_order",
        colors=["أبيض"],
        styles=["modern", "classic"],
    ),
    _p(
        sku="DEMO-TBL-004",
        category_slug="tables",
        name="طاولة قهوة دائرية صفاء",
        description="طاولة قهوة دائرية بسطح زجاجي.",
        furniture_type="coffee_table",
        width_cm=90,
        depth_cm=90,
        height_cm=40,
        price_ils=Decimal("950"),
        availability="in_stock",
        colors=["شفاف", "ذهبي"],
        styles=["modern"],
    ),
    # TV units
    _p(
        sku="DEMO-TV-001",
        category_slug="tv-units",
        name="وحدة تلفاز أفق",
        description="وحدة تلفاز منخفضة بدرجين ورف مفتوح.",
        furniture_type="tv_unit",
        width_cm=180,
        depth_cm=40,
        height_cm=50,
        price_ils=Decimal("1490"),
        availability="in_stock",
        colors=["أبيض", "خشبي"],
        styles=["modern", "simple"],
    ),
    _p(
        sku="DEMO-TV-002",
        category_slug="tv-units",
        name="وحدة تلفاز معلقة طيف",
        description="وحدة تثبت على الجدار وتترك الأرضية خالية.",
        furniture_type="tv_unit",
        width_cm=160,
        depth_cm=35,
        height_cm=30,
        price_ils=Decimal("990"),
        old_price_ils=Decimal("1190"),
        availability="in_stock",
        colors=["رمادي"],
        styles=["modern"],
    ),
    _p(
        sku="DEMO-TV-003",
        category_slug="tv-units",
        name="وحدة تلفاز جذور",
        description="وحدة تلفاز خشبية بأدراج تخزين واسعة.",
        furniture_type="tv_unit",
        width_cm=200,
        depth_cm=45,
        height_cm=55,
        price_ils=Decimal("2190"),
        availability="made_to_order",
        colors=["بني جوزي"],
        styles=["warm", "classic"],
    ),
    _p(
        sku="DEMO-TV-004",
        category_slug="tv-units",
        name="وحدة تلفاز صغيرة بسمة",
        description="وحدة صغيرة تناسب الشاشات حتى 50 بوصة.",
        furniture_type="tv_unit",
        width_cm=120,
        depth_cm=38,
        height_cm=48,
        price_ils=Decimal("690"),
        availability="out_of_stock",
        colors=["أسود"],
        styles=["simple"],
    ),
    # Storage
    _p(
        sku="DEMO-STR-001",
        category_slug="storage",
        name="مكتبة مفتوحة سطور",
        description="مكتبة بخمسة رفوف مفتوحة للكتب والديكور.",
        furniture_type="bookshelf",
        width_cm=80,
        depth_cm=30,
        height_cm=180,
        price_ils=Decimal("790"),
        availability="in_stock",
        colors=["أبيض"],
        styles=["simple", "modern"],
    ),
    _p(
        sku="DEMO-STR-002",
        category_slug="storage",
        name="خزانة جانبية دار",
        description="خزانة منخفضة بأبواب ورفوف داخلية.",
        furniture_type="cabinet",
        width_cm=150,
        depth_cm=42,
        height_cm=80,
        price_ils=Decimal("1890"),
        availability="in_stock",
        colors=["خشبي", "أبيض"],
        styles=["warm"],
    ),
    _p(
        sku="DEMO-STR-003",
        category_slug="storage",
        name="مكتبة زاوية ركن",
        description="مكتبة تستغل زاوية الغرفة بخمسة رفوف.",
        furniture_type="bookshelf",
        width_cm=60,
        depth_cm=60,
        height_cm=170,
        price_ils=Decimal("990"),
        availability="made_to_order",
        colors=["بني"],
        styles=["classic"],
    ),
    _p(
        sku="DEMO-STR-004",
        category_slug="storage",
        name="وحدة تخزين مكعبات",
        description="وحدة بأربعة مكعبات مفتوحة تقبل صناديق تخزين.",
        furniture_type="cabinet",
        width_cm=110,
        depth_cm=40,
        height_cm=110,
        price_ils=Decimal("590"),
        old_price_ils=Decimal("690"),
        availability="in_stock",
        colors=["أبيض", "رمادي"],
        styles=["simple"],
    ),
]
