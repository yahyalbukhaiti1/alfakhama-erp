from decimal import Decimal

from django.db import models

from apps.products.models import Product
from apps.accessories.models import Accessory
from apps.accessories.models import AccessorySale
from apps.invoices.models import Invoice, InvoiceItem
from apps.tenants.models import ShopOwnedModel


class Return(ShopOwnedModel):

    RETURN_PRODUCT = 'product'
    RETURN_ACCESSORY = 'accessory'

    RETURN_TYPE_CHOICES = [
        (RETURN_PRODUCT, 'جوال'),
        (RETURN_ACCESSORY, 'إكسسوار'),
    ]

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.PROTECT,
        related_name='returns',
        null=True,
        blank=True,
        verbose_name='الفاتورة'
    )

    accessory_sale = models.ForeignKey(
        AccessorySale,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='returns',
    )

    invoice_item = models.ForeignKey(
        InvoiceItem,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='returns',
        verbose_name='تفصيل الفاتورة'
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='returns',
        verbose_name='الجوال'
    )

    accessory = models.ForeignKey(
        Accessory,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='returns',
        verbose_name='الإكسسوار'
    )

    return_type = models.CharField(
        max_length=20,
        choices=RETURN_TYPE_CHOICES,
        verbose_name='نوع المرتجع'
    )

    quantity = models.PositiveIntegerField(
        verbose_name='الكمية المرتجعة'
    )

    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name='سعر الوحدة'
    )

    unit_cost = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0'))
    cost_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    cash_refund = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    credit_adjustment = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0'),
        verbose_name='إجمالي المرتجع'
    )

    reason = models.TextField(
        blank=True,
        null=True,
        verbose_name='سبب الإرجاع'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='تاريخ الإرجاع'
    )

    def save(self, *args, **kwargs):

        self.total_amount = (
            self.unit_price * self.quantity
        )
        self.cost_amount = self.unit_cost * self.quantity

        super().save(*args, **kwargs)

    def __str__(self):

        if self.product:

            item_name = self.product.name

        elif self.accessory:

            item_name = self.accessory.name

        else:

            item_name = 'منتج غير محدد'

        return (
            f'مرتجع - {item_name} - '
            f'{self.quantity}'
        )

    class Meta:

        ordering = ['-created_at']

        verbose_name = 'مرتجع'

        verbose_name_plural = 'المرتجعات'
