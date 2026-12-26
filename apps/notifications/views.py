from decimal import Decimal

from django.db.models import Sum
from django.shortcuts import render

from apps.accessories.models import Accessory
from apps.accounting.models import JournalEntry, JournalLine
from apps.customers.models import Customer
from apps.products.models import Product
from apps.repairs.models import Repair
from apps.suppliers.models import Supplier
from apps.tenants.context import tenant_required

ZERO = Decimal('0.00')
LOW_STOCK_THRESHOLD = 3


@tenant_required
def notification_list(request):
    shop = request.shop

    low_products = Product.objects.filter(shop=shop, quantity__lte=LOW_STOCK_THRESHOLD).order_by('quantity', 'name')[:30]
    low_accessories = Accessory.objects.filter(shop=shop, quantity__lte=LOW_STOCK_THRESHOLD).order_by('quantity', 'name')[:30]

    receivable_rows = (
        JournalLine.objects.filter(
            shop=shop,
            customer__isnull=False,
            entry__status=JournalEntry.Status.POSTED,
            account__system_key='receivables',
        )
        .values('customer_id')
        .annotate(debit=Sum('debit'), credit=Sum('credit'))
    )
    customer_debts = []
    debt_map = {
        r['customer_id']: (r['debit'] or ZERO) - (r['credit'] or ZERO)
        for r in receivable_rows
    }
    debt_ids = [cid for cid, bal in debt_map.items() if bal > ZERO]
    if debt_ids:
        for customer in Customer.objects.filter(shop=shop, pk__in=debt_ids):
            customer.balance = debt_map[customer.pk]
            customer_debts.append(customer)
        customer_debts.sort(key=lambda c: c.balance, reverse=True)

    payable_rows = (
        JournalLine.objects.filter(
            shop=shop,
            supplier__isnull=False,
            entry__status=JournalEntry.Status.POSTED,
            account__system_key='payables',
        )
        .values('supplier_id')
        .annotate(debit=Sum('debit'), credit=Sum('credit'))
    )
    supplier_dues = []
    due_map = {
        r['supplier_id']: (r['credit'] or ZERO) - (r['debit'] or ZERO)
        for r in payable_rows
    }
    due_ids = [sid for sid, bal in due_map.items() if bal > ZERO]
    if due_ids:
        for supplier in Supplier.objects.filter(shop=shop, pk__in=due_ids):
            supplier.balance = due_map[supplier.pk]
            supplier_dues.append(supplier)
        supplier_dues.sort(key=lambda s: s.balance, reverse=True)

    active_repairs = (
        Repair.objects.filter(shop=shop, is_void=False)
        .exclude(status__in=('delivered', 'cancelled'))
        .order_by('-received_at')[:30]
    )

    total_alerts = (
        len(low_products)
        + len(low_accessories)
        + len(customer_debts)
        + len(supplier_dues)
        + len(active_repairs)
    )

    return render(
        request,
        'notifications/notification_list.html',
        {
            'low_products': low_products,
            'low_accessories': low_accessories,
            'customer_debts': customer_debts,
            'supplier_dues': supplier_dues,
            'active_repairs': active_repairs,
            'total_alerts': total_alerts,
            'low_stock_threshold': LOW_STOCK_THRESHOLD,
        },
    )
