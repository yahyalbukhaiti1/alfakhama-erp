from django.contrib import admin
from .models import Brand, Product
from apps.tenants.admin import TenantScopedModelAdmin


@admin.register(Brand)
class BrandAdmin(TenantScopedModelAdmin):
    list_display = ("name", "shop")
    list_filter = ("shop",)
    search_fields = ("name",)


@admin.register(Product)
class ProductAdmin(TenantScopedModelAdmin):
    list_display = (
        "name",
        "shop",
        "brand",
        "color",
        "storage",
        "buy_price",
        "sell_price",
        "quantity",
        "created_at",
    )

    list_filter = (
        "shop",
        "brand",
        "created_at",
    )

    search_fields = (
        "name",
        "brand__name",
        "color",
        "storage",
    )

    ordering = ("-created_at",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'brand' and not request.user.is_superuser:
            shop = getattr(request, 'shop', None)
            kwargs['queryset'] = Brand.objects.filter(shop=shop) if shop else Brand.objects.none()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
