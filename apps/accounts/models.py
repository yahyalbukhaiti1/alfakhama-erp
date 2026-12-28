from django.db import models
from django.utils import timezone


class PasswordResetOTP(models.Model):
    """Shared PostgreSQL OTP storage safe across multiple Gunicorn workers."""
    email = models.EmailField(unique=True, db_index=True)
    code_hash = models.CharField(max_length=128, blank=True, default='')
    expires_at = models.DateTimeField(default=timezone.now)
    attempts = models.PositiveSmallIntegerField(default=0)
    send_count = models.PositiveSmallIntegerField(default=0)
    window_started_at = models.DateTimeField(default=timezone.now)
    is_used = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'رمز استعادة كلمة المرور'
        verbose_name_plural = 'رموز استعادة كلمة المرور'

    def __str__(self):
        return f'OTP ({self.email})'
