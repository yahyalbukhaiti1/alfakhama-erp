from django.shortcuts import render

from .context import get_active_membership
from .models import ShopSubscription
from .subscriptions import get_platform_settings

EXEMPT_PREFIXES = (
    '/accounts/',
    '/static/',
    '/media/',
    '/shops/manage/',
    '/shops/select/',
    '/shops/subscription-status/',
    '/admin/',
)


class ActiveShopMiddleware:
    """Expose verified active membership and enforce platform & subscription status."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.shop_membership = get_active_membership(request, required=False)
        request.shop = request.shop_membership.shop if request.shop_membership else None
        request.shop_subscription = None

        path = request.path or '/'
        is_exempt = path.startswith(EXEMPT_PREFIXES)
        user = getattr(request, 'user', None)
        is_super = bool(user and user.is_authenticated and user.is_superuser)

        if not is_exempt and not is_super:
            try:
                platform = get_platform_settings()
            except Exception:
                platform = None

            if platform and platform.maintenance_mode:
                return render(
                    request,
                    'tenants/platform_paused.html',
                    {'platform': platform},
                    status=503,
                )

            if request.shop is not None:
                try:
                    sub = ShopSubscription.objects.filter(shop=request.shop).first()
                except Exception:
                    sub = None
                request.shop_subscription = sub
                if sub is not None and not sub.is_access_allowed:
                    return render(
                        request,
                        'tenants/subscription_expired.html',
                        {
                            'shop': request.shop,
                            'subscription': sub,
                            'platform': platform,
                            'is_suspended': sub.is_suspended,
                        },
                        status=403,
                    )
        elif request.shop is not None:
            try:
                request.shop_subscription = ShopSubscription.objects.filter(shop=request.shop).first()
            except Exception:
                request.shop_subscription = None

        return self.get_response(request)
