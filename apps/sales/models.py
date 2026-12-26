from django.db import models

from apps.products.models import Product
from apps.invoices.models import Invoice
from apps.tenants.models import ShopOwnedModel


class Sale(ShopOwnedModel):

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.PROTECT,
        related_name='phone_sales',
        null=True,
        blank=True,
        verbose_name='الفاتورة'
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='sales',
        verbose_name='الجوال'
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
        return f"{self.product.name} - {self.quantity}"

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'عملية بيع'
        verbose_name_plural = 'المبيعات'
