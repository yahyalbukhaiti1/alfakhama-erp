from django.shortcuts import redirect
from django.urls import reverse

from apps.tenants.models import ShopAccessAudit

ALLOWED_PREFIXES = (
    '/accounts/change-password/',
    '/accounts/logout/',
    '/accounts/login/',
    '/static/',
    '/media/',
)


def user_must_change_password(user):
    """True when the latest password-reset audit event requires a user password change."""
    if not user or not user.is_authenticated or user.is_superuser:
        return False
    latest = (
        ShopAccessAudit.objects.filter(
            user=user,
            action__in=('admin_password_reset_required', 'user_password_changed_self'),
        )
        .order_by('-created_at', '-pk')
        .values_list('action', flat=True)
        .first()
    )
    return latest == 'admin_password_reset_required'


class ForcePasswordChangeMiddleware:
    """Redirect users whose password was reset by Platform Super Admin until they change it."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        path = request.path or '/'
        if (
            user is not None
            and user.is_authenticated
            and not user.is_superuser
            and not path.startswith(ALLOWED_PREFIXES)
            and user_must_change_password(user)
        ):
            return redirect(reverse('accounts:force_password_change'))
        return self.get_response(request)
