import uuid

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils.text import slugify

from apps.tenants.context import select_active_shop
from apps.tenants.models import Shop, ShopMembership, ShopSettings
from apps.tenants.subscriptions import create_initial_subscription_for_signup
from .forms import ShopOwnerSignupForm


class AccountLoginView(LoginView):
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True


def signup_view(request):
    """Public registration: creates user + shop + shop settings (for invoices) + owner membership."""
    if request.user.is_authenticated:
        return redirect('dashboard:home')

    form = ShopOwnerSignupForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        User = get_user_model()
        shop_name = form.cleaned_data['shop_name'].strip()
        base_slug = slugify(shop_name, allow_unicode=False) or 'shop'
        slug = base_slug
        while Shop.objects.filter(slug=slug).exists():
            slug = f'{base_slug}-{uuid.uuid4().hex[:6]}'

        with transaction.atomic():
            # Strictly enforce non-privileged normal user account on public signup.
            user = User.objects.create_user(
                username=form.cleaned_data['username'],
                email=form.cleaned_data.get('email', ''),
                password=form.cleaned_data['password'],
                is_staff=False,
                is_superuser=False,
            )
            shop = Shop.objects.create(
                name=shop_name,
                slug=slug,
                is_active=True,
            )
            ShopSettings.objects.create(
                shop=shop,
                shop_name=shop_name,
                phone=form.cleaned_data.get('phone', ''),
                address=form.cleaned_data.get('address', ''),
                email=form.cleaned_data.get('email', ''),
                currency=form.cleaned_data.get('currency', 'ريال'),
                currency_code=form.cleaned_data.get('currency_code', 'YER'),
                invoice_footer=form.cleaned_data.get('invoice_footer', 'شكراً لتعاملكم معنا'),
            )
            membership = ShopMembership.objects.create(
                shop=shop,
                user=user,
                role=ShopMembership.Role.OWNER,
                is_active=True,
            )
            subscription, granted_trial = create_initial_subscription_for_signup(
                shop,
                user,
                shop_name=shop_name,
                phone=form.cleaned_data.get('phone', ''),
                email=form.cleaned_data.get('email', ''),
            )

        login(request, user)
        select_active_shop(request, membership.pk)
        if granted_trial:
            messages.success(
                request,
                f'مرحباً بك! تم إنشاء حسابك ومتجرك "{shop.name}" مع فترة تجريبية مجانية لمدة 6 أشهر تقويمية.',
            )
        else:
            messages.warning(
                request,
                f'تم إنشاء متجرك "{shop.name}" لكن لم تُمنح فترة تجريبية مجانية جديدة لتطابق بيانات سجل سابق. تواصل مع إدارة المنصة للتفعيل.',
            )
        return redirect('dashboard:home')

    return render(request, 'accounts/signup.html', {'form': form})
