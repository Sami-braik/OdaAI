"""Public, read-only catalog endpoints. Thin: validate input, call selectors, serialize."""

import uuid

from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog import selectors
from apps.catalog.serializers import (
    MAX_PAGE_SIZE,
    CategorySerializer,
    ProductDetailSerializer,
    ProductQuerySerializer,
    ProductSerializer,
)

PRODUCT_NOT_FOUND = "Product not found."


class ProductPagination(PageNumberPagination):
    """{count, next, previous, results}; ?page=N&pageSize=1..50, default 20."""

    page_size = 20
    page_size_query_param = "pageSize"
    max_page_size = MAX_PAGE_SIZE


class PublicCatalogAPIView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]


class CategoryListAPIView(PublicCatalogAPIView):
    def get(self, request: Request) -> Response:
        categories = selectors.active_categories()
        return Response(CategorySerializer(categories, many=True).data)


class ProductListAPIView(PublicCatalogAPIView):
    def get(self, request: Request) -> Response:
        query = ProductQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        products = selectors.list_products(
            **query.category_filter(),
            max_price_ils=query.validated_data.get("maxPriceIls"),
        )
        paginator = ProductPagination()
        page = paginator.paginate_queryset(products, request, view=self)
        return paginator.get_paginated_response(ProductSerializer(page, many=True).data)


class ProductDetailAPIView(PublicCatalogAPIView):
    def get(self, request: Request, product_id: str) -> Response:
        # Malformed, unknown, inactive and hidden-category IDs share one 404.
        try:
            parsed = uuid.UUID(product_id)
        except ValueError:
            raise NotFound(PRODUCT_NOT_FOUND) from None
        product = selectors.get_visible_product(parsed)
        if product is None:
            raise NotFound(PRODUCT_NOT_FOUND)
        return Response(ProductDetailSerializer(product).data)
