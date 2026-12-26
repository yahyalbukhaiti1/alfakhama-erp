from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from apps.invoices.models import Invoice, InvoiceItem
from apps.sales.models import Sale
from apps.accessories.models import Accessory, AccessorySale
from apps.products.models import Product
from apps.accounting.services import post_return
from apps.tenants.context import tenant_required

from .forms import ReturnForm
from .models import Return


# =========================================================
# قائمة المرتجعات
# =========================================================

@tenant_required
def return_list(request):

    returns = Return.objects.filter(shop=request.shop).select_related(
        'invoice',
        'accessory_sale',
        'invoice_item',
        'product',
        'accessory',
    ).order_by('-created_at')

    context = {

        'returns': returns,

        'total_returns': returns.aggregate(
            total=Sum('total_amount')
        )['total'] or Decimal('0'),

        'total_quantity': returns.aggregate(
            total=Sum('quantity')
        )['total'] or 0,

        'total_count': returns.count(),

    }

    return render(
        request,
        'returns/return_list.html',
        context
    )


# =========================================================
# جلب منتجات الفاتورة المحددة
# =========================================================

@tenant_required
def invoice_items(request, invoice_id):

    invoice = get_object_or_404(
        Invoice.objects.filter(shop=request.shop),
        pk=invoice_id
    )

    items = (
        InvoiceItem.objects
        .filter(invoice=invoice, shop=request.shop)
        .select_related(
            'product',
            'accessory',
        )
        .order_by('id')
    )

    data = []

    for item in items:

        # تحديد اسم المنتج
        if item.product:

            name = item.product.name

        elif item.accessory:

            name = item.accessory.name

        else:

            name = 'منتج غير محدد'

        # حساب الكمية التي تم إرجاعها سابقًا
        already_returned = (
            Return.objects
            .filter(
                invoice_item=item,
                shop=request.shop,
            )
            .aggregate(
                total=Sum('quantity')
            )['total'] or 0
        )

        # الكمية المتبقية القابلة للإرجاع
        remaining = (
            item.quantity - already_returned
        )

        # لا نظهر المنتج إذا تم إرجاع كامل كميته
        if remaining > 0:

            data.append({
                'id': item.id,
                'name': name,
                'quantity': remaining,
                'unit_price': str(
                    item.unit_price
                ),
            })

    return JsonResponse({
        'items': data
    })


@tenant_required
def accessory_sale_info(request, sale_id):
    sale = get_object_or_404(
        AccessorySale.objects.select_related('accessory').filter(shop=request.shop),
        pk=sale_id,
    )
    returned = Return.objects.filter(accessory_sale=sale, shop=request.shop).aggregate(total=Sum('quantity'))['total'] or 0
    return JsonResponse({
        'quantity': max(sale.quantity - returned, 0),
        'unit_price': str(sale.unit_sale_price),
    })


def _create_accessory_sale_return(request, form, sale):
    quantity = form.cleaned_data['quantity']
    unit_price = form.cleaned_data['unit_price']
    with transaction.atomic():
        sale = AccessorySale.objects.select_for_update().select_related('accessory').get(pk=sale.pk, shop=request.shop)
        returned_quantity = Return.objects.filter(accessory_sale=sale, shop=request.shop).aggregate(total=Sum('quantity'))['total'] or 0
        remaining = sale.quantity - returned_quantity
        if quantity > remaining:
            form.add_error('quantity', f'المتبقي القابل للإرجاع فقط: {remaining}')
            return render(request, 'returns/return_form.html', {'form': form, 'title': 'إضافة مرتجع'})

        total = unit_price * quantity
        previous_credit = Return.objects.filter(accessory_sale=sale, shop=request.shop).aggregate(total=Sum('credit_adjustment'))['total'] or Decimal('0')
        credit_before = max(sale.remaining_amount - previous_credit, Decimal('0'))
        credit_adjustment = min(total, credit_before)
        cash_refund = total - credit_adjustment
        returned = Return.objects.create(
            shop=request.shop,
            accessory_sale=sale,
            accessory=sale.accessory,
            return_type=Return.RETURN_ACCESSORY,
            quantity=quantity,
            unit_price=unit_price,
            unit_cost=sale.unit_buy_price,
            cash_refund=cash_refund,
            credit_adjustment=credit_adjustment,
            reason=form.cleaned_data.get('reason'),
        )
        accessory = sale.accessory.__class__.objects.select_for_update().get(pk=sale.accessory_id, shop=request.shop)
        accessory.quantity += quantity
        accessory.save(update_fields=['quantity', 'updated_at'])
        post_return(shop=request.shop, returned=returned, created_by=request.user)
    messages.success(request, 'تم تسجيل المرتجع وإعادة الكمية للمخزون.')
    return redirect('returns:list')


# =========================================================
# إضافة مرتجع
# =========================================================

@tenant_required
def return_create(request):

    if request.method == 'POST':

        form = ReturnForm(request.POST, shop=request.shop)

        if form.is_valid():

            accessory_sale = form.cleaned_data.get('accessory_sale')
            if accessory_sale:
                return _create_accessory_sale_return(request, form, accessory_sale)

            invoice = form.cleaned_data['invoice']

            invoice_item = form.cleaned_data[
                'invoice_item'
            ]

            quantity = form.cleaned_data[
                'quantity'
            ]

            unit_price = form.cleaned_data[
                'unit_price'
            ]

            reason = form.cleaned_data.get(
                'reason'
            )

            with transaction.atomic():

                # =================================================
                # قفل الفاتورة أثناء عملية الإرجاع
                # =================================================

                invoice = (
                    Invoice.objects
                    .select_for_update()
                    .get(pk=invoice.pk, shop=request.shop)
                )

                # =================================================
                # قفل تفاصيل الفاتورة
                # =================================================

                invoice_item = (
                    InvoiceItem.objects
                    .select_for_update()
                    .get(pk=invoice_item.pk, invoice=invoice, shop=request.shop)
                )

                # =================================================
                # التأكد أن المنتج تابع للفواتير المختارة
                # =================================================

                if invoice_item.invoice_id != invoice.id:

                    form.add_error(
                        'invoice_item',
                        'المنتج لا يتبع الفاتورة المحددة.'
                    )

                else:

                    # =================================================
                    # حساب الكمية التي تم إرجاعها سابقًا
                    # =================================================

                    already_returned = (
                        Return.objects
                        .filter(
                            invoice_item=invoice_item,
                            shop=request.shop,
                        )
                        .aggregate(
                            total=Sum('quantity')
                        )['total'] or 0
                    )

                    # =================================================
                    # حساب الكمية المتبقية للإرجاع
                    # =================================================

                    remaining_returnable = (
                        invoice_item.quantity
                        - already_returned
                    )

                    # =================================================
                    # التأكد من وجود كمية قابلة للإرجاع
                    # =================================================

                    if remaining_returnable <= 0:

                        form.add_error(
                            'quantity',
                            'تم إرجاع كامل كمية هذا المنتج من قبل.'
                        )

                    # =================================================
                    # منع إرجاع كمية أكبر من المتبقي
                    # =================================================

                    elif quantity > remaining_returnable:

                        form.add_error(
                            'quantity',
                            f'المتبقي القابل للإرجاع فقط: '
                            f'{remaining_returnable}'
                        )

                    else:

                        # =================================================
                        # تحديد المنتج
                        # =================================================

                        product = None
                        accessory = None

                        if invoice_item.product_id:
                            product = (
                                Product.objects
                                .select_for_update()
                                .get(pk=invoice_item.product_id, shop=request.shop)
                            )
                        elif invoice_item.accessory_id:
                            accessory = (
                                Accessory.objects
                                .select_for_update()
                                .get(pk=invoice_item.accessory_id, shop=request.shop)
                            )

                        # =================================================
                        # تحديد نوع المرتجع
                        # =================================================

                        if product:

                            return_type = (
                                Return.RETURN_PRODUCT
                            )

                        elif accessory:

                            return_type = (
                                Return.RETURN_ACCESSORY
                            )

                        else:

                            form.add_error(
                                'invoice_item',
                                'تفصيل الفاتورة لا يحتوي على جوال أو إكسسوار.'
                            )

                            return render(
                                request,
                                'returns/return_form.html',
                                {
                                    'form': form,
                                    'title': 'إضافة مرتجع',
                                }
                            )

                        if product:
                            original_sale = Sale.objects.filter(
                                shop=request.shop, invoice=invoice, product=product
                            ).order_by('pk').first()
                            unit_cost = original_sale.unit_buy_price if original_sale else product.buy_price
                        else:
                            original_sale = AccessorySale.objects.filter(
                                shop=request.shop, invoice=invoice, accessory=accessory
                            ).order_by('pk').first()
                            unit_cost = original_sale.unit_buy_price if original_sale else accessory.buy_price

                        returned_amount = unit_price * quantity
                        previous_credit = Return.objects.filter(
                            shop=request.shop, invoice=invoice
                        ).aggregate(total=Sum('credit_adjustment'))['total'] or Decimal('0')
                        unpaid_before = max(invoice.remaining_amount - previous_credit, Decimal('0'))
                        credit_adjustment = min(returned_amount, unpaid_before)
                        cash_refund = returned_amount - credit_adjustment

                        # =================================================
                        # إنشاء سجل المرتجع
                        # =================================================

                        returned = Return.objects.create(

                            shop=request.shop,

                            invoice=invoice,

                            invoice_item=invoice_item,

                            product=product,

                            accessory=accessory,

                            return_type=return_type,

                            quantity=quantity,

                            unit_price=unit_price,

                            unit_cost=unit_cost,
                            cash_refund=cash_refund,
                            credit_adjustment=credit_adjustment,

                            reason=reason,

                        )

                        # =================================================
                        # إعادة الكمية إلى مخزون الجوال
                        # =================================================

                        if product:

                            product = (
                                product.__class__
                                .objects
                                .select_for_update()
                                .get(
                                    pk=product.pk,
                                    shop=request.shop,
                                )
                            )

                            product.quantity += quantity

                            product.save(
                                update_fields=[
                                    'quantity',
                                    'updated_at',
                                ]
                            )

                        # =================================================
                        # إعادة الكمية إلى مخزون الإكسسوارات
                        # =================================================

                        else:

                            accessory = (
                                accessory.__class__
                                .objects
                                .select_for_update()
                                .get(
                                    pk=accessory.pk,
                                    shop=request.shop,
                                )
                            )

                            accessory.quantity += quantity

                            accessory.save(
                                update_fields=[
                                    'quantity',
                                    'updated_at',
                                ]
                            )

                        post_return(
                            shop=request.shop,
                            returned=returned,
                            created_by=request.user,
                        )

                        # =================================================
                        # رسالة نجاح
                        # =================================================

                        messages.success(
                            request,
                            f'تم تسجيل المرتجع بنجاح. '
                            f'إجمالي المرتجع: '
                            f'{returned.total_amount}'
                        )

                        return redirect(
                            'returns:list'
                        )

    else:

        form = ReturnForm(shop=request.shop)

    return render(
        request,
        'returns/return_form.html',
        {
            'form': form,
            'title': 'إضافة مرتجع',
        }
    )
