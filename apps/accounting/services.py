import calendar
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
import uuid

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Max, Prefetch, Sum
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from apps.accessories.models import AccessorySale
from apps.accessories.models import Accessory
from apps.customers.models import Customer
from apps.expenses.models import Expense
from apps.invoices.models import Invoice
from apps.products.models import Product
from apps.repairs.models import Repair
from apps.returns.models import Return
from apps.sales.models import Sale
from apps.suppliers.models import Purchase, Supplier
from apps.tenants.models import Shop

from .models import Account, AccountingProfile, JournalEntry, JournalLine, MonthlyFinanceReport, PartyPayment, StockAdjustment

ZERO = Decimal('0.00')
CENT = Decimal('0.01')

ACCOUNT_DEFINITIONS = (
    ('1000', 'cash', 'الصندوق النقدي', Account.Type.ASSET, Account.Side.DEBIT, Account.Activity.GENERAL, Account.Liquidity.CASH),
    ('1010', 'bank', 'الحساب البنكي', Account.Type.ASSET, Account.Side.DEBIT, Account.Activity.GENERAL, Account.Liquidity.BANK),
    ('1100', 'receivables', 'ذمم العملاء', Account.Type.ASSET, Account.Side.DEBIT, Account.Activity.GENERAL, ''),
    ('1200', 'inventory_phones', 'مخزون الجوالات', Account.Type.ASSET, Account.Side.DEBIT, Account.Activity.PHONES, ''),
    ('1210', 'inventory_accessories', 'مخزون الإكسسوارات', Account.Type.ASSET, Account.Side.DEBIT, Account.Activity.ACCESSORIES, ''),
    ('2000', 'payables', 'ذمم الموردين', Account.Type.LIABILITY, Account.Side.CREDIT, Account.Activity.GENERAL, ''),
    ('3000', 'capital_phones', 'رأس مال الجوالات', Account.Type.EQUITY, Account.Side.CREDIT, Account.Activity.PHONES, ''),
    ('3010', 'capital_accessories', 'رأس مال الإكسسوارات', Account.Type.EQUITY, Account.Side.CREDIT, Account.Activity.ACCESSORIES, ''),
    ('3020', 'capital_draw_phones', 'عجز رأس مال الجوالات', Account.Type.EQUITY, Account.Side.DEBIT, Account.Activity.PHONES, ''),
    ('3021', 'capital_draw_accessories', 'عجز رأس مال الإكسسوارات', Account.Type.EQUITY, Account.Side.DEBIT, Account.Activity.ACCESSORIES, ''),
    ('3030', 'profit_drawings', 'مسحوبات الأرباح', Account.Type.EQUITY, Account.Side.DEBIT, Account.Activity.GENERAL, ''),
    ('3031', 'profit_reinvestment', 'أرباح معادة إلى رأس المال', Account.Type.EQUITY, Account.Side.DEBIT, Account.Activity.GENERAL, ''),
    ('3032', 'profit_draw_phones', 'مسحوبات أرباح الجوالات', Account.Type.EQUITY, Account.Side.DEBIT, Account.Activity.PHONES, ''),
    ('3033', 'profit_draw_accessories', 'مسحوبات أرباح الإكسسوارات', Account.Type.EQUITY, Account.Side.DEBIT, Account.Activity.ACCESSORIES, ''),
    ('3034', 'profit_reinvestment_phones', 'أرباح الجوالات المعادة إلى رأس المال', Account.Type.EQUITY, Account.Side.DEBIT, Account.Activity.PHONES, ''),
    ('3035', 'profit_reinvestment_accessories', 'أرباح الإكسسوارات المعادة إلى رأس المال', Account.Type.EQUITY, Account.Side.DEBIT, Account.Activity.ACCESSORIES, ''),
    ('3040', 'opening_adjustment', 'تسوية الأرصدة الافتتاحية', Account.Type.EQUITY, Account.Side.CREDIT, Account.Activity.GENERAL, ''),
    ('4000', 'revenue_phones', 'إيرادات الجوالات', Account.Type.REVENUE, Account.Side.CREDIT, Account.Activity.PHONES, ''),
    ('4010', 'revenue_accessories', 'إيرادات الإكسسوارات', Account.Type.REVENUE, Account.Side.CREDIT, Account.Activity.ACCESSORIES, ''),
    ('4020', 'revenue_maintenance', 'إيرادات الصيانة', Account.Type.REVENUE, Account.Side.CREDIT, Account.Activity.MAINTENANCE, ''),
    ('4030', 'revenue_software', 'إيرادات البرمجة', Account.Type.REVENUE, Account.Side.CREDIT, Account.Activity.SOFTWARE, ''),
    ('4090', 'revenue_other', 'إيرادات أخرى', Account.Type.REVENUE, Account.Side.CREDIT, Account.Activity.GENERAL, ''),
    ('4100', 'returns_phones', 'مرتجعات الجوالات', Account.Type.REVENUE, Account.Side.DEBIT, Account.Activity.PHONES, ''),
    ('4110', 'returns_accessories', 'مرتجعات الإكسسوارات', Account.Type.REVENUE, Account.Side.DEBIT, Account.Activity.ACCESSORIES, ''),
    ('4120', 'inventory_gain_phones', 'فروقات زيادة مخزون الجوالات', Account.Type.REVENUE, Account.Side.CREDIT, Account.Activity.PHONES, ''),
    ('4121', 'inventory_gain_accessories', 'فروقات زيادة مخزون الإكسسوارات', Account.Type.REVENUE, Account.Side.CREDIT, Account.Activity.ACCESSORIES, ''),
    ('5000', 'cogs_phones', 'تكلفة بضاعة الجوالات المباعة', Account.Type.EXPENSE, Account.Side.DEBIT, Account.Activity.PHONES, ''),
    ('5010', 'cogs_accessories', 'تكلفة بضاعة الإكسسوارات المباعة', Account.Type.EXPENSE, Account.Side.DEBIT, Account.Activity.ACCESSORIES, ''),
    ('5020', 'service_cost_maintenance', 'تكلفة خدمات الصيانة', Account.Type.EXPENSE, Account.Side.DEBIT, Account.Activity.MAINTENANCE, ''),
    ('5030', 'service_cost_software', 'تكلفة خدمات البرمجة', Account.Type.EXPENSE, Account.Side.DEBIT, Account.Activity.SOFTWARE, ''),
    ('5040', 'inventory_loss_phones', 'فروقات نقص مخزون الجوالات', Account.Type.EXPENSE, Account.Side.DEBIT, Account.Activity.PHONES, ''),
    ('5041', 'inventory_loss_accessories', 'فروقات نقص مخزون الإكسسوارات', Account.Type.EXPENSE, Account.Side.DEBIT, Account.Activity.ACCESSORIES, ''),
    ('2100', 'service_cost_payable', 'مستحقات تكلفة الخدمات', Account.Type.LIABILITY, Account.Side.CREDIT, Account.Activity.GENERAL, ''),
    ('6000', 'expenses_general', 'مصروفات تشغيلية', Account.Type.EXPENSE, Account.Side.DEBIT, Account.Activity.GENERAL, ''),
)

ACTIVITY_REVENUE_KEYS = {
    Account.Activity.PHONES: ('revenue_phones', 'returns_phones', 'inventory_gain_phones'),
    Account.Activity.ACCESSORIES: ('revenue_accessories', 'returns_accessories', 'inventory_gain_accessories'),
    Account.Activity.MAINTENANCE: ('revenue_maintenance',),
    Account.Activity.SOFTWARE: ('revenue_software',),
}
ACTIVITY_COST_KEYS = {
    Account.Activity.PHONES: ('cogs_phones', 'inventory_loss_phones'),
    Account.Activity.ACCESSORIES: ('cogs_accessories', 'inventory_loss_accessories'),
    Account.Activity.MAINTENANCE: ('service_cost_maintenance',),
    Account.Activity.SOFTWARE: ('service_cost_software',),
}


def _money(value):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValidationError('المبلغ غير صالح.')
        amount = amount.quantize(CENT)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError('المبلغ غير صالح.') from exc
    if amount.adjusted() > 13:
        raise ValidationError('المبلغ يتجاوز الحد المسموح.')
    return amount


def ensure_chart_of_accounts(shop):
    accounts = {}
    with transaction.atomic():
        for code, key, name, account_type, normal_side, activity, liquidity in ACCOUNT_DEFINITIONS:
            account, _ = Account.objects.get_or_create(
                shop=shop,
                system_key=key,
                defaults={
                    'code': code,
                    'name': name,
                    'account_type': account_type,
                    'normal_side': normal_side,
                    'activity': activity,
                    'liquidity': liquidity,
                    'is_system': True,
                },
            )
            accounts[key] = account
        AccountingProfile.objects.get_or_create(shop=shop)
    return accounts


def _account(shop, value, accounts=None):
    accounts = accounts or ensure_chart_of_accounts(shop)
    if isinstance(value, Account):
        account = value
    else:
        account = accounts.get(value)
        if account is None:
            account = Account.objects.filter(shop=shop, system_key=value, is_active=True).first()
    if account is None or account.shop_id != shop.pk or not account.is_active:
        raise ValidationError('الحساب غير متاح لهذا المحل.')
    return account


def _normalized_lines(shop, lines, accounts):
    result = []
    debit_total = ZERO
    credit_total = ZERO
    for line in lines:
        debit = _money(line.get('debit', ZERO))
        credit = _money(line.get('credit', ZERO))
        if (debit > ZERO) == (credit > ZERO):
            raise ValidationError('يجب أن يحتوي كل سطر على مبلغ مدين أو دائن واحد فقط.')
        account = _account(shop, line.get('account'), accounts)
        customer = line.get('customer')
        supplier = line.get('supplier')
        if customer and (not isinstance(customer, Customer) or customer.shop_id != shop.pk):
            raise ValidationError('العميل لا يتبع المحل المحدد.')
        if supplier and (not isinstance(supplier, Supplier) or supplier.shop_id != shop.pk):
            raise ValidationError('المورد لا يتبع المحل المحدد.')
        if customer and supplier:
            raise ValidationError('لا يمكن ربط السطر بعميل ومورد في الوقت نفسه.')
        result.append({
            'shop': shop,
            'account': account,
            'activity': line.get('activity') or account.activity,
            'debit': debit,
            'credit': credit,
            'customer': customer,
            'supplier': supplier,
            'memo': line.get('memo', ''),
        })
        debit_total += debit
        credit_total += credit
    if len(result) < 2:
        raise ValidationError('يتطلب القيد سطرين على الأقل.')
    if debit_total != credit_total:
        raise ValidationError('القيد غير متوازن: مجموع المدين لا يساوي مجموع الدائن.')
    return result


def _line_signature(lines):
    return sorted(
        [
            (
                line['account_id'],
                line['activity'],
                line['debit'],
                line['credit'],
                line['customer_id'],
                line['supplier_id'],
                line['memo'],
            )
            for line in lines
        ],
        key=repr,
    )


def post_journal(
    *,
    shop,
    source_key,
    description,
    lines,
    created_by=None,
    occurred_at=None,
    reversal_of=None,
):
    if not source_key or len(source_key) > 140:
        raise ValidationError('مرجع العملية مفقود أو طويل أكثر من اللازم.')
    occurred_at = occurred_at or timezone.now()
    if is_period_closed(shop, occurred_at.date() if hasattr(occurred_at, 'date') else occurred_at):
        raise ValidationError('هذا الشهر مغلق ومؤرشف؛ لا يمكن تسجيل أو تعديل عمليات فيه.')
    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        accounts = ensure_chart_of_accounts(shop)
        normalized = _normalized_lines(shop, lines, accounts)
        existing = JournalEntry.objects.filter(shop=shop, source_key=source_key).first()
        if existing:
            persisted = list(existing.lines.order_by('pk').values(
                'account_id', 'activity', 'debit', 'credit',
                'customer_id', 'supplier_id', 'memo',
            ))
            requested = [
                {
                    'account_id': line['account'].pk,
                    'activity': line['activity'],
                    'debit': line['debit'],
                    'credit': line['credit'],
                    'customer_id': line['customer'].pk if line['customer'] else None,
                    'supplier_id': line['supplier'].pk if line['supplier'] else None,
                    'memo': line['memo'],
                }
                for line in normalized
            ]
            if _line_signature(persisted) != _line_signature(requested):
                raise ValidationError('مرجع العملية مستخدم مسبقًا لقيد مختلف.')
            return existing, False

        number = (JournalEntry.objects.filter(shop=shop).aggregate(maximum=Max('number'))['maximum'] or 0) + 1
        entry = JournalEntry.objects.create(
            shop=shop,
            number=number,
            source_key=source_key,
            description=description[:255],
            occurred_at=occurred_at,
            status=JournalEntry.Status.DRAFT,
            reversal_of=reversal_of,
            created_by=created_by,
        )
        JournalLine.objects.bulk_create([
            JournalLine(entry=entry, **line)
            for line in normalized
        ])
        entry.status = JournalEntry.Status.POSTED
        entry.save(update_fields=('status',))
        return entry, True


def reverse_journal_entry(*, entry, created_by=None, reason='تصحيح العملية'):
    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=entry.shop_id)
        original = JournalEntry.objects.select_for_update().get(pk=entry.pk, shop_id=entry.shop_id)
        if original.status != JournalEntry.Status.POSTED:
            raise ValidationError('لا يمكن عكس قيد غير مرحّل.')
        if original.reversals.filter(status=JournalEntry.Status.POSTED).exists():
            raise ValidationError('سبق عكس هذا القيد.')
        lines = [
            {
                'account': line.account,
                'activity': line.activity,
                'debit': line.credit,
                'credit': line.debit,
                'customer': line.customer,
                'supplier': line.supplier,
                'memo': line.memo,
            }
            for line in original.lines.select_related('account', 'customer', 'supplier')
        ]
        return post_journal(
            shop=original.shop,
            source_key=f'reversal:{original.source_key}',
            description=f'عكس القيد {original.number}: {reason}'[:255],
            lines=lines,
            created_by=created_by,
            reversal_of=original,
        )


def _append(lines, account, *, debit=ZERO, credit=ZERO, activity=None, customer=None, supplier=None, memo=''):
    debit = _money(debit)
    credit = _money(credit)
    if debit == ZERO and credit == ZERO:
        return
    lines.append({
        'account': account,
        'debit': debit,
        'credit': credit,
        'activity': activity,
        'customer': customer,
        'supplier': supplier,
        'memo': memo,
    })


def _existing_manual_entry(shop, source_key):
    return JournalEntry.objects.filter(
        shop=shop,
        source_key=source_key,
        status=JournalEntry.Status.POSTED,
    ).prefetch_related('lines__account').first()


def post_sale(
    *,
    shop,
    source_key,
    activity,
    total,
    cost,
    paid,
    customer=None,
    created_by=None,
    occurred_at=None,
):
    total, cost, paid = _money(total), _money(cost), _money(paid)
    if total <= ZERO or cost < ZERO or paid < ZERO or paid > total:
        raise ValidationError('مبالغ البيع غير صحيحة.')
    if activity not in {
        Account.Activity.PHONES,
        Account.Activity.ACCESSORIES,
    }:
        raise ValidationError('نشاط البيع غير مدعوم.')
    accounts = ensure_chart_of_accounts(shop)
    stock_key = 'inventory_phones' if activity == Account.Activity.PHONES else 'inventory_accessories'
    cogs_key = 'cogs_phones' if activity == Account.Activity.PHONES else 'cogs_accessories'
    revenue_key = 'revenue_phones' if activity == Account.Activity.PHONES else 'revenue_accessories'
    lines = []
    _append(lines, accounts['cash'], debit=paid, memo='تحصيل البيع')
    _append(lines, accounts['receivables'], debit=total - paid, customer=customer, memo='المتبقي على العميل')
    _append(lines, accounts[revenue_key], credit=total, activity=activity, memo='إيراد البيع')
    _append(lines, accounts[cogs_key], debit=cost, activity=activity, memo='تكلفة البضاعة المباعة')
    _append(lines, accounts[stock_key], credit=cost, activity=activity, memo='إخراج من المخزون')
    return post_journal(
        shop=shop,
        source_key=source_key,
        description='بيع جوال' if activity == Account.Activity.PHONES else 'بيع إكسسوار',
        lines=lines,
        created_by=created_by,
        occurred_at=occurred_at,
    )


def post_standalone_invoice(*, shop, invoice, created_by=None):
    total = _money(invoice.total_amount)
    paid = _money(invoice.paid_amount)
    if total <= ZERO or paid < ZERO or paid > total:
        raise ValidationError('مبالغ الفاتورة غير صحيحة.')
    accounts = ensure_chart_of_accounts(shop)
    lines = []
    _append(lines, accounts['cash'], debit=paid, memo='تحصيل الفاتورة')
    _append(
        lines,
        accounts['receivables'],
        debit=total - paid,
        customer=invoice.customer,
        memo='المتبقي على العميل',
    )
    _append(lines, accounts['revenue_other'], credit=total, memo='إيراد الفاتورة')
    return post_journal(
        shop=shop,
        source_key=f'standalone-invoice:{invoice.pk}',
        description=f'فاتورة بيع رقم {invoice.invoice_number}',
        lines=lines,
        created_by=created_by,
        occurred_at=invoice.created_at,
    )


def post_purchase(*, shop, purchase, created_by=None):
    items = list(purchase.items.select_related('product', 'accessory'))
    phone_total = sum(
        (item.total_cost for item in items if item.product_id),
        ZERO,
    )
    accessory_total = sum(
        (item.total_cost for item in items if item.accessory_id),
        ZERO,
    )
    total = _money(phone_total + accessory_total)
    paid = _money(purchase.paid_amount)
    if total <= ZERO or paid < ZERO or paid > total:
        raise ValidationError('مبالغ المشتريات غير صحيحة.')
    accounts = ensure_chart_of_accounts(shop)
    lines = []
    _append(lines, accounts['inventory_phones'], debit=phone_total, activity=Account.Activity.PHONES)
    _append(lines, accounts['inventory_accessories'], debit=accessory_total, activity=Account.Activity.ACCESSORIES)
    _append(lines, accounts['cash'], credit=paid, memo='المدفوع للمورد')
    _append(
        lines,
        accounts['payables'],
        credit=total - paid,
        supplier=purchase.supplier,
        memo='المستحق للمورد',
    )
    return post_journal(
        shop=shop,
        source_key=f'purchase:{purchase.pk}',
        description=f'شراء من {purchase.supplier.name}',
        lines=lines,
        created_by=created_by,
        occurred_at=purchase.created_at,
    )


def post_stock_adjustment(
    *,
    shop,
    item_type,
    item_id,
    item_name,
    quantity_before,
    quantity_after,
    unit_cost,
    created_by=None,
    reason='',
    request_id=None,
):
    if item_type == StockAdjustment.ItemType.PHONES:
        activity = Account.Activity.PHONES
        inventory_key = 'inventory_phones'
        gain_key = 'inventory_gain_phones'
        loss_key = 'inventory_loss_phones'
    elif item_type == StockAdjustment.ItemType.ACCESSORIES:
        activity = Account.Activity.ACCESSORIES
        inventory_key = 'inventory_accessories'
        gain_key = 'inventory_gain_accessories'
        loss_key = 'inventory_loss_accessories'
    else:
        raise ValidationError('نوع صنف المخزون غير معروف.')

    try:
        quantity_before = int(quantity_before)
        quantity_after = int(quantity_after)
        item_id = int(item_id)
    except (TypeError, ValueError) as exc:
        raise ValidationError('بيانات تسوية المخزون غير صحيحة.') from exc
    if min(quantity_before, quantity_after, item_id) < 0 or item_id == 0:
        raise ValidationError('بيانات تسوية المخزون غير صحيحة.')

    quantity_delta = quantity_after - quantity_before
    if quantity_delta == 0:
        return None, False

    unit_cost = _money(unit_cost)
    if unit_cost < ZERO:
        raise ValidationError('تكلفة الصنف لا يمكن أن تكون سالبة.')

    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        profile = AccountingProfile.objects.select_for_update().filter(shop=shop).first()
        if profile is None or profile.opening_entry_id is None:
            return None, False

        request_id = request_id or uuid.uuid4()
        existing = StockAdjustment.objects.filter(shop=shop, request_id=request_id).first()
        if existing:
            expected = (
                item_type,
                item_id,
                quantity_before,
                quantity_after,
                unit_cost,
            )
            actual = (
                existing.item_type,
                existing.item_id,
                existing.quantity_before,
                existing.quantity_after,
                existing.unit_cost,
            )
            if actual != expected:
                raise ValidationError('مرجع تسوية المخزون مستخدم لعملية مختلفة.')
            return existing, False

        value = _money(abs(quantity_delta) * unit_cost)
        request_key = f'stock-adjustment:{request_id}'
        entry = None
        if value > ZERO:
            accounts = ensure_chart_of_accounts(shop)
            lines = []
            if quantity_delta > 0:
                _append(lines, accounts[inventory_key], debit=value, activity=activity)
                _append(lines, accounts[gain_key], credit=value, activity=activity)
            else:
                _append(lines, accounts[loss_key], debit=value, activity=activity)
                _append(lines, accounts[inventory_key], credit=value, activity=activity)
            entry, _ = post_journal(
                shop=shop,
                source_key=request_key,
                description=f'تسوية مخزون {item_name}'[:255],
                lines=lines,
                created_by=created_by,
            )

        adjustment = StockAdjustment.objects.create(
            shop=shop,
            request_id=request_id,
            item_type=item_type,
            item_id=item_id,
            item_name=str(item_name)[:200],
            quantity_before=quantity_before,
            quantity_after=quantity_after,
            quantity_delta=quantity_delta,
            unit_cost=unit_cost,
            value_delta=value if quantity_delta > 0 else -value,
            reason=(reason or 'تعديل يدوي للكمية')[:255],
            entry=entry,
            created_by=created_by,
        )
        return adjustment, True


def post_return(*, shop, returned, created_by=None):
    activity = (
        Account.Activity.PHONES
        if returned.return_type == Return.RETURN_PRODUCT
        else Account.Activity.ACCESSORIES
    )
    accounts = ensure_chart_of_accounts(shop)
    revenue_key = 'returns_phones' if activity == Account.Activity.PHONES else 'returns_accessories'
    stock_key = 'inventory_phones' if activity == Account.Activity.PHONES else 'inventory_accessories'
    cogs_key = 'cogs_phones' if activity == Account.Activity.PHONES else 'cogs_accessories'
    if returned.invoice_id:
        customer = returned.invoice.customer
    elif returned.accessory_sale_id:
        customer = returned.accessory_sale.customer
    else:
        customer = None
    lines = []
    _append(lines, accounts[revenue_key], debit=returned.total_amount, activity=activity, memo='عكس إيراد المرتجع')
    _append(lines, accounts['cash'], credit=returned.cash_refund, memo='المبلغ المسترد نقدًا')
    _append(lines, accounts['receivables'], credit=returned.credit_adjustment, customer=customer, memo='تخفيض ذمة العميل')
    _append(lines, accounts[stock_key], debit=returned.cost_amount, activity=activity, memo='إعادة المخزون')
    _append(lines, accounts[cogs_key], credit=returned.cost_amount, activity=activity, memo='عكس تكلفة البضاعة')
    return post_journal(
        shop=shop,
        source_key=f'return:{returned.pk}',
        description=f'مرتجع بيع رقم {returned.pk}',
        lines=lines,
        created_by=created_by,
        occurred_at=returned.created_at,
    )


def post_repair(*, shop, repair, created_by=None, source_key=None):
    activity = (
        Account.Activity.SOFTWARE
        if repair.service_type == 'software'
        else Account.Activity.MAINTENANCE
    )
    revenue_key = 'revenue_software' if activity == Account.Activity.SOFTWARE else 'revenue_maintenance'
    cost_key = 'service_cost_software' if activity == Account.Activity.SOFTWARE else 'service_cost_maintenance'
    accounts = ensure_chart_of_accounts(shop)
    paid = _money(repair.paid_amount)
    total = _money(repair.total_amount)
    cost = _money(repair.repair_cost)
    if paid > total or cost < ZERO:
        raise ValidationError('مبالغ الخدمة غير صحيحة.')
    lines = []
    _append(lines, accounts['cash'], debit=paid, memo='تحصيل الخدمة')
    _append(lines, accounts['receivables'], debit=total - paid, customer=repair.customer, memo='المتبقي على العميل')
    _append(lines, accounts[revenue_key], credit=total, activity=activity, memo='إيراد الخدمة')
    _append(lines, accounts[cost_key], debit=cost, activity=activity, memo='تكلفة قطع الخدمة')
    _append(lines, accounts['service_cost_payable'], credit=cost, memo='مستحق تكلفة قطع الخدمة')
    return post_journal(
        shop=shop,
        source_key=source_key or f'repair:{repair.pk}',
        description=f'إيراد خدمة {repair.device_model}',
        lines=lines,
        created_by=created_by,
        occurred_at=repair.received_at,
    )


def post_expense(*, shop, expense, created_by=None, source_key=None):
    amount = _money(expense.amount)
    if amount <= ZERO:
        raise ValidationError('قيمة المصروف يجب أن تكون أكبر من صفر.')
    payment_source = getattr(expense, 'payment_source', None) or 'cash'
    if payment_source not in {'cash', 'bank'}:
        raise ValidationError('مصدر الدفع غير صالح.')
    funding_source = getattr(expense, 'funding_source', None) or 'profits'
    if funding_source == 'capital_phones':
        debit_account = 'capital_draw_phones'
        activity = Account.Activity.PHONES
    elif funding_source == 'capital_accessories':
        debit_account = 'capital_draw_accessories'
        activity = Account.Activity.ACCESSORIES
    else:
        debit_account = 'expenses_general'
        activity = Account.Activity.GENERAL
    return post_journal(
        shop=shop,
        source_key=source_key or f'expense:{expense.pk}',
        description=f'مصروف: {expense.name}',
        lines=[
            {'account': debit_account, 'debit': amount, 'activity': activity, 'memo': expense.name},
            {'account': payment_source, 'credit': amount, 'memo': expense.name},
        ],
        created_by=created_by,
        occurred_at=expense.created_at,
    )


def post_service_cost_payment(*, shop, amount, source_account_key, request_key, created_by=None):
    amount = _money(amount)
    if amount <= ZERO:
        raise ValidationError('المبلغ يجب أن يكون أكبر من صفر.')
    if source_account_key not in {'cash', 'bank'}:
        raise ValidationError('حساب السداد غير صالح.')
    if not request_key or len(request_key) > 64:
        raise ValidationError('مرجع السداد غير صالح.')

    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        accounts = ensure_chart_of_accounts(shop)
        source_key = f'service-cost-payment:{request_key}'
        lines = [
            {
                'account': accounts['service_cost_payable'],
                'debit': amount,
                'memo': 'تسديد تكلفة قطع وخدمات',
            },
            {
                'account': accounts[source_account_key],
                'credit': amount,
                'memo': 'سداد تكلفة الخدمة',
            },
        ]
        if JournalEntry.objects.filter(shop=shop, source_key=source_key).exists():
            return post_journal(
                shop=shop,
                source_key=source_key,
                description='سداد تكلفة قطع وخدمات',
                lines=lines,
                created_by=created_by,
            )

        due = _account_balance(accounts['service_cost_payable'])
        if amount > due:
            raise ValidationError(f'المبلغ أكبر من مستحق تكلفة الخدمات. المتبقي {due:.2f}.')
        return post_journal(
            shop=shop,
            source_key=source_key,
            description='سداد تكلفة قطع وخدمات',
            lines=lines,
            created_by=created_by,
        )


def post_party_payment(*, shop, kind, party, amount, request_key, created_by=None):
    amount = _money(amount)
    if amount <= ZERO:
        raise ValidationError('المبلغ يجب أن يكون أكبر من صفر.')
    if not request_key or len(request_key) > 64:
        raise ValidationError('مرجع عملية الدفع غير صالح.')
    if kind not in {PartyPayment.Kind.CUSTOMER_RECEIPT, PartyPayment.Kind.SUPPLIER_PAYMENT}:
        raise ValidationError('نوع الدفعة غير معروف.')
    party_field = 'customer' if kind == PartyPayment.Kind.CUSTOMER_RECEIPT else 'supplier'
    if getattr(party, 'shop_id', None) != shop.pk:
        raise ValidationError('الطرف لا يتبع المحل.')

    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        existing = PartyPayment.objects.filter(shop=shop, external_ref=request_key).select_related('entry').first()
        if existing:
            if (
                existing.kind != kind
                or getattr(existing, f'{party_field}_id') != party.pk
                or existing.amount != amount
            ):
                raise ValidationError('مرجع الدفع مستخدم لعملية مختلفة.')
            return existing.entry, False

        allocations = []
        remaining_to_allocate = amount
        if kind == PartyPayment.Kind.CUSTOMER_RECEIPT:
            if not isinstance(party, Customer):
                raise ValidationError('يجب اختيار عميل للتحصيل.')
            documents = list(
                Invoice.objects.select_for_update()
                .filter(shop=shop, customer=party)
                .order_by('created_at', 'pk')
            )
            for invoice in documents:
                credits = Return.objects.filter(shop=shop, invoice=invoice).aggregate(
                    total=Sum('credit_adjustment'),
                )['total'] or ZERO
                due = max(_money(invoice.total_amount) - _money(invoice.paid_amount) - _money(credits), ZERO)
                applied = min(due, remaining_to_allocate)
                if applied:
                    invoice.paid_amount = _money(invoice.paid_amount) + applied
                    invoice.remaining_amount = max(
                        _money(invoice.total_amount) - invoice.paid_amount - _money(credits),
                        ZERO,
                    )
                    invoice.save(update_fields=('paid_amount', 'remaining_amount'))
                    allocations.append({'document': 'invoice', 'id': invoice.pk, 'amount': str(applied)})
                    remaining_to_allocate -= applied

            accessory_sales = list(
                AccessorySale.objects.select_for_update()
                .filter(shop=shop, customer=party, invoice__isnull=True)
                .order_by('created_at', 'pk')
            )
            for sale in accessory_sales:
                credits = Return.objects.filter(shop=shop, accessory_sale=sale).aggregate(
                    total=Sum('credit_adjustment'),
                )['total'] or ZERO
                due = max(_money(sale.total_sale) - _money(sale.paid_amount) - _money(credits), ZERO)
                applied = min(due, remaining_to_allocate)
                if applied:
                    sale.paid_amount = _money(sale.paid_amount) + applied
                    sale.remaining_amount = max(
                        _money(sale.total_sale) - sale.paid_amount - _money(credits),
                        ZERO,
                    )
                    sale.save(update_fields=('paid_amount', 'remaining_amount'))
                    allocations.append({'document': 'accessory_sale', 'id': sale.pk, 'amount': str(applied)})
                    remaining_to_allocate -= applied

            repairs = list(
                Repair.objects.select_for_update()
                .filter(shop=shop, customer=party, is_void=False)
                .order_by('received_at', 'pk')
            )
            for repair in repairs:
                due = max(_money(repair.total_amount) - _money(repair.paid_amount), ZERO)
                applied = min(due, remaining_to_allocate)
                if applied:
                    repair.paid_amount = _money(repair.paid_amount) + applied
                    repair.save(update_fields=('paid_amount', 'remaining_amount'))
                    allocations.append({'document': 'repair', 'id': repair.pk, 'amount': str(applied)})
                    remaining_to_allocate -= applied

            if remaining_to_allocate:
                raise ValidationError('مبلغ التحصيل أكبر من ديون هذا العميل.')

            lines = [
                {'account': 'cash', 'debit': amount, 'memo': 'تحصيل من عميل'},
                {
                    'account': 'receivables',
                    'credit': amount,
                    'customer': party,
                    'memo': 'تسوية ذمة العميل',
                },
            ]
        else:
            if not isinstance(party, Supplier):
                raise ValidationError('يجب اختيار مورد لسداد المبلغ.')
            purchases = list(
                Purchase.objects.select_for_update()
                .filter(shop=shop, supplier=party)
                .order_by('created_at', 'pk')
            )
            for purchase in purchases:
                due = max(_money(purchase.total_amount) - _money(purchase.paid_amount), ZERO)
                applied = min(due, remaining_to_allocate)
                if applied:
                    purchase.paid_amount = _money(purchase.paid_amount) + applied
                    purchase.remaining_amount = max(
                        _money(purchase.total_amount) - purchase.paid_amount,
                        ZERO,
                    )
                    purchase.save(update_fields=('paid_amount', 'remaining_amount'))
                    allocations.append({'document': 'purchase', 'id': purchase.pk, 'amount': str(applied)})
                    remaining_to_allocate -= applied

            if remaining_to_allocate:
                raise ValidationError('مبلغ السداد أكبر من مستحقات هذا المورد.')
            state = ledger_summary(shop)
            if amount > state['cash']:
                raise ValidationError('رصيد الصندوق لا يكفي لسداد المبلغ.')
            lines = [
                {
                    'account': 'payables',
                    'debit': amount,
                    'supplier': party,
                    'memo': 'تسوية مستحق المورد',
                },
                {'account': 'cash', 'credit': amount, 'memo': 'سداد للمورد'},
            ]

        entry, created = post_journal(
            shop=shop,
            source_key=f'party-payment:{request_key}',
            description='تحصيل من عميل' if kind == PartyPayment.Kind.CUSTOMER_RECEIPT else 'سداد لمورد',
            lines=lines,
            created_by=created_by,
        )
        payment = PartyPayment.objects.create(
            shop=shop,
            kind=kind,
            customer=party if kind == PartyPayment.Kind.CUSTOMER_RECEIPT else None,
            supplier=party if kind == PartyPayment.Kind.SUPPLIER_PAYMENT else None,
            entry=entry,
            external_ref=request_key,
            amount=amount,
            allocations=allocations,
            created_by=created_by,
        )
        return payment.entry, created


def _opening_receivables(shop):
    total = ZERO
    for invoice in Invoice.objects.filter(shop=shop).select_related('customer'):
        credit_adjustment = Return.objects.filter(
            shop=shop,
            invoice=invoice,
        ).aggregate(total=Sum('credit_adjustment'))['total'] or ZERO
        total += max(_money(invoice.remaining_amount) - _money(credit_adjustment), ZERO)

    accessory_sales = AccessorySale.objects.filter(shop=shop, invoice__isnull=True)
    for sale in accessory_sales:
        credit_adjustment = Return.objects.filter(
            shop=shop,
            accessory_sale=sale,
        ).aggregate(total=Sum('credit_adjustment'))['total'] or ZERO
        total += max(_money(sale.remaining_amount) - _money(credit_adjustment), ZERO)

    total += sum(
        (_money(value) for value in Repair.objects.filter(shop=shop, is_void=False).values_list('remaining_amount', flat=True)),
        ZERO,
    )
    return total


def initialize_opening_balances(
    *,
    shop,
    phone_capital,
    accessory_capital,
    cash,
    created_by=None,
    legacy_snapshot=None,
    legacy_reviewed_by=None,
):
    phone_capital = _money(phone_capital)
    accessory_capital = _money(accessory_capital)
    cash = _money(cash)
    if min(phone_capital, accessory_capital, cash) < ZERO:
        raise ValidationError('الأرصدة الافتتاحية لا يمكن أن تكون سالبة.')

    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        accounts = ensure_chart_of_accounts(shop)
        profile, _ = AccountingProfile.objects.select_for_update().get_or_create(shop=shop)
        if profile.opening_entry_id or JournalEntry.objects.filter(shop=shop, status=JournalEntry.Status.POSTED).exists():
            raise ValidationError('تم بدء الدفتر المحاسبي سابقًا؛ لا يمكن استبدال الأرصدة الافتتاحية.')

        phone_stock = sum(
            (_money(product.buy_price) * product.quantity for product in Product.objects.filter(shop=shop)),
            ZERO,
        )
        accessory_stock = sum(
            (_money(item.buy_price) * item.quantity for item in Accessory.objects.filter(shop=shop)),
            ZERO,
        )
        receivables = _opening_receivables(shop)
        payables = sum(
            (_money(value) for value in Purchase.objects.filter(shop=shop).values_list('remaining_amount', flat=True)),
            ZERO,
        )
        lines = []
        _append(lines, accounts['cash'], debit=cash)
        _append(lines, accounts['inventory_phones'], debit=phone_stock, activity=Account.Activity.PHONES)
        _append(lines, accounts['inventory_accessories'], debit=accessory_stock, activity=Account.Activity.ACCESSORIES)
        _append(lines, accounts['receivables'], debit=receivables)
        _append(lines, accounts['payables'], credit=payables)
        _append(lines, accounts['capital_phones'], credit=phone_capital, activity=Account.Activity.PHONES)
        _append(lines, accounts['capital_accessories'], credit=accessory_capital, activity=Account.Activity.ACCESSORIES)

        debits = sum((line.get('debit', ZERO) for line in lines), ZERO)
        credits = sum((line.get('credit', ZERO) for line in lines), ZERO)
        if debits == ZERO and credits == ZERO:
            raise ValidationError('أدخل رصيدًا افتتاحيًا واحدًا على الأقل لبدء الدفتر.')
        if debits > credits:
            _append(lines, accounts['opening_adjustment'], credit=debits - credits)
        elif credits > debits:
            _append(lines, accounts['opening_adjustment'], debit=credits - debits)

        entry, _ = post_journal(
            shop=shop,
            source_key='opening:ledger:v1',
            description='الأرصدة الافتتاحية عند بدء الدفتر المحاسبي',
            lines=lines,
            created_by=created_by,
        )
        profile.opening_entry = entry
        profile.initialized_at = timezone.now()
        update_fields = ['opening_entry', 'initialized_at', 'updated_at']
        if legacy_snapshot is not None:
            profile.legacy_snapshot = legacy_snapshot
            profile.legacy_reviewed_at = timezone.now()
            profile.legacy_reviewed_by = legacy_reviewed_by
            update_fields.extend(('legacy_snapshot', 'legacy_reviewed_at', 'legacy_reviewed_by'))
        profile.save(update_fields=update_fields)
        return entry


def _account_balance(account, *, start=None, end=None):
    lines = JournalLine.objects.filter(
        shop_id=account.shop_id,
        account=account,
        entry__status=JournalEntry.Status.POSTED,
    )
    if start:
        lines = lines.filter(entry__occurred_at__gte=start)
    if end:
        lines = lines.filter(entry__occurred_at__lte=end)
    totals = lines.aggregate(debit=Sum('debit'), credit=Sum('credit'))
    debit = totals['debit'] or ZERO
    credit = totals['credit'] or ZERO
    return debit - credit if account.normal_side == Account.Side.DEBIT else credit - debit


def _activity_profit(shop, activity, *, start=None, end=None):
    accounts = Account.objects.filter(shop=shop, is_active=True, activity=activity)
    lines = JournalLine.objects.filter(
        shop=shop,
        account__in=accounts,
        entry__status=JournalEntry.Status.POSTED,
        account__account_type__in=(Account.Type.REVENUE, Account.Type.EXPENSE),
    )
    if start:
        lines = lines.filter(entry__occurred_at__gte=start)
    if end:
        lines = lines.filter(entry__occurred_at__lte=end)
    totals = lines.values('account__account_type').annotate(debit=Sum('debit'), credit=Sum('credit'))
    revenue = ZERO
    expenses = ZERO
    for row in totals:
        debit = row['debit'] or ZERO
        credit = row['credit'] or ZERO
        if row['account__account_type'] == Account.Type.REVENUE:
            revenue += credit - debit
        else:
            expenses += debit - credit
    return revenue - expenses


def ledger_summary(shop, *, start=None, end=None):
    accounts = ensure_chart_of_accounts(shop)
    full_balances = {
        key: _account_balance(account)
        for key, account in accounts.items()
    }
    balances_at_end = full_balances if end is None else {
        key: _account_balance(account, end=end)
        for key, account in accounts.items()
    }
    period_activity_profits = {
        activity: _activity_profit(shop, activity, start=start, end=end)
        for activity in (
            Account.Activity.PHONES,
            Account.Activity.ACCESSORIES,
            Account.Activity.MAINTENANCE,
            Account.Activity.SOFTWARE,
        )
    }
    period_general_profit = _activity_profit(shop, Account.Activity.GENERAL, start=start, end=end)
    period_profit = sum(period_activity_profits.values(), ZERO) + period_general_profit
    cumulative_activity_profits = {
        activity: _activity_profit(shop, activity, end=end)
        for activity in (
            Account.Activity.PHONES,
            Account.Activity.ACCESSORIES,
            Account.Activity.MAINTENANCE,
            Account.Activity.SOFTWARE,
            Account.Activity.GENERAL,
        )
    }
    cumulative_profit = sum(cumulative_activity_profits.values(), ZERO)
    phone_profit_available = (
        cumulative_activity_profits[Account.Activity.PHONES]
        - balances_at_end['profit_draw_phones']
        - balances_at_end['profit_reinvestment_phones']
    )
    accessory_profit_available = (
        cumulative_activity_profits[Account.Activity.ACCESSORIES]
        - balances_at_end['profit_draw_accessories']
        - balances_at_end['profit_reinvestment_accessories']
    )
    available_profit = (
        cumulative_profit
        - balances_at_end['profit_drawings']
        - balances_at_end['profit_reinvestment']
        - balances_at_end['profit_draw_phones']
        - balances_at_end['profit_draw_accessories']
        - balances_at_end['profit_reinvestment_phones']
        - balances_at_end['profit_reinvestment_accessories']
    )
    liquidity = Account.objects.filter(
        shop=shop,
        is_active=True,
        liquidity__in=(Account.Liquidity.CASH, Account.Liquidity.BANK),
    )
    cash = sum(
        (_account_balance(account, end=end) for account in liquidity if account.liquidity == Account.Liquidity.CASH),
        ZERO,
    )
    bank = sum(
        (_account_balance(account, end=end) for account in liquidity if account.liquidity == Account.Liquidity.BANK),
        ZERO,
    )
    return {
        'accounts': accounts,
        'account_balances': balances_at_end,
        'phone_capital': balances_at_end['capital_phones'] - balances_at_end['capital_draw_phones'],
        'accessory_capital': balances_at_end['capital_accessories'] - balances_at_end['capital_draw_accessories'],
        'phone_deficit': balances_at_end['capital_draw_phones'],
        'accessory_deficit': balances_at_end['capital_draw_accessories'],
        'phone_profit': period_activity_profits[Account.Activity.PHONES],
        'accessory_profit': period_activity_profits[Account.Activity.ACCESSORIES],
        'maintenance_profit': period_activity_profits[Account.Activity.MAINTENANCE],
        'software_profit': period_activity_profits[Account.Activity.SOFTWARE],
        'total_profit': period_profit,
        'profit_available': available_profit,
        'phone_profit_available': phone_profit_available,
        'accessory_profit_available': accessory_profit_available,
        'cash': cash,
        'bank': bank,
        'receivables': balances_at_end['receivables'],
        'payables': balances_at_end['payables'],
        'service_cost_payable': balances_at_end['service_cost_payable'],
        'inventory_phones': balances_at_end['inventory_phones'],
        'inventory_accessories': balances_at_end['inventory_accessories'],
        'opening_adjustment': balances_at_end['opening_adjustment'],
        'profile': AccountingProfile.objects.get(shop=shop),
    }


def post_owner_withdrawal(*, shop, source, amount, reason, request_key, created_by=None):
    amount = _money(amount)
    if amount <= ZERO:
        raise ValidationError('المبلغ يجب أن يكون أكبر من صفر.')
    if source not in {'phones', 'accessories', 'profit'}:
        raise ValidationError('مصدر السحب غير معروف.')
    if not request_key or len(request_key) > 64:
        raise ValidationError('مرجع السحب غير صالح.')
    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        source_key = f'owner-withdrawal:{request_key}'
        existing = _existing_manual_entry(shop, source_key)
        if existing:
            cash_total = existing.lines.filter(account__system_key='cash', credit__gt=ZERO).aggregate(
                total=Sum('credit'),
            )['total'] or ZERO
            debit_keys = set(existing.lines.filter(debit__gt=ZERO).values_list('account__system_key', flat=True))
            expected_keys = {
                'phones': {'profit_draw_phones', 'capital_draw_phones'},
                'accessories': {'profit_draw_accessories', 'capital_draw_accessories'},
                'profit': {'profit_drawings'},
            }[source]
            if cash_total != amount or not debit_keys.intersection(expected_keys) or debit_keys.intersection(
                {'profit_drawings', 'profit_draw_phones', 'profit_draw_accessories', 'capital_draw_phones', 'capital_draw_accessories'}
            ) - expected_keys:
                raise ValidationError('مرجع السحب مستخدم لعملية مختلفة.')
            return existing, False
        state = ledger_summary(shop)
        if amount > state['cash']:
            raise ValidationError('المبلغ أكبر من رصيد الصندوق المتاح.')
        lines = []
        if source == 'profit':
            if amount > state['profit_available']:
                raise ValidationError('المبلغ أكبر من الأرباح المتاحة.')
            _append(lines, 'profit_drawings', debit=amount, memo=reason or 'سحب من الأرباح')
            _append(lines, 'cash', credit=amount, memo=reason or 'سحب نقدي')
        else:
            if source == 'phones':
                profit_key = 'phone_profit_available'
                profit_draw_key = 'profit_draw_phones'
                capital_balance = state['phone_capital']
                capital_key = 'capital_draw_phones'
                activity = Account.Activity.PHONES
                label = 'الجوالات'
            else:
                profit_key = 'accessory_profit_available'
                profit_draw_key = 'profit_draw_accessories'
                capital_balance = state['accessory_capital']
                capital_key = 'capital_draw_accessories'
                activity = Account.Activity.ACCESSORIES
                label = 'الإكسسوارات'
            profit_part = min(amount, max(state[profit_key], ZERO))
            capital_part = amount - profit_part
            if capital_part > capital_balance:
                raise ValidationError('السحب يتجاوز رأس المال المتاح لهذا النشاط.')
            _append(
                lines,
                profit_draw_key,
                debit=profit_part,
                activity=activity,
                memo=reason or 'الجزء المسحوب من أرباح النشاط',
            )
            _append(lines, capital_key, debit=capital_part, activity=activity, memo=reason or 'عجز رأس المال')
            _append(lines, 'cash', credit=amount, memo=reason or 'سحب نقدي')
            description = f'سحب من رأس مال {label}: {reason or "بدون سبب"}'
            return post_journal(
                shop=shop,
                source_key=source_key,
                description=description,
                lines=lines,
                created_by=created_by,
            )
        return post_journal(
            shop=shop,
            source_key=source_key,
            description=f'سحب من الأرباح: {reason or "بدون سبب"}',
            lines=lines,
            created_by=created_by,
        )


def reimburse_capital_from_profit(*, shop, source, amount, request_key, created_by=None):
    amount = _money(amount)
    if amount <= ZERO:
        raise ValidationError('المبلغ يجب أن يكون أكبر من صفر.')
    if source not in {'phones', 'accessories'}:
        raise ValidationError('مصدر رأس المال غير معروف.')
    if not request_key or len(request_key) > 64:
        raise ValidationError('مرجع التعويض غير صالح.')
    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        source_key = f'capital-reimbursement:{request_key}'
        existing = _existing_manual_entry(shop, source_key)
        if existing:
            capital_key = 'capital_draw_phones' if source == 'phones' else 'capital_draw_accessories'
            investment_key = 'profit_reinvestment_phones' if source == 'phones' else 'profit_reinvestment_accessories'
            credit_total = existing.lines.filter(account__system_key=capital_key, credit__gt=ZERO).aggregate(
                total=Sum('credit'),
            )['total'] or ZERO
            debit_total = existing.lines.filter(account__system_key=investment_key, debit__gt=ZERO).aggregate(
                total=Sum('debit'),
            )['total'] or ZERO
            if debit_total != amount or credit_total != amount:
                raise ValidationError('مرجع التعويض مستخدم لعملية مختلفة.')
            return existing, False
        state = ledger_summary(shop)
        deficit_key = 'phone_deficit' if source == 'phones' else 'accessory_deficit'
        if amount > state[deficit_key]:
            raise ValidationError('مبلغ التعويض أكبر من العجز المستحق.')
        profit_key = 'phone_profit_available' if source == 'phones' else 'accessory_profit_available'
        if amount > state[profit_key]:
            raise ValidationError('الأرباح المتاحة لهذا النشاط لا تكفي لتعويض رأس المال.')
        capital_draw_key = 'capital_draw_phones' if source == 'phones' else 'capital_draw_accessories'
        reinvestment_key = 'profit_reinvestment_phones' if source == 'phones' else 'profit_reinvestment_accessories'
        activity = Account.Activity.PHONES if source == 'phones' else Account.Activity.ACCESSORIES
        return post_journal(
            shop=shop,
            source_key=source_key,
            description='تحويل أرباح إلى رأس المال لتخفيض العجز',
            lines=[
                {
                    'account': reinvestment_key,
                    'debit': amount,
                    'activity': activity,
                    'memo': 'تخصيص أرباح النشاط لتعويض رأس المال',
                },
                {'account': capital_draw_key, 'credit': amount, 'activity': activity, 'memo': 'تخفيض عجز رأس المال'},
            ],
            created_by=created_by,
        )


def post_liquidity_transfer(*, shop, source, destination, amount, reason, request_key, created_by=None):
    amount = _money(amount)
    if amount <= ZERO or source.pk == destination.pk:
        raise ValidationError('اختر حسابين مختلفين ومبلغًا أكبر من صفر.')
    if source.shop_id != shop.pk or destination.shop_id != shop.pk:
        raise ValidationError('حساب التحويل لا يتبع المحل.')
    if source.liquidity not in {Account.Liquidity.CASH, Account.Liquidity.BANK}:
        raise ValidationError('حساب المصدر ليس صندوقًا أو حسابًا بنكيًا.')
    if destination.liquidity not in {Account.Liquidity.CASH, Account.Liquidity.BANK}:
        raise ValidationError('حساب الوجهة ليس صندوقًا أو حسابًا بنكيًا.')
    if not request_key or len(request_key) > 64:
        raise ValidationError('مرجع التحويل غير صالح.')
    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        source_key = f'liquidity-transfer:{request_key}'
        existing = _existing_manual_entry(shop, source_key)
        if existing:
            debit_total = existing.lines.filter(account_id=destination.pk, debit__gt=ZERO).aggregate(
                total=Sum('debit'),
            )['total'] or ZERO
            credit_total = existing.lines.filter(account_id=source.pk, credit__gt=ZERO).aggregate(
                total=Sum('credit'),
            )['total'] or ZERO
            if debit_total != amount or credit_total != amount:
                raise ValidationError('مرجع التحويل مستخدم لعملية مختلفة.')
            return existing, False
        if amount > _account_balance(source):
            raise ValidationError('المبلغ أكبر من رصيد الحساب المصدر.')
        return post_journal(
            shop=shop,
            source_key=source_key,
            description=reason or 'تحويل بين حسابات السيولة',
            lines=[
                {'account': destination, 'debit': amount, 'memo': 'استلام تحويل'},
                {'account': source, 'credit': amount, 'memo': 'تحويل صادر'},
            ],
            created_by=created_by,
        )


def monthly_finance_snapshot(shop, year, month):
    last_day = calendar.monthrange(year, month)[1]
    start = timezone.make_aware(datetime.combine(date(year, month, 1), time.min))
    end = timezone.make_aware(datetime.combine(date(year, month, last_day), time.max))
    summary = ledger_summary(shop, start=start, end=end)
    current = ledger_summary(shop, end=end)
    snapshot = {
        'period': f'{year}-{month:02d}',
        'phone_profit': str(summary['phone_profit']),
        'accessory_profit': str(summary['accessory_profit']),
        'maintenance_profit': str(summary['maintenance_profit']),
        'software_profit': str(summary['software_profit']),
        'total_profit': str(summary['total_profit']),
        'profit_available': str(current['profit_available']),
        'cash': str(current['cash']),
        'bank': str(current['bank']),
        'receivables': str(current['receivables']),
        'payables': str(current['payables']),
    }
    return snapshot


def financial_statements(shop, *, start_date=None, end_date=None):
    if start_date and end_date and start_date > end_date:
        raise ValidationError('بداية الفترة لا يمكن أن تسبق نهايتها.')

    accounts = list(Account.objects.filter(shop=shop, is_active=True).order_by('code'))
    posted_lines = JournalLine.objects.filter(
        shop=shop,
        entry__status=JournalEntry.Status.POSTED,
    )
    ending_lines = posted_lines
    period_lines = posted_lines
    if end_date:
        ending_lines = ending_lines.filter(entry__occurred_at__date__lte=end_date)
        period_lines = period_lines.filter(entry__occurred_at__date__lte=end_date)
    if start_date:
        period_lines = period_lines.filter(entry__occurred_at__date__gte=start_date)

    def totals_by_account(queryset):
        return {
            row['account_id']: (
                row['debit_total'] or ZERO,
                row['credit_total'] or ZERO,
            )
            for row in queryset.values('account_id').annotate(
                debit_total=Sum('debit'),
                credit_total=Sum('credit'),
            )
        }

    ending_totals = totals_by_account(ending_lines)
    period_totals = totals_by_account(period_lines)

    trial_balance = []
    period_revenue = []
    period_expenses = []
    cumulative_revenue = ZERO
    cumulative_expenses = ZERO
    assets = []
    liabilities = []
    equity_accounts = []
    total_debit = ZERO
    total_credit = ZERO

    for account in accounts:
        debit, credit = ending_totals.get(account.pk, (ZERO, ZERO))
        net_debit = debit - credit
        trial_debit = max(net_debit, ZERO)
        trial_credit = max(-net_debit, ZERO)
        total_debit += trial_debit
        total_credit += trial_credit
        trial_balance.append({
            'account': account,
            'debit': trial_debit,
            'credit': trial_credit,
        })

        period_debit, period_credit = period_totals.get(account.pk, (ZERO, ZERO))
        ending_net = debit - credit
        if account.account_type == Account.Type.ASSET:
            assets.append({'account': account, 'amount': ending_net})
        elif account.account_type == Account.Type.LIABILITY:
            liabilities.append({'account': account, 'amount': -ending_net})
        elif account.account_type == Account.Type.EQUITY:
            equity_accounts.append({'account': account, 'amount': -ending_net})

        if account.account_type == Account.Type.REVENUE:
            amount = period_credit - period_debit
            period_revenue.append({'account': account, 'amount': amount})
            cumulative_revenue += credit - debit
        elif account.account_type == Account.Type.EXPENSE:
            amount = period_debit - period_credit
            period_expenses.append({'account': account, 'amount': amount})
            cumulative_expenses += debit - credit

    revenue_total = sum((row['amount'] for row in period_revenue), ZERO)
    expense_total = sum((row['amount'] for row in period_expenses), ZERO)
    net_income = revenue_total - expense_total
    retained_earnings = cumulative_revenue - cumulative_expenses
    asset_total = sum((row['amount'] for row in assets), ZERO)
    liability_total = sum((row['amount'] for row in liabilities), ZERO)
    equity_total = sum((row['amount'] for row in equity_accounts), ZERO) + retained_earnings
    balance_difference = asset_total - liability_total - equity_total

    start_time = (
        timezone.make_aware(datetime.combine(start_date, time.min))
        if start_date else None
    )
    end_time = (
        timezone.make_aware(datetime.combine(end_date + timedelta(days=1), time.min))
        if end_date else None
    )
    cash_before = ZERO
    if start_time:
        cash_totals = posted_lines.filter(
            entry__occurred_at__lt=start_time,
            account__liquidity__in=(Account.Liquidity.CASH, Account.Liquidity.BANK),
        ).aggregate(debit=Sum('debit'), credit=Sum('credit'))
        cash_before = (cash_totals['debit'] or ZERO) - (cash_totals['credit'] or ZERO)

    cash_flow_totals = {
        'operating': ZERO,
        'investing': ZERO,
        'financing': ZERO,
    }
    entries = JournalEntry.objects.filter(
        shop=shop,
        status=JournalEntry.Status.POSTED,
    )
    if start_time:
        entries = entries.filter(occurred_at__gte=start_time)
    if end_time:
        entries = entries.filter(occurred_at__lt=end_time)
    entries = entries.prefetch_related(
        Prefetch('lines', queryset=JournalLine.objects.select_related('account')),
    )
    operating_asset_keys = {
        'receivables',
        'inventory_phones',
        'inventory_accessories',
    }
    for entry in entries:
        lines = list(entry.lines.all())
        liquidity_lines = [
            line for line in lines
            if line.account.liquidity in (Account.Liquidity.CASH, Account.Liquidity.BANK)
        ]
        cash_delta = sum(
            (line.debit - line.credit for line in liquidity_lines),
            ZERO,
        )
        if cash_delta == ZERO:
            continue
        counterpart_accounts = [
            line.account for line in lines
            if line.account.liquidity not in (Account.Liquidity.CASH, Account.Liquidity.BANK)
        ]
        if any(account.account_type == Account.Type.EQUITY for account in counterpart_accounts):
            category = 'financing'
        elif any(
            account.account_type == Account.Type.ASSET
            and account.system_key not in operating_asset_keys
            for account in counterpart_accounts
        ):
            category = 'investing'
        else:
            category = 'operating'
        cash_flow_totals[category] += cash_delta

    closing_cash = sum(
        (
            debit - credit
            for account in accounts
            if account.liquidity in (Account.Liquidity.CASH, Account.Liquidity.BANK)
            for debit, credit in (ending_totals.get(account.pk, (ZERO, ZERO)),)
        ),
        ZERO,
    )
    cash_flow_totals['net_change'] = sum(cash_flow_totals.values(), ZERO)
    cash_flow_totals['opening_cash'] = cash_before
    cash_flow_totals['closing_cash'] = closing_cash

    return {
        'start_date': start_date,
        'end_date': end_date,
        'trial_balance': trial_balance,
        'trial_balance_debit': total_debit,
        'trial_balance_credit': total_credit,
        'trial_balance_balanced': total_debit == total_credit,
        'income_statement': {
            'revenues': period_revenue,
            'expenses': period_expenses,
            'revenue_total': revenue_total,
            'expense_total': expense_total,
            'net_income': net_income,
        },
        'balance_sheet': {
            'assets': assets,
            'liabilities': liabilities,
            'equity': equity_accounts,
            'retained_earnings': retained_earnings,
            'asset_total': asset_total,
            'liability_total': liability_total,
            'equity_total': equity_total,
            'difference': balance_difference,
            'balanced': abs(balance_difference) <= CENT,
        },
        'cash_flow': cash_flow_totals,
    }


def build_financial_statements_excel(statements):
    workbook = Workbook()
    trial = workbook.active
    trial.title = 'ميزان المراجعة'
    trial.sheet_view.rightToLeft = True
    trial.append(['رمز الحساب', 'الحساب', 'مدين', 'دائن'])
    for row in statements['trial_balance']:
        trial.append([
            row['account'].code,
            row['account'].name,
            str(row['debit']),
            str(row['credit']),
        ])
    trial.append(['', 'الإجمالي', str(statements['trial_balance_debit']), str(statements['trial_balance_credit'])])

    income = workbook.create_sheet('الأرباح والخسائر')
    income.sheet_view.rightToLeft = True
    income.append(['البند', 'المبلغ'])
    for title, key in (('الإيرادات', 'revenues'), ('المصروفات والتكاليف', 'expenses')):
        income.append([title, ''])
        for row in statements['income_statement'][key]:
            income.append([row['account'].name, str(row['amount'])])
    income.append(['إجمالي الإيرادات', str(statements['income_statement']['revenue_total'])])
    income.append(['إجمالي المصروفات والتكاليف', str(statements['income_statement']['expense_total'])])
    income.append(['صافي الربح', str(statements['income_statement']['net_income'])])

    balance = workbook.create_sheet('الميزانية العمومية')
    balance.sheet_view.rightToLeft = True
    balance.append(['البند', 'المبلغ'])
    for group, key in (('الأصول', 'assets'), ('الالتزامات', 'liabilities'), ('حقوق الملكية', 'equity')):
        balance.append([group, ''])
        for row in statements['balance_sheet'][key]:
            balance.append([row['account'].name, str(row['amount'])])
    balance.append(['الأرباح المحتجزة', str(statements['balance_sheet']['retained_earnings'])])
    balance.append(['إجمالي الأصول', str(statements['balance_sheet']['asset_total'])])
    balance.append(['إجمالي الالتزامات وحقوق الملكية', str(
        statements['balance_sheet']['liability_total'] + statements['balance_sheet']['equity_total']
    )])
    balance.append(['فرق التوازن', str(statements['balance_sheet']['difference'])])

    cash_flow = workbook.create_sheet('التدفقات النقدية')
    cash_flow.sheet_view.rightToLeft = True
    cash_flow.append(['النشاط', 'المبلغ'])
    for key, label in (
        ('operating', 'التدفقات التشغيلية'),
        ('investing', 'التدفقات الاستثمارية'),
        ('financing', 'التدفقات التمويلية'),
        ('net_change', 'صافي التغير النقدي'),
        ('opening_cash', 'رصيد النقدية أول الفترة'),
        ('closing_cash', 'رصيد النقدية آخر الفترة'),
    ):
        cash_flow.append([label, str(statements['cash_flow'][key])])

    for sheet in workbook.worksheets:
        sheet.freeze_panes = 'A2'
        for cell in sheet[1]:
            cell.fill = PatternFill('solid', fgColor='176B55')
            cell.font = Font(color='FFFFFF', bold=True)
            cell.alignment = Alignment(horizontal='center')
        for row in sheet.iter_rows():
            for cell in row:
                cell.alignment = Alignment(horizontal='right', vertical='center')

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def build_monthly_excel(snapshot, entries):
    workbook = Workbook()
    summary = workbook.active
    summary.title = 'ملخص الشهر'
    summary.sheet_view.rightToLeft = True
    summary.append(['التقرير المالي الشهري', snapshot['period']])
    summary.append(['البند', 'المبلغ'])
    labels = (
        ('phone_profit', 'أرباح الجوالات'),
        ('accessory_profit', 'أرباح الإكسسوارات'),
        ('maintenance_profit', 'أرباح الصيانة'),
        ('software_profit', 'أرباح البرمجة'),
        ('total_profit', 'إجمالي أرباح الفترة'),
        ('profit_available', 'الأرباح المتاحة بعد السحوبات والتعويضات'),
        ('cash', 'الصندوق النقدي'),
        ('bank', 'الحسابات البنكية'),
        ('receivables', 'ديون العملاء'),
        ('payables', 'المبالغ المستحقة للموردين'),
    )
    for key, label in labels:
        summary.append([label, snapshot[key]])

    journal = workbook.create_sheet('دفتر اليومية')
    journal.sheet_view.rightToLeft = True
    journal.append(['رقم القيد', 'التاريخ', 'المرجع', 'الوصف', 'الحساب', 'مدين', 'دائن', 'النشاط'])
    for entry in entries:
        for line in entry.lines.select_related('account'):
            journal.append([
                entry.number,
                timezone.localtime(entry.occurred_at).strftime('%Y-%m-%d %H:%M'),
                entry.source_key,
                entry.description,
                line.account.name,
                str(line.debit),
                str(line.credit),
                line.get_activity_display(),
            ])

    for sheet in workbook.worksheets:
        sheet.freeze_panes = 'A2'
        for cell in sheet[1]:
            cell.fill = PatternFill('solid', fgColor='176B55')
            cell.font = Font(color='FFFFFF', bold=True)
            cell.alignment = Alignment(horizontal='center')
        for row in sheet.iter_rows():
            for cell in row:
                cell.alignment = Alignment(horizontal='right', vertical='center')

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def is_period_closed(shop, target_date):
    period = date(target_date.year, target_date.month, 1)
    return MonthlyFinanceReport.objects.filter(
        shop=shop, period=period, is_closed=True
    ).exists()


def _create_verified_month_backup(shop, year, month):
    import shutil
    import subprocess
    from pathlib import Path
    from django.conf import settings

    pg_dump = shutil.which('pg_dump')
    pg_restore = shutil.which('pg_restore')
    if not pg_dump:
        matches = sorted(Path(r'C:\Program Files\PostgreSQL').glob('*/bin/pg_dump.exe'), reverse=True)
        pg_dump = str(matches[0]) if matches else None
    if not pg_restore:
        matches = sorted(Path(r'C:\Program Files\PostgreSQL').glob('*/bin/pg_restore.exe'), reverse=True)
        pg_restore = str(matches[0]) if matches else None
    if not pg_dump:
        raise ValidationError('أداة pg_dump غير متوفرة؛ لم يتم إغلاق الشهر.')

    backup_dir = Path(settings.BASE_DIR) / 'backups'
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = timezone.now().strftime('%Y%m%d_%H%M%S_%f')
    target = backup_dir / f'month_close_shop{shop.pk}_{year}_{month:02d}_{ts}.dump'
    db = settings.DATABASES['default']
    res = subprocess.run(
        [
            pg_dump,
            '-h', str(db.get('HOST') or '127.0.0.1'),
            '-p', str(db.get('PORT') or '5432'),
            '-U', str(db.get('USER') or ''),
            '-d', str(db.get('NAME') or ''),
            '-Fc',
            '-f', str(target),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if res.returncode != 0 or not target.exists() or target.stat().st_size == 0:
        if target.exists():
            target.unlink(missing_ok=True)
        raise ValidationError('فشل إنشاء النسخة الاحتياطية لقاعدة البيانات؛ لم يتم إغلاق الشهر.')

    if pg_restore:
        chk = subprocess.run([pg_restore, '--list', str(target)], capture_output=True, text=True, timeout=60)
        if chk.returncode != 0:
            target.unlink(missing_ok=True)
            raise ValidationError('فشلت النسخة الاحتياطية في فحص السلامة (pg_restore --list)؛ لم يتم إغلاق الشهر.')
    return str(target)


def auto_close_previous_month(shop, today=None, created_by=None):
    """Idempotently close the previous calendar month without ever closing the current month."""
    today = today or timezone.localdate()
    prev_last = today.replace(day=1) - timedelta(days=1)
    if is_period_closed(shop, prev_last):
        return None, False
    return close_month(shop=shop, year=prev_last.year, month=prev_last.month, created_by=created_by)


def close_month(*, shop, year, month, created_by=None, require_backup=True):
    """Idempotently archive and close a monthly period with a verified pg_dump backup.
    Never duplicates entries or zeroes permanent balances (capital, deficit, cash, bank, inventory, debts).
    """
    period = date(year, month, 1)
    with transaction.atomic():
        Shop.objects.select_for_update().get(pk=shop.pk)
        report = MonthlyFinanceReport.objects.select_for_update().filter(
            shop=shop, period=period
        ).first()
        if report and report.is_closed:
            return report, False

        backup_path = _create_verified_month_backup(shop, year, month) if require_backup else ''
        snapshot = monthly_finance_snapshot(shop, year, month)
        if backup_path:
            snapshot['backup_file'] = backup_path
        if report is None:
            report = MonthlyFinanceReport.objects.create(
                shop=shop,
                period=period,
                snapshot=snapshot,
                is_closed=True,
                closed_at=timezone.now(),
                closed_by=created_by,
            )
        else:
            report.snapshot = snapshot
            report.is_closed = True
            report.closed_at = timezone.now()
            report.closed_by = created_by
            report.save(update_fields=('snapshot', 'is_closed', 'closed_at', 'closed_by'))
        return report, True
