from django.db import models
from django.db.models import UniqueConstraint

from apps.tenants.models import ShopOwnedModel


class Brand(ShopOwnedModel):
    name = models.CharField(
        max_length=100,
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = [UniqueConstraint(fields=('shop', 'name'), name='products_brand_shop_name_uniq')]

    def __str__(self):
        return self.name


class Product(ShopOwnedModel):

    CONDITION_CHOICES = [
        ('new', 'جديد'),
        ('used', 'مستعمل'),
    ]

    name = models.CharField(
        max_length=200
    )

    # الشركة أصبحت اختيارية
    brand = models.ForeignKey(
        Brand,
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )

    color = models.CharField(
        max_length=50
    )

    storage = models.CharField(
        max_length=50
    )

    buy_price = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    sell_price = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    quantity = models.PositiveIntegerField(
        default=0
    )

    condition = models.CharField(
        max_length=10,
        choices=CONDITION_CHOICES,
        default='new'
    )

    notes = models.TextField(
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    def __str__(self):
        return self.name
