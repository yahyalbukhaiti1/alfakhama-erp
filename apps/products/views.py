from django.contrib import messages
from django.db import transaction
from django.db.models import Q, F, Sum, DecimalField, ExpressionWrapper
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounting.models import StockAdjustment
from apps.accounting.services import post_stock_adjustment
from .forms import ProductForm
from .models import Product
from apps.sales.models import Sale
from apps.tenants.context import tenant_required


@tenant_required
def product_list(request):

    # =========================
    # جميع الجوالات
    # =========================

    products = Product.objects.select_related(
        'brand'
    ).filter(shop=request.shop).order_by('-created_at')


    # =========================
    # البحث والفلترة
    # =========================

    search = request.GET.get('search', '').strip()
    condition = request.GET.get('condition', '').strip()

    if search:
        products = products.filter(
            Q(name__icontains=search)
            | Q(brand__name__icontains=search)
            | Q(color__icontains=search)
            | Q(storage__icontains=search)
        )

    if condition in ['new', 'used']:
        products = products.filter(
            condition=condition
        )


    # ==================================================
    # إحصائيات الجوالات
    # ==================================================

    # إجمالي كمية الجوالات الموجودة في المخزون
    # وليس عدد أنواع الجوالات

    total_phones = Product.objects.filter(shop=request.shop).aggregate(
        total=Sum('quantity')
    )['total'] or 0


    # ==================================================
    # قيمة المخزون بسعر الشراء
    # الكمية × سعر الشراء
    # ==================================================

    stock_value = Product.objects.filter(shop=request.shop).aggregate(
        total=Sum(
            ExpressionWrapper(
                F('quantity') * F('buy_price'),
                output_field=DecimalField(
                    max_digits=15,
                    decimal_places=2
                )
            )
        )
    )['total'] or 0


    # ==================================================
    # إجمالي مبيعات الجوالات
    # ==================================================

    phone_sales = Sale.objects.filter(shop=request.shop).aggregate(
        total=Sum('total_sale')
    )['total'] or 0


    # ==================================================
    # إجمالي أرباح الجوالات
    # ==================================================

    phone_profit = Sale.objects.filter(shop=request.shop).aggregate(
        total=Sum('profit')
    )['total'] or 0


    # ==================================================
    # البيانات التي نرسلها للصفحة
    # ==================================================

    context = {
        'products': products,

        'search': search,
        'condition': condition,

        # العدد الحقيقي للجوالات الموجودة
        'total_phones': total_phones,

        # قيمة المخزون
        'stock_value': stock_value,

        # إجمالي المبيعات
        'phone_sales': phone_sales,

        # إجمالي الأرباح
        'phone_profit': phone_profit,

        # عدد السجلات/الأنواع بعد البحث والفلترة
        'total_products': products.count(),
    }


    return render(
        request,
        'products/product_list.html',
        context
    )


# ==========================================================
# إضافة جوال
# ==========================================================

@tenant_required
def product_create(request):

    if request.method == 'POST':

        form = ProductForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                product = form.save(commit=False)
                product.shop = request.shop
                product.save()
                post_stock_adjustment(
                    shop=request.shop,
                    item_type=StockAdjustment.ItemType.PHONES,
                    item_id=product.pk,
                    item_name=product.name,
                    quantity_before=0,
                    quantity_after=product.quantity,
                    unit_cost=product.buy_price,
                    created_by=request.user,
                    reason='إضافة كمية يدوية بعد بدء الدفتر',
                )

            messages.success(
                request,
                'تمت إضافة الجوال بنجاح.'
            )

            return redirect(
                'products:list'
            )

    else:

        form = ProductForm()


    return render(
        request,
        'products/product_form.html',
        {
            'form': form,
            'title': 'إضافة جوال جديد',
            'button_text': 'إضافة الجوال',
        }
    )


# ==========================================================
# تعديل جوال
# ==========================================================

@tenant_required
def product_update(request, pk):

    if request.method == 'POST':
        with transaction.atomic():
            product = get_object_or_404(
                Product.objects.select_for_update().filter(shop=request.shop),
                pk=pk
            )
            quantity_before = product.quantity
            cost_before = product.buy_price
            form = ProductForm(request.POST, instance=product)

            if form.is_valid():
                product = form.save()
                post_stock_adjustment(
                    shop=request.shop,
                    item_type=StockAdjustment.ItemType.PHONES,
                    item_id=product.pk,
                    item_name=product.name,
                    quantity_before=quantity_before,
                    quantity_after=product.quantity,
                    unit_cost=cost_before if product.quantity < quantity_before else product.buy_price,
                    created_by=request.user,
                    reason='تعديل يدوي لكمية مخزون الجوالات',
                )

                messages.success(
                    request,
                    'تم تعديل بيانات الجوال بنجاح.'
                )

                return redirect('products:list')

    else:
        product = get_object_or_404(
            Product.objects.filter(shop=request.shop),
            pk=pk
        )
        form = ProductForm(
            instance=product
        )


    return render(
        request,
        'products/product_form.html',
        {
            'form': form,
            'title': 'تعديل بيانات الجوال',
            'button_text': 'حفظ التعديلات',
            'product': product,
        }
    )


# ==========================================================
# حذف جوال
# ==========================================================

@tenant_required
def product_delete(request, pk):

    product = get_object_or_404(
        Product.objects.filter(shop=request.shop),
        pk=pk
    )


    if request.method == 'POST':

        if product.quantity > 0:
            messages.error(
                request,
                'لا يمكن حذف جوال لديه كمية بالمخزون. صفّر الكمية بتسوية مخزون أولًا.',
            )
            return redirect('products:list')

        product.delete()

        messages.success(
            request,
            'تم حذف الجوال بنجاح.'
        )

        return redirect(
            'products:list'
        )


    return render(
        request,
        'products/product_confirm_delete.html',
        {
            'product': product,
        }
    )
