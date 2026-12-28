import logging
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.views import LoginView
from django.core.mail import send_mail
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.text import slugify

from apps.tenants.context import select_active_shop
from apps.tenants.models import Shop, ShopMembership, ShopSettings
from apps.tenants.subscriptions import create_initial_subscription_for_signup
from .forms import PasswordResetRequestForm, PasswordResetVerifyForm, ShopOwnerSignupForm
from .models import PasswordResetOTP

logger = logging.getLogger('django.request')

OTP_TTL_SECONDS = 600  # 10 minutes
OTP_MAX_SENDS = 3
OTP_MAX_ATTEMPTS = 5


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

        login(request, user, backend='apps.accounts.backends.UsernameOrEmailBackend')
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


def _send_otp_email(email, code):
    """Send OTP via Resend HTTPS API (port 443, works on Railway) if RESEND_API_KEY is set, else Django send_mail."""
    import json
    import os
    import urllib.request

    subject = 'Web Design — رمز استعادة كلمة المرور'
    body = (
        f'رمز التحقق الخاص بك في منصة Web Design هو: {code}\n'
        f'صلاحية الرمز 10 دقائق فقط.\n'
        f'إذا لم تطلب تغيير كلمة المرور، تجاهل هذه الرسالة.'
    )

    resend_key = os.environ.get('RESEND_API_KEY', '').strip()
    if resend_key:
        from_addr = os.environ.get('RESEND_FROM_EMAIL', 'Web Design <onboarding@resend.dev>').strip()
        payload = json.dumps({
            'from': from_addr,
            'to': [email],
            'subject': subject,
            'text': body,
        }).encode('utf-8')
        req = urllib.request.Request(
            'https://api.resend.com/emails',
            data=payload,
            headers={
                'Authorization': f'Bearer {resend_key}',
                'Content-Type': 'application/json',
            },
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status >= 400:
                raise RuntimeError(f'Resend API returned {resp.status}')
        return

    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        fail_silently=False,
    )


def password_reset_request_view(request):
    """Display central Platform Admin contact instructions (no email or OTP)."""
    return render(request, 'accounts/password_reset_request.html')


def force_password_change_view(request):
    """Allow an authenticated user forced after admin reset to set their own password."""
    from django.contrib.auth import update_session_auth_hash
    from django.contrib.auth.decorators import login_required
    from django.contrib.auth.forms import SetPasswordForm
    from apps.tenants.models import Shop, ShopAccessAudit

    if not request.user.is_authenticated:
        return redirect('accounts:login')

    form = SetPasswordForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        shop = getattr(request, 'shop', None) or Shop.objects.order_by('pk').first()
        if shop is not None:
            ShopAccessAudit.objects.create(
                shop=shop,
                user=user,
                action='user_password_changed_self',
            )
        messages.success(request, 'تم تحديث كلمة المرور بنجاح.')
        return redirect('dashboard:home')

    return render(request, 'accounts/force_password_change.html', {'form': form})


def password_reset_verify_view(request):
    """OTP verification disabled in favor of central Platform Admin password reset."""
    return redirect('accounts:password_reset')
