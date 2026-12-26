import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models


class Shop(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('name',)

    def __str__(self):
        return self.name


class ShopMembership(models.Model):
    class Role(models.TextChoices):
        OWNER = 'owner', 'مالك'
        MANAGER = 'manager', 'مدير'
        ACCOUNTANT = 'accountant', 'محاسب'
        SALES = 'sales', 'موظف مبيعات'
        INVENTORY = 'inventory', 'أمين مخزن'

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='memberships')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='shop_memberships')
    role = models.CharField(max_length=20, choices=Role.choices)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=('shop', 'user'), name='tenant_unique_shop_user')]
        indexes = [models.Index(fields=('user', 'is_active'))]

    def __str__(self):
        return f'{self.user} — {self.shop} ({self.role})'


class ShopSettings(models.Model):
    shop = models.OneToOneField(Shop, on_delete=models.CASCADE, related_name='settings')
    timezone = models.CharField(max_length=64, default='Asia/Riyadh')
    # Keep the historic display label and store the canonical code separately.
    shop_name = models.CharField(max_length=200, default='الفخامة موبايل')
    phone = models.CharField(max_length=50, blank=True)
    address = models.CharField(max_length=255, blank=True)
    email = models.EmailField(blank=True)
    invoice_footer = models.TextField(blank=True, default='شكرًا لتعاملكم معنا')
    currency = models.CharField(max_length=20, default='ريال')
    currency_code = models.CharField(
        max_length=3,
        default='SAR',
        validators=[RegexValidator(r'^[A-Z]{3}$', 'Use a three-letter uppercase currency code.')],
    )
    settings = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(currency_code__regex=r'^[A-Z]{3}$'),
                name='tenants_currency_code_format',
            ),
        ]

    def __str__(self):
        return f'إعدادات {self.shop}'


class ShopOwnedModel(models.Model):
    """Abstract ownership primitive; concrete business models opt in explicitly."""
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, db_index=True)

    def validate_shop_relationships(self, *, require_shop=True):
        related_shop_ids = set()
        for field in self._meta.concrete_fields:
            if not isinstance(field, models.ForeignKey) or field.name == 'shop':
                continue
            if getattr(self, field.attname) is None:
                continue
            related = getattr(self, field.name)
            related_shop_id = getattr(related, 'shop_id', None)
            if related_shop_id is not None:
                related_shop_ids.add(related_shop_id)

        if self.shop_id is None and related_shop_ids:
            if len(related_shop_ids) != 1:
                raise ValidationError('Related records belong to different shops.')
            self.shop_id = next(iter(related_shop_ids))

        if self.shop_id is None and require_shop:
            raise ValidationError({'shop': 'A shop is required for this record.'})
        if self.shop_id is not None and related_shop_ids and related_shop_ids != {self.shop_id}:
            raise ValidationError('Related records must belong to the same shop.')

    def clean(self):
        super().clean()
        self.validate_shop_relationships(require_shop=False)

    def save(self, *args, **kwargs):
        self.validate_shop_relationships()
        return super().save(*args, **kwargs)

    class Meta:
        abstract = True


class ShopAccessAudit(models.Model):
    """Optional audit record for tenant selection and privileged access events."""
    event_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='access_events')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)


