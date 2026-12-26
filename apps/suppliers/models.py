from decimal import Decimal

from django.db import models

from apps.products.models import Product
from apps.accessories.models import Accessory
from apps.tenants.models import ShopOwnedModel


class Supplier(ShopOwnedModel):

    name = models.CharField(
        max_length=200,
        verbose_name="اسم المورد"
    )

    phone = models.CharField(
        max_length=30,
        blank=True,
        verbose_name="رقم الهاتف"
    )

    address = models.CharField(
        max_length=255,
        blank=True,
        verbose_name="العنوان"
    )

    company = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="الشركة"
    )

    notes = models.TextField(
        blank=True,
        verbose_name="ملاحظات"
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاريخ الإضافة"
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="آخر تعديل"
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "مورد"
        verbose_name_plural = "الموردون"

    def __str__(self):
        return self.name


class Purchase(ShopOwnedModel):

    PAYMENT_CASH = "cash"
    PAYMENT_CREDIT = "credit"

    PAYMENT_CHOICES = [
        (PAYMENT_CASH, "نقدًا"),
        (PAYMENT_CREDIT, "آجل"),
    ]

    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name="purchases",
        verbose_name="المورد"
    )

    invoice_number = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="رقم فاتورة المورد"
    )

    payment_method = models.CharField(
        max_length=10,
        choices=PAYMENT_CHOICES,
        default=PAYMENT_CASH,
        verbose_name="طريقة الدفع"
    )

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0"),
        verbose_name="إجمالي المشتريات"
    )

    paid_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0"),
        verbose_name="المبلغ المدفوع"
    )

    remaining_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0"),
        verbose_name="المبلغ المتبقي"
    )

    notes = models.TextField(
        blank=True,
        verbose_name="ملاحظات"
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاريخ الشراء"
    )

    def save(self, *args, **kwargs):

        if self.payment_method == self.PAYMENT_CASH:
            self.paid_amount = self.total_amount
            self.remaining_amount = Decimal("0")

        else:
            self.remaining_amount = (
                self.total_amount - self.paid_amount
            )

            if self.remaining_amount < 0:
                self.remaining_amount = Decimal("0")

        super().save(*args, **kwargs)

    def __str__(self):
        return f"شراء #{self.id} - {self.supplier.name}"


class PurchaseItem(ShopOwnedModel):

    purchase = models.ForeignKey(
        Purchase,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="عملية الشراء"
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="purchase_items",
        verbose_name="الجوال"
    )

    accessory = models.ForeignKey(
        Accessory,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="purchase_items",
        verbose_name="الإكسسوار"
    )

    quantity = models.PositiveIntegerField(
        default=1,
        verbose_name="الكمية"
    )

    unit_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name="سعر الشراء للوحدة"
    )

    total_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0"),
        verbose_name="إجمالي التكلفة"
    )

    def save(self, *args, **kwargs):

        self.total_cost = self.unit_cost * self.quantity

        super().save(*args, **kwargs)

    def __str__(self):

        if self.product:
            item_name = self.product.name

        elif self.accessory:
            item_name = self.accessory.name

        else:
            item_name = "منتج غير محدد"

        return f"{item_name} - {self.quantity}"

    class Meta:
        verbose_name = "تفصيل المشتريات"
        verbose_name_plural = "تفاصيل المشتريات"
