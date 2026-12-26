from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from apps.tenants.context import tenant_required
from apps.accounting.services import post_standalone_invoice
from apps.returns.models import Return

from .forms import InvoiceForm
from .models import Invoice


@tenant_required
def invoice_list(request):

    invoices = Invoice.objects.filter(shop=request.shop).prefetch_related('returns').order_by('-created_at')
    for invoice in invoices:
        returned = sum((item.total_amount for item in invoice.returns.all()), Decimal('0'))
        refunded = sum((item.cash_refund for item in invoice.returns.all()), Decimal('0'))
        credit_adjustment = sum((item.credit_adjustment for item in invoice.returns.all()), Decimal('0'))
        invoice.net_total = max(invoice.total_amount - returned, Decimal('0'))
        invoice.net_paid = min(max(invoice.paid_amount - refunded, Decimal('0')), invoice.net_total)
        invoice.net_remaining = max(invoice.net_total - invoice.net_paid, Decimal('0'))

    context = {
        'invoices': invoices,
        'total_invoices': invoices.count(),
    }

    return render(
        request,
        'invoices/invoice_list.html',
        context
    )


@tenant_required
def invoice_create(request):

    if request.method == 'POST':

        form = InvoiceForm(request.POST, shop=request.shop)

        if form.is_valid():

            try:
                with transaction.atomic():
                    invoice = form.save(commit=False)
                    invoice.shop = request.shop
                    if invoice.customer_id:
                        invoice.customer_name = invoice.customer.name
                    invoice.save()
                    post_standalone_invoice(
                        shop=request.shop,
                        invoice=invoice,
                        created_by=request.user,
                    )
            except ValidationError as exc:
                for error in exc.messages:
                    form.add_error(None, error)
            else:
                messages.success(
                    request,
                    f'تم إنشاء الفاتورة رقم {invoice.invoice_number} بنجاح.'
                )
                return redirect('invoices:detail', pk=invoice.pk)

    else:

        form = InvoiceForm(shop=request.shop)

    return render(
        request,
        'invoices/invoice_form.html',
        {
            'form': form,
            'title': 'إنشاء فاتورة جديدة',
        }
    )


@tenant_required
def invoice_detail(request, pk):

    invoice = get_object_or_404(
        Invoice.objects.filter(shop=request.shop),
        pk=pk
    )

    returns = invoice.returns.all()
    returned = sum((item.total_amount for item in returns), Decimal('0'))
    refunded = sum((item.cash_refund for item in returns), Decimal('0'))
    credit_adjustment = sum((item.credit_adjustment for item in returns), Decimal('0'))
    invoice.net_total = max(invoice.total_amount - returned, Decimal('0'))
    invoice.net_paid = min(max(invoice.paid_amount - refunded, Decimal('0')), invoice.net_total)
    invoice.net_remaining = max(invoice.net_total - invoice.net_paid, Decimal('0'))

    return render(
        request,
        'invoices/invoice_detail.html',
        {
            'invoice': invoice,
            'returns': returns,
        }
    )
