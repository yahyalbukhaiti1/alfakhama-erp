from decimal import Decimal

from django.contrib import messages
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounting.models import JournalEntry, JournalLine, PartyPayment
from apps.accessories.models import AccessorySale
from apps.repairs.models import Repair
from apps.sales.models import Sale
from apps.tenants.context import tenant_required

from .forms import CustomerForm
from .models import Customer

ZERO = Decimal('0.00')


def _customer_ledger_balance(shop, customer):
    agg = JournalLine.objects.filter(
        shop=shop,
        customer=customer,
        entry__status=JournalEntry.Status.POSTED,
        account__system_key='receivables',
    ).aggregate(debit=Sum('debit'), credit=Sum('credit'))
    debit = agg['debit'] or ZERO
    credit = agg['credit'] or ZERO
    return debit - credit


@tenant_required
def customer_list(request):
    search = request.GET.get('search', '').strip()
    customers = Customer.objects.filter(shop=request.shop)
    if search:
        customers = customers.filter(
            Q(name__icontains=search) | Q(phone__icontains=search) | Q(address__icontains=search)
        )

    balance_rows = (
        JournalLine.objects.filter(
            shop=request.shop,
            customer__isnull=False,
            entry__status=JournalEntry.Status.POSTED,
            account__system_key='receivables',
        )
        .values('customer_id')
        .annotate(debit=Sum('debit'), credit=Sum('credit'))
    )
    balance_map = {
        row['customer_id']: (row['debit'] or ZERO) - (row['credit'] or ZERO)
        for row in balance_rows
    }

    customer_items = []
    total_receivables = ZERO
    for customer in customers:
        bal = balance_map.get(customer.pk, ZERO)
        customer.ledger_balance = bal
        if bal > ZERO:
            total_receivables += bal
        customer_items.append(customer)

    return render(
        request,
        'customers/customer_list.html',
        {
            'customers': customer_items,
            'search': search,
            'total_receivables': total_receivables,
            'customer_count': len(customer_items),
        },
    )


@tenant_required
def customer_create(request):
    if request.method == 'POST':
        form = CustomerForm(request.POST)
        if form.is_valid():
            customer = form.save(commit=False)
            customer.shop = request.shop
            customer.save()
            messages.success(request, f'تم إضافة العميل "{customer.name}" بنجاح.')
            return redirect('customers:detail', pk=customer.pk)
    else:
        form = CustomerForm()

    return render(
        request,
        'customers/customer_form.html',
        {'form': form, 'is_edit': False},
    )


@tenant_required
def customer_edit(request, pk):
    customer = get_object_or_404(Customer, pk=pk, shop=request.shop)
    if request.method == 'POST':
        form = CustomerForm(request.POST, instance=customer)
        if form.is_valid():
            updated = form.save(commit=False)
            updated.shop = request.shop
            updated.save()
            messages.success(request, f'تم تحديث بيانات العميل "{updated.name}" بنجاح.')
            return redirect('customers:detail', pk=updated.pk)
    else:
        form = CustomerForm(instance=customer)

    return render(
        request,
        'customers/customer_form.html',
        {'form': form, 'customer': customer, 'is_edit': True},
    )


@tenant_required
def customer_detail(request, pk):
    customer = get_object_or_404(Customer, pk=pk, shop=request.shop)
    balance = _customer_ledger_balance(request.shop, customer)
    sales = Sale.objects.filter(shop=request.shop, invoice__customer=customer).select_related('product', 'invoice')[:25]
    accessory_sales = AccessorySale.objects.filter(
        shop=request.shop, customer=customer
    ).select_related('accessory')[:25]
    repairs = Repair.objects.filter(shop=request.shop, customer=customer)[:25]
    receipts = PartyPayment.objects.filter(
        shop=request.shop,
        customer=customer,
        kind=PartyPayment.Kind.CUSTOMER_RECEIPT,
    )[:25]

    return render(
        request,
        'customers/customer_detail.html',
        {
            'customer': customer,
            'balance': balance,
            'sales': sales,
            'accessory_sales': accessory_sales,
            'repairs': repairs,
            'receipts': receipts,
        },
    )
