from decimal import Decimal

from django.db import models

from apps.customers.models import Customer
from apps.tenants.models import ShopOwnedModel


class Repair(ShopOwnedModel):

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='repairs',
        verbose_name='العميل',
    )

    SERVICE_CHOICES = [
        ("maintenance", "صيانة"),
        ("software", "برمجة"),
        ("hardware", "صيانة هاردوير"),
        ("other", "أخرى"),
    ]

    STATUS_CHOICES = [
        ("pending", "قيد الانتظار"),
        ("in_progress", "قيد الصيانة"),
        ("completed", "مكتمل"),
        ("delivered", "تم التسليم"),
        ("cancelled", "ملغي"),
    ]

    service_type = models.CharField(
        max_length=30,
        choices=SERVICE_CHOICES,
        default="maintenance",
        verbose_name="نوع الصيانة",
    )

    customer_name = models.CharField(
        max_length=150,
        default="عميل",
        verbose_name="اسم العميل",
    )

    customer_phone = models.CharField(
        max_length=30,
        blank=True,
        default="",
        verbose_name="رقم الهاتف",
    )

    device_type = models.CharField(
        max_length=100,
        default="جوال",
        verbose_name="نوع الجهاز",
    )

    device_model = models.CharField(
        max_length=150,
        verbose_name="اسم الجهاز",
    )

    problem = models.TextField(
        verbose_name="العطل",
    )

    repair_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="تكلفة القطع",
    )

    labor_charge = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="أجرة العمل",
    )

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="الإجمالي",
    )

    paid_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="المبلغ المدفوع",
    )

    remaining_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="المبلغ المتبقي",
    )

    profit = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="الربح",
    )

    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default="pending",
        verbose_name="حالة الصيانة",
    )

    is_void = models.BooleanField(
        default=False,
        verbose_name='ملغي محاسبيًا',
    )

    notes = models.TextField(
        blank=True,
        default="",
        verbose_name="ملاحظات",
    )

    # نستخدم اسم الحقل القديم لتجنب التعارض مع قاعدة البيانات الحالية.
    received_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاريخ الاستلام",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="آخر تحديث",
    )

    def save(self, *args, **kwargs):
        self.repair_cost = self.repair_cost or Decimal("0.00")
        self.labor_charge = self.labor_charge or Decimal("0.00")
        self.paid_amount = self.paid_amount or Decimal("0.00")

        self.total_amount = self.repair_cost + self.labor_charge

        self.paid_amount = max(
            Decimal("0.00"),
            min(self.paid_amount, self.total_amount),
        )

        self.remaining_amount = self.total_amount - self.paid_amount
        self.profit = self.total_amount - self.repair_cost

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.device_model} - {self.problem}"

    class Meta:
        ordering = ["-received_at"]
        verbose_name = "صيانة"
        verbose_name_plural = "الصيانة"


class RepairPart(ShopOwnedModel):
    repair = models.ForeignKey(
        Repair,
        on_delete=models.PROTECT,
        related_name='parts',
        verbose_name='أمر الصيانة',
    )
    accessory = models.ForeignKey(
        'accessories.Accessory',
        on_delete=models.PROTECT,
        related_name='repair_usages',
        verbose_name='قطعة الغيار (من المخزون)',
    )
    quantity = models.PositiveIntegerField(verbose_name='الكمية')
    unit_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name='تكلفة الوحدة',
    )
    total_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name='إجمالي التكلفة',
    )
    is_returned = models.BooleanField(default=False, verbose_name='مُرجعة للمخزون')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاريخ الإضافة')

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'قطعة غيار صيانة'
        verbose_name_plural = 'قطع غيار الصيانة'

    def __str__(self):
        return f'{self.accessory.name} × {self.quantity} (صيانة #{self.repair_id})'
