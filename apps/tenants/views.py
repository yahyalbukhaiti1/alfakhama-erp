from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .context import select_active_shop
from .forms import ShopCreateForm, ShopMemberCreateForm
from .models import (
    Shop,
    ShopAccessAudit,
    ShopMembership,
    ShopSettings,
    ShopSubscription,
    SubscriptionPayment,
)
from .subscriptions import add_calendar_months, get_platform_settings, log_audit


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
    """Central Platform Super Admin dashboard — strictly is_superuser only."""
    if not request.user.is_superuser:
        raise PermissionDenied('هذه اللوحة مخصصة لمدير المنصة فقط.')

    platform = get_platform_settings()
    shop_form = ShopCreateForm(prefix='shop')
    member_form = ShopMemberCreateForm(prefix='member')

    if request.method == 'POST':
        action = request.POST.get('action', '')

        if action == 'toggle_maintenance':
            enable = request.POST.get('maintenance_mode') == '1'
            msg = request.POST.get('maintenance_message', '').strip()
            contact = request.POST.get('renewal_contact_info', '').strip()
            platform.maintenance_mode = enable
            if msg:
                platform.maintenance_message = msg
            if contact:
                platform.renewal_contact_info = contact
            platform.save()
            first_shop = Shop.objects.order_by('pk').first()
            if first_shop:
                log_audit(first_shop, request.user, 'platform_paused' if enable else 'platform_resumed')
            messages.success(
                request,
                'تم إيقاف المنصة مؤقتاً للصيانة (مع بقاء لوحة مدير المنصة متاحة).' if enable else 'تم إعادة تشغيل المنصة بنجاح.',
            )
            return redirect('tenants:manage')

        elif action == 'create_shop':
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
                    ShopMembership.objects.get_or_create(
                        shop=shop,
                        user=request.user,
                        defaults={'role': ShopMembership.Role.OWNER, 'is_active': True},
                    )
                    log_audit(shop, request.user, 'shop_created_by_admin')
                messages.success(request, f'تم إنشاء المحل "{shop.name}" بنجاح.')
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
                    log_audit(shop, request.user, f'member_{"added" if m_created else "updated"}:{username}')
                messages.success(request, f'تم حفظ المستخدم "{user.username}" في محل "{shop.name}" بصلاحية ({membership.get_role_display()}).')
                return redirect('tenants:manage')

        elif action == 'reset_user_password':
            from django.contrib.auth.password_validation import validate_password
            from django.core.exceptions import ValidationError as DjangoValidationError

            User = get_user_model()
            target_user = get_object_or_404(User, pk=request.POST.get('user_id'))
            shop = get_object_or_404(Shop, pk=request.POST.get('shop_id'))
            new_pw = request.POST.get('new_password') or ''
            confirm_pw = request.POST.get('new_password_confirm') or ''
            if not new_pw or new_pw != confirm_pw:
                messages.error(request, 'كلمتا المرور غير متطابقتين.')
                return redirect('tenants:manage')
            try:
                validate_password(new_pw, user=target_user)
            except DjangoValidationError as exc:
                messages.error(request, ' '.join(exc.messages))
                return redirect('tenants:manage')
            with transaction.atomic():
                target_user.set_password(new_pw)
                target_user.save(update_fields=['password'])
                # Mark target user as requiring password change on next login (zero migration).
                ShopAccessAudit.objects.create(
                    shop=shop,
                    user=target_user,
                    action='admin_password_reset_required',
                )
                # Audit entry recording the platform admin action (never stores password/hash).
                ShopAccessAudit.objects.create(
                    shop=shop,
                    user=request.user,
                    action=f'password_reset_by_admin:uid={target_user.pk}',
                )
            messages.success(request, f'تم إعادة تعيين كلمة المرور للمستخدم "{target_user.username}" بنجاح، وسيُطلب منه تغييرها عند أول تسجيل دخول.')
            return redirect('tenants:manage')

        elif action == 'suspend_shop':
            shop = get_object_or_404(Shop, pk=request.POST.get('shop_id'))
            with transaction.atomic():
                shop.is_active = False
                shop.save(update_fields=['is_active', 'updated_at'])
                sub, _ = ShopSubscription.objects.get_or_create(
                    shop=shop,
                    defaults={
                        'status': ShopSubscription.Status.SUSPENDED,
                        'ends_at': timezone.now(),
                        'annual_price_usd': platform.default_annual_price_usd,
                    },
                )
                sub.status = ShopSubscription.Status.SUSPENDED
                sub.save(update_fields=['status', 'updated_at'])
                log_audit(shop, request.user, 'shop_suspended')
            messages.warning(request, f'تم إيقاف المحل "{shop.name}" إدارياً مع الاحتفاظ بكامل بياناته.')
            return redirect('tenants:manage')

        elif action == 'reactivate_shop':
            shop = get_object_or_404(Shop, pk=request.POST.get('shop_id'))
            with transaction.atomic():
                shop.is_active = True
                shop.save(update_fields=['is_active', 'updated_at'])
                sub = ShopSubscription.objects.filter(shop=shop).first()
                if sub and sub.status == ShopSubscription.Status.SUSPENDED:
                    sub.status = (
                        ShopSubscription.Status.ACTIVE
                        if sub.ends_at and sub.ends_at > timezone.now()
                        else ShopSubscription.Status.EXPIRED
                    )
                    sub.save(update_fields=['status', 'updated_at'])
                log_audit(shop, request.user, 'shop_reactivated')
            messages.success(request, f'تم إعادة تفعيل المحل "{shop.name}".')
            return redirect('tenants:manage')

        elif action == 'extend_subscription':
            shop = get_object_or_404(Shop, pk=request.POST.get('shop_id'))
            days_raw = (request.POST.get('days') or '30').strip()
            try:
                days = max(1, int(days_raw))
            except ValueError:
                days = 30
            now = timezone.now()
            with transaction.atomic():
                sub = ShopSubscription.objects.filter(shop=shop).first()
                if sub is None:
                    sub = ShopSubscription.objects.create(
                        shop=shop,
                        status=ShopSubscription.Status.TRIAL,
                        activated_at=now,
                        starts_at=now,
                        ends_at=now + timedelta(days=days),
                        annual_price_usd=platform.default_annual_price_usd,
                    )
                else:
                    base = sub.ends_at if sub.ends_at and sub.ends_at > now else now
                    sub.ends_at = base + timedelta(days=days)
                    if sub.status == ShopSubscription.Status.EXPIRED:
                        sub.status = ShopSubscription.Status.ACTIVE
                    sub.save(update_fields=['ends_at', 'status', 'updated_at'])
                log_audit(shop, request.user, f'subscription_extended_{days}d')
            messages.success(request, f'تم تمديد اشتراك "{shop.name}" لمدة {days} يوماً إضافياً.')
            return redirect('tenants:manage')

        elif action == 'renew_subscription':
            shop = get_object_or_404(Shop, pk=request.POST.get('shop_id'))
            months_raw = (request.POST.get('months') or '12').strip()
            try:
                months = max(1, int(months_raw))
            except ValueError:
                months = 12
            amount_raw = (request.POST.get('amount_usd') or str(platform.default_annual_price_usd)).strip()
            try:
                amount = Decimal(amount_raw)
                if amount < 0:
                    raise InvalidOperation
            except InvalidOperation:
                amount = platform.default_annual_price_usd
            method = request.POST.get('payment_method') or SubscriptionPayment.Method.CASH
            notes = (request.POST.get('notes') or '').strip()
            now = timezone.now()

            with transaction.atomic():
                shop.is_active = True
                shop.save(update_fields=['is_active', 'updated_at'])
                sub = ShopSubscription.objects.filter(shop=shop).first()
                start_dt = (sub.ends_at if (sub and sub.ends_at and sub.ends_at > now) else now)
                end_dt = add_calendar_months(start_dt, months)
                if sub is None:
                    sub = ShopSubscription.objects.create(
                        shop=shop,
                        status=ShopSubscription.Status.ACTIVE,
                        activated_at=now,
                        starts_at=start_dt,
                        ends_at=end_dt,
                        annual_price_usd=amount if months == 12 else platform.default_annual_price_usd,
                        notes=notes,
                    )
                else:
                    sub.status = ShopSubscription.Status.ACTIVE
                    sub.starts_at = start_dt
                    sub.ends_at = end_dt
                    if months == 12:
                        sub.annual_price_usd = amount
                    sub.notes = notes or sub.notes
                    sub.save()
                SubscriptionPayment.objects.create(
                    shop=shop,
                    subscription=sub,
                    amount_usd=amount,
                    payment_date=timezone.localdate(),
                    period_start=start_dt.date(),
                    period_end=end_dt.date(),
                    payment_method=method,
                    notes=notes,
                    recorded_by=request.user,
                )
                log_audit(shop, request.user, f'subscription_renewed_{months}m_${amount}')
            messages.success(request, f'تم تسجيل تجديد اشتراك "{shop.name}" لمدة {months} شهر بقيمة ${amount}.')
            return redirect('tenants:manage')

    # Query, search, filter, sort
    q = (request.GET.get('q') or '').strip().lower()
    status_filter = (request.GET.get('status') or '').strip()
    sort_by = (request.GET.get('sort') or 'newest').strip()

    all_shops = list(
        Shop.objects.select_related('settings', 'subscription')
        .prefetch_related('memberships__user')
        .all()
    )

    stats = {'total': len(all_shops), 'active': 0, 'trial': 0, 'expired': 0, 'suspended': 0, 'unreviewed': 0}
    rows = []
    for s in all_shops:
        sub = getattr(s, 'subscription', None)
        owner = next((m.user for m in s.memberships.all() if m.role == ShopMembership.Role.OWNER), None)
        phone = s.settings.phone if hasattr(s, 'settings') else ''
        if not s.is_active:
            eff = 'suspended'
        elif sub is None:
            eff = 'unreviewed'
        else:
            eff = sub.effective_status
        stats[eff] = stats.get(eff, 0) + 1

        if q:
            hay = f'{s.name} {s.slug} {owner.username if owner else ""} {phone}'.lower()
            if q not in hay:
                continue
        if status_filter and eff != status_filter:
            continue
        rows.append({'shop': s, 'sub': sub, 'owner': owner, 'phone': phone, 'status': eff})

    if sort_by == 'ending_soon':
        rows.sort(key=lambda r: (r['sub'].ends_at if r['sub'] and r['sub'].ends_at else timezone.now() + timedelta(days=99999)))
    else:
        rows.sort(key=lambda r: r['shop'].created_at, reverse=True)

    payments = SubscriptionPayment.objects.select_related('shop', 'recorded_by').all()[:20]
    total_revenue = SubscriptionPayment.objects.aggregate(total=Sum('amount_usd'))['total'] or Decimal('0.00')
    audits = ShopAccessAudit.objects.select_related('shop', 'user').all()[:25]

    return render(
        request,
        'tenants/manage_shops.html',
        {
            'platform': platform,
            'rows': rows,
            'stats': stats,
            'total_revenue': total_revenue,
            'payments': payments,
            'audits': audits,
            'q': request.GET.get('q', ''),
            'status_filter': status_filter,
            'sort_by': sort_by,
            'shop_form': shop_form,
            'member_form': member_form,
            'payment_methods': SubscriptionPayment.Method.choices,
        },
    )
