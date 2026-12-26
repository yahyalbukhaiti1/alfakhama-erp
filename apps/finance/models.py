from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.tenants.models import Shop


class FinanceAccount(models.Model):
    """Opening equity and cash balances for one shop."""

    shop = models.OneToOneField(Shop, on_delete=models.PROTECT, related_name='finance_account')
    phone_capital_opening = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    accessory_capital_opening = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    cash_opening_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(phone_capital_opening__gte=0), name='finance_phone_opening_nonnegative'),
            models.CheckConstraint(condition=models.Q(accessory_capital_opening__gte=0), name='finance_accessory_opening_nonnegative'),
            models.CheckConstraint(condition=models.Q(cash_opening_balance__gte=0), name='finance_cash_opening_nonnegative'),
        ]

    def __str__(self):
        return f'أرصدة {self.shop}'


class CashMovement(models.Model):
    IN = 'in'
    OUT = 'out'
    DIRECTION_CHOICES = [(IN, 'داخل'), (OUT, 'خارج')]

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='cash_movements')
    source_key = models.CharField(max_length=100)
    kind = models.CharField(max_length=30)
    direction = models.CharField(max_length=3, choices=DIRECTION_CHOICES)
    amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        constraints = [
            models.UniqueConstraint(fields=['shop', 'source_key'], name='finance_cash_source_uniq'),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name='finance_cash_amount_positive'),
        ]


class OwnerWithdrawal(models.Model):
    PROFIT = 'profit'
    PHONE_CAPITAL = 'phone_capital'
    ACCESSORY_CAPITAL = 'accessory_capital'
    SOURCE_CHOICES = [
        (PROFIT, 'أرباح المحل'),
        (PHONE_CAPITAL, 'رأس مال الجوالات'),
        (ACCESSORY_CAPITAL, 'رأس مال الإكسسوارات'),
    ]

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='owner_withdrawals')
    source = models.CharField(max_length=30, choices=SOURCE_CHOICES)
    amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    balance_before = models.DecimalField(max_digits=14, decimal_places=2)
    balance_after = models.DecimalField(max_digits=14, decimal_places=2)
    cash_before = models.DecimalField(max_digits=14, decimal_places=2)
    cash_after = models.DecimalField(max_digits=14, decimal_places=2)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name='finance_withdrawal_amount_positive'),
            models.CheckConstraint(condition=models.Q(balance_after__gte=0), name='finance_withdrawal_balance_nonnegative'),
            models.CheckConstraint(condition=models.Q(cash_after__gte=0), name='finance_withdrawal_cash_nonnegative'),
        ]


class IndependentFinanceAccount(models.Model):
    """Separate balances for the balances-and-withdrawals section."""

    shop = models.OneToOneField(
        Shop,
        on_delete=models.PROTECT,
        related_name='independent_finance_account',
    )
    phone_capital_opening = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    accessory_capital_opening = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    maintenance_capital_opening = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    software_capital_opening = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    cash_opening_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    is_initialized = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(phone_capital_opening__gte=0),
                name='independent_phone_opening_nonnegative',
            ),
            models.CheckConstraint(
                condition=models.Q(accessory_capital_opening__gte=0),
                name='independent_accessory_opening_nonnegative',
            ),
            models.CheckConstraint(
                condition=models.Q(maintenance_capital_opening__gte=0),
                name='independent_maintenance_opening_nonnegative',
            ),
            models.CheckConstraint(
                condition=models.Q(software_capital_opening__gte=0),
                name='independent_software_opening_nonnegative',
            ),
            models.CheckConstraint(
                condition=models.Q(cash_opening_balance__gte=0),
                name='independent_cash_opening_nonnegative',
            ),
        ]


class IndependentMovement(models.Model):
    PERSONAL_WITHDRAWAL = 'personal_withdrawal'
    CAPITAL_WITHDRAWAL = 'capital_withdrawal'
    EXPENSE = 'expense'
    GOODS_REINVESTMENT = 'goods_reinvestment'
    CAPITAL_REPAYMENT = 'capital_repayment'
    BALANCE_TRANSFER = 'balance_transfer'
    CAPITAL_ADDITION = 'capital_addition'
    PROFIT_DISTRIBUTION = 'profit_distribution'

    PROFIT_SOURCE_CHOICES = [
        ('phone_profit', 'الجوالات'),
        ('accessory_profit', 'الإكسسوارات'),
        ('maintenance_profit', 'الصيانة'),
        ('software_profit', 'البرمجة'),
    ]

    KIND_CHOICES = [
        (PERSONAL_WITHDRAWAL, 'سحب شخصي'),
        (CAPITAL_WITHDRAWAL, 'سحب من رأس المال'),
        (EXPENSE, 'مصروف محل'),
        (GOODS_REINVESTMENT, 'شراء بضاعة وإعادة استثمار'),
        (CAPITAL_REPAYMENT, 'تعويض رأس المال'),
        (BALANCE_TRANSFER, 'تحويل بين الأرصدة'),
        (CAPITAL_ADDITION, 'إضافة رأس مال جديد'),
        (PROFIT_DISTRIBUTION, 'توزيع الأرباح واستخدامها'),
    ]

    PROFIT_DISTRIBUTION_DESTINATIONS = [
        ('expense', 'مصروف تشغيلي'),
        ('personal', 'سحب شخصي'),
        ('phone_capital', 'إضافة إلى رأس مال الجوالات'),
        ('accessory_capital', 'إضافة إلى رأس مال الإكسسوارات'),
        ('maintenance_capital', 'إضافة إلى رأس مال الصيانة'),
        ('software_capital', 'إضافة إلى رأس مال البرمجة'),
        ('available_profit', 'الاحتفاظ بالأرباح دون تحويل'),
    ]

    BALANCE_CHOICES = [
        ('phone_profit', 'أرباح الجوالات'),
        ('accessory_profit', 'أرباح الإكسسوارات'),
        ('maintenance_profit', 'أرباح الصيانة'),
        ('software_profit', 'أرباح البرمجة'),
        ('available_profit', 'الأرباح المتاحة'),
        ('phone_capital', 'رأس مال الجوالات'),
        ('accessory_capital', 'رأس مال الإكسسوارات'),
        ('maintenance_capital', 'رأس مال الصيانة'),
        ('software_capital', 'رأس مال البرمجة'),
        ('cash', 'الصندوق'),
        ('owner_funds', 'أموال شخصية'),
        ('personal', 'سحب شخصي'),
        ('expense', 'مصروفات المحل'),
        ('goods_purchase', 'شراء بضاعة'),
    ]

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='independent_movements')
    kind = models.CharField(max_length=30, choices=KIND_CHOICES)
    source = models.CharField(max_length=30, choices=BALANCE_CHOICES)
    destination = models.CharField(max_length=30, choices=BALANCE_CHOICES)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    occurred_at = models.DateTimeField()
    note = models.CharField(max_length=255, blank=True)
    external_ref = models.CharField(max_length=64, unique=False)
    expense = models.ForeignKey(
        'expenses.Expense',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='profit_distribution_movements',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-occurred_at', '-pk']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name='independent_movement_amount_positive',
            ),
            models.UniqueConstraint(
                fields=('shop', 'external_ref'),
                name='independent_movement_unique_ref',
            ),
        ]


class IndependentMonthlyReport(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='independent_monthly_reports')
    period = models.DateField()
    snapshot = models.JSONField(default=dict)
    excel_file = models.FileField(
        upload_to='financial_reports/',
        blank=True,
        null=True,
    )
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-period']
        constraints = [
            models.UniqueConstraint(
                fields=('shop', 'period'),
                name='independent_report_shop_month',
            ),
        ]
