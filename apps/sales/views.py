from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render

from apps.products.models import Product
from apps.invoices.models import Invoice, InvoiceItem
from apps.accounting.services import post_sale
from apps.accounting.models import Account
from apps.tenants.context import tenant_required

from .forms import SaleForm
from .models import Sale


@tenant_required
def sale_list(request):

    sales = Sale.objects.filter(shop=request.shop).select_related(
        'product',
        'product__brand',
        'invoice'
    ).order_by('-created_at')

    context = {
        'sales': sales,

        'total_sales': sales.aggregate(
            total=Sum('total_sale')
        )['total'] or Decimal('0'),

        'total_profit': sales.aggregate(
            total=Sum('profit')
        )['total'] or Decimal('0'),
    }

    return render(
        request,
        'sales/sale_list.html',
        context
    )


@tenant_required
def sale_create(request, product_id=None):

    if request.method == 'GET':

        initial = {}

        if product_id:

            product = get_object_or_404(
                Product.objects.filter(shop=request.shop),
                id=product_id
            )

            if product.quantity <= 0:

                messages.error(
                    request,
                    'هذا الجوال غير متوفر في المخزون.'
                )

                return redirect('products:list')

            initial = {
                'product': product,
                'unit_sale_price': product.sell_price,
                'quantity': 1,
                'payment_method': 'cash',
            }

        form = SaleForm(
            initial=initial,
            shop=request.shop,
        )

        return render(
            request,
            'sales/sale_form.html',
            {
                'form': form,
                'title': 'بيع جوال',
            }
        )

    form = SaleForm(request.POST, shop=request.shop)

    if form.is_valid():

        selected_product = form.cleaned_data['product']
        quantity = form.cleaned_data['quantity']
        sale_price = form.cleaned_data['unit_sale_price']

        customer = form.cleaned_data.get('customer')
        customer_name = customer.name if customer else form.cleaned_data['customer_name']
        payment_method = form.cleaned_data['payment_method']
        paid_amount = (
            form.cleaned_data['paid_amount']
            or Decimal('0')
        )

        with transaction.atomic():

            product = (
                Product.objects
                .select_for_update()
                .get(id=selected_product.id, shop=request.shop)
            )

            if quantity > product.quantity:

                form.add_error(
                    'quantity',
                    f'الكمية المتوفرة فقط: '
                    f'{product.quantity}'
                )

            else:

                buy_price = product.buy_price

                total_sale = (
                    sale_price * quantity
                )

                total_cost = (
                    buy_price * quantity
                )

                profit = (
                    total_sale - total_cost
                )

                if payment_method == 'cash':

                    paid_amount = total_sale

                remaining_amount = (
                    total_sale - paid_amount
                )

                if remaining_amount < 0:

                    remaining_amount = Decimal('0')

                # إنشاء الفاتورة
                invoice = Invoice.objects.create(
                    shop=request.shop,
                    customer=customer,
                    customer_name=customer_name,
                    payment_method=payment_method,
                    total_amount=total_sale,
                    paid_amount=paid_amount,
                    remaining_amount=remaining_amount,
                )

                # تسجيل عملية البيع
                sale = Sale.objects.create(
                    shop=request.shop,
                    invoice=invoice,
                    product=product,
                    quantity=quantity,
                    unit_sale_price=sale_price,
                    unit_buy_price=buy_price,
                    total_sale=total_sale,
                    total_cost=total_cost,
                    profit=profit,
                )

                post_sale(
                    shop=request.shop,
                    source_key=f'sale:{sale.pk}',
                    activity=Account.Activity.PHONES,
                    total=total_sale,
                    cost=total_cost,
                    paid=paid_amount,
                    customer=customer,
                    created_by=request.user,
                    occurred_at=sale.created_at,
                )

                # إضافة الجوال إلى تفاصيل الفاتورة
                InvoiceItem.objects.create(
                    shop=request.shop,
                    invoice=invoice,
                    product=product,
                    quantity=quantity,
                    unit_price=sale_price,
                    total_price=total_sale,
                )

                # خصم الكمية من المخزون
                product.quantity -= quantity

                product.save(
                    update_fields=[
                        'quantity',
                        'updated_at'
                    ]
                )

                messages.success(
                    request,
                    f'تم إنشاء الفاتورة رقم '
                    f'{invoice.invoice_number} '
                    f'وتسجيل بيع {product.name} بنجاح.'
                )

                return redirect(
                    'invoices:detail',
                    pk=invoice.pk
                )

    return render(
        request,
        'sales/sale_form.html',
        {
            'form': form,
            'title': 'بيع جوال',
        }
    )
