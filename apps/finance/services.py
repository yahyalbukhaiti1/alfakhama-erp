import calendar
import uuid
from datetime import date, datetime, time
from decimal import Decimal
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from apps.accessories.models import AccessorySale
from apps.expenses.models import Expense
from apps.repairs.models import Repair
from apps.returns.models import Return
from apps.sales.models import Sale
from apps.suppliers.models import Purchase

from .models import (
    CashMovement,
    FinanceAccount,
    IndependentFinanceAccount,
    IndependentMonthlyReport,
    IndependentMovement,
    OwnerWithdrawal,
)

ZERO = Decimal('0.00')


def record_cash_movement(*, shop, source_key, kind, direction, amount, note=''):
    amount = Decimal(amount or ZERO)
    if amount <= 0:
        CashMovement.objects.filter(shop=shop, source_key=source_key).delete()
        return None
    movement, _ = CashMovement.objects.update_or_create(
        shop=shop,
        source_key=source_key,
        defaults={'kind': kind, 'direction': direction, 'amount': amount, 'note': note},
    )
    return movement


def delete_cash_movement(*, shop, source_key):
    CashMovement.objects.filter(shop=shop, source_key=source_key).delete()


def _total(queryset, field):
    return queryset.aggregate(total=Sum(field))['total'] or ZERO


def financial_balances(shop, account=None):
    account = account or FinanceAccount.objects.get_or_create(shop=shop)[0]
    phone_capital = account.phone_capital_opening - _total(
        OwnerWithdrawal.objects.filter(shop=shop, source=OwnerWithdrawal.PHONE_CAPITAL), 'amount'
    )
    accessory_capital = account.accessory_capital_opening - _total(
        OwnerWithdrawal.objects.filter(shop=shop, source=OwnerWithdrawal.ACCESSORY_CAPITAL), 'amount'
    )
    phone_profit = _total(Sale.objects.filter(shop=shop), 'profit')
    accessory_profit = _total(AccessorySale.objects.filter(shop=shop), 'profit')
    repair_profit = _total(Repair.objects.filter(shop=shop), 'profit')

    phone_returns = Return.objects.filter(shop=shop, return_type=Return.RETURN_PRODUCT)
    accessory_returns = Return.objects.filter(shop=shop, return_type=Return.RETURN_ACCESSORY)
    phone_return_reversal = _total(phone_returns, 'total_amount') - _total(phone_returns, 'cost_amount')
    accessory_return_reversal = _total(accessory_returns, 'total_amount') - _total(accessory_returns, 'cost_amount')

    phone_profit -= phone_return_reversal
    accessory_profit -= accessory_return_reversal
    gross_profit = phone_profit + accessory_profit + repair_profit
    operating_profit = gross_profit - _total(Expense.objects.filter(shop=shop), 'amount')
    profit = operating_profit - _total(
        OwnerWithdrawal.objects.filter(shop=shop, source=OwnerWithdrawal.PROFIT), 'amount'
    )
    profit_distributions = IndependentMovement.objects.filter(
        shop=shop,
        kind=IndependentMovement.PROFIT_DISTRIBUTION,
    ).exclude(destination__in=['expense', 'available_profit'])
    profit -= _total(profit_distributions, 'amount')
    phone_profit = max(phone_profit, ZERO)
    accessory_profit = max(accessory_profit, ZERO)
    repair_profit = max(repair_profit, ZERO)
    gross_profit = max(gross_profit, ZERO)
    operating_profit = max(operating_profit, ZERO)
    profit = max(profit, ZERO)
    cash_in = _total(CashMovement.objects.filter(shop=shop, direction=CashMovement.IN), 'amount')
    cash_out = _total(CashMovement.objects.filter(shop=shop, direction=CashMovement.OUT), 'amount')
    cash = account.cash_opening_balance + cash_in - cash_out
    return {
        OwnerWithdrawal.PHONE_CAPITAL: phone_capital,
        OwnerWithdrawal.ACCESSORY_CAPITAL: accessory_capital,
        OwnerWithdrawal.PROFIT: profit,
        'phone_profit': phone_profit,
        'accessory_profit': accessory_profit,
        'repair_profit': repair_profit,
        'gross_profit': gross_profit,
        'operating_profit': operating_profit,
        'cash': cash,
        'account': account,
    }


def legacy_finance_snapshot(shop):
    finance_account = FinanceAccount.objects.filter(shop=shop).first()
    independent_account = IndependentFinanceAccount.objects.filter(shop=shop).first()
    movement_counts = {
        'cash_movements': CashMovement.objects.filter(shop=shop).count(),
        'owner_withdrawals': OwnerWithdrawal.objects.filter(shop=shop).count(),
        'independent_movements': IndependentMovement.objects.filter(shop=shop).count(),
        'independent_reports': IndependentMonthlyReport.objects.filter(shop=shop).count(),
    }
    movement_totals = {
        row['kind']: str(row['total'])
        for row in IndependentMovement.objects.filter(shop=shop)
        .values('kind')
        .annotate(total=Sum('amount'))
    }
    withdrawal_totals = {
        row['source']: str(row['total'])
        for row in OwnerWithdrawal.objects.filter(shop=shop)
        .values('source')
        .annotate(total=Sum('amount'))
    }
    cash_totals = {
        row['direction']: str(row['total'])
        for row in CashMovement.objects.filter(shop=shop)
        .values('direction')
        .annotate(total=Sum('amount'))
    }
    return {
        'has_history': any(movement_counts.values()),
        'record_counts': movement_counts,
        'finance_opening': {
            'phone_capital': str(finance_account.phone_capital_opening) if finance_account else '0',
            'accessory_capital': str(finance_account.accessory_capital_opening) if finance_account else '0',
            'cash': str(finance_account.cash_opening_balance) if finance_account else '0',
        },
        'independent_opening': {
            'phone_capital': str(independent_account.phone_capital_opening) if independent_account else '0',
            'accessory_capital': str(independent_account.accessory_capital_opening) if independent_account else '0',
            'maintenance_capital': str(independent_account.maintenance_capital_opening) if independent_account else '0',
            'software_capital': str(independent_account.software_capital_opening) if independent_account else '0',
            'cash': str(independent_account.cash_opening_balance) if independent_account else '0',
        },
        'movement_totals': movement_totals,
        'withdrawal_totals': withdrawal_totals,
        'cash_movement_totals': cash_totals,
        'migration_policy': 'cutover_balances_only_legacy_history_preserved',
    }


def _month_range(year, month):
    last_day = calendar.monthrange(year, month)[1]
    start = timezone.make_aware(datetime.combine(date(year, month, 1), time.min))
    end = timezone.make_aware(datetime.combine(date(year, month, last_day), time.max))
    return start, end


def _apply_capital_and_cash_movement(capital, cash, movement):
    amount = movement.amount
    source = movement.source
    destination = movement.destination

    if movement.kind in {
        IndependentMovement.CAPITAL_ADDITION,
        IndependentMovement.CAPITAL_REPAYMENT,
    }:
        if destination in capital:
            capital[destination] += amount
        cash += amount
    elif movement.kind == IndependentMovement.CAPITAL_WITHDRAWAL:
        if source in capital:
            capital[source] -= amount
        cash -= amount
    elif movement.kind == IndependentMovement.GOODS_REINVESTMENT:
        if destination in capital:
            capital[destination] += amount
        cash -= amount
    elif movement.kind in {
        IndependentMovement.PERSONAL_WITHDRAWAL,
        IndependentMovement.EXPENSE,
    }:
        cash -= amount
    elif movement.kind == IndependentMovement.PROFIT_DISTRIBUTION:
        if destination in capital:
            capital[destination] += amount
        elif destination in {'personal', 'expense'}:
            cash -= amount
    elif movement.kind == IndependentMovement.BALANCE_TRANSFER:
        if source in capital:
            capital[source] -= amount
        if destination in capital:
            capital[destination] += amount

    return cash


def get_independent_account(shop):
    account = IndependentFinanceAccount.objects.filter(shop=shop).first()
    if account:
        return account

    existing = FinanceAccount.objects.filter(shop=shop).first()
    account = IndependentFinanceAccount.objects.create(
        shop=shop,
        phone_capital_opening=existing.phone_capital_opening if existing else ZERO,
        accessory_capital_opening=existing.accessory_capital_opening if existing else ZERO,
        cash_opening_balance=existing.cash_opening_balance if existing else ZERO,
        is_initialized=True,
    )
    return account


def monthly_activity_profit(shop, year, month):
    start, end = _month_range(year, month)

    phone_sales = Sale.objects.filter(shop=shop, created_at__gte=start, created_at__lte=end)
    phone_returns = Return.objects.filter(
        shop=shop,
        return_type=Return.RETURN_PRODUCT,
        created_at__gte=start,
        created_at__lte=end,
    )
    phone_profit = _total(phone_sales, 'profit')
    phone_profit -= (
        _total(phone_returns, 'total_amount') - _total(phone_returns, 'cost_amount')
    )

    accessory_sales = AccessorySale.objects.filter(shop=shop, created_at__gte=start, created_at__lte=end)
    accessory_returns = Return.objects.filter(
        shop=shop,
        return_type=Return.RETURN_ACCESSORY,
        created_at__gte=start,
        created_at__lte=end,
    )
    accessory_profit = _total(accessory_sales, 'profit')
    accessory_profit -= (
        _total(accessory_returns, 'total_amount') - _total(accessory_returns, 'cost_amount')
    )

    repairs = Repair.objects.filter(shop=shop, received_at__gte=start, received_at__lte=end)
    maintenance_profit = _total(
        repairs.exclude(service_type='software'),
        'profit',
    )
    software_profit = _total(
        repairs.filter(service_type='software'),
        'profit',
    )

    expenses = _total(
        Expense.objects.filter(shop=shop, created_at__gte=start, created_at__lte=end),
        'amount',
    )
    purchases = _total(
        Purchase.objects.filter(shop=shop, created_at__gte=start, created_at__lte=end),
        'paid_amount',
    )

    return {
        'phone_profit': phone_profit,
        'accessory_profit': accessory_profit,
        'maintenance_profit': maintenance_profit,
        'software_profit': software_profit,
        'total_profit': phone_profit + accessory_profit + maintenance_profit + software_profit,
        'expenses': expenses,
        'purchases': purchases,
    }


def independent_financial_state(shop):
    account = IndependentFinanceAccount.objects.filter(shop=shop).first()
    if account is None:
        account = get_independent_account(shop)

    movements = IndependentMovement.objects.filter(shop=shop)

    phone_profit = _total(Sale.objects.filter(shop=shop), 'profit')
    phone_returns = Return.objects.filter(shop=shop, return_type=Return.RETURN_PRODUCT)
    phone_profit -= _total(phone_returns, 'total_amount') - _total(phone_returns, 'cost_amount')

    accessory_profit = _total(AccessorySale.objects.filter(shop=shop), 'profit')
    accessory_returns = Return.objects.filter(shop=shop, return_type=Return.RETURN_ACCESSORY)
    accessory_profit -= (
        _total(accessory_returns, 'total_amount') - _total(accessory_returns, 'cost_amount')
    )

    repairs = Repair.objects.filter(shop=shop)
    maintenance_profit = _total(repairs.exclude(service_type='software'), 'profit')
    software_profit = _total(repairs.filter(service_type='software'), 'profit')

    activity = {
        'phone_profit': max(phone_profit, ZERO),
        'accessory_profit': max(accessory_profit, ZERO),
        'maintenance_profit': max(maintenance_profit, ZERO),
        'software_profit': max(software_profit, ZERO),
    }

    capital = {
        'phone_capital': account.phone_capital_opening,
        'accessory_capital': account.accessory_capital_opening,
        'maintenance_capital': account.maintenance_capital_opening,
        'software_capital': account.software_capital_opening,
    }
    cash = account.cash_opening_balance

    for movement in movements:
        amount = movement.amount
        source = movement.source
        destination = movement.destination

        if source in activity and (
            movement.kind == IndependentMovement.BALANCE_TRANSFER
            or (
                movement.kind == IndependentMovement.PROFIT_DISTRIBUTION
                and destination != 'available_profit'
            )
        ):
            activity[source] = max(activity[source] - amount, ZERO)

        if movement.kind == IndependentMovement.BALANCE_TRANSFER:
            if destination in activity:
                activity[destination] += amount
        cash = _apply_capital_and_cash_movement(capital, cash, movement)

    deficits = {}
    for capital_name, deficit_name in [
        ('phone_capital', 'phone_deficit'),
        ('accessory_capital', 'accessory_deficit'),
        ('maintenance_capital', 'maintenance_deficit'),
        ('software_capital', 'software_deficit'),
    ]:
        withdrawals = _total(
            movements.filter(kind=IndependentMovement.CAPITAL_WITHDRAWAL, source=capital_name),
            'amount',
        )
        returns = _total(
            movements.filter(kind=IndependentMovement.CAPITAL_REPAYMENT, destination=capital_name),
            'amount',
        )
        deficits[deficit_name] = max(withdrawals - returns, ZERO)

    distributed_expense_ids = movements.filter(
        kind=IndependentMovement.PROFIT_DISTRIBUTION,
        destination='expense',
        expense__isnull=False,
    ).values_list('expense_id', flat=True)
    expenses = _total(
        Expense.objects.filter(shop=shop).exclude(pk__in=distributed_expense_ids),
        'amount',
    )
    personal_withdrawals = movements.filter(
        kind=IndependentMovement.PERSONAL_WITHDRAWAL,
        source='available_profit',
    ).aggregate(total=Sum('amount'))['total'] or ZERO
    independent_expenses = movements.filter(
        kind=IndependentMovement.EXPENSE,
        source='available_profit',
    ).aggregate(total=Sum('amount'))['total'] or ZERO
    available_profit_transfers = movements.filter(
        source='available_profit',
        kind=IndependentMovement.BALANCE_TRANSFER,
    ).aggregate(total=Sum('amount'))['total'] or ZERO
    legacy_profit_withdrawals = _total(
        OwnerWithdrawal.objects.filter(shop=shop, source=OwnerWithdrawal.PROFIT),
        'amount',
    )
    profit_available = max(
        sum(activity.values(), ZERO)
        - expenses
        - personal_withdrawals
        - independent_expenses
        - available_profit_transfers,
        ZERO,
    )
    profit_available = max(profit_available - legacy_profit_withdrawals, ZERO)

    return {
        'account': account,
        **{name: max(value, ZERO) for name, value in capital.items()},
        **deficits,
        'profit_available': profit_available,
        'available_profit': profit_available,
        'cash': max(cash, ZERO),
        **activity,
    }


def validate_independent_movement(shop, kind, source, destination, amount):
    state = independent_financial_state(shop)
    amount = Decimal(amount)
    errors = []

    if amount <= 0:
        errors.append('المبلغ يجب أن يكون أكبر من صفر.')
        return errors

    if kind == IndependentMovement.PERSONAL_WITHDRAWAL:
        if amount > state['profit_available']:
            errors.append('السحب يتجاوز الأرباح المتاحة.')
        if amount > state['cash']:
            errors.append('السحب يتجاوز رصيد الصندوق المتاح.')
    elif kind == IndependentMovement.CAPITAL_WITHDRAWAL:
        if source not in {
            'phone_capital',
            'accessory_capital',
            'maintenance_capital',
            'software_capital',
        }:
            errors.append('اختر رأس المال كمصدر للسحب.')
        else:
            available = state[source]
            if amount > available:
                errors.append('السحب يتجاوز رصيد رأس المال المتاح.')
        if amount > state['cash']:
            errors.append('السحب يتجاوز رصيد الصندوق المتاح.')
    elif kind == IndependentMovement.EXPENSE:
        if amount > state['profit_available']:
            errors.append('المصروف يتجاوز الأرباح المتاحة.')
        if amount > state['cash']:
            errors.append('المصروف يتجاوز رصيد الصندوق المتاح.')
    elif kind == IndependentMovement.GOODS_REINVESTMENT:
        if destination not in {'phone_capital', 'accessory_capital'}:
            errors.append('اختر رأس مال الجوالات أو الإكسسوارات كوجهة للشراء.')
        if amount > state['cash']:
            errors.append('الشراء يتجاوز رصيد الصندوق المتاح.')
    elif kind == IndependentMovement.CAPITAL_REPAYMENT:
        capital_deficits = {
            'phone_capital': 'phone_deficit',
            'accessory_capital': 'accessory_deficit',
            'maintenance_capital': 'maintenance_deficit',
            'software_capital': 'software_deficit',
        }
        deficit_name = capital_deficits.get(destination)
        if deficit_name is None:
            errors.append('اختر رأس المال المراد تعويضه.')
        elif amount > state[deficit_name]:
            errors.append('المبلغ أكبر من العجز المطلوب تعويضه في رأس المال.')
        if amount > state['cash']:
            errors.append('التعويض يتجاوز رصيد الصندوق المتاح.')
    elif kind == IndependentMovement.BALANCE_TRANSFER:
        if source not in state:
            errors.append('المصدر غير معروف.')
        elif source in {
            'phone_profit',
            'accessory_profit',
            'maintenance_profit',
            'software_profit',
            'available_profit',
            'phone_capital',
            'accessory_capital',
            'maintenance_capital',
            'software_capital',
        }:
            if amount > state[source]:
                errors.append('التحويل يتجاوز الرصيد المتاح للمصدر.')
        if destination not in state and destination not in {'cash', 'personal', 'expense', 'goods_purchase'}:
            errors.append('الوجهة غير معروفة.')
    elif kind == IndependentMovement.CAPITAL_ADDITION:
        if destination not in {
            'phone_capital',
            'accessory_capital',
            'maintenance_capital',
            'software_capital',
        }:
            errors.append('اختر رأس المال كوجهة للإضافة.')
    return errors


def record_profit_distribution(
    *,
    shop,
    source,
    destination,
    amount,
    reason,
    occurred_at,
    external_ref,
    created_by=None,
):
    amount = Decimal(amount)
    if amount <= 0:
        raise ValidationError('المبلغ يجب أن يكون أكبر من صفر.')
    if source not in dict(IndependentMovement.PROFIT_SOURCE_CHOICES):
        raise ValidationError('مصدر الربح غير معروف.')
    if destination not in dict(IndependentMovement.PROFIT_DISTRIBUTION_DESTINATIONS):
        raise ValidationError('وجهة المبلغ غير معروفة.')

    account = get_independent_account(shop)
    with transaction.atomic():
        IndependentFinanceAccount.objects.select_for_update().get(pk=account.pk)
        existing = IndependentMovement.objects.filter(
            shop=shop,
            external_ref=external_ref,
        ).first()
        if existing:
            return existing, False

        state = independent_financial_state(shop)
        if amount > state[source]:
            raise ValidationError(
                f'المبلغ يتجاوز ربح النشاط المتاح ({state[source]:.2f}).'
            )
        if amount > state['profit_available']:
            raise ValidationError(
                f'المبلغ يتجاوز إجمالي الأرباح المتاحة ({state["profit_available"]:.2f}).'
            )
        cash_available = financial_balances(shop)['cash']
        if destination in {'expense', 'personal'} and amount > cash_available:
            raise ValidationError(
                f'المبلغ يتجاوز رصيد الصندوق المتاح ({cash_available:.2f}).'
            )

        movement = IndependentMovement.objects.create(
            shop=shop,
            kind=IndependentMovement.PROFIT_DISTRIBUTION,
            source=source,
            destination=destination,
            amount=amount,
            occurred_at=occurred_at,
            note=reason,
            external_ref=external_ref,
            created_by=created_by,
        )

        if destination == 'expense':
            source_label = dict(IndependentMovement.PROFIT_SOURCE_CHOICES)[source]
            expense = Expense.objects.create(
                shop=shop,
                name=f'مصروف من أرباح {source_label}',
                expense_type=Expense.EXPENSE_GENERAL,
                amount=amount,
                notes=reason,
            )
            Expense.objects.filter(pk=expense.pk).update(created_at=occurred_at)
            movement.expense = expense
            movement.save(update_fields=['expense'])

        if destination in {'expense', 'personal'}:
            record_cash_movement(
                shop=shop,
                source_key=f'profit-distribution:{movement.pk}',
                kind='expense' if destination == 'expense' else 'withdrawal',
                direction=CashMovement.OUT,
                amount=amount,
                note=reason,
            )
        return movement, True


def independent_month_snapshot(shop, year, month):
    profit = monthly_activity_profit(shop, year, month)
    state = independent_financial_state(shop)
    start, end = _month_range(year, month)
    movements = IndependentMovement.objects.filter(
        shop=shop,
        occurred_at__gte=start,
        occurred_at__lte=end,
    )
    movement_total = _total(movements, 'amount')

    account = state['account']
    capital_names = [
        'phone_capital',
        'accessory_capital',
        'maintenance_capital',
        'software_capital',
    ]
    opening_capital = {
        'phone_capital': account.phone_capital_opening,
        'accessory_capital': account.accessory_capital_opening,
        'maintenance_capital': account.maintenance_capital_opening,
        'software_capital': account.software_capital_opening,
    }
    opening_cash = account.cash_opening_balance
    for movement in IndependentMovement.objects.filter(shop=shop, occurred_at__lt=start):
        opening_cash = _apply_capital_and_cash_movement(
            opening_capital,
            opening_cash,
            movement,
        )

    ending_capital = opening_capital.copy()
    ending_cash = opening_cash
    for movement in movements:
        ending_cash = _apply_capital_and_cash_movement(
            ending_capital,
            ending_cash,
            movement,
        )

    snapshot = {
        'period': f'{year}-{month:02d}',
        'phone_profit': str(profit['phone_profit']),
        'accessory_profit': str(profit['accessory_profit']),
        'maintenance_profit': str(profit['maintenance_profit']),
        'software_profit': str(profit['software_profit']),
        'total_profit': str(profit['total_profit']),
        'expenses': str(profit['expenses']),
        'purchases': str(profit['purchases']),
        'opening_cash': str(max(opening_cash, ZERO)),
        'ending_cash': str(max(ending_cash, ZERO)),
        'profit_available': str(state['profit_available']),
        'cash': str(state['cash']),
        'movement_total': str(movement_total),
    }
    for capital_name in capital_names:
        snapshot[capital_name] = str(state[capital_name])
        snapshot[f'opening_{capital_name}'] = str(max(opening_capital[capital_name], ZERO))
        snapshot[f'ending_{capital_name}'] = str(max(ending_capital[capital_name], ZERO))
    for deficit_name in [
        'phone_deficit',
        'accessory_deficit',
        'maintenance_deficit',
        'software_deficit',
    ]:
        snapshot[deficit_name] = str(state[deficit_name])
    return snapshot


def generate_independent_excel(shop, year, month):
    snapshot = independent_month_snapshot(shop, year, month)
    start, end = _month_range(year, month)
    movements = IndependentMovement.objects.filter(
        shop=shop,
        occurred_at__gte=start,
        occurred_at__lte=end,
    ).select_related('created_by')

    workbook = Workbook()
    summary = workbook.active
    summary.title = 'ملخص الشهر'
    summary.append(['تقرير الأرصدة والسحوبات', snapshot['period']])
    summary.append(['البند', 'القيمة'])
    for key, label in [
        ('phone_profit', 'أرباح الجوالات'),
        ('accessory_profit', 'أرباح الإكسسوارات'),
        ('maintenance_profit', 'أرباح الصيانة'),
        ('software_profit', 'أرباح البرمجة'),
        ('total_profit', 'إجمالي الأرباح'),
        ('expenses', 'المصروفات الفعلية'),
        ('purchases', 'المشتريات وإعادة الاستثمار'),
        ('opening_phone_capital', 'بداية شهر: رأس مال الجوالات'),
        ('ending_phone_capital', 'نهاية شهر: رأس مال الجوالات'),
        ('opening_accessory_capital', 'بداية شهر: رأس مال الإكسسوارات'),
        ('ending_accessory_capital', 'نهاية شهر: رأس مال الإكسسوارات'),
        ('opening_maintenance_capital', 'بداية شهر: رأس مال الصيانة'),
        ('ending_maintenance_capital', 'نهاية شهر: رأس مال الصيانة'),
        ('opening_software_capital', 'بداية شهر: رأس مال البرمجة'),
        ('ending_software_capital', 'نهاية شهر: رأس مال البرمجة'),
        ('opening_cash', 'بداية شهر: رصيد الصندوق'),
        ('ending_cash', 'نهاية شهر: رصيد الصندوق'),
        ('phone_capital', 'رأس مال الجوالات'),
        ('accessory_capital', 'رأس مال الإكسسوارات'),
        ('maintenance_capital', 'رأس مال الصيانة'),
        ('software_capital', 'رأس مال البرمجة'),
        ('profit_available', 'الأرباح المتاحة'),
        ('phone_deficit', 'تعويض رأس مال الجوالات'),
        ('accessory_deficit', 'تعويض رأس مال الإكسسوارات'),
        ('maintenance_deficit', 'تعويض رأس مال الصيانة'),
        ('software_deficit', 'تعويض رأس مال البرمجة'),
        ('cash', 'الصندوق'),
    ]:
        summary.append([label, snapshot[key]])

    movements_sheet = workbook.create_sheet('الحركات')
    movements_sheet.append(['التاريخ', 'التصنيف', 'المصدر', 'الوجهة', 'المبلغ', 'الملاحظة'])
    for movement in movements:
        movements_sheet.append([
            timezone.localtime(movement.occurred_at).strftime('%Y-%m-%d %H:%M'),
            dict(IndependentMovement.KIND_CHOICES).get(movement.kind, movement.kind),
            dict(IndependentMovement.BALANCE_CHOICES).get(movement.source, movement.source),
            dict(IndependentMovement.BALANCE_CHOICES).get(movement.destination, movement.destination),
            str(movement.amount),
            movement.note,
        ])

    profit_sheet = workbook.create_sheet('الأرباح')
    profit_sheet.append(['النشاط', 'الربح'])
    for key, label in [
        ('phone_profit', 'الجوالات'),
        ('accessory_profit', 'الإكسسوارات'),
        ('maintenance_profit', 'الصيانة'),
        ('software_profit', 'البرمجة'),
        ('total_profit', 'الإجمالي'),
    ]:
        profit_sheet.append([label, snapshot[key]])

    cash_sheet = workbook.create_sheet('حركة الأموال')
    cash_sheet.append(['من أين جاء المال', 'المبلغ'])
    cash_sheet.append(['رصيد الصندوق', snapshot['cash']])
    cash_sheet.append(['إجمالي حركات الشهر', snapshot['movement_total']])
    cash_sheet.append([])
    cash_sheet.append(['إلى أين ذهب المال', 'المبلغ'])
    cash_sheet.append(['المصروفات', snapshot['expenses']])
    cash_sheet.append(['المشتريات', snapshot['purchases']])

    for sheet in workbook.worksheets:
        sheet.freeze_panes = 'A2'
        sheet.sheet_view.rightToLeft = True
        for cell in sheet[1]:
            cell.fill = PatternFill('solid', fgColor='176B55')
            cell.font = Font(color='FFFFFF', bold=True)
            cell.alignment = Alignment(horizontal='center')
        for row in sheet.iter_rows():
            for cell in row:
                cell.alignment = Alignment(horizontal='right', vertical='center')

    output = BytesIO()
    workbook.save(output)
    return snapshot, output.getvalue()
