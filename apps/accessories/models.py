from django.db import models

from apps.customers.models import Customer
from apps.tenants.models import ShopOwnedModel


class Accessory(ShopOwnedModel):

    name = models.CharField(
        max_length=200,
        verbose_name='اسم الإكسسوار'
    )

    buy_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name='سعر الشراء'
    )

    sell_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name='سعر البيع'
    )

    quantity = models.PositiveIntegerField(
        default=0,
        verbose_name='الكمية'
    )

    notes = models.TextField(
        blank=True,
        null=True,
        verbose_name='ملاحظات'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='تاريخ الإضافة'
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name='آخر تعديل'
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'إكسسوار'
        verbose_name_plural = 'الإكسسوارات'

    def __str__(self):
        return self.name


class AccessorySale(ShopOwnedModel):

    PAYMENT_CASH = 'cash'
    PAYMENT_CREDIT = 'credit'

    accessory = models.ForeignKey(
        Accessory,
        on_delete=models.PROTECT,
        related_name='sales',
        verbose_name='الإكسسوار'
    )

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='accessory_sales',
        verbose_name='العميل',
    )

    invoice = models.ForeignKey(
        'invoices.Invoice',
        on_delete=models.PROTECT,
        related_name='accessory_sales',
        null=True,
        blank=True,
        verbose_name='الفاتورة'
    )

    quantity = models.PositiveIntegerField(
        verbose_name='الكمية'
    )

    unit_sale_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name='سعر البيع'
    )

    unit_buy_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name='سعر الشراء'
    )

    payment_method = models.CharField(max_length=10, choices=[(PAYMENT_CASH, 'نقدًا'), (PAYMENT_CREDIT, 'آجل')], default=PAYMENT_CASH)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    remaining_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    total_sale = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        verbose_name='إجمالي البيع'
    )

    total_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        verbose_name='تكلفة البضاعة'
    )

    profit = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        verbose_name='الربح'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='تاريخ البيع'
    )

    def __str__(self):
        return f"{self.accessory.name} - {self.quantity}"

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'عملية بيع إكسسوار'
        verbose_name_plural = 'مبيعات الإكسسوارات'
