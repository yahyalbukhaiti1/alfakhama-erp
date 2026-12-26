import calendar
import uuid
from datetime import date, datetime, time

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.http import HttpResponse
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.tenants.context import tenant_required
from apps.suppliers.models import Purchase, PurchaseItem
from apps.products.models import Product
from apps.accessories.models import Accessory
from decimal import Decimal
from django.db.models import Sum
from apps.accounting.models import AccountingProfile, JournalEntry, JournalLine, MonthlyFinanceReport, PartyPayment
from django.views.decorators.http import require_POST
from apps.expenses.models import Expense
from apps.accounting.services import (
    close_month,
    post_expense,
    post_journal,
    build_monthly_excel,
    build_financial_statements_excel,
    financial_statements,
    initialize_opening_balances,
    ledger_summary,
    monthly_finance_snapshot,
    post_liquidity_transfer,
    post_owner_withdrawal,
    post_party_payment,
    post_service_cost_payment,
    reimburse_capital_from_profit,
    reverse_journal_entry,
)

from .forms import (
    CapitalReturnForm,
    CapitalWithdrawalForm,
    FinanceAccountForm,
    IndependentFinanceAccountForm,
    IndependentMovementForm,
    OwnerWithdrawalForm,
    ProfitDistributionForm,
    LedgerWithdrawalForm,
    LedgerReimbursementForm,
    LiquidityTransferForm,
    CustomerReceiptForm,
    SupplierPaymentForm,
    ServiceCostPaymentForm,
    FinancialStatementFilterForm,
)
from .models import (
    CashMovement,
    FinanceAccount,
    IndependentFinanceAccount,
    IndependentMonthlyReport,
    IndependentMovement,
    OwnerWithdrawal,
)
from .services import (
    financial_balances,
    generate_independent_excel,
    get_independent_account,
    independent_financial_state,
    independent_month_snapshot,
    monthly_activity_profit,
    legacy_finance_snapshot,
    record_cash_movement,
    record_profit_distribution,
    validate_independent_movement,
)


def _owner_only(request):
    return request.shop_membership.role == 'owner'


def _total_capital_deficit(state):
    return sum(
        state[key]
        for key in [
            'phone_deficit',
            'accessory_deficit',
            'maintenance_deficit',
            'software_deficit',
        ]
    )


@tenant_required
@require_POST
def quick_capital_action(request):
    if not _owner_only(request):
        messages.error(request, 'هذه العملية متاحة لمالك المحل فقط.')
        return redirect('finance:dashboard')

    action = request.POST.get('action', '').strip()
    amount_raw = request.POST.get('amount', '').strip()
    reason = request.POST.get('reason', '').strip()[:200]
    try:
        amount = Decimal(amount_raw)
        if not amount.is_finite() or amount <= Decimal('0.00'):
            raise ValueError
        amount = amount.quantize(Decimal('0.01'))
    except Exception:
        messages.error(request, 'يرجى إدخال مبلغ صحيح أكبر من صفر.')
        return redirect('finance:dashboard')

    ref = uuid.uuid4().hex[:12]
    cap_map = {
        'phones': ('capital_phones', 'capital_draw_phones', 'profit_reinvestment_phones', 'رأس مال الجوالات'),
        'accessories': ('capital_accessories', 'capital_draw_accessories', 'profit_reinvestment_accessories', 'رأس مال الإكسسوارات'),
    }

    try:
        with transaction.atomic():
            if action in ('add_phones', 'add_accessories'):
                key = 'phones' if action == 'add_phones' else 'accessories'
                cap_key, _, _, label = cap_map[key]
                post_journal(
                    shop=request.shop,
                    source_key=f'quick-cap-add:{key}:{ref}',
                    description=reason or f'إضافة إلى {label}',
                    lines=[
                        {'account': 'cash', 'debit': amount},
                        {'account': cap_key, 'credit': amount},
                    ],
                    created_by=request.user,
                )
                messages.success(request, f'تمت إضافة {amount:.2f} إلى {label} بنجاح.')

            elif action in ('withdraw_phones', 'withdraw_accessories'):
                key = 'phones' if action == 'withdraw_phones' else 'accessories'
                _, draw_key, _, label = cap_map[key]
                post_journal(
                    shop=request.shop,
                    source_key=f'quick-cap-draw:{key}:{ref}',
                    description=reason or f'سحب من {label}',
                    lines=[
                        {'account': draw_key, 'debit': amount},
                        {'account': 'cash', 'credit': amount},
                    ],
                    created_by=request.user,
                )
                messages.success(request, f'تم سحب {amount:.2f} من {label} وتسجيله كدين مستحق عليك.')

            elif action in ('reinvest_phones', 'reinvest_accessories'):
                key = 'phones' if action == 'reinvest_phones' else 'accessories'
                cap_key, _, reinv_key, label = cap_map[key]
                state = ledger_summary(request.shop)
                avail = max(state['profit_available'], Decimal('0.00'))
                if amount > avail:
                    messages.error(request, f'الأرباح المتاحة ({avail:.2f}) لا تكفي لتحويل {amount:.2f}.')
                    return redirect('finance:dashboard')
                post_journal(
                    shop=request.shop,
                    source_key=f'quick-reinvest:{key}:{ref}',
                    description=reason or f'ضمّ من الأرباح إلى {label}',
                    lines=[
                        {'account': reinv_key, 'debit': amount},
                        {'account': cap_key, 'credit': amount},
                    ],
                    created_by=request.user,
                )
                messages.success(request, f'تم ضمّ {amount:.2f} من الأرباح إلى {label} بنجاح.')

            elif action == 'profit_expense':
                state = ledger_summary(request.shop)
                avail = max(state['profit_available'], Decimal('0.00'))
                if amount > avail:
                    messages.error(
                        request,
                        f'الرصيد غير كافٍ للصرف. الأرباح المتاحة حالياً {avail:.2f} فقط.',
                    )
                    return redirect('finance:dashboard')
                expense = Expense.objects.create(
                    shop=request.shop,
                    name=reason or 'مصروف من الأرباح',
                    expense_type=Expense.EXPENSE_GENERAL,
                    payment_source=Expense.PAYMENT_CASH,
                    amount=amount,
                )
                post_expense(
                    shop=request.shop,
                    expense=expense,
                    created_by=request.user,
                    source_key=f'expense:{expense.pk}:v1',
                )
                messages.success(request, f'تم تسجيل المصروف ({amount:.2f}) وخصمه من الأرباح بنجاح.')

            else:
                messages.error(request, 'العملية غير معروفة.')
    except ValidationError as exc:
        messages.error(request, str(exc))

    return redirect('finance:dashboard')


@tenant_required
def where_profits_went(request):
    shop = request.shop
    state = ledger_summary(shop)
    zero = Decimal('0.00')

    def _net(keys, side='debit'):
        agg = JournalLine.objects.filter(
            shop=shop,
            entry__status=JournalEntry.Status.POSTED,
            account__system_key__in=keys,
        ).aggregate(d=Sum('debit'), c=Sum('credit'))
        d = agg['d'] or zero
        c = agg['c'] or zero
        return (d - c) if side == 'debit' else (c - d)

    total_expenses = _net(('expenses_general',), 'debit')
    personal_draws = _net(('profit_drawings', 'profit_draw_phones', 'profit_draw_accessories'), 'debit')
    to_phones = _net(('profit_reinvestment_phones',), 'debit')
    to_accessories = _net(('profit_reinvestment_accessories', 'profit_reinvestment'), 'debit')

    profit_lines = (
        JournalLine.objects.filter(
            shop=shop,
            entry__status=JournalEntry.Status.POSTED,
            account__system_key__in=(
                'expenses_general',
                'profit_drawings', 'profit_draw_phones', 'profit_draw_accessories',
                'profit_reinvestment', 'profit_reinvestment_phones', 'profit_reinvestment_accessories',
            ),
        )
        .select_related('entry', 'account', 'entry__created_by')
        .order_by('-entry__occurred_at', '-pk')[:100]
    )

    label_map = {
        'expenses_general': 'مصروف تشغيلي',
        'profit_drawings': 'سحب شخصي',
        'profit_draw_phones': 'سحب شخصي (جوالات)',
        'profit_draw_accessories': 'سحب شخصي (إكسسوارات)',
        'profit_reinvestment': 'تحويل لرأس المال',
        'profit_reinvestment_phones': 'تحويل لرأس مال الجوالات',
        'profit_reinvestment_accessories': 'تحويل لرأس مال الإكسسوارات',
    }
    rows = [
        {
            'date': line.entry.occurred_at,
            'kind': label_map.get(line.account.system_key, line.account.name),
            'description': line.entry.description,
            'user': line.entry.created_by.username if line.entry.created_by else '—',
            'amount': line.debit - line.credit,
        }
        for line in profit_lines
    ]

    return render(
        request,
        'finance/where_profits_went.html',
        {
            'state': state,
            'profit_available_display': max(state['profit_available'], zero),
            'profit_shortfall': max(-state['profit_available'], zero),
            'total_expenses': total_expenses,
            'personal_draws': personal_draws,
            'to_phones': to_phones,
            'to_accessories': to_accessories,
            'rows': rows,
        },
    )


def _capital_page(request, section):
    shop = request.shop
    state = ledger_summary(shop)
    zero = Decimal('0.00')
    if section == 'phones':
        title = 'رأس مال الجوالات'
        cap_key = 'capital_phones'
        draw_key = 'capital_draw_phones'
        current_balance = state['phone_capital']
        deficit = state['phone_deficit']
        add_action = 'add_phones'
        withdraw_action = 'withdraw_phones'
    else:
        title = 'رأس مال الإكسسوارات'
        cap_key = 'capital_accessories'
        draw_key = 'capital_draw_accessories'
        current_balance = state['accessory_capital']
        deficit = state['accessory_deficit']
        add_action = 'add_accessories'
        withdraw_action = 'withdraw_accessories'

    cap_agg = JournalLine.objects.filter(
        shop=shop, entry__status=JournalEntry.Status.POSTED, account__system_key=cap_key
    ).aggregate(adds=Sum('credit'), subs=Sum('debit'))
    draw_agg = JournalLine.objects.filter(
        shop=shop, entry__status=JournalEntry.Status.POSTED, account__system_key=draw_key
    ).aggregate(draws=Sum('debit'), returns=Sum('credit'))

    lines = (
        JournalLine.objects.filter(
            shop=shop,
            entry__status=JournalEntry.Status.POSTED,
            account__system_key__in=(cap_key, draw_key),
        )
        .select_related('entry', 'account', 'entry__created_by')
        .order_by('-entry__occurred_at', '-pk')[:100]
    )
    rows = [
        {
            'date': line.entry.occurred_at,
            'kind': line.account.name,
            'description': line.entry.description,
            'user': line.entry.created_by.username if line.entry.created_by else '—',
            'amount': line.credit - line.debit if line.account.system_key == cap_key else line.debit - line.credit,
        }
        for line in lines
    ]

    return render(
        request,
        'finance/capital_page.html',
        {
            'title': title,
            'section': section,
            'current_balance': current_balance,
            'total_added': (cap_agg['adds'] or zero) - (cap_agg['subs'] or zero),
            'total_withdrawn': draw_agg['draws'] or zero,
            'total_returned': draw_agg['returns'] or zero,
            'deficit': deficit,
            'add_action': add_action,
            'withdraw_action': withdraw_action,
            'can_manage_finance': _owner_only(request),
            'rows': rows,
        },
    )


@tenant_required
def months_archive_page(request):
    reports = MonthlyFinanceReport.objects.filter(shop=request.shop).order_by('-period')
    today = timezone.localdate()
    return render(
        request,
        'finance/months_archive.html',
        {
            'reports': reports,
            'current_year': today.year,
            'current_month': today.month,
            'can_manage_finance': _owner_only(request),
        },
    )


@tenant_required
@require_POST
def close_month_action(request):
    if not _owner_only(request):
        messages.error(request, 'إغلاق الشهر متاح لمالك المحل فقط.')
        return redirect('finance:months_archive')
    try:
        year = int(request.POST.get('year', ''))
        month = int(request.POST.get('month', ''))
        if not (2000 <= year <= 2100 and 1 <= month <= 12):
            raise ValueError
    except (TypeError, ValueError):
        messages.error(request, 'تاريخ الشهر غير صالح.')
        return redirect('finance:months_archive')

    report, created = close_month(shop=request.shop, year=year, month=month, created_by=request.user)
    if created:
        messages.success(request, f'تم إغلاق وأرشفة شهر {year}-{month:02d} بنجاح.')
    else:
        messages.info(request, f'الشهر {year}-{month:02d} مغلق مسبقًا.')
    return redirect('finance:months_archive')


@tenant_required
def capital_phones_page(request):
    return _capital_page(request, 'phones')


@tenant_required
def capital_accessories_page(request):
    return _capital_page(request, 'accessories')


@tenant_required
def profits_page(request):
    shop = request.shop
    state = ledger_summary(shop)
    zero = Decimal('0.00')

    def _net(keys, side='debit'):
        agg = JournalLine.objects.filter(
            shop=shop,
            entry__status=JournalEntry.Status.POSTED,
            account__system_key__in=keys,
        ).aggregate(d=Sum('debit'), c=Sum('credit'))
        d = agg['d'] or zero
        c = agg['c'] or zero
        return (d - c) if side == 'debit' else (c - d)

    total_expenses = _net(('expenses_general',), 'debit')
    total_reinvested = _net(('profit_reinvestment', 'profit_reinvestment_phones', 'profit_reinvestment_accessories'), 'debit')

    profit_lines = (
        JournalLine.objects.filter(
            shop=shop,
            entry__status=JournalEntry.Status.POSTED,
            account__system_key__in=(
                'revenue_phones', 'revenue_accessories', 'revenue_maintenance', 'revenue_software',
                'cogs_phones', 'cogs_accessories', 'service_cost_maintenance', 'service_cost_software',
                'expenses_general',
                'profit_drawings', 'profit_draw_phones', 'profit_draw_accessories',
                'profit_reinvestment', 'profit_reinvestment_phones', 'profit_reinvestment_accessories',
            ),
        )
        .select_related('entry', 'account', 'entry__created_by')
        .order_by('-entry__occurred_at', '-pk')[:100]
    )
    rows = [
        {
            'date': line.entry.occurred_at,
            'kind': line.account.name,
            'description': line.entry.description,
            'user': line.entry.created_by.username if line.entry.created_by else '—',
            'amount': line.credit - line.debit,
        }
        for line in profit_lines
    ]

    return render(
        request,
        'finance/profits_page.html',
        {
            'state': state,
            'profit_available_display': max(state['profit_available'], zero),
            'profit_shortfall': max(-state['profit_available'], zero),
            'total_expenses': total_expenses,
            'total_reinvested': total_reinvested,
            'can_manage_finance': _owner_only(request),
            'rows': rows,
        },
    )


@tenant_required
def dashboard(request):
    today = timezone.localdate()
    start = timezone.make_aware(datetime.combine(today.replace(day=1), time.min))
    month_accounts = ledger_summary(request.shop, start=start, end=timezone.now())
    state = ledger_summary(request.shop)
    profile = AccountingProfile.objects.get(shop=request.shop)
    reports = MonthlyFinanceReport.objects.filter(
        shop=request.shop
    )[:12]
    journal_entries = JournalEntry.objects.filter(
        shop=request.shop,
        status=JournalEntry.Status.POSTED,
    ).prefetch_related('lines__account').select_related('created_by')[:30]

    reinvest_agg = JournalLine.objects.filter(
        shop=request.shop,
        entry__status=JournalEntry.Status.POSTED,
        account__system_key__in=('profit_reinvestment', 'profit_reinvestment_phones', 'profit_reinvestment_accessories'),
    ).aggregate(d=Sum('debit'), c=Sum('credit'))
    total_reinvested = (reinvest_agg['d'] or Decimal('0.00')) - (reinvest_agg['c'] or Decimal('0.00'))

    exp_agg = JournalLine.objects.filter(
        shop=request.shop,
        entry__status=JournalEntry.Status.POSTED,
        account__system_key='expenses_general',
    ).aggregate(d=Sum('debit'), c=Sum('credit'))
    total_expenses = (exp_agg['d'] or Decimal('0.00')) - (exp_agg['c'] or Decimal('0.00'))

    total_capital = state['phone_capital'] + state['accessory_capital']
    total_deficit = state['phone_deficit'] + state['accessory_deficit']
    raw_profit_available = state['profit_available']
    profit_available_display = max(raw_profit_available, Decimal('0.00'))
    profit_shortfall = max(-raw_profit_available, Decimal('0.00'))

    return render(request, 'finance/dashboard.html', {
        'balances': state,
        'profit_available_display': profit_available_display,
        'profit_shortfall': profit_shortfall,
        'total_expenses': total_expenses,
        'total_capital': total_capital,
        'total_reinvested': total_reinvested,
        'total_deficit': total_deficit,
        'monthly_profit': {
            'phone_profit': month_accounts['phone_profit'],
            'accessory_profit': month_accounts['accessory_profit'],
            'maintenance_profit': month_accounts['maintenance_profit'],
            'software_profit': month_accounts['software_profit'],
            'total_profit': month_accounts['total_profit'],
        },
        'initial_locked': bool(profile.opening_entry_id),
        'opening_required': not bool(profile.opening_entry_id),
        'can_manage_finance': _owner_only(request),
        'journal_entries': journal_entries,
        'party_payments': PartyPayment.objects.filter(shop=request.shop).select_related(
            'customer', 'supplier', 'entry',
        )[:20],
        'monthly_reports': reports,
        'month_label': today.strftime('%Y-%m'),
    })


@tenant_required
def opening_balances(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    account, _ = FinanceAccount.objects.get_or_create(shop=request.shop)
    profile, _ = AccountingProfile.objects.get_or_create(shop=request.shop)
    legacy_snapshot = legacy_finance_snapshot(request.shop)
    if profile.opening_entry_id:
        messages.error(request, 'تم بدء الدفتر المحاسبي ولا يمكن إعادة ضبط أرصدته الافتتاحية.')
        return redirect('finance:dashboard')
    if request.method == 'POST':
        form = FinanceAccountForm(request.POST, instance=account)
        if form.is_valid():
            if legacy_snapshot['has_history'] and not form.cleaned_data['legacy_reconciled']:
                form.add_error(
                    'legacy_reconciled',
                    'يجب مراجعة أرصدة النظام القديم قبل إنشاء قيد الافتتاح.',
                )
                return render(request, 'finance/opening_form.html', {
                    'form': form,
                    'legacy_snapshot': legacy_snapshot,
                })
            legacy_snapshot['verified_cutover_balances'] = {
                'phone_capital': str(form.cleaned_data['phone_capital_opening']),
                'accessory_capital': str(form.cleaned_data['accessory_capital_opening']),
                'cash': str(form.cleaned_data['cash_opening_balance']),
            }
            try:
                with transaction.atomic():
                    account = form.save()
                    initialize_opening_balances(
                        shop=request.shop,
                        phone_capital=account.phone_capital_opening,
                        accessory_capital=account.accessory_capital_opening,
                        cash=account.cash_opening_balance,
                        created_by=request.user,
                        legacy_snapshot=legacy_snapshot,
                        legacy_reviewed_by=request.user,
                    )
            except ValidationError as exc:
                for error in exc.messages:
                    form.add_error(None, error)
            else:
                messages.success(
                    request,
                    'تم بدء الدفتر بأرصدة افتتاحية متوازنة. الأرصدة التاريخية القديمة محفوظة ولم تُرحّل تلقائيًا.',
                )
                return redirect('finance:dashboard')
    else:
        form = FinanceAccountForm(instance=account)
    return render(request, 'finance/opening_form.html', {
        'form': form,
        'legacy_snapshot': legacy_snapshot,
    })


@tenant_required
def withdrawal_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    account, _ = FinanceAccount.objects.get_or_create(shop=request.shop)
    return render(request, 'finance/withdrawal_form.html', {
        'form': OwnerWithdrawalForm(),
        'balances': financial_balances(request.shop, account),
    })


@tenant_required
def withdrawal_create(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    if request.method != 'POST':
        return redirect('finance:dashboard')

    form = OwnerWithdrawalForm(request.POST)
    if form.is_valid():
        with transaction.atomic():
            account, _ = FinanceAccount.objects.select_for_update().get_or_create(shop=request.shop)
            balances = financial_balances(request.shop, account)
            source = form.cleaned_data['source']
            amount = form.cleaned_data['amount']
            before = balances[source]
            cash_before = balances['cash']
            if amount > before:
                form.add_error('amount', f'الرصيد المتاح لهذا المصدر هو {before:.2f}.')
            elif amount > cash_before:
                form.add_error('amount', f'رصيد الصندوق النقدي المتاح هو {cash_before:.2f}.')
            else:
                withdrawal = form.save(commit=False)
                withdrawal.shop = request.shop
                withdrawal.balance_before = before
                withdrawal.balance_after = before - amount
                withdrawal.cash_before = cash_before
                withdrawal.cash_after = cash_before - amount
                withdrawal.created_by = request.user
                withdrawal.save()
                record_cash_movement(
                    shop=request.shop,
                    source_key=f'withdrawal:{withdrawal.pk}',
                    kind='withdrawal',
                    direction=CashMovement.OUT,
                    amount=amount,
                    note=f'سحب من {withdrawal.get_source_display()}',
                )
                messages.success(request, 'تم تسجيل السحب وحفظ أثره في سجل الصندوق.')
                return redirect('finance:dashboard')

    account = FinanceAccount.objects.get_or_create(shop=request.shop)[0]
    return render(request, 'finance/withdrawal_form.html', {
        'form': form,
        'balances': financial_balances(request.shop, account),
    })


@tenant_required
def independent_opening(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    account = get_independent_account(request.shop)
    if IndependentMovement.objects.filter(shop=request.shop).exists():
        messages.error(request, 'الأرصدة المستقلة مقفلة بعد تسجيل أول حركة مستقلة.')
        return redirect('finance:dashboard')
    if request.method == 'POST':
        form = IndependentFinanceAccountForm(request.POST, instance=account)
        if form.is_valid():
            account = form.save(commit=False)
            account.is_initialized = True
            account.save()
            messages.success(request, 'تم حفظ الأرصدة المستقلة الافتتاحية.')
            return redirect('finance:dashboard')
    else:
        form = IndependentFinanceAccountForm(instance=account)
    return render(request, 'finance/independent_opening_form.html', {'form': form})


@tenant_required
def independent_movement_create(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    get_independent_account(request.shop)

    if request.method != 'POST':
        return redirect('finance:dashboard')

    form = IndependentMovementForm(request.POST, shop=request.shop)
    if form.is_valid():
        kind = form.cleaned_data['kind']
        source = form.cleaned_data['source']
        destination = form.cleaned_data['destination']
        amount = form.cleaned_data['amount']
        errors = validate_independent_movement(
            request.shop,
            kind,
            source,
            destination,
            amount,
        )
        request_id = form.cleaned_data.get('request_id') or uuid.uuid4().hex

        if kind == IndependentMovement.GOODS_REINVESTMENT:
            supplier = form.cleaned_data.get('supplier')
            item_type = form.cleaned_data.get('item_type')
            product = form.cleaned_data.get('product')
            accessory = form.cleaned_data.get('accessory')
            quantity = form.cleaned_data.get('quantity')
            unit_cost = form.cleaned_data.get('unit_cost')

            if supplier is None:
                errors.append('اختر المورد لإنشاء عملية الشراء.')
            if item_type not in {'phone', 'accessory'}:
                errors.append('اختر الجوالات أو الإكسسوارات.')
            if item_type == 'phone' and product is None:
                errors.append('اختر الجوال المراد شراؤه.')
            if item_type == 'accessory' and accessory is None:
                errors.append('اختر الإكسسوار المراد شراؤه.')
            if quantity is None or quantity < 1:
                errors.append('الكمية يجب أن تكون أكبر من صفر.')
            if unit_cost is None or unit_cost < 0:
                errors.append('سعر الشراء للوحدة غير صالح.')
            if quantity is not None and unit_cost is not None:
                expected_amount = unit_cost * quantity
                if expected_amount != amount:
                    errors.append('المبلغ المدفوع يجب أن يساوي الكمية مضروبة في سعر الشراء للوحدة.')

        if errors:
            for error in errors:
                form.add_error(None, error)
        else:
            try:
                with transaction.atomic():
                    account = IndependentFinanceAccount.objects.select_for_update().get(shop=request.shop)
                    existing = IndependentMovement.objects.select_for_update().filter(
                        shop=request.shop,
                        external_ref=request_id,
                    ).first()
                    if existing:
                        movement = existing
                    else:
                        movement = form.save(commit=False)
                        movement.shop = request.shop
                        movement.external_ref = request_id
                        movement.created_by = request.user
                        movement.save()

                        if kind == IndependentMovement.GOODS_REINVESTMENT:
                            supplier = form.cleaned_data['supplier']
                            item_type = form.cleaned_data['item_type']
                            product = form.cleaned_data.get('product')
                            accessory = form.cleaned_data.get('accessory')
                            quantity = form.cleaned_data['quantity']
                            unit_cost = form.cleaned_data['unit_cost']

                            purchase = Purchase.objects.create(
                                shop=request.shop,
                                supplier=supplier,
                                invoice_number=f'INDEPENDENT-{request_id[:12]}',
                                payment_method=Purchase.PAYMENT_CASH,
                                total_amount=amount,
                                paid_amount=amount,
                                notes='إعادة استثمار مسجلة من قسم الأرصدة والسحوبات',
                            )
                            if item_type == 'phone':
                                locked_product = Product.objects.select_for_update().get(
                                    pk=product.pk,
                                    shop=request.shop,
                                )
                                PurchaseItem.objects.create(
                                    shop=request.shop,
                                    purchase=purchase,
                                    product=locked_product,
                                    quantity=quantity,
                                    unit_cost=unit_cost,
                                )
                                locked_product.quantity += quantity
                                locked_product.buy_price = unit_cost
                                locked_product.save(update_fields=('quantity', 'buy_price'))
                            else:
                                locked_accessory = Accessory.objects.select_for_update().get(
                                    pk=accessory.pk,
                                    shop=request.shop,
                                )
                                PurchaseItem.objects.create(
                                    shop=request.shop,
                                    purchase=purchase,
                                    accessory=locked_accessory,
                                    quantity=quantity,
                                    unit_cost=unit_cost,
                                )
                                locked_accessory.quantity += quantity
                                locked_accessory.buy_price = unit_cost
                                locked_accessory.save(update_fields=('quantity', 'buy_price'))

                            record_cash_movement(
                                shop=request.shop,
                                source_key=f'purchase:independent:{purchase.pk}',
                                kind='purchase_payment',
                                direction=CashMovement.OUT,
                                amount=amount,
                                note='شراء بضاعة وإعادة استثمار مستقل',
                            )
            except IntegrityError:
                movement = IndependentMovement.objects.filter(
                    shop=request.shop,
                    external_ref=request_id,
                ).first()

            if movement:
                messages.success(request, 'تم حفظ الحركة مرة واحدة فقط دون تكرار المبلغ أو المخزون.')
            else:
                messages.error(request, 'تعذر حفظ الحركة بسبب تعارض في قاعدة البيانات.')
            return redirect('finance:dashboard')

    return render(request, 'finance/independent_movement_form.html', {'form': form})


@tenant_required
def independent_movement_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    get_independent_account(request.shop)
    state = independent_financial_state(request.shop)
    return render(
        request,
        'finance/independent_movement_form.html',
        {
            'form': IndependentMovementForm(shop=request.shop),
            'state': state,
        },
    )


@tenant_required
def profit_distribution_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    state = independent_financial_state(request.shop)
    return render(
        request,
        'finance/profit_distribution_form.html',
        {
            'form': ProfitDistributionForm(),
            'state': state,
        },
    )


@tenant_required
def profit_distribution_create(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    if request.method != 'POST':
        return redirect('finance:dashboard')

    form = ProfitDistributionForm(request.POST)
    if form.is_valid():
        try:
            movement, created = record_profit_distribution(
                shop=request.shop,
                source=form.cleaned_data['source'],
                destination=form.cleaned_data['destination'],
                amount=form.cleaned_data['amount'],
                reason=form.cleaned_data['reason'].strip(),
                occurred_at=form.cleaned_data['occurred_at'],
                external_ref=form.cleaned_data.get('request_id') or uuid.uuid4().hex,
                created_by=request.user,
            )
        except ValidationError as exc:
            for error in exc.messages:
                form.add_error(None, error)
        except IntegrityError:
            movement = IndependentMovement.objects.filter(
                shop=request.shop,
                external_ref=form.cleaned_data.get('request_id', ''),
            ).first()
            if movement is None:
                form.add_error(None, 'تعذر حفظ العملية بسبب تعارض في قاعدة البيانات.')
            else:
                messages.success(request, 'تم تسجيل العملية مرة واحدة فقط.')
                return redirect('finance:dashboard')
        else:
            if created:
                messages.success(request, 'تم تسجيل توزيع الأرباح واستخدامها بنجاح.')
            else:
                messages.info(request, 'هذه العملية سبق تسجيلها ولم يُكرر أثرها المالي.')
            return redirect('finance:dashboard')

    return render(
        request,
        'finance/profit_distribution_form.html',
        {
            'form': form,
            'state': independent_financial_state(request.shop),
        },
    )


@tenant_required
def capital_withdrawal_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    state = independent_financial_state(request.shop)
    return render(request, 'finance/capital_withdrawal_form.html', {
        'form': CapitalWithdrawalForm(),
        'phone_deficit': state['phone_deficit'],
        'accessory_deficit': state['accessory_deficit'],
        'maintenance_deficit': state['maintenance_deficit'],
        'software_deficit': state['software_deficit'],
        'total_deficit': _total_capital_deficit(state),
    })


@tenant_required
def capital_withdrawal_create(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    if request.method != 'POST':
        return redirect('finance:dashboard')

    form = CapitalWithdrawalForm(request.POST)
    if form.is_valid():
        capital = form.cleaned_data['capital']
        amount = form.cleaned_data['amount']
        reason = form.cleaned_data['reason'].strip()
        request_id = form.cleaned_data.get('request_id') or uuid.uuid4().hex

        if amount <= 0:
            form.add_error('amount', 'المبلغ يجب أن يكون أكبر من صفر.')
        else:
            movement = None
            try:
                with transaction.atomic():
                    IndependentFinanceAccount.objects.select_for_update().get(shop=request.shop)
                    existing = IndependentMovement.objects.select_for_update().filter(
                        shop=request.shop,
                        external_ref=request_id,
                    ).first()
                    if existing is not None:
                        movement = existing
                    else:
                        movement = IndependentMovement.objects.create(
                            shop=request.shop,
                            kind=IndependentMovement.CAPITAL_WITHDRAWAL,
                            source=capital,
                            destination='personal',
                            amount=amount,
                            occurred_at=timezone.now(),
                            note=reason,
                            external_ref=request_id,
                            created_by=request.user,
                        )
                        record_cash_movement(
                            shop=request.shop,
                            source_key=f'independent-capital-withdrawal:{movement.pk}',
                            kind='capital_withdrawal',
                            direction=CashMovement.OUT,
                            amount=amount,
                            note=reason,
                        )
            except IntegrityError:
                movement = IndependentMovement.objects.filter(
                    shop=request.shop,
                    external_ref=request_id,
                ).first()
            if movement is None:
                form.add_error(None, 'تعذر تسجيل سحب رأس المال بسبب تعارض في قاعدة البيانات.')
            else:
                messages.success(request, 'تم تسجيل سحب رأس المال وزيادة العجز المستحق.')
                return redirect('finance:dashboard')

    state = independent_financial_state(request.shop)
    return render(request, 'finance/capital_withdrawal_form.html', {
        'form': form,
        'phone_deficit': state['phone_deficit'],
        'accessory_deficit': state['accessory_deficit'],
        'maintenance_deficit': state['maintenance_deficit'],
        'software_deficit': state['software_deficit'],
        'total_deficit': _total_capital_deficit(state),
    })


@tenant_required
def capital_return_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    state = independent_financial_state(request.shop)
    return render(request, 'finance/capital_return_form.html', {
        'form': CapitalReturnForm(),
        'phone_deficit': state['phone_deficit'],
        'accessory_deficit': state['accessory_deficit'],
        'maintenance_deficit': state['maintenance_deficit'],
        'software_deficit': state['software_deficit'],
        'total_deficit': _total_capital_deficit(state),
    })


@tenant_required
def capital_return_create(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    if request.method != 'POST':
        return redirect('finance:dashboard')

    form = CapitalReturnForm(request.POST)
    if form.is_valid():
        capital = form.cleaned_data['capital']
        amount = form.cleaned_data['amount']
        request_id = form.cleaned_data.get('request_id') or uuid.uuid4().hex
        deficit_name = {
            'phone_capital': 'phone_deficit',
            'accessory_capital': 'accessory_deficit',
            'maintenance_capital': 'maintenance_deficit',
            'software_capital': 'software_deficit',
        }[capital]
        movement = None
        try:
            with transaction.atomic():
                IndependentFinanceAccount.objects.select_for_update().get(shop=request.shop)
                existing = IndependentMovement.objects.select_for_update().filter(
                    shop=request.shop,
                    external_ref=request_id,
                ).first()
                if existing is not None:
                    movement = existing
                else:
                    state = independent_financial_state(request.shop)
                    deficit = state[deficit_name]
                    if amount > deficit:
                        form.add_error(
                            'amount',
                            f'المبلغ أكبر من العجز المستحق. المتبقي هو {deficit:.2f}.',
                        )
                    else:
                        movement = IndependentMovement.objects.create(
                            shop=request.shop,
                            kind=IndependentMovement.CAPITAL_REPAYMENT,
                            source='owner_funds',
                            destination=capital,
                            amount=amount,
                            occurred_at=timezone.now(),
                            note='إرجاع رأس المال',
                            external_ref=request_id,
                            created_by=request.user,
                        )
                        record_cash_movement(
                            shop=request.shop,
                            source_key=f'independent-capital-return:{movement.pk}',
                            kind='capital_return',
                            direction=CashMovement.IN,
                            amount=amount,
                            note='إرجاع رأس المال',
                        )
        except IntegrityError:
            movement = IndependentMovement.objects.filter(
                shop=request.shop,
                external_ref=request_id,
            ).first()
            if movement is None:
                form.add_error(None, 'تعذر تسجيل إرجاع رأس المال بسبب تعارض في قاعدة البيانات.')
        if movement is not None:
            messages.success(request, 'تم تسجيل إرجاع رأس المال ونقص العجز بالمبلغ.')
            return redirect('finance:dashboard')

    state = independent_financial_state(request.shop)
    return render(request, 'finance/capital_return_form.html', {
        'form': form,
        'phone_deficit': state['phone_deficit'],
        'accessory_deficit': state['accessory_deficit'],
        'maintenance_deficit': state['maintenance_deficit'],
        'software_deficit': state['software_deficit'],
        'total_deficit': _total_capital_deficit(state),
    })


@tenant_required
def independent_report_download(request):
    month_value = request.GET.get('month', '').strip()
    today = timezone.localdate()
    try:
        year, month = (int(part) for part in month_value.split('-'))
        if not 1 <= month <= 12:
            raise ValueError
    except (ValueError, AttributeError):
        year, month = today.year, today.month

    period = date(year, month, 1)
    report = IndependentMonthlyReport.objects.filter(
        shop=request.shop,
        period=period,
    ).first()

    if report and report.excel_file:
        report.excel_file.open('rb')
        content = report.excel_file.read()
        report.excel_file.close()
        filename = f"alfakhama-finance-{year}-{month:02d}.xlsx"
    else:
        snapshot, content = generate_independent_excel(request.shop, year, month)
        if report is None:
            report = IndependentMonthlyReport(
                shop=request.shop,
                period=period,
                snapshot=snapshot,
            )
        else:
            report.snapshot = snapshot
        filename = f"alfakhama-finance-{year}-{month:02d}.xlsx"
        report.excel_file.save(filename, ContentFile(content), save=True)

    response = HttpResponse(
        content,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@tenant_required
def ledger_withdrawal_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    return render(request, 'finance/ledger_withdrawal_form.html', {
        'form': LedgerWithdrawalForm(),
        'balances': ledger_summary(request.shop),
    })


@tenant_required
def ledger_profit_withdrawal_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    form = LedgerWithdrawalForm(initial={'source': 'profit'})
    return render(request, 'finance/ledger_withdrawal_form.html', {
        'form': form,
        'balances': ledger_summary(request.shop),
    })


@tenant_required
def ledger_withdrawal_create(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    if request.method != 'POST':
        return redirect('finance:dashboard')

    form = LedgerWithdrawalForm(request.POST)
    if form.is_valid():
        request_key = form.cleaned_data.get('request_id') or uuid.uuid4().hex
        try:
            entry, created = post_owner_withdrawal(
                shop=request.shop,
                source=form.cleaned_data['source'],
                amount=form.cleaned_data['amount'],
                reason=form.cleaned_data['reason'].strip(),
                request_key=request_key,
                created_by=request.user,
            )
        except ValidationError as exc:
            for error in exc.messages:
                form.add_error(None, error)
        else:
            if created:
                messages.success(request, f'تم تسجيل السحب في القيد رقم {entry.number}.')
            else:
                messages.info(request, 'سبق تسجيل هذه العملية ولم يُكرر أثرها.')
            return redirect('finance:dashboard')

    return render(request, 'finance/ledger_withdrawal_form.html', {
        'form': form,
        'balances': ledger_summary(request.shop),
    })


@tenant_required
def ledger_reimbursement_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    return render(request, 'finance/ledger_reimbursement_form.html', {
        'form': LedgerReimbursementForm(),
        'balances': ledger_summary(request.shop),
    })


@tenant_required
def ledger_reimbursement_create(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    if request.method != 'POST':
        return redirect('finance:dashboard')

    form = LedgerReimbursementForm(request.POST)
    if form.is_valid():
        request_key = form.cleaned_data.get('request_id') or uuid.uuid4().hex
        try:
            entry, created = reimburse_capital_from_profit(
                shop=request.shop,
                source=form.cleaned_data['source'],
                amount=form.cleaned_data['amount'],
                request_key=request_key,
                created_by=request.user,
            )
        except ValidationError as exc:
            for error in exc.messages:
                form.add_error(None, error)
        else:
            if created:
                messages.success(
                    request,
                    f'تم تسجيل التعويض في القيد رقم {entry.number} دون تغيير رصيد الصندوق.',
                )
            else:
                messages.info(request, 'سبق تسجيل هذا التعويض ولم يُكرر أثره.')
            return redirect('finance:dashboard')

    return render(request, 'finance/ledger_reimbursement_form.html', {
        'form': form,
        'balances': ledger_summary(request.shop),
    })


@tenant_required
def liquidity_transfer_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    return render(request, 'finance/liquidity_transfer_form.html', {
        'form': LiquidityTransferForm(shop=request.shop),
        'balances': ledger_summary(request.shop),
    })


@tenant_required
def liquidity_transfer_create(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    if request.method != 'POST':
        return redirect('finance:dashboard')

    form = LiquidityTransferForm(request.POST, shop=request.shop)
    if form.is_valid():
        request_key = form.cleaned_data.get('request_id') or uuid.uuid4().hex
        try:
            entry, created = post_liquidity_transfer(
                shop=request.shop,
                source=form.cleaned_data['source'],
                destination=form.cleaned_data['destination'],
                amount=form.cleaned_data['amount'],
                reason=form.cleaned_data['reason'].strip(),
                request_key=request_key,
                created_by=request.user,
            )
        except ValidationError as exc:
            for error in exc.messages:
                form.add_error(None, error)
        else:
            if created:
                messages.success(request, f'تم تسجيل التحويل في القيد رقم {entry.number}.')
            else:
                messages.info(request, 'سبق تسجيل هذا التحويل ولم يُكرر أثره.')
            return redirect('finance:dashboard')

    return render(request, 'finance/liquidity_transfer_form.html', {
        'form': form,
        'balances': ledger_summary(request.shop),
    })


@tenant_required
def customer_receipt_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    return render(request, 'finance/customer_receipt_form.html', {
        'form': CustomerReceiptForm(shop=request.shop),
        'balances': ledger_summary(request.shop),
    })


@tenant_required
def customer_receipt_create(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    if request.method != 'POST':
        return redirect('finance:dashboard')

    form = CustomerReceiptForm(request.POST, shop=request.shop)
    if form.is_valid():
        request_key = form.cleaned_data.get('request_id') or uuid.uuid4().hex
        try:
            entry, created = post_party_payment(
                shop=request.shop,
                kind=PartyPayment.Kind.CUSTOMER_RECEIPT,
                party=form.cleaned_data['customer'],
                amount=form.cleaned_data['amount'],
                request_key=request_key,
                created_by=request.user,
            )
        except ValidationError as exc:
            for error in exc.messages:
                form.add_error(None, error)
        else:
            if created:
                messages.success(request, f'تم تسجيل التحصيل في القيد رقم {entry.number}.')
            else:
                messages.info(request, 'سبق تسجيل هذا التحصيل ولم يُكرر أثره.')
            return redirect('finance:dashboard')

    return render(request, 'finance/customer_receipt_form.html', {
        'form': form,
        'balances': ledger_summary(request.shop),
    })


@tenant_required
def supplier_payment_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    return render(request, 'finance/supplier_payment_form.html', {
        'form': SupplierPaymentForm(shop=request.shop),
        'balances': ledger_summary(request.shop),
    })


@tenant_required
def supplier_payment_create(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    if request.method != 'POST':
        return redirect('finance:dashboard')

    form = SupplierPaymentForm(request.POST, shop=request.shop)
    if form.is_valid():
        request_key = form.cleaned_data.get('request_id') or uuid.uuid4().hex
        try:
            entry, created = post_party_payment(
                shop=request.shop,
                kind=PartyPayment.Kind.SUPPLIER_PAYMENT,
                party=form.cleaned_data['supplier'],
                amount=form.cleaned_data['amount'],
                request_key=request_key,
                created_by=request.user,
            )
        except ValidationError as exc:
            for error in exc.messages:
                form.add_error(None, error)
        else:
            if created:
                messages.success(request, f'تم تسجيل السداد في القيد رقم {entry.number}.')
            else:
                messages.info(request, 'سبق تسجيل هذا السداد ولم يُكرر أثره.')
            return redirect('finance:dashboard')

    return render(request, 'finance/supplier_payment_form.html', {
        'form': form,
        'balances': ledger_summary(request.shop),
    })


@tenant_required
def service_cost_payment_form(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    return render(request, 'finance/service_cost_payment_form.html', {
        'form': ServiceCostPaymentForm(),
        'service_cost_payable': ledger_summary(request.shop)['service_cost_payable'],
    })


@tenant_required
def service_cost_payment_create(request):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    if request.method != 'POST':
        return redirect('finance:service_cost_payment')

    form = ServiceCostPaymentForm(request.POST)
    if form.is_valid():
        try:
            entry, created = post_service_cost_payment(
                shop=request.shop,
                amount=form.cleaned_data['amount'],
                source_account_key=form.cleaned_data['source_account'],
                request_key=form.cleaned_data.get('request_id') or uuid.uuid4().hex,
                created_by=request.user,
            )
        except ValidationError as exc:
            for error in exc.messages:
                form.add_error(None, error)
        else:
            messages.success(
                request,
                'تم تسجيل سداد تكلفة الخدمة.' if created else 'سبق تسجيل هذا السداد ولم يتكرر.',
            )
            return redirect('finance:dashboard')

    return render(request, 'finance/service_cost_payment_form.html', {
        'form': form,
        'service_cost_payable': ledger_summary(request.shop)['service_cost_payable'],
    })


@tenant_required
def financial_statements_view(request):
    today = timezone.localdate()
    initial = {
        'period': 'year',
        'year': today.year,
        'month': today.month,
    }
    form = FinancialStatementFilterForm(request.GET or None, initial=initial)
    statements = None
    selected_period = initial['period']
    selected_year = initial['year']
    selected_month = initial['month']

    if form.is_bound:
        valid = form.is_valid()
    else:
        valid = True

    if valid:
        values = form.cleaned_data if form.is_bound else initial
        selected_period = values['period']
        selected_year = values['year']
        selected_month = values.get('month') or today.month
        if selected_period == 'month':
            start_date = date(selected_year, selected_month, 1)
            end_date = date(
                selected_year,
                selected_month,
                calendar.monthrange(selected_year, selected_month)[1],
            )
        else:
            start_date = date(selected_year, 1, 1)
            end_date = date(selected_year, 12, 31)
        statements = financial_statements(
            request.shop,
            start_date=start_date,
            end_date=end_date,
        )
        if request.GET.get('format') == 'xlsx':
            content = build_financial_statements_excel(statements)
            response = HttpResponse(
                content,
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            )
            response['Content-Disposition'] = (
                f'attachment; filename="alfakhama-statements-{selected_year}-'
                f'{selected_month:02d}.xlsx"'
                if selected_period == 'month'
                else f'attachment; filename="alfakhama-statements-{selected_year}.xlsx"'
            )
            return response
    elif request.GET.get('format') == 'xlsx':
        return HttpResponse('معايير التقرير غير صحيحة.', status=400)

    return render(request, 'finance/statements.html', {
        'form': form,
        'statements': statements,
        'selected_period': selected_period,
        'selected_year': selected_year,
        'selected_month': selected_month,
    })


@tenant_required
def journal_reverse(request, pk):
    if not _owner_only(request):
        return redirect('finance:dashboard')
    if request.method != 'POST':
        return redirect('finance:dashboard')
    entry = get_object_or_404(
        JournalEntry.objects.filter(shop=request.shop, status=JournalEntry.Status.POSTED),
        pk=pk,
    )
    try:
        reversal, created = reverse_journal_entry(
            entry=entry,
            created_by=request.user,
            reason=request.POST.get('reason', '').strip() or 'تصحيح العملية',
        )
    except ValidationError as exc:
        for error in exc.messages:
            messages.error(request, error)
    else:
        if created:
            messages.success(request, f'تم عكس القيد بقيد رقم {reversal.number}.')
        else:
            messages.info(request, 'سبق تسجيل القيد العكسي.')
    return redirect('finance:dashboard')


@tenant_required
def ledger_monthly_report_download(request):
    month_value = request.GET.get('month', '').strip()
    today = timezone.localdate()
    if month_value:
        try:
            year, month = (int(part) for part in month_value.split('-'))
            if not 1 <= month <= 12:
                raise ValueError
        except (ValueError, AttributeError):
            return HttpResponse('صيغة الشهر غير صحيحة. استخدم YYYY-MM.', status=400)
    else:
        year, month = today.year, today.month

    period = date(year, month, 1)
    filename = f'alfakhama-ledger-{year}-{month:02d}.xlsx'
    with transaction.atomic():
        from apps.tenants.models import Shop

        Shop.objects.select_for_update().get(pk=request.shop.pk)
        report, _ = MonthlyFinanceReport.objects.select_for_update().get_or_create(
            shop=request.shop,
            period=period,
        )
        if report.excel_file:
            report.excel_file.open('rb')
            content = report.excel_file.read()
            report.excel_file.close()
        else:
            snapshot = monthly_finance_snapshot(request.shop, year, month)
            last_day = calendar.monthrange(year, month)[1]
            start = timezone.make_aware(datetime.combine(period, time.min))
            end = timezone.make_aware(datetime.combine(date(year, month, last_day), time.max))
            entries = JournalEntry.objects.filter(
                shop=request.shop,
                status=JournalEntry.Status.POSTED,
                occurred_at__gte=start,
                occurred_at__lte=end,
            ).prefetch_related('lines__account').order_by('number')
            content = build_monthly_excel(snapshot, entries)
            report.snapshot = snapshot
            report.excel_file.save(filename, ContentFile(content), save=True)

    response = HttpResponse(
        content,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response
