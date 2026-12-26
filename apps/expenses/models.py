from decimal import Decimal

from django.db import models

from apps.tenants.models import ShopOwnedModel


class Expense(ShopOwnedModel):

    EXPENSE_GENERAL = 'general'
    EXPENSE_RENT = 'rent'
    EXPENSE_ELECTRICITY = 'electricity'
    EXPENSE_WATER = 'water'
    EXPENSE_SALARY = 'salary'
    EXPENSE_TRANSPORT = 'transport'
    EXPENSE_MAINTENANCE = 'maintenance'
    EXPENSE_OTHER = 'other'

    EXPENSE_TYPE_CHOICES = [
        (EXPENSE_GENERAL, 'مصروف عام'),
        (EXPENSE_RENT, 'إيجار'),
        (EXPENSE_ELECTRICITY, 'كهرباء'),
        (EXPENSE_WATER, 'ماء'),
        (EXPENSE_SALARY, 'رواتب'),
        (EXPENSE_TRANSPORT, 'مواصلات'),
        (EXPENSE_MAINTENANCE, 'صيانة'),
        (EXPENSE_OTHER, 'أخرى'),
    ]

    name = models.CharField(
        max_length=200,
        verbose_name='اسم المصروف'
    )

    expense_type = models.CharField(
        max_length=30,
        choices=EXPENSE_TYPE_CHOICES,
        default=EXPENSE_GENERAL,
        verbose_name='نوع المصروف'
    )

    PAYMENT_CASH = 'cash'
    PAYMENT_BANK = 'bank'

    PAYMENT_SOURCE_CHOICES = [
        (PAYMENT_CASH, 'الصندوق النقدي'),
        (PAYMENT_BANK, 'البنك'),
    ]

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0'),
        verbose_name='المبلغ'
    )

    FUNDING_PROFITS = 'profits'
    FUNDING_CAPITAL_PHONES = 'capital_phones'
    FUNDING_CAPITAL_ACCESSORIES = 'capital_accessories'

    FUNDING_SOURCE_CHOICES = [
        (FUNDING_PROFITS, 'الأرباح'),
        (FUNDING_CAPITAL_PHONES, 'رأس مال الجوالات'),
        (FUNDING_CAPITAL_ACCESSORIES, 'رأس مال الإكسسوارات'),
    ]

    payment_source = models.CharField(
        max_length=10,
        choices=PAYMENT_SOURCE_CHOICES,
        default=PAYMENT_CASH,
        verbose_name='مصدر الدفع',
    )

    funding_source = models.CharField(
        max_length=25,
        choices=FUNDING_SOURCE_CHOICES,
        default=FUNDING_PROFITS,
        verbose_name='مصدر المبلغ',
    )

    is_void = models.BooleanField(
        default=False,
        verbose_name='ملغي محاسبيًا',
    )

    notes = models.TextField(
        blank=True,
        null=True,
        verbose_name='ملاحظات'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='تاريخ المصروف'
    )

    def __str__(self):
        return f'{self.name} - {self.amount}'

    class Meta:
        ordering = ['-created_at']

        verbose_name = 'مصروف'
        verbose_name_plural = 'المصروفات'
