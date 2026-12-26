from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render

from .forms import ExpenseForm
from .models import Expense
from apps.tenants.context import tenant_required
from apps.finance.models import IndependentMovement
from apps.accounting.models import JournalEntry, JournalLine
from apps.accounting.services import post_expense, reverse_journal_entry

ZERO = Decimal('0.00')


def _available_profit(shop):
    rev_keys = ('revenue_phones', 'revenue_accessories', 'revenue_maintenance', 'revenue_software', 'revenue_other')
    cost_keys = ('cogs_phones', 'cogs_accessories', 'service_cost_maintenance', 'service_cost_software', 'expenses_general')
    draw_keys = (
        'profit_drawings', 'profit_reinvestment',
        'profit_draw_phones', 'profit_draw_accessories',
        'profit_reinvestment_phones', 'profit_reinvestment_accessories',
    )
    rows = (
        JournalLine.objects.filter(
            shop=shop,
            entry__status=JournalEntry.Status.POSTED,
            account__system_key__in=(rev_keys + cost_keys + draw_keys),
        )
        .values('account__system_key')
        .annotate(debit=Sum('debit'), credit=Sum('credit'))
    )
    by_key = {
        r['account__system_key']: (r['debit'] or ZERO, r['credit'] or ZERO)
        for r in rows
    }
    rev = sum((by_key.get(k, (ZERO, ZERO))[1] - by_key.get(k, (ZERO, ZERO))[0] for k in rev_keys), ZERO)
    cost = sum((by_key.get(k, (ZERO, ZERO))[0] - by_key.get(k, (ZERO, ZERO))[1] for k in cost_keys), ZERO)
    draws = sum((by_key.get(k, (ZERO, ZERO))[0] - by_key.get(k, (ZERO, ZERO))[1] for k in draw_keys), ZERO)
    return rev - cost - draws


@tenant_required
def expense_list(request):

    expenses = Expense.objects.filter(shop=request.shop, is_void=False)

    funding_source = request.GET.get('funding_source', '').strip()
    expense_type = request.GET.get('expense_type', '').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()

    if funding_source in dict(Expense.FUNDING_SOURCE_CHOICES):
        expenses = expenses.filter(funding_source=funding_source)
    if expense_type in dict(Expense.EXPENSE_TYPE_CHOICES):
        expenses = expenses.filter(expense_type=expense_type)
    if date_from:
        expenses = expenses.filter(created_at__date__gte=date_from)
    if date_to:
        expenses = expenses.filter(created_at__date__lte=date_to)

    context = {
        'expenses': expenses,
        'funding_choices': Expense.FUNDING_SOURCE_CHOICES,
        'expense_type_choices': Expense.EXPENSE_TYPE_CHOICES,
        'selected_funding': funding_source,
        'selected_type': expense_type,
        'date_from': date_from,
        'date_to': date_to,

        'total_expenses': expenses.aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0'),

        'total_count': expenses.count(),
    }

    return render(
        request,
        'expenses/expense_list.html',
        context
    )


@tenant_required
def expense_create(request):

    if request.method == 'POST':

        form = ExpenseForm(request.POST)

        if form.is_valid():
            amount = form.cleaned_data['amount']
            funding = form.cleaned_data.get('funding_source') or Expense.FUNDING_PROFITS
            avail = _available_profit(request.shop)
            capital_fallback = request.POST.get('capital_fallback', '').strip()

            if funding == Expense.FUNDING_PROFITS and amount > avail and capital_fallback not in ('phones', 'accessories'):
                shortfall = amount - max(avail, ZERO)
                return render(
                    request,
                    'expenses/expense_form.html',
                    {
                        'form': form,
                        'title': 'إضافة مصروف',
                        'button_text': 'تأكيد وحفظ المصروف',
                        'needs_capital_fallback': True,
                        'available_profit': max(avail, ZERO),
                        'shortfall': shortfall,
                    },
                )

            with transaction.atomic():
                form.instance.shop = request.shop
                if funding == Expense.FUNDING_PROFITS and amount > avail and capital_fallback in ('phones', 'accessories'):
                    form.instance.funding_source = (
                        Expense.FUNDING_CAPITAL_PHONES
                        if capital_fallback == 'phones'
                        else Expense.FUNDING_CAPITAL_ACCESSORIES
                    )
                expense = form.save()
                post_expense(
                    shop=request.shop,
                    expense=expense,
                    created_by=request.user,
                    source_key=f'expense:{expense.pk}:v1',
                )

            messages.success(
                request,
                f'تم تسجيل المصروف "{expense.name}" ({amount:.2f}) من {expense.get_funding_source_display()} بنجاح.',
            )

            return redirect('expenses:list')

    else:

        form = ExpenseForm()

    return render(
        request,
        'expenses/expense_form.html',
        {
            'form': form,
            'title': 'إضافة مصروف',
            'button_text': 'حفظ المصروف',
        }
    )


@tenant_required
def expense_update(request, pk):

    expense = get_object_or_404(
        Expense.objects.filter(shop=request.shop, is_void=False),
        pk=pk
    )
    if IndependentMovement.objects.filter(expense=expense).exists():
        messages.error(request, 'لا يمكن تعديل مصروف مرتبط بعملية توزيع أرباح مسجلة.')
        return redirect('expenses:list')

    if request.method == 'POST':

        form = ExpenseForm(
            request.POST,
            instance=expense
        )

        if form.is_valid():

            with transaction.atomic():
                original = JournalEntry.objects.filter(
                    shop=request.shop,
                    source_key__startswith=f'expense:{expense.pk}:v',
                    status=JournalEntry.Status.POSTED,
                ).order_by('-number').first()
                next_version = JournalEntry.objects.filter(
                    shop=request.shop,
                    source_key__startswith=f'expense:{expense.pk}:v',
                ).count() + 1
                if original:
                    reverse_journal_entry(
                        entry=original,
                        created_by=request.user,
                        reason='تعديل المصروف',
                    )
                expense = form.save()
                post_expense(
                    shop=request.shop,
                    expense=expense,
                    created_by=request.user,
                    source_key=f'expense:{expense.pk}:v{next_version}',
                )

            messages.success(
                request,
                'تم تعديل المصروف بنجاح.'
            )

            return redirect(
                'expenses:list'
            )

    else:

        form = ExpenseForm(
            instance=expense
        )

    return render(
        request,
        'expenses/expense_form.html',
        {
            'form': form,
            'title': 'تعديل المصروف',
            'button_text': 'حفظ التعديلات',
            'expense': expense,
        }
    )


@tenant_required
def expense_delete(request, pk):

    expense = get_object_or_404(
        Expense.objects.filter(shop=request.shop, is_void=False),
        pk=pk
    )
    if IndependentMovement.objects.filter(expense=expense).exists():
        messages.error(request, 'لا يمكن حذف مصروف مرتبط بعملية توزيع أرباح مسجلة.')
        return redirect('expenses:list')

    if request.method == 'POST':

        with transaction.atomic():
            original = JournalEntry.objects.filter(
                shop=request.shop,
                source_key__startswith=f'expense:{expense.pk}:v',
                status=JournalEntry.Status.POSTED,
            ).order_by('-number').first()
            if original:
                reverse_journal_entry(
                    entry=original,
                    created_by=request.user,
                    reason='إلغاء المصروف',
                )
            expense.is_void = True
            expense.save(update_fields=('is_void',))

        messages.success(
            request,
            'تم حذف المصروف بنجاح.'
        )

        return redirect(
            'expenses:list'
        )

    return render(
        request,
        'expenses/expense_confirm_delete.html',
        {
            'expense': expense,
        }
    )
