from decimal import Decimal
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from apps.tenants.models import Shop


class Account(models.Model):
    class Type(models.TextChoices):
        ASSET = 'asset', 'أصل'
        LIABILITY = 'liability', 'التزام'
        EQUITY = 'equity', 'حقوق ملكية'
        REVENUE = 'revenue', 'إيراد'
        EXPENSE = 'expense', 'مصروف'

    class Side(models.TextChoices):
        DEBIT = 'debit', 'مدين'
        CREDIT = 'credit', 'دائن'

    class Activity(models.TextChoices):
        PHONES = 'phones', 'الجوالات'
        ACCESSORIES = 'accessories', 'الإكسسوارات'
        MAINTENANCE = 'maintenance', 'الصيانة'
        SOFTWARE = 'software', 'البرمجة'
        GENERAL = 'general', 'عام'

    class Liquidity(models.TextChoices):
        NONE = '', 'غير نقدي'
        CASH = 'cash', 'صندوق'
        BANK = 'bank', 'بنك'

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='accounting_accounts')
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=120)
    account_type = models.CharField(max_length=12, choices=Type.choices)
    normal_side = models.CharField(max_length=6, choices=Side.choices)
    activity = models.CharField(
        max_length=20,
        choices=Activity.choices,
        default=Activity.GENERAL,
    )
    liquidity = models.CharField(
        max_length=5,
        choices=Liquidity.choices,
        blank=True,
        default='',
    )
    system_key = models.CharField(max_length=50, blank=True, default='')
    is_system = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('code',)
        constraints = [
            models.UniqueConstraint(fields=('shop', 'code'), name='accounting_account_shop_code_uniq'),
            models.UniqueConstraint(
                fields=('id', 'shop'),
                name='accounting_account_id_shop_uniq',
            ),
            models.UniqueConstraint(
                fields=('shop', 'system_key'),
                condition=~Q(system_key=''),
                name='accounting_account_system_key_uniq',
            ),
            models.CheckConstraint(
                condition=(
                    Q(account_type='asset', normal_side='debit')
                    | Q(account_type='liability', normal_side='credit')
                    | Q(account_type='revenue')
                    | Q(account_type='expense', normal_side='debit')
                    | Q(account_type='equity')
                ),
                name='accounting_account_normal_side_valid',
            ),
        ]

    def __str__(self):
        return f'{self.code} — {self.name}'


class AccountingProfile(models.Model):
    shop = models.OneToOneField(Shop, on_delete=models.PROTECT, related_name='accounting_profile')
    opening_entry = models.OneToOneField(
        'JournalEntry',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='opening_profile',
    )
    legacy_snapshot = models.JSONField(default=dict, blank=True)
    legacy_reviewed_at = models.DateTimeField(null=True, blank=True)
    legacy_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='accounting_legacy_reviews',
    )
    initialized_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'الدفتر المحاسبي — {self.shop}'


class JournalEntry(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'مسودة'
        POSTED = 'posted', 'مرحّل'

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='journal_entries')
    number = models.PositiveIntegerField()
    source_key = models.CharField(max_length=140)
    description = models.CharField(max_length=255)
    occurred_at = models.DateTimeField()
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.DRAFT)
    reversal_of = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='reversals',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='accounting_journal_entries',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-occurred_at', '-number')
        constraints = [
            models.UniqueConstraint(fields=('shop', 'number'), name='accounting_entry_shop_number_uniq'),
            models.UniqueConstraint(fields=('shop', 'source_key'), name='accounting_entry_source_uniq'),
            models.UniqueConstraint(fields=('id', 'shop'), name='accounting_entry_id_shop_uniq'),
            models.UniqueConstraint(
                fields=('shop', 'reversal_of'),
                condition=Q(reversal_of__isnull=False),
                name='accounting_entry_single_reversal_uniq',
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).values('status').first()
            if previous and previous['status'] == self.Status.POSTED:
                raise ValidationError('لا يمكن تعديل قيد مرحّل؛ سجّل قيدًا عكسيًا.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('لا يمكن حذف القيود؛ صححها بقيد عكسي.')

    def __str__(self):
        return f'قيد {self.number} — {self.description}'


class JournalLine(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='journal_lines')
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name='lines')
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name='journal_lines')
    activity = models.CharField(
        max_length=20,
        choices=Account.Activity.choices,
        default=Account.Activity.GENERAL,
    )
    debit = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal('0.00'))
    credit = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal('0.00'))
    customer = models.ForeignKey(
        'customers.Customer',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='accounting_lines',
    )
    supplier = models.ForeignKey(
        'suppliers.Supplier',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='accounting_lines',
    )
    memo = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('id', 'shop'), name='accounting_line_id_shop_uniq'),
            models.CheckConstraint(
                condition=(
                    Q(debit__gt=0, credit=0)
                    | Q(credit__gt=0, debit=0)
                ),
                name='accounting_line_one_positive_side',
            ),
            models.CheckConstraint(
                condition=~(Q(customer__isnull=False) & Q(supplier__isnull=False)),
                name='accounting_line_one_party_type',
            ),
        ]

    def save(self, *args, **kwargs):
        entry_id = self.entry_id
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).values('entry_id').first()
            if previous:
                entry_id = previous['entry_id']
        if entry_id and JournalEntry.objects.filter(
            pk=entry_id,
            status=JournalEntry.Status.POSTED,
        ).exists():
            raise ValidationError('لا يمكن تعديل أسطر قيد مرحّل؛ سجّل قيدًا عكسيًا.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.entry_id and JournalEntry.objects.filter(
            pk=self.entry_id,
            status=JournalEntry.Status.POSTED,
        ).exists():
            raise ValidationError('لا يمكن حذف أسطر قيد مرحّل؛ سجّل قيدًا عكسيًا.')
        return super().delete(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.entry_id and self.entry.shop_id != self.shop_id:
            raise ValidationError('القيد والسطر يجب أن ينتميا إلى المحل نفسه.')
        if self.account_id and self.account.shop_id != self.shop_id:
            raise ValidationError('الحساب والسطر يجب أن ينتميا إلى المحل نفسه.')
        if self.customer_id and self.customer.shop_id != self.shop_id:
            raise ValidationError('العميل والسطر يجب أن ينتميا إلى المحل نفسه.')
        if self.supplier_id and self.supplier.shop_id != self.shop_id:
            raise ValidationError('المورد والسطر يجب أن ينتميا إلى المحل نفسه.')

    def __str__(self):
        return f'{self.account} — مدين {self.debit} / دائن {self.credit}'


class MonthlyFinanceReport(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='accounting_monthly_reports')
    period = models.DateField()
    snapshot = models.JSONField(default=dict)
    excel_file = models.FileField(upload_to='financial_reports/ledger/', blank=True, null=True)
    is_closed = models.BooleanField(default=False)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='closed_monthly_reports',
    )
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-period',)
        constraints = [
            models.UniqueConstraint(fields=('shop', 'period'), name='accounting_report_shop_period_uniq'),
        ]


class PartyPayment(models.Model):
    class Kind(models.TextChoices):
        CUSTOMER_RECEIPT = 'customer_receipt', 'تحصيل من عميل'
        SUPPLIER_PAYMENT = 'supplier_payment', 'سداد لمورد'

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='accounting_party_payments')
    kind = models.CharField(max_length=20, choices=Kind.choices)
    customer = models.ForeignKey(
        'customers.Customer',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='accounting_receipts',
    )
    supplier = models.ForeignKey(
        'suppliers.Supplier',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='accounting_payments',
    )
    entry = models.OneToOneField(
        JournalEntry,
        on_delete=models.PROTECT,
        related_name='party_payment',
    )
    external_ref = models.CharField(max_length=64)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    allocations = models.JSONField(default=list)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='accounting_party_payments',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)
        constraints = [
            models.UniqueConstraint(fields=('shop', 'external_ref'), name='accounting_party_payment_ref_uniq'),
            models.CheckConstraint(
                condition=(
                    Q(kind='customer_receipt', customer__isnull=False, supplier__isnull=True)
                    | Q(kind='supplier_payment', customer__isnull=True, supplier__isnull=False)
                ),
                name='accounting_party_payment_party_valid',
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name='accounting_party_payment_amount_positive'),
        ]


class StockAdjustment(models.Model):
    class ItemType(models.TextChoices):
        PHONES = 'phones', 'الجوالات'
        ACCESSORIES = 'accessories', 'الإكسسوارات'

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='accounting_stock_adjustments')
    request_id = models.UUIDField(default=uuid.uuid4, editable=False)
    item_type = models.CharField(max_length=12, choices=ItemType.choices)
    item_id = models.PositiveBigIntegerField()
    item_name = models.CharField(max_length=200)
    quantity_before = models.PositiveIntegerField()
    quantity_after = models.PositiveIntegerField()
    quantity_delta = models.IntegerField()
    unit_cost = models.DecimalField(max_digits=16, decimal_places=2)
    value_delta = models.DecimalField(max_digits=16, decimal_places=2)
    reason = models.CharField(max_length=255)
    entry = models.OneToOneField(
        JournalEntry,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='stock_adjustment',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='accounting_stock_adjustments',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at', '-pk')
        constraints = [
            models.UniqueConstraint(fields=('shop', 'request_id'), name='accounting_stock_adjustment_request_uniq'),
            models.CheckConstraint(
                condition=Q(quantity_delta=F('quantity_after') - F('quantity_before')),
                name='accounting_stock_adjustment_delta_matches',
            ),
            models.CheckConstraint(
                condition=Q(unit_cost__gte=0),
                name='accounting_stock_adjustment_cost_nonnegative',
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError('تسويات المخزون سجل تاريخي غير قابل للتعديل.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('لا يمكن حذف تسوية مخزون تاريخية.')

    def clean(self):
        super().clean()
        if self.entry_id and self.entry.shop_id != self.shop_id:
            raise ValidationError('القيد وتسوية المخزون يجب أن ينتميا إلى المحل نفسه.')
