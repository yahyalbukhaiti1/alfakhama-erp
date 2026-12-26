from decimal import Decimal

from django.db.models import Sum, F, DecimalField, ExpressionWrapper
from django.db.models.functions import Coalesce
from django.shortcuts import render

from apps.products.models import Product
from apps.sales.models import Sale
from apps.accessories.models import Accessory, AccessorySale
from apps.repairs.models import Repair
from apps.expenses.models import Expense
from apps.tenants.context import tenant_required
from apps.accounting.models import JournalEntry, JournalLine
from apps.accounting.services import ledger_summary


ZERO = Decimal("0")


@tenant_required
def dashboard(request):

    # ==================================================
    # 📱 المخزون
    # ==================================================

    total_phones = Product.objects.filter(shop=request.shop).aggregate(
        total=Coalesce(Sum("quantity"), 0)
    )["total"]

    total_accessory_quantity = Accessory.objects.filter(shop=request.shop).aggregate(
        total=Coalesce(Sum("quantity"), 0)
    )["total"]

    phone_buy = Product.objects.filter(shop=request.shop).aggregate(
        total=Coalesce(
            Sum(
                ExpressionWrapper(
                    F("quantity") * F("buy_price"),
                    output_field=DecimalField(
                        max_digits=14,
                        decimal_places=2
                    )
                )
            ),
            ZERO
        )
    )["total"]

    phone_sell = Product.objects.filter(shop=request.shop).aggregate(
        total=Coalesce(
            Sum(
                ExpressionWrapper(
                    F("quantity") * F("sell_price"),
                    output_field=DecimalField(
                        max_digits=14,
                        decimal_places=2
                    )
                )
            ),
            ZERO
        )
    )["total"]

    accessory_buy = Accessory.objects.filter(shop=request.shop).aggregate(
        total=Coalesce(
            Sum(
                ExpressionWrapper(
                    F("quantity") * F("buy_price"),
                    output_field=DecimalField(
                        max_digits=14,
                        decimal_places=2
                    )
                )
            ),
            ZERO
        )
    )["total"]

    accessory_sell = Accessory.objects.filter(shop=request.shop).aggregate(
        total=Coalesce(
            Sum(
                ExpressionWrapper(
                    F("quantity") * F("sell_price"),
                    output_field=DecimalField(
                        max_digits=14,
                        decimal_places=2
                    )
                )
            ),
            ZERO
        )
    )["total"]

    total_stock_buy = phone_buy + accessory_buy
    total_stock_sell = phone_sell + accessory_sell

    # ==================================================
    # 🧾 عدد العمليات
    # ==================================================

    sales_operations = (
        Sale.objects.filter(shop=request.shop).count() +
        AccessorySale.objects.filter(shop=request.shop).count()
    )

    repair_operations = Repair.objects.filter(shop=request.shop, is_void=False).count()

    expense_operations = Expense.objects.filter(shop=request.shop, is_void=False).count()

    # ==================================================
    # 📊 الأرقام المالية من دفتر الأستاذ
    # ==================================================

    ledger = ledger_summary(request.shop)

    def posted_account_amount(key, *, revenue=False):
        account = ledger['accounts'][key]
        totals = JournalLine.objects.filter(
            shop=request.shop,
            account=account,
            entry__status=JournalEntry.Status.POSTED,
        ).aggregate(debit=Sum('debit'), credit=Sum('credit'))
        debit = totals['debit'] or ZERO
        credit = totals['credit'] or ZERO
        return credit - debit if revenue else debit - credit

    phone_sales = posted_account_amount('revenue_phones', revenue=True)
    accessory_sales = posted_account_amount('revenue_accessories', revenue=True)
    returned_amount = -(
        posted_account_amount('returns_phones', revenue=True)
        + posted_account_amount('returns_accessories', revenue=True)
    )
    total_sales = phone_sales + accessory_sales - returned_amount
    phone_profit = ledger['phone_profit']
    accessory_profit = ledger['accessory_profit']
    total_sales_profit = phone_profit + accessory_profit
    service_revenue = (
        posted_account_amount('revenue_maintenance', revenue=True)
        + posted_account_amount('revenue_software', revenue=True)
    )
    service_profit = ledger['maintenance_profit'] + ledger['software_profit']
    total_expenses = posted_account_amount('expenses_general')
    gross_profit = ledger['total_profit'] + total_expenses
    net_profit = ledger['total_profit']

    total_operations = (
        sales_operations +
        repair_operations +
        expense_operations
    )

    # ==================================================
    # 🕐 آخر المبيعات
    # ==================================================

    latest_phone_sales = Sale.objects.filter(shop=request.shop).select_related(
        "product",
        "product__brand"
    ).order_by("-created_at")[:5]

    latest_accessory_sales = AccessorySale.objects.filter(shop=request.shop).select_related(
        "accessory"
    ).order_by("-created_at")[:5]

    # ==================================================
    # 📊 البيانات
    # ==================================================

    context = {

        # المخزون
        "total_phones": total_phones,
        "total_accessory_quantity": total_accessory_quantity,
        "total_stock_buy": total_stock_buy,
        "total_stock_sell": total_stock_sell,

        # المبيعات
        "phone_sales": phone_sales,
        "accessory_sales": accessory_sales,
        "total_sales": total_sales,
        "returned_amount": returned_amount,

        # الأرباح
        "phone_profit": phone_profit,
        "accessory_profit": accessory_profit,
        "total_sales_profit": total_sales_profit,

        # الخدمات
        "service_revenue": service_revenue,
        "service_profit": service_profit,

        # المصروفات
        "total_expenses": total_expenses,

        # المالية
        "gross_profit": gross_profit,
        "net_profit": net_profit,

        # العمليات
        "sales_operations": sales_operations,
        "repair_operations": repair_operations,
        "expense_operations": expense_operations,
        "total_operations": total_operations,

        # آخر المبيعات
        "latest_sales": latest_phone_sales,
        "latest_accessory_sales": latest_accessory_sales,
    }

    return render(
        request,
        "dashboard/dashboard.html",
        context
    )
