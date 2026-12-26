import calendar
from datetime import date, datetime, time
from decimal import Decimal

from django.db.models import Sum, F, DecimalField, ExpressionWrapper
from django.db.models.functions import Coalesce
from django.shortcuts import render
from django.utils import timezone

from apps.products.models import Product
from apps.sales.models import Sale
from apps.accessories.models import Accessory, AccessorySale
from apps.repairs.models import Repair
from apps.expenses.models import Expense
from apps.returns.models import Return
from apps.tenants.context import tenant_required
from apps.accounting.models import Account, JournalLine, JournalEntry
from apps.accounting.services import ledger_summary

from .forms import ReportFilterForm


ZERO = Decimal('0')


def _filter_dates(queryset, field, form):
    if form.is_valid():
        date_from = form.cleaned_data.get('date_from')
        date_to = form.cleaned_data.get('date_to')

        if date_from:
            queryset = queryset.filter(
                **{f'{field}__date__gte': date_from}
            )

        if date_to:
            queryset = queryset.filter(
                **{f'{field}__date__lte': date_to}
            )

    return queryset


def _sum(queryset, field):
    return queryset.aggregate(
        total=Coalesce(Sum(field), ZERO)
    )['total']


def _stock_value(model, price_field, shop):
    return model.objects.filter(shop=shop).aggregate(
        total=Coalesce(
            Sum(
                ExpressionWrapper(
                    F('quantity') * F(price_field),
                    output_field=DecimalField(
                        max_digits=14,
                        decimal_places=2
                    )
                )
            ),
            ZERO
        )
    )['total']


def _report_data(form, shop):
    phones = _filter_dates(
        Sale.objects.filter(shop=shop),
        'created_at',
        form
    )

    accessories = _filter_dates(
        AccessorySale.objects.filter(shop=shop),
        'created_at',
        form
    )

    repairs = _filter_dates(
        Repair.objects.filter(shop=shop, is_void=False),
        'received_at',
        form
    )

    expenses = _filter_dates(
        Expense.objects.filter(shop=shop, is_void=False),
        'created_at',
        form
    )

    returns = _filter_dates(Return.objects.filter(shop=shop), 'created_at', form)

    start = end = None
    if form.is_valid():
        date_from = form.cleaned_data.get('date_from')
        date_to = form.cleaned_data.get('date_to')
        if date_from:
            start = timezone.make_aware(datetime.combine(date_from, time.min))
        if date_to:
            end = timezone.make_aware(datetime.combine(date_to, time.max))
    summary = ledger_summary(shop, start=start, end=end)
    accounts = summary['accounts']

    def account_activity(key, *, revenue=False):
        lines = JournalLine.objects.filter(
            shop=shop,
            account=accounts[key],
            entry__status=JournalEntry.Status.POSTED,
        )
        if start:
            lines = lines.filter(entry__occurred_at__gte=start)
        if end:
            lines = lines.filter(entry__occurred_at__lte=end)
        totals = lines.aggregate(debit=Sum('debit'), credit=Sum('credit'))
        debit = totals['debit'] or ZERO
        credit = totals['credit'] or ZERO
        return credit - debit if revenue else debit - credit

    phone_sales = account_activity('revenue_phones', revenue=True)
    accessory_sales = account_activity('revenue_accessories', revenue=True)
    phone_returns = account_activity('returns_phones', revenue=True)
    accessory_returns = account_activity('returns_accessories', revenue=True)
    total_returns = -(phone_returns + accessory_returns)
    phone_profit = summary['phone_profit']
    accessory_profit = summary['accessory_profit']
    repair_profit = summary['maintenance_profit'] + summary['software_profit']
    repair_revenue = (
        account_activity('revenue_maintenance', revenue=True)
        + account_activity('revenue_software', revenue=True)
    )
    total_expenses = account_activity('expenses_general')
    total_sales = phone_sales + accessory_sales + phone_returns + accessory_returns
    total_sales_profit = phone_profit + accessory_profit
    net_profit = summary['total_profit']
    gross_profit = net_profit + total_expenses

    return {
        'phones': phones,
        'accessories': accessories,
        'repairs': repairs,
        'expenses': expenses,
        'returns': returns,
        'total_returns': total_returns,

        'phone_sales': phone_sales,
        'accessory_sales': accessory_sales,
        'total_sales': total_sales,

        'phone_profit': phone_profit,
        'accessory_profit': accessory_profit,
        'total_sales_profit': total_sales_profit,

        'repair_profit': repair_profit,
        'repair_revenue': repair_revenue,

        'total_expenses': total_expenses,
        'gross_profit': gross_profit,
        'net_profit': net_profit,

        'phone_operations': phones.count(),
        'accessory_operations': accessories.count(),
        'repair_operations': repairs.count(),
        'expense_operations': expenses.count(),
    }


@tenant_required
def reports_dashboard(request):
    today = date.today()

    first_day = today.replace(day=1)

    last_day = today.replace(
        day=calendar.monthrange(today.year, today.month)[1]
    )

    # افتراضيًا: التقرير يعرض الشهر الحالي.
    # عند اختيار تواريخ من الصفحة، يعرض الفترة المحددة.
    if request.GET:
        form = ReportFilterForm(request.GET)
    else:
        form = ReportFilterForm({
            'date_from': first_day,
            'date_to': last_day,
        })

    data = _report_data(form, request.shop)

    context = {
        'form': form,
        **data,

        'month_label': today.strftime('%Y-%m'),

        'total_service_profit': data['repair_profit'],

        'total_operations': (
            data['phone_operations']
            + data['accessory_operations']
            + data['repair_operations']
            + data['expense_operations']
        ),
    }

    return render(
        request,
        'reports/reports_dashboard.html',
        context
    )


@tenant_required
def sales_report(request):
    form = ReportFilterForm(request.GET or None)

    sales = Sale.objects.filter(shop=request.shop).select_related(
        'product',
        'product__brand'
    ).order_by('-created_at')

    sales = _filter_dates(sales, 'created_at', form)

    return render(
        request,
        'reports/sales_report.html',
        {
            'form': form,
            'sales': sales,
        }
    )


@tenant_required
def profit_report(request):
    form = ReportFilterForm(request.GET or None)
    data = _report_data(form, request.shop)

    return render(
        request,
        'reports/profit_report.html',
        {
            'form': form,
            'phone_profit': data['phone_profit'],
            'accessory_profit': data['accessory_profit'],
            'repair_profit': data['repair_profit'],
            'gross_profit': data['gross_profit'],
            'total_expenses': data['total_expenses'],
            'net_profit': data['net_profit'],
        }
    )


@tenant_required
def stock_report(request):
    products = Product.objects.filter(shop=request.shop).order_by('quantity')
    accessories = Accessory.objects.filter(shop=request.shop).order_by('quantity')

    return render(
        request,
        'reports/stock_report.html',
        {
            'products': products,
            'accessories': accessories,
            'total_stock_buy': (
                _stock_value(Product, 'buy_price', request.shop)
                + _stock_value(Accessory, 'buy_price', request.shop)
            ),
            'total_stock_sell': (
                _stock_value(Product, 'sell_price', request.shop)
                + _stock_value(Accessory, 'sell_price', request.shop)
            ),
        }
    )


@tenant_required
def repairs_report(request):
    form = ReportFilterForm(request.GET or None)

    repairs = _filter_dates(
        Repair.objects.filter(shop=request.shop, is_void=False).order_by('-received_at'),
        'received_at',
        form
    )

    return render(
        request,
        'reports/repairs_report.html',
        {
            'form': form,
            'repairs': repairs,
        }
    )


@tenant_required
def expenses_report(request):
    form = ReportFilterForm(request.GET or None)

    expenses = _filter_dates(
        Expense.objects.filter(shop=request.shop, is_void=False).order_by('-created_at'),
        'created_at',
        form
    )

    return render(
        request,
        'reports/expenses_report.html',
        {
            'form': form,
            'expenses': expenses,
        }
    )


@tenant_required
def financial_report(request):
    form = ReportFilterForm(request.GET or None)
    data = _report_data(form, request.shop)

    total_revenue = data['total_sales'] + data['repair_revenue']

    return render(
        request,
        'reports/financial_report.html',
        {
            'form': form,

            'phone_sales': data['phone_sales'],
            'accessory_sales': data['accessory_sales'],
            'total_returns': data['total_returns'],
            'repair_total': data['repair_revenue'],
            'total_revenue': total_revenue,

            'phone_profit': data['phone_profit'],
            'accessory_profit': data['accessory_profit'],
            'repair_profit': data['repair_profit'],

            'gross_profit': data['gross_profit'],
            'total_expenses': data['total_expenses'],
            'net_profit': data['net_profit'],
        }
    )
