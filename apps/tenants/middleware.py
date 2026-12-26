from .context import get_active_membership


class ActiveShopMiddleware:
    """Expose the verified active membership; does not trust a request shop_id."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.shop_membership = get_active_membership(request, required=False)
        request.shop = request.shop_membership.shop if request.shop_membership else None
        return self.get_response(request)
