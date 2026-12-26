from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import render, redirect

from apps.tenants.context import get_active_membership, membership_allows
from apps.tenants.models import ShopSettings
from .forms import ShopSettingsForm


@login_required
def settings_dashboard(request):
    membership = get_active_membership(request)
    if not membership_allows(membership, 'shop.manage'):
        raise PermissionDenied('لا تملك صلاحية تعديل إعدادات هذا المحل.')

    settings_obj, _ = ShopSettings.objects.get_or_create(
        shop=membership.shop,
        defaults={'shop_name': membership.shop.name},
    )

    if request.method == "POST":
        form = ShopSettingsForm(
            request.POST,
            instance=settings_obj
        )

        if form.is_valid():
            with transaction.atomic():
                settings_obj = form.save(commit=False)
                settings_obj.shop = membership.shop
                settings_obj.save()
                if membership.shop.name != settings_obj.shop_name:
                    membership.shop.name = settings_obj.shop_name
                    membership.shop.save(update_fields=('name', 'updated_at'))

            return redirect("settings_app:dashboard")

    else:

        form = ShopSettingsForm(
            instance=settings_obj
        )

    context = {
        "form": form,
        "settings": settings_obj,
    }

    return render(
        request,
        "settings_app/settings.html",
        context
    )
