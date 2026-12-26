from django.db import models

from apps.tenants.models import ShopOwnedModel


class Customer(ShopOwnedModel):

    name = models.CharField(
        max_length=200,
        verbose_name="اسم العميل"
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
        verbose_name = "عميل"
        verbose_name_plural = "العملاء"

    def __str__(self):
        return self.name
