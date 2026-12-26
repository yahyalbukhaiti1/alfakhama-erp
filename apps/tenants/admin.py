from django.contrib import admin

from .models import Shop, ShopAccessAudit, ShopMembership, ShopSettings


class TenantScopedModelAdmin(admin.ModelAdmin):
    """Scope staff admin to its selected shop; platform superusers remain global."""
    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        shop = getattr(request, 'shop', None)
        return queryset.filter(shop=shop) if shop is not None else queryset.none()

    def save_model(self, request, obj, form, change):
        if not request.user.is_superuser:
            obj.shop = getattr(request, 'shop', None)
        super().save_model(request, obj, form, change)

    def get_exclude(self, request, obj=None):
        exclude = tuple(super().get_exclude(request, obj) or ())
        if not request.user.is_superuser:
            return exclude + (('shop',) if 'shop' not in exclude else ())
        return exclude

    def has_add_permission(self, request):
        return super().has_add_permission(request) and (
            request.user.is_superuser or getattr(request, 'shop', None) is not None
        )

    def has_change_permission(self, request, obj=None):
        if obj is not None and not request.user.is_superuser:
            if getattr(request, 'shop', None) is None or obj.shop_id != request.shop.pk:
                return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and not request.user.is_superuser:
            if getattr(request, 'shop', None) is None or obj.shop_id != request.shop.pk:
                return False
        return super().has_delete_permission(request, obj)


class PlatformOnlyAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(Shop)
class ShopAdmin(PlatformOnlyAdmin):
    list_display = ('name', 'slug', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('name', 'slug')
    readonly_fields = ('created_at', 'updated_at')

@admin.register(ShopMembership)
class ShopMembershipAdmin(PlatformOnlyAdmin):
    list_display = ('shop', 'user', 'role', 'is_active', 'created_at')
    list_filter = ('role', 'is_active')
    search_fields = ('shop__name', 'user__username', 'user__email')
    readonly_fields = ('created_at',)

@admin.register(ShopSettings)
class ShopSettingsAdmin(PlatformOnlyAdmin):
    list_display = ('shop', 'shop_name', 'currency_code', 'updated_at')
    search_fields = ('shop__name', 'shop_name')
    readonly_fields = ('updated_at',)

@admin.register(ShopAccessAudit)
class ShopAccessAuditAdmin(PlatformOnlyAdmin):
    list_display = ('created_at', 'shop', 'user', 'action', 'event_id')
    list_filter = ('action', 'created_at')
    search_fields = ('shop__name', 'user__username', 'action', 'event_id')
    readonly_fields = ('event_id', 'shop', 'user', 'action', 'created_at')

    def has_change_permission(self, request, obj=None):
        return False
