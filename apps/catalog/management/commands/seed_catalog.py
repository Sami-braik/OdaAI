"""Create missing demonstration catalog records.

Create-only and idempotent: records are matched by stable identifiers
(category slug, product SKU). Existing records, including any edits made in
Django Admin, are never updated or deleted. Unrelated records are untouched.
"""

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.catalog.models import Category, Product
from apps.catalog.seed_data import CATEGORIES, DEMO_SUPPLIER, PRODUCTS


class Command(BaseCommand):
    help = "Create missing demo categories and products. Never updates or deletes records."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--allow-non-debug",
            action="store_true",
            help="Allow running when DEBUG is False (never on a production database).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG and not options["allow_non_debug"]:
            raise CommandError(
                "Refusing to seed demo data with DEBUG=False. Demo data must not reach a "
                "production database. Pass --allow-non-debug only for a disposable database."
            )

        with transaction.atomic():
            categories_created, categories = self._ensure_categories()
            products_created = self._ensure_products(categories)

        self.stdout.write(
            self.style.SUCCESS(
                f"Categories: {categories_created} created, "
                f"{len(CATEGORIES) - categories_created} already present. "
                f"Products: {products_created} created, "
                f"{len(PRODUCTS) - products_created} already present."
            )
        )

    def _ensure_categories(self) -> tuple[int, dict[str, Category]]:
        created_count = 0
        by_slug: dict[str, Category] = {}
        for seed in CATEGORIES:
            category, created = Category.objects.get_or_create(
                slug=seed.slug,
                defaults={"name": seed.name, "description": seed.description},
            )
            created_count += created
            by_slug[seed.slug] = category
        return created_count, by_slug

    def _ensure_products(self, categories: dict[str, Category]) -> int:
        existing = set(
            Product.objects.filter(sku__in=[p.sku for p in PRODUCTS]).values_list("sku", flat=True)
        )
        existing_folded = {sku.casefold() for sku in existing}
        to_create = []
        for seed in PRODUCTS:
            if seed.sku.casefold() in existing_folded:
                continue
            product = Product(
                sku=seed.sku,
                category=categories[seed.category_slug],
                name=seed.name,
                description=seed.description,
                furniture_type=seed.furniture_type,
                supplier=DEMO_SUPPLIER,
                image_url=seed.image_url,
                width_cm=seed.width_cm,
                depth_cm=seed.depth_cm,
                height_cm=seed.height_cm,
                price_ils=seed.price_ils,
                old_price_ils=seed.old_price_ils,
                availability=seed.availability,
                colors=list(seed.colors),
                styles=list(seed.styles),
                seat_count=seed.seat_count,
            )
            product.full_clean(validate_unique=False, validate_constraints=False)
            to_create.append(product)
        for product in to_create:
            product.save(force_insert=True)
        return len(to_create)
