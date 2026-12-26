from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Q, Sum, F, DecimalField, ExpressionWrapper
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounting.models import Account, StockAdjustment
from apps.accounting.services import post_sale, post_stock_adjustment
from apps.tenants.context import tenant_required

from .forms import AccessoryForm, AccessorySaleForm
from .models import Accessory, AccessorySale


@tenant_required
def accessory_list(request):

    accessories = Accessory.objects.filter(shop=request.shop)

    search = request.GET.get('search', '').strip()

    if search:
        accessories = accessories.filter(
            Q(name__icontains=search) |
            Q(notes__icontains=search)
        )

    # =========================
    # إحصائيات المخزون
    # =========================

    total_quantity = accessories.aggregate(
        total=Sum('quantity')
    )['total'] or 0

    stock_buy_value = accessories.aggregate(
        total=Sum(
            ExpressionWrapper(
                F('buy_price') * F('quantity'),
                output_field=DecimalField(
                    max_digits=14,
                    decimal_places=2
                )
            )
        )
    )['total'] or Decimal('0')

    # =========================
    # إجمالي مبيعات الإكسسوارات
    # =========================

    total_sales = AccessorySale.objects.filter(shop=request.shop).aggregate(
        total=Sum('total_sale')
    )['total'] or Decimal('0')

    # =========================
    # إجمالي أرباح الإكسسوارات
    # =========================

    total_profit = AccessorySale.objects.filter(shop=request.shop).aggregate(
        total=Sum('profit')
    )['total'] or Decimal('0')

    context = {

        'accessories': accessories,

        'search': search,

        # إجمالي كمية الإكسسوارات الموجودة
        'total_quantity': total_quantity,

        # قيمة المخزون بسعر الشراء
        'stock_buy_value': stock_buy_value,

        # إجمالي مبيعات الإكسسوارات
        'total_sales': total_sales,

        # إجمالي أرباح الإكسسوارات
        'total_profit': total_profit,
    }

    return render(
        request,
        'accessories/accessory_list.html',
        context
    )


@tenant_required
def accessory_create(request):

    if request.method == 'POST':

        form = AccessoryForm(request.POST)

        if form.is_valid():

            with transaction.atomic():
                accessory = form.save(commit=False)
                accessory.shop = request.shop
                accessory.save()
                post_stock_adjustment(
                    shop=request.shop,
                    item_type=StockAdjustment.ItemType.ACCESSORIES,
                    item_id=accessory.pk,
                    item_name=accessory.name,
                    quantity_before=0,
                    quantity_after=accessory.quantity,
                    unit_cost=accessory.buy_price,
                    created_by=request.user,
                    reason='إضافة كمية يدوية بعد بدء الدفتر',
                )

            messages.success(
                request,
                'تمت إضافة الإكسسوار بنجاح.'
            )

            return redirect('accessories:list')

    else:
        form = AccessoryForm()

    return render(
        request,
        'accessories/accessory_form.html',
        {
            'form': form,
            'title': 'إضافة إكسسوار جديد',
            'button_text': 'إضافة الإكسسوار',
        }
    )


@tenant_required
def accessory_update(request, pk):

    if request.method == 'POST':
        with transaction.atomic():
            accessory = get_object_or_404(
                Accessory.objects.select_for_update().filter(shop=request.shop),
                pk=pk
            )
            quantity_before = accessory.quantity
            cost_before = accessory.buy_price
            form = AccessoryForm(request.POST, instance=accessory)

            if form.is_valid():
                accessory = form.save()
                post_stock_adjustment(
                    shop=request.shop,
                    item_type=StockAdjustment.ItemType.ACCESSORIES,
                    item_id=accessory.pk,
                    item_name=accessory.name,
                    quantity_before=quantity_before,
                    quantity_after=accessory.quantity,
                    unit_cost=cost_before if accessory.quantity < quantity_before else accessory.buy_price,
                    created_by=request.user,
                    reason='تعديل يدوي لكمية مخزون الإكسسوارات',
                )

                messages.success(
                    request,
                    'تم تعديل بيانات الإكسسوار بنجاح.'
                )

                return redirect('accessories:list')

    else:
        accessory = get_object_or_404(
            Accessory.objects.filter(shop=request.shop),
            pk=pk
        )
        form = AccessoryForm(
            instance=accessory
        )

    return render(
        request,
        'accessories/accessory_form.html',
        {
            'form': form,
            'title': 'تعديل الإكسسوار',
            'button_text': 'حفظ التعديلات',
            'accessory': accessory,
        }
    )


@tenant_required
def accessory_delete(request, pk):

    accessory = get_object_or_404(
        Accessory.objects.filter(shop=request.shop),
        pk=pk
    )

    if request.method == 'POST':

        if accessory.quantity > 0:
            messages.error(
                request,
                'لا يمكن حذف إكسسوار لديه كمية بالمخزون. صفّر الكمية بتسوية مخزون أولًا.',
            )
            return redirect('accessories:list')

        accessory.delete()

        messages.success(
            request,
            'تم حذف الإكسسوار بنجاح.'
        )

        return redirect('accessories:list')

    return render(
        request,
        'accessories/accessory_confirm_delete.html',
        {
            'accessory': accessory,
        }
    )


@tenant_required
def accessory_sale_list(request):

    sales = AccessorySale.objects.filter(shop=request.shop).select_related(
        'accessory',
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

        'total_quantity': sales.aggregate(
            total=Sum('quantity')
        )['total'] or 0,
    }

    return render(
        request,
        'accessories/sale_list.html',
        context
    )


@tenant_required
def accessory_sale_create(
    request,
    accessory_id=None
):

    if request.method == 'POST':

        form = AccessorySaleForm(request.POST, shop=request.shop)

        if form.is_valid():

            selected_accessory = form.cleaned_data[
                'accessory'
            ]

            quantity = form.cleaned_data[
                'quantity'
            ]

            sale_price = form.cleaned_data[
                'unit_sale_price'
            ]

            payment_method = form.cleaned_data[
                'payment_method'
            ]

            paid_amount = (
                form.cleaned_data.get(
                    'paid_amount'
                ) or Decimal('0')
            )
            customer = form.cleaned_data.get('customer')

            with transaction.atomic():

                accessory = (
                    Accessory.objects
                    .select_for_update()
                    .get(
                        id=selected_accessory.id,
                        shop=request.shop,
                    )
                )

                if quantity > accessory.quantity:

                    form.add_error(
                        'quantity',
                        f'الكمية المتوفرة فقط: '
                        f'{accessory.quantity}'
                    )

                else:

                    buy_price = accessory.buy_price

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

                    remaining_amount = max(total_sale - paid_amount, Decimal('0'))

                    # =========================
                    # تسجيل بيع الإكسسوار
                    # =========================

                    sale = AccessorySale.objects.create(
                        shop=request.shop,
                        accessory=accessory,
                        customer=customer,
                        invoice=None,
                        quantity=quantity,
                        unit_sale_price=sale_price,
                        unit_buy_price=buy_price,
                        payment_method=payment_method,
                        paid_amount=paid_amount,
                        remaining_amount=remaining_amount,
                        total_sale=total_sale,
                        total_cost=total_cost,
                        profit=profit,
                    )

                    post_sale(
                        shop=request.shop,
                        source_key=f'accessory-sale:{sale.pk}',
                        activity=Account.Activity.ACCESSORIES,
                        total=total_sale,
                        cost=total_cost,
                        paid=paid_amount,
                        customer=customer,
                        created_by=request.user,
                        occurred_at=sale.created_at,
                    )

                    # =========================
                    # خصم الكمية من المخزون
                    # =========================

                    accessory.quantity -= quantity

                    accessory.save(
                        update_fields=[
                            'quantity',
                            'updated_at',
                        ]
                    )

                    messages.success(
                        request,
                        f'تم تسجيل بيع {quantity} من '
                        f'{accessory.name} بنجاح.'
                    )
                    return redirect('accessories:sales')

    else:

        initial = {}

        if accessory_id:

            accessory = get_object_or_404(
                Accessory.objects.filter(shop=request.shop),
                id=accessory_id,
            )

            if accessory.quantity <= 0:

                messages.error(
                    request,
                    'هذا الإكسسوار غير متوفر في المخزون.'
                )

                return redirect(
                    'accessories:list'
                )

            initial = {
                'accessory': accessory,
                'unit_sale_price': accessory.sell_price,
                'quantity': 1,
                'payment_method': 'cash',
            }

        form = AccessorySaleForm(
            initial=initial,
            shop=request.shop,
        )

    return render(
        request,
        'accessories/sale_form.html',
        {
            'form': form,
            'title': 'بيع إكسسوار',
        }
    )
