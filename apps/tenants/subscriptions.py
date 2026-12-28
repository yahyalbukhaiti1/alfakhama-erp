import calendar
import re
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .models import (
    PlatformSettings,
    ShopAccessAudit,
    ShopSubscription,
    TrialClaimLog,
)


def add_calendar_months(dt, months):
    """Add exact calendar months while clamping end-of-month days safely."""
    year = dt.year + (dt.month - 1 + months) // 12
    month = (dt.month - 1 + months) % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return dt.replace(year=year, month=month, day=min(dt.day, last_day))


def normalize_text(value):
    return re.sub(r'\s+', ' ', (value or '').strip().lower())


def normalize_phone(value):
    return re.sub(r'\D+', '', (value or '').strip())


def normalize_email(value):
    return (value or '').strip().lower()


def get_platform_settings():
    obj, _ = PlatformSettings.objects.get_or_create(pk=1)
    return obj


def log_audit(shop, user, action):
    """Record privileged/subscription events in existing ShopAccessAudit."""
    if shop is None or user is None:
        return None
    return ShopAccessAudit.objects.create(shop=shop, user=user, action=action[:80])


def has_previous_trial_claim(*, shop_name='', phone='', email=''):
    name_norm = normalize_text(shop_name)
    phone_norm = normalize_phone(phone)
    email_norm = normalize_email(email)
    if name_norm and TrialClaimLog.objects.filter(shop_name_norm=name_norm).exists():
        return True
    if phone_norm and TrialClaimLog.objects.filter(phone_norm=phone_norm).exists():
        return True
    if email_norm and TrialClaimLog.objects.filter(email_norm=email_norm).exists():
        return True
    return False


@transaction.atomic
def create_initial_subscription_for_signup(shop, user, *, shop_name='', phone='', email=''):
    """Grant 6 full calendar months trial once; block duplicate trials via TrialClaimLog."""
    platform = get_platform_settings()
    now = timezone.now()
    already_claimed = has_previous_trial_claim(shop_name=shop_name, phone=phone, email=email)

    if already_claimed:
        sub = ShopSubscription.objects.create(
            shop=shop,
            status=ShopSubscription.Status.EXPIRED,
            activated_at=now,
            starts_at=now,
            ends_at=now - timedelta(seconds=1),
            annual_price_usd=platform.default_annual_price_usd or Decimal('30.00'),
            notes='تم منع تكرار التجربة المجانية لتطابق بيانات سجل سابق؛ بانتظار التفعيل اليدوي.',
        )
        log_audit(shop, user, 'trial_blocked_duplicate')
        return sub, False

    trial_months = platform.default_trial_months or 6
    ends_at = add_calendar_months(now, trial_months)
    sub = ShopSubscription.objects.create(
        shop=shop,
        status=ShopSubscription.Status.TRIAL,
        activated_at=now,
        starts_at=now,
        ends_at=ends_at,
        annual_price_usd=platform.default_annual_price_usd or Decimal('30.00'),
        notes=f'فترة تجريبية مجانية لمدة {trial_months} أشهر تقويمية.',
    )
    TrialClaimLog.objects.create(
        shop_name_norm=normalize_text(shop_name),
        phone_norm=normalize_phone(phone),
        email_norm=normalize_email(email),
        original_shop_name=(shop_name or '')[:200],
    )
    log_audit(shop, user, 'subscription_trial_started')
    return sub, True
