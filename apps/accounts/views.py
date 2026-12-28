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
    """Send a random 6-digit OTP stored hashed in PostgreSQL (atomic, shared across workers)."""
    form = PasswordResetRequestForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email'].strip().lower()
        now = timezone.now()
        code_to_send = None
        should_send = False

        with transaction.atomic():
            record, _ = PasswordResetOTP.objects.select_for_update().get_or_create(
                email=email,
                defaults={
                    'window_started_at': now,
                    'expires_at': now,
                    'send_count': 0,
                    'attempts': 0,
                    'is_used': True,
                },
            )
            if now - record.window_started_at >= timedelta(seconds=OTP_TTL_SECONDS):
                record.window_started_at = now
                record.send_count = 0

            if record.send_count < OTP_MAX_SENDS:
                record.send_count += 1
                User = get_user_model()
                user_exists = User.objects.filter(email__iexact=email, is_active=True).exists()
                if user_exists:
                    code_to_send = f'{secrets.randbelow(1_000_000):06d}'
                    record.code_hash = make_password(code_to_send)
                    record.expires_at = now + timedelta(seconds=OTP_TTL_SECONDS)
                    record.attempts = 0
                    record.is_used = False
                    should_send = True
                record.save()

        if should_send and code_to_send:
            try:
                _send_otp_email(email, code_to_send)
            except Exception as exc:
                logger.error('Password reset SMTP send failed (%s).', type(exc).__name__)
                # Invalidate unsent OTP so no stale code remains active.
                with transaction.atomic():
                    PasswordResetOTP.objects.filter(email=email).update(is_used=True, code_hash='')
                messages.error(request, 'تعذر إرسال البريد الإلكتروني حالياً. يرجى المحاولة لاحقاً أو التواصل مع الإدارة.')
                return render(request, 'accounts/password_reset_request.html', {'form': form})

        # Always show neutral message to prevent email enumeration.
        messages.success(
            request,
            'إذا كان البريد الإلكتروني مسجلاً لدينا، فقد تم إرسال رمز تحقق مكوّن من 6 أرقام (صالح لمدة 10 دقائق).',
        )
        request.session['pw_reset_email'] = email
        return redirect('accounts:password_reset_verify')

    return render(request, 'accounts/password_reset_request.html', {'form': form})


def password_reset_verify_view(request):
    """Verify hashed 6-digit OTP atomically in PostgreSQL (max 5 attempts, single use)."""
    initial = {'email': request.session.get('pw_reset_email', '')}
    form = PasswordResetVerifyForm(request.POST or None, initial=initial)

    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email'].strip().lower()
        code = form.cleaned_data['code']
        new_password = form.cleaned_data['new_password']
        now = timezone.now()

        with transaction.atomic():
            record = PasswordResetOTP.objects.select_for_update().filter(email=email).first()
            if (
                record is None
                or record.is_used
                or not record.code_hash
                or now > record.expires_at
                or record.attempts >= OTP_MAX_ATTEMPTS
            ):
                if record is not None:
                    record.is_used = True
                    record.code_hash = ''
                    record.save(update_fields=['is_used', 'code_hash', 'updated_at'])
                messages.error(request, 'انتهت صلاحية رمز التحقق أو تم تجاوز عدد المحاولات المسموح. اطلب رمزاً جديداً.')
                return redirect('accounts:password_reset')

            if not check_password(code, record.code_hash):
                record.attempts += 1
                if record.attempts >= OTP_MAX_ATTEMPTS:
                    record.is_used = True
                    record.code_hash = ''
                    record.save(update_fields=['attempts', 'is_used', 'code_hash', 'updated_at'])
                    messages.error(request, 'تم تجاوز عدد المحاولات المسموح. اطلب رمز تحقق جديداً.')
                    return redirect('accounts:password_reset')
                record.save(update_fields=['attempts', 'updated_at'])
                messages.error(request, 'رمز التحقق غير صحيح. حاول مرة أخرى.')
                return render(request, 'accounts/password_reset_verify.html', {'form': form})

            User = get_user_model()
            user = User.objects.filter(email__iexact=email, is_active=True).order_by('pk').first()
            record.is_used = True
            record.code_hash = ''
            record.save(update_fields=['is_used', 'code_hash', 'updated_at'])
            request.session.pop('pw_reset_email', None)

            if user is None:
                messages.error(request, 'تعذر إتمام الطلب. حاول مرة أخرى.')
                return redirect('accounts:password_reset')

            user.set_password(new_password)
            user.save(update_fields=['password'])

        messages.success(request, 'تم تغيير كلمة المرور بنجاح. يمكنك تسجيل الدخول الآن.')
        return redirect('accounts:login')

    return render(request, 'accounts/password_reset_verify.html', {'form': form})
