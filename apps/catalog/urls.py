from django.urls import path

from apps.catalog.views import CategoryListAPIView, ProductDetailAPIView, ProductListAPIView

app_name = "catalog"

# Slashless routes. The product ID is matched as text so a malformed ID still
# gets the JSON 404 from the view instead of Django's HTML 404 page.
urlpatterns = [
    path("categories", CategoryListAPIView.as_view(), name="category-list"),
    path("products", ProductListAPIView.as_view(), name="product-list"),
    path("products/<str:product_id>", ProductDetailAPIView.as_view(), name="product-detail"),
]
