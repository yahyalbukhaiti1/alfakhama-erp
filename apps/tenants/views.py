from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .context import select_active_shop
from .forms import ShopCreateForm, ShopMemberCreateForm
from .models import Shop, ShopMembership, ShopSettings


@login_required
@require_POST
def select_shop(request):
    """Select a membership, never a caller-supplied shop id."""
    membership_id = request.POST.get('membership_id', '')
    if not membership_id.isdecimal():
        raise PermissionDenied('معرّف العضوية غير صالح.')

    select_active_shop(request, membership_id)
    return redirect('dashboard:home')


@login_required
def manage_shops(request):
    """Simple UI for platform admins to create shops and assign users."""
    if not (request.user.is_superuser or request.user.is_staff):
        raise PermissionDenied('هذه الصفحة مخصصة لمدير النظام فقط.')

    shop_form = ShopCreateForm(prefix='shop')
    member_form = ShopMemberCreateForm(prefix='member')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_shop':
            shop_form = ShopCreateForm(request.POST, prefix='shop')
            if shop_form.is_valid():
                with transaction.atomic():
                    shop = shop_form.save()
                    ShopSettings.objects.update_or_create(
                        shop=shop,
                        defaults={
                            'shop_name': shop.name,
                            'phone': shop_form.cleaned_data.get('phone', ''),
                            'address': shop_form.cleaned_data.get('address', ''),
                            'currency': shop_form.cleaned_data.get('currency', 'ريال'),
                            'currency_code': shop_form.cleaned_data.get('currency_code', 'YER'),
                        },
                    )
                    # Automatically grant the creating admin owner access so it appears in the switcher.
                    ShopMembership.objects.get_or_create(
                        shop=shop,
                        user=request.user,
                        defaults={'role': ShopMembership.Role.OWNER, 'is_active': True},
                    )
                messages.success(request, f'تم إنشاء المحل "{shop.name}" بنجاح وإضافته إلى مبدّل المتاجر.')
                return redirect('tenants:manage')

        elif action == 'add_member':
            member_form = ShopMemberCreateForm(request.POST, prefix='member')
            if member_form.is_valid():
                User = get_user_model()
                shop = member_form.cleaned_data['shop']
                username = member_form.cleaned_data['username'].strip()
                password = member_form.cleaned_data['password']
                role = member_form.cleaned_data['role']

                with transaction.atomic():
                    user, created = User.objects.get_or_create(username=username)
                    if created or password:
                        user.set_password(password)
                        user.save(update_fields=['password'])

                    membership, m_created = ShopMembership.objects.update_or_create(
                        shop=shop,
                        user=user,
                        defaults={'role': role, 'is_active': True},
                    )
                action_text = 'إضافة' if m_created else 'تحديث'
                messages.success(request, f'تم {action_text} المستخدم "{user.username}" في محل "{shop.name}" بصلاحية ({membership.get_role_display()}).')
                return redirect('tenants:manage')

    shops = Shop.objects.select_related('settings').prefetch_related('memberships__user').all()
    context = {
        'shops': shops,
        'shop_form': shop_form,
        'member_form': member_form,
    }
    return render(request, 'tenants/manage_shops.html', context)
