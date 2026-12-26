from decimal import Decimal

from django.db import models, transaction
from django.db.models import Max, UniqueConstraint

from apps.products.models import Product
from apps.accessories.models import Accessory
from apps.customers.models import Customer
from apps.tenants.models import Shop, ShopOwnedModel


class Invoice(ShopOwnedModel):

    PAYMENT_CASH = 'cash'
    PAYMENT_CREDIT = 'credit'

    PAYMENT_CHOICES = [
        (PAYMENT_CASH, 'نقدًا'),
        (PAYMENT_CREDIT, 'آجل'),
    ]

    invoice_number = models.PositiveIntegerField(
        verbose_name='رقم الفاتورة'
    )

    # العميل المرتبط بالفاتورة
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='invoices',
        verbose_name='العميل'
    )

    # نبقي هذا الحقل حتى لا نخسر البيانات القديمة
    customer_name = models.CharField(
        max_length=200,
        verbose_name='اسم العميل'
    )

    payment_method = models.CharField(
        max_length=10,
        choices=PAYMENT_CHOICES,
        default=PAYMENT_CASH,
        verbose_name='طريقة الدفع'
    )

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0'),
        verbose_name='إجمالي الفاتورة'
    )

    paid_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0'),
        verbose_name='المبلغ المدفوع'
    )

    remaining_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0'),
        verbose_name='المبلغ المتبقي'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='تاريخ الفاتورة'
    )

    def save(self, *args, **kwargs):
        with transaction.atomic():
            self.validate_shop_relationships()

            # Lock the shop row so invoice numbering is serialized per shop.
            if not self.invoice_number:
                Shop.objects.select_for_update().get(pk=self.shop_id)
                last_number = Invoice.objects.filter(shop_id=self.shop_id).aggregate(
                    maximum=Max('invoice_number')
                )['maximum'] or 0
                self.invoice_number = last_number + 1

            # If the invoice is cash-paid.
            if self.payment_method == self.PAYMENT_CASH:
                self.paid_amount = self.total_amount
                self.remaining_amount = Decimal('0')
            else:
                self.remaining_amount = max(
                    self.total_amount - self.paid_amount,
                    Decimal('0'),
                )

            super().save(*args, **kwargs)

    def __str__(self):

        return (
            f'فاتورة رقم {self.invoice_number} '
            f'- {self.customer_name}'
        )

    class Meta:

        ordering = ['-created_at']

        verbose_name = 'فاتورة'
        verbose_name_plural = 'الفواتير'
        constraints = [
            UniqueConstraint(fields=('shop', 'invoice_number'), name='invoice_shop_number_uniq'),
        ]


class InvoiceItem(ShopOwnedModel):

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name='items',
        verbose_name='الفاتورة'
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='invoice_items',
        verbose_name='الجوال'
    )

    accessory = models.ForeignKey(
        Accessory,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='invoice_items',
        verbose_name='الإكسسوار'
    )

    quantity = models.PositiveIntegerField(
        verbose_name='الكمية'
    )

    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name='سعر الوحدة'
    )

    total_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        verbose_name='الإجمالي'
    )

    def save(self, *args, **kwargs):

        if self.shop_id is None and self.invoice_id:
            self.shop_id = self.invoice.shop_id

        self.total_price = (
            self.unit_price * self.quantity
        )

        super().save(*args, **kwargs)

    def __str__(self):

        if self.product:
            item_name = self.product.name

        elif self.accessory:
            item_name = self.accessory.name

        else:
            item_name = 'منتج غير محدد'

        return (
            f'{item_name} - '
            f'{self.quantity}'
        )

    class Meta:

        verbose_name = 'تفصيل الفاتورة'
        verbose_name_plural = 'تفاصيل الفاتورة'
