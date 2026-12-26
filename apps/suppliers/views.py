from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render

from .models import Supplier, Purchase, PurchaseItem
from apps.products.models import Product
from apps.accessories.models import Accessory
from apps.accounting.models import JournalEntry, JournalLine, PartyPayment
from apps.accounting.services import post_purchase
from apps.tenants.context import tenant_required


# =========================================================
# الموردين
# =========================================================

@tenant_required
def supplier_list(request):

    suppliers = Supplier.objects.filter(shop=request.shop)

    search = request.GET.get("search", "").strip()

    if search:
        suppliers = suppliers.filter(
            Q(name__icontains=search) | Q(company__icontains=search) | Q(phone__icontains=search)
        )

    for supplier in suppliers:

        purchases = supplier.purchases.filter(shop=request.shop)

        supplier.total_purchases = (
            purchases.aggregate(
                total=Sum("total_amount")
            )["total"] or Decimal("0")
        )

        supplier.total_paid = (
            purchases.aggregate(
                total=Sum("paid_amount")
            )["total"] or Decimal("0")
        )

        supplier.total_remaining = (
            purchases.aggregate(
                total=Sum("remaining_amount")
            )["total"] or Decimal("0")
        )

        supplier.purchase_count = purchases.count()

    return render(
        request,
        "suppliers/supplier_list.html",
        {
            "suppliers": suppliers,
            "search": search,
        }
    )


@tenant_required
def supplier_create(request):

    if request.method == "POST":

        name = request.POST.get("name", "").strip()
        phone = request.POST.get("phone", "").strip()
        address = request.POST.get("address", "").strip()
        company = request.POST.get("company", "").strip()
        notes = request.POST.get("notes", "").strip()

        if not name:

            messages.error(
                request,
                "يرجى إدخال اسم المورد."
            )

            return render(
                request,
                "suppliers/supplier_form.html"
            )

        Supplier.objects.create(
            shop=request.shop,
            name=name,
            phone=phone,
            address=address,
            company=company,
            notes=notes,
        )

        messages.success(
            request,
            "تمت إضافة المورد بنجاح."
        )

        return redirect(
            "suppliers:supplier_list"
        )

    return render(
        request,
        "suppliers/supplier_form.html"
    )


@tenant_required
def supplier_edit(request, pk):

    supplier = get_object_or_404(
        Supplier.objects.filter(shop=request.shop),
        pk=pk
    )

    if request.method == "POST":

        name = request.POST.get("name", "").strip()
        phone = request.POST.get("phone", "").strip()
        address = request.POST.get("address", "").strip()
        company = request.POST.get("company", "").strip()
        notes = request.POST.get("notes", "").strip()

        if not name:

            messages.error(
                request,
                "يرجى إدخال اسم المورد."
            )

            return render(
                request,
                "suppliers/supplier_form.html",
                {
                    "supplier": supplier
                }
            )

        supplier.name = name
        supplier.phone = phone
        supplier.address = address
        supplier.company = company
        supplier.notes = notes

        supplier.save()

        messages.success(
            request,
            "تم تعديل بيانات المورد بنجاح."
        )

        return redirect(
            "suppliers:supplier_list"
        )

    return render(
        request,
        "suppliers/supplier_form.html",
        {
            "supplier": supplier
        }
    )


@tenant_required
def supplier_delete(request, pk):

    supplier = get_object_or_404(
        Supplier.objects.filter(shop=request.shop),
        pk=pk
    )

    if request.method == "POST":

        try:

            supplier.delete()

            messages.success(
                request,
                "تم حذف المورد بنجاح."
            )

        except Exception:

            messages.error(
                request,
                "لا يمكن حذف المورد لأنه مرتبط بعمليات شراء."
            )

    return redirect(
        "suppliers:supplier_list"
    )


@tenant_required
def supplier_detail(request, pk):

    supplier = get_object_or_404(
        Supplier.objects.filter(shop=request.shop),
        pk=pk
    )

    purchases = supplier.purchases.filter(shop=request.shop).order_by(
        "-created_at"
    )

    total_purchases = (
        purchases.aggregate(
            total=Sum("total_amount")
        )["total"] or Decimal("0")
    )

    total_paid = (
        purchases.aggregate(
            total=Sum("paid_amount")
        )["total"] or Decimal("0")
    )

    total_remaining = (
        purchases.aggregate(
            total=Sum("remaining_amount")
        )["total"] or Decimal("0")
    )

    payable_agg = JournalLine.objects.filter(
        shop=request.shop,
        supplier=supplier,
        entry__status=JournalEntry.Status.POSTED,
        account__system_key="payables",
    ).aggregate(debit=Sum("debit"), credit=Sum("credit"))
    ledger_balance = (payable_agg["credit"] or Decimal("0")) - (payable_agg["debit"] or Decimal("0"))

    payments = PartyPayment.objects.filter(
        shop=request.shop,
        supplier=supplier,
        kind=PartyPayment.Kind.SUPPLIER_PAYMENT,
    ).order_by("-created_at")[:25]

    return render(
        request,
        "suppliers/supplier_detail.html",
        {
            "supplier": supplier,
            "purchases": purchases,
            "total_purchases": total_purchases,
            "total_paid": total_paid,
            "total_remaining": total_remaining,
            "ledger_balance": ledger_balance,
            "payments": payments,
        }
    )


# =========================================================
# المشتريات
# =========================================================

@tenant_required
def purchase_list(request):

    purchases = (
        Purchase.objects.filter(shop=request.shop)
        .select_related("supplier")
        .prefetch_related(
            "items",
            "items__product",
            "items__accessory"
        )
        .order_by("-created_at")
    )

    return render(
        request,
        "suppliers/purchase_list.html",
        {
            "purchases": purchases,
        }
    )


@tenant_required
def purchase_detail(request, pk):

    purchase = get_object_or_404(
        Purchase.objects.filter(shop=request.shop)
        .select_related("supplier")
        .prefetch_related(
            "items__product",
            "items__accessory"
        ),
        pk=pk
    )

    return render(
        request,
        "suppliers/purchase_detail.html",
        {
            "purchase": purchase,
            "items": purchase.items.all(),
        }
    )


# =========================================================
# إضافة فاتورة شراء
# =========================================================

@tenant_required
@transaction.atomic
def purchase_create(request):

    suppliers = Supplier.objects.filter(shop=request.shop).order_by("name")

    products = Product.objects.filter(shop=request.shop).order_by("name")

    accessories = Accessory.objects.filter(shop=request.shop).order_by("name")

    if request.method == "POST":

        # =================================================
        # بيانات الفاتورة
        # =================================================

        supplier_id = request.POST.get("supplier")

        invoice_number = request.POST.get(
            "invoice_number",
            ""
        ).strip()

        payment_method = request.POST.get(
            "payment_method",
            Purchase.PAYMENT_CASH
        )

        notes = request.POST.get(
            "notes",
            ""
        ).strip()

        # =================================================
        # التأكد من المورد
        # =================================================

        if not supplier_id:

            messages.error(
                request,
                "يرجى اختيار المورد."
            )

            return redirect(
                "suppliers:purchase_create"
            )

        supplier = get_object_or_404(
            Supplier.objects.filter(shop=request.shop),
            pk=supplier_id
        )

        # =================================================
        # بيانات الأصناف
        # =================================================

        product_ids = request.POST.getlist(
            "product_id"
        )

        accessory_ids = request.POST.getlist(
            "accessory_id"
        )

        quantities = request.POST.getlist(
            "quantity"
        )

        unit_costs = request.POST.getlist(
            "unit_cost"
        )

        items_data = []

        total_amount = Decimal("0")

        rows = max(
            len(product_ids),
            len(accessory_ids),
            len(quantities),
            len(unit_costs)
        )

        # =================================================
        # قراءة الأصناف
        # =================================================

        for i in range(rows):

            product_id = (
                product_ids[i]
                if i < len(product_ids)
                else ""
            )

            accessory_id = (
                accessory_ids[i]
                if i < len(accessory_ids)
                else ""
            )

            quantity_text = (
                quantities[i]
                if i < len(quantities)
                else ""
            )

            cost_text = (
                unit_costs[i]
                if i < len(unit_costs)
                else ""
            )

            # السطر فارغ
            if not quantity_text or not cost_text:
                continue

            # لا يمكن اختيار جوال وإكسسوار معًا
            if product_id and accessory_id:

                messages.error(
                    request,
                    "لا يمكن اختيار جوال وإكسسوار في نفس السطر."
                )

                return redirect(
                    "suppliers:purchase_create"
                )

            # لا يوجد صنف
            if not product_id and not accessory_id:
                continue

            # =================================================
            # تحويل الكمية والسعر
            # =================================================

            try:

                quantity = int(quantity_text)

                unit_cost = Decimal(
                    cost_text
                )

            except (
                ValueError,
                InvalidOperation
            ):

                messages.error(
                    request,
                    "الكمية أو سعر الشراء غير صحيح."
                )

                return redirect(
                    "suppliers:purchase_create"
                )

            # =================================================
            # التحقق من الكمية
            # =================================================

            if quantity <= 0:

                messages.error(
                    request,
                    "الكمية يجب أن تكون أكبر من صفر."
                )

                return redirect(
                    "suppliers:purchase_create"
                )

            # =================================================
            # التحقق من السعر
            # =================================================

            if unit_cost < 0:

                messages.error(
                    request,
                    "سعر الشراء لا يمكن أن يكون سالبًا."
                )

                return redirect(
                    "suppliers:purchase_create"
                )

            # =================================================
            # حساب إجمالي السطر
            # =================================================

            line_total = (
                unit_cost * quantity
            )

            total_amount += line_total

            # =================================================
            # حفظ بيانات السطر مؤقتًا
            # =================================================

            items_data.append(
                {
                    "product_id": product_id,
                    "accessory_id": accessory_id,
                    "quantity": quantity,
                    "unit_cost": unit_cost,
                }
            )

        # =================================================
        # التأكد من وجود أصناف
        # =================================================

        if not items_data:

            messages.error(
                request,
                "يجب إضافة صنف واحد على الأقل."
            )

            return redirect(
                "suppliers:purchase_create"
            )

        # =================================================
        # الدفع
        # =================================================

        paid_text = request.POST.get(
            "paid_amount",
            "0"
        ) or "0"

        try:

            paid_amount = Decimal(
                paid_text
            )

        except InvalidOperation:

            messages.error(
                request,
                "المبلغ المدفوع غير صحيح."
            )

            return redirect(
                "suppliers:purchase_create"
            )

        # =================================================
        # منع المبلغ السالب
        # =================================================

        if paid_amount < 0:

            messages.error(
                request,
                "المبلغ المدفوع لا يمكن أن يكون سالبًا."
            )

            return redirect(
                "suppliers:purchase_create"
            )

        # =================================================
        # الدفع نقدًا
        # =================================================

        if payment_method == Purchase.PAYMENT_CASH:

            paid_amount = total_amount

        # =================================================
        # الدفع آجل
        # =================================================

        elif paid_amount > total_amount:

            messages.error(
                request,
                "المبلغ المدفوع أكبر من إجمالي الفاتورة."
            )

            return redirect(
                "suppliers:purchase_create"
            )

        # =================================================
        # إنشاء فاتورة الشراء
        # =================================================

        purchase = Purchase.objects.create(
            shop=request.shop,
            supplier=supplier,
            invoice_number=invoice_number,
            payment_method=payment_method,
            total_amount=total_amount,
            paid_amount=paid_amount,
            notes=notes,
        )

        # =================================================
        # إضافة الأصناف وتحديث المخزون
        # =================================================

        for item in items_data:

            quantity = item["quantity"]

            unit_cost = item["unit_cost"]

            # =================================================
            # شراء جوال
            # =================================================

            if item["product_id"]:

                product = get_object_or_404(
                    Product.objects.select_for_update().filter(shop=request.shop),
                    pk=item["product_id"]
                )

                # إنشاء تفاصيل الشراء
                PurchaseItem.objects.create(
                    shop=request.shop,
                    purchase=purchase,
                    product=product,
                    quantity=quantity,
                    unit_cost=unit_cost,
                )

                # زيادة كمية الجوال في المخزون
                product.quantity += quantity

                # تحديث سعر الشراء
                product.buy_price = unit_cost

                product.save(
                    update_fields=[
                        "quantity",
                        "buy_price",
                    ]
                )

            # =================================================
            # شراء إكسسوار
            # =================================================

            elif item["accessory_id"]:

                accessory = get_object_or_404(
                    Accessory.objects.select_for_update().filter(shop=request.shop),
                    pk=item["accessory_id"]
                )

                # إنشاء تفاصيل الشراء
                PurchaseItem.objects.create(
                    shop=request.shop,
                    purchase=purchase,
                    accessory=accessory,
                    quantity=quantity,
                    unit_cost=unit_cost,
                )

                # زيادة كمية الإكسسوار في المخزون
                accessory.quantity += quantity

                # تحديث سعر الشراء
                accessory.buy_price = unit_cost

                accessory.save(
                    update_fields=[
                        "quantity",
                        "buy_price",
                    ]
                )

        post_purchase(
            shop=request.shop,
            purchase=purchase,
            created_by=request.user,
        )

        # =================================================
        # رسالة نجاح
        # =================================================

        messages.success(
            request,
            f"تم تسجيل فاتورة الشراء رقم #{purchase.id} وتحديث المخزون بنجاح."
        )

        return redirect(
            "suppliers:purchase_detail",
            pk=purchase.pk
        )

    # =====================================================
    # صفحة إضافة شراء
    # =====================================================

    return render(
        request,
        "suppliers/purchase_form.html",
        {
            "suppliers": suppliers,
            "products": products,
            "accessories": accessories,
        }
    )
