from decimal import Decimal
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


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


class PlatformSettings(models.Model):
    """Singleton settings controlled exclusively by the platform superuser."""
    maintenance_mode = models.BooleanField(default=False)
    maintenance_message = models.TextField(
        blank=True,
        default='المنصة متوقفة مؤقتاً للصيانة والتحديث. جميع بياناتكم محفوظة بأمان.',
    )
    default_trial_months = models.PositiveSmallIntegerField(default=6)
    default_annual_price_usd = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('30.00'),
    )
    renewal_contact_info = models.TextField(
        blank=True,
        default='للتجديد وتفعيل الاشتراك تواصل عبر واتساب أو الهاتف: 772922525',
    )
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        self.pk = 1
        return super().save(*args, **kwargs)

    class Meta:
        verbose_name = 'إعدادات المنصة'
        verbose_name_plural = 'إعدادات المنصة'

    def __str__(self):
        return 'إعدادات منصة ويب ديزاين'


class TrialClaimLog(models.Model):
    """Permanent anti-abuse log preventing repeated free trials after deletion/re-signup."""
    shop_name_norm = models.CharField(max_length=200, blank=True, db_index=True)
    phone_norm = models.CharField(max_length=32, blank=True, db_index=True)
    email_norm = models.EmailField(blank=True, db_index=True)
    original_shop_name = models.CharField(max_length=200, blank=True)
    claimed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-claimed_at',)

    def __str__(self):
        return self.original_shop_name or self.phone_norm or self.email_norm or f'Claim #{self.pk}'


class ShopSubscription(models.Model):
    """Subscription lifecycle per shop; separates admin suspension from expiration."""
    class Status(models.TextChoices):
        TRIAL = 'trial', 'فترة تجريبية'
        ACTIVE = 'active', 'نشط'
        EXPIRED = 'expired', 'منتهي'
        SUSPENDED = 'suspended', 'موقوف إدارياً'

    shop = models.OneToOneField(Shop, on_delete=models.PROTECT, related_name='subscription')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.TRIAL)
    activated_at = models.DateTimeField(default=timezone.now)
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField()
    annual_price_usd = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('30.00'),
    )
    custom_duration_days = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_suspended(self):
        return self.status == self.Status.SUSPENDED or not self.shop.is_active

    @property
    def is_expired(self):
        if self.status == self.Status.EXPIRED:
            return True
        return self.ends_at is not None and timezone.now() > self.ends_at

    @property
    def effective_status(self):
        """Distinctly report administrative suspension separately from expiry."""
        if self.is_suspended:
            return self.Status.SUSPENDED
        if self.is_expired:
            return self.Status.EXPIRED
        return self.status

    @property
    def effective_status_display(self):
        return dict(self.Status.choices).get(self.effective_status, self.effective_status)

    @property
    def is_access_allowed(self):
        return not self.is_suspended and not self.is_expired

    @property
    def days_remaining(self):
        if not self.ends_at:
            return 0
        delta = self.ends_at - timezone.now()
        return max(0, delta.days + (1 if delta.seconds > 0 else 0)) if delta.total_seconds() > 0 else 0

    def __str__(self):
        return f'اشتراك {self.shop} ({self.effective_status_display})'


class SubscriptionPayment(models.Model):
    """Manual payment & renewal ledger recorded by platform superuser only."""
    class Method(models.TextChoices):
        CASH = 'cash', 'نقداً'
        BANK = 'bank', 'تحويل بنكي'
        KURAIMI = 'kuraimi', 'الكريمي'
        MOBILE = 'mobile', 'محفظة جوال'
        FREE = 'free', 'مجاني / منحة'
        OTHER = 'other', 'أخرى'

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name='subscription_payments')
    subscription = models.ForeignKey(ShopSubscription, on_delete=models.PROTECT, related_name='payments')
    amount_usd = models.DecimalField(max_digits=10, decimal_places=2)
    payment_date = models.DateField(default=timezone.localdate)
    period_start = models.DateField()
    period_end = models.DateField()
    payment_method = models.CharField(max_length=20, choices=Method.choices, default=Method.CASH)
    notes = models.TextField(blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='recorded_subscription_payments')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-payment_date', '-created_at')

    def __str__(self):
        return f'{self.shop} — ${self.amount_usd} ({self.payment_date})'


