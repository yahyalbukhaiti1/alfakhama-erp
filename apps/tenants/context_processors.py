from .models import ShopSubscription


def active_shop_context(request):
    """Expose active shops and subscription expiry banner (<=30 days remaining)."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {
            'available_shop_memberships': (),
            'subscription_warning': None,
        }

    memberships = user.shop_memberships.filter(
        is_active=True,
        shop__is_active=True,
    ).select_related('shop')

    warning = None
    sub = getattr(request, 'shop_subscription', None)
    if sub is None and getattr(request, 'shop', None) is not None and not user.is_superuser:
        try:
            sub = ShopSubscription.objects.filter(shop=request.shop).first()
        except Exception:
            sub = None
    if sub is not None and sub.is_access_allowed and sub.days_remaining <= 30:
        warning = {
            'days_remaining': sub.days_remaining,
            'ends_at': sub.ends_at,
            'status_display': sub.effective_status_display,
            'annual_price_usd': sub.annual_price_usd,
        }

    return {
        'available_shop_memberships': memberships,
        'subscription_warning': warning,
    }
