from functools import wraps

from django.core.exceptions import PermissionDenied
from django.contrib.auth.views import redirect_to_login
from .models import ShopAccessAudit, ShopMembership

SESSION_KEY = 'active_shop_membership_id'


def tenant_required(view_func):
    """Require a verified membership and attach its shop to the request."""
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), login_url='accounts:login')
        membership = get_active_membership(request)
        request.shop_membership = membership
        request.shop = membership.shop
        return view_func(request, *args, **kwargs)

    return wrapped


def get_active_membership(request, *, required=True):
    """Resolve active tenant only through the authenticated user's membership."""
    user = getattr(request, 'user', None)
    membership_id = request.session.get(SESSION_KEY) if hasattr(request, 'session') else None
    membership = None
    if user is not None and user.is_authenticated and membership_id:
        membership = (
            ShopMembership.objects
            .select_related('shop')
            .filter(pk=membership_id, user=user, is_active=True, shop__is_active=True)
            .first()
        )
        # Never silently fall back when an explicit session membership ID is invalid or unauthorized.
        if membership is None:
            if required:
                raise PermissionDenied('لا توجد عضوية نشطة لمحل محدد.')
            return None
    if membership is None and user is not None and user.is_authenticated:
        memberships = list(
            ShopMembership.objects
            .select_related('shop')
            .filter(user=user, is_active=True, shop__is_active=True)
            .order_by('pk')[:2]
        )
        if memberships:
            membership = memberships[0]
            if hasattr(request, 'session'):
                request.session[SESSION_KEY] = membership.pk
    if membership is None and required:
        raise PermissionDenied('لا توجد عضوية نشطة لمحل محدد.')
    return membership


def select_active_shop(request, membership_id):
    """Select by membership ID, verifying it belongs to the signed-in user."""
    if not request.user.is_authenticated:
        raise PermissionDenied
    membership = ShopMembership.objects.select_related('shop').filter(
        pk=membership_id, user=request.user, is_active=True, shop__is_active=True
    ).first()
    if membership is None:
        raise PermissionDenied('العضوية غير صالحة لهذا المستخدم.')
    ShopAccessAudit.objects.create(
        shop=membership.shop,
        user=request.user,
        action='shop.select',
    )
    request.session[SESSION_KEY] = membership.pk
    return membership


def shop_queryset(queryset, request, *, required=True):
    """Scope a tenant-owned queryset to the authenticated active membership."""
    membership = get_active_membership(request, required=required)
    if membership is None:
        return queryset.none()
    if 'shop' not in {field.name for field in queryset.model._meta.get_fields()}:
        raise TypeError(f'{queryset.model.__name__} is not tenant-owned')
    return queryset.filter(shop_id=membership.shop_id)


def require_same_shop(*objects):
    """Reject relations that cross tenant boundaries before saving a workflow."""
    shop_ids = set()
    for obj in objects:
        if obj is None:
            continue
        shop_id = getattr(obj, 'shop_id', None)
        if shop_id is None:
            raise TypeError(f'{obj.__class__.__name__} has no persisted shop ownership')
        shop_ids.add(shop_id)
    if len(shop_ids) > 1:
        raise PermissionDenied('لا يمكن ربط سجلات من محلات مختلفة.')
    return next(iter(shop_ids), None)


ROLE_PERMISSIONS = {
    'owner': frozenset({'*'}),
    'manager': frozenset({'shop.manage', 'staff.manage', 'sales.*', 'purchases.*', 'inventory.*', 'customers.*', 'suppliers.*', 'repairs.*', 'expenses.*', 'reports.*'}),
    'accountant': frozenset({'sales.read', 'invoices.read', 'purchases.read', 'suppliers.read', 'expenses.*', 'reports.*'}),
    'sales': frozenset({'sales.read', 'sales.create', 'invoices.read', 'customers.read', 'customers.create'}),
    'inventory': frozenset({'inventory.*', 'products.read', 'accessories.read', 'purchases.read'}),
}


def membership_allows(membership, permission):
    """Starter role policy; callers must still scope their queryset to membership.shop."""
    if membership is None or not membership.is_active or not membership.shop.is_active:
        return False
    grants = ROLE_PERMISSIONS.get(membership.role, ())
    return '*' in grants or permission in grants or any(
        grant.endswith('.*') and permission.startswith(grant[:-1]) for grant in grants
    )
