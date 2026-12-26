def active_shop_context(request):
    """Expose only active shops that the authenticated user belongs to."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {'available_shop_memberships': ()}

    memberships = user.shop_memberships.filter(
        is_active=True,
        shop__is_active=True,
    ).select_related('shop')
    return {'available_shop_memberships': memberships}
