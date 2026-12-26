import uuid

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accessories.models import Accessory
from apps.products.models import Product
from apps.tenants.context import tenant_required

from .models import StockAdjustment
from .services import post_stock_adjustment


@tenant_required
def stock_adjustment_list(request):
    shop = request.shop
    adjustments = (
        StockAdjustment.objects.filter(shop=shop)
        .select_related('entry', 'created_by')
        .order_by('-created_at', '-pk')[:100]
    )
    products = Product.objects.filter(shop=shop).order_by('name')
    accessories = Accessory.objects.filter(shop=shop).order_by('name')

    return render(
        request,
        'accounting/stock_adjustments.html',
        {
            'adjustments': adjustments,
            'products': products,
            'accessories': accessories,
            'request_id': str(uuid.uuid4()),
        },
    )


@tenant_required
@require_POST
def stock_adjustment_create(request):
    shop = request.shop
    item_type = request.POST.get('item_type', '').strip()
    item_id_raw = request.POST.get('item_id', '').strip()
    quantity_after_raw = request.POST.get('quantity_after', '').strip()
    reason = request.POST.get('reason', '').strip()[:255]
    request_id_raw = request.POST.get('request_id', '').strip()

    if item_type not in (StockAdjustment.ItemType.PHONES, StockAdjustment.ItemType.ACCESSORIES):
        messages.error(request, 'نوع الصنف غير صالح.')
        return redirect('accounting:stock_adjustments')

    try:
        item_id = int(item_id_raw)
        quantity_after = int(quantity_after_raw)
        req_uuid = uuid.UUID(request_id_raw) if request_id_raw else uuid.uuid4()
    except (TypeError, ValueError):
        messages.error(request, 'بيانات التسوية غير صالحة.')
        return redirect('accounting:stock_adjustments')

    if quantity_after < 0:
        messages.error(request, 'الكمية الجديدة لا يمكن أن تكون سالبة.')
        return redirect('accounting:stock_adjustments')

    if not reason:
        messages.error(request, 'يرجى كتابة سبب التسوية (تالف / جرد / فرق مخزون).')
        return redirect('accounting:stock_adjustments')

    try:
        with transaction.atomic():
            if item_type == StockAdjustment.ItemType.PHONES:
                item = get_object_or_404(Product.objects.select_for_update(), pk=item_id, shop=shop)
                unit_cost = item.buy_price
            else:
                item = get_object_or_404(Accessory.objects.select_for_update(), pk=item_id, shop=shop)
                unit_cost = item.buy_price

            qty_before = item.quantity
            if quantity_after == qty_before:
                messages.info(request, 'الكمية الجديدة مطابقة للكمية الحالية؛ لم يتم تسجيل أي حركة.')
                return redirect('accounting:stock_adjustments')

            adjustment, created = post_stock_adjustment(
                shop=shop,
                item_type=item_type,
                item_id=item.pk,
                item_name=item.name,
                quantity_before=qty_before,
                quantity_after=quantity_after,
                unit_cost=unit_cost,
                created_by=request.user,
                reason=reason,
                request_id=req_uuid,
            )
            if adjustment is None:
                messages.error(
                    request,
                    'يجب تهيئة الأرصدة الافتتاحية للمحل من صفحة المالية (/finance/opening/) قبل تسجيل تسويات المخزون.',
                )
            elif created:
                item.quantity = quantity_after
                item.save(update_fields=('quantity',))
                messages.success(
                    request,
                    f'تم تسجيل تسوية المخزون للصنف "{item.name}" ({qty_before} ← {quantity_after}) وترحيل القيد المحاسبي.',
                )
            else:
                messages.info(request, 'تم تسجيل هذه التسوية مسبقًا ولم يتم تكرارها.')
    except ValidationError as exc:
        messages.error(request, str(exc))

    return redirect('accounting:stock_adjustments')
