import re
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.tenants.models import Shop, ShopMembership
from .models import PasswordResetOTP


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AccountAuthAndResetTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            username='merchant_one',
            email='merchant@example.com',
            password='OldStrongPassword123!',
        )
        self.shop = Shop.objects.create(name='Merchant Shop', slug='merchant-shop', is_active=True)
        ShopMembership.objects.create(
            shop=self.shop, user=self.user, role=ShopMembership.Role.OWNER, is_active=True
        )
        self.client = Client()

    def _request_otp(self, email='merchant@example.com'):
        self.client.post(reverse('accounts:password_reset'), {'email': email})
        if not mail.outbox:
            return None
        match = re.search(r'(\d{6})', mail.outbox[-1].body)
        return match.group(1) if match else None

    def test_login_with_username_and_email(self):
        r1 = self.client.post(
            reverse('accounts:login'),
            {'username': 'merchant_one', 'password': 'OldStrongPassword123!'},
        )
        self.assertEqual(r1.status_code, 302)
        self.client.logout()

        r2 = self.client.post(
            reverse('accounts:login'),
            {'username': 'MERCHANT@EXAMPLE.COM', 'password': 'OldStrongPassword123!'},
        )
        self.assertEqual(r2.status_code, 302)

    def test_otp_is_hashed_and_single_use(self):
        otp = self._request_otp()
        self.assertIsNotNone(otp)
        record = PasswordResetOTP.objects.get(email='merchant@example.com')
        # Must NEVER store plaintext OTP
        self.assertNotEqual(record.code_hash, otp)
        self.assertNotIn(otp, record.code_hash)

        # Verify across a completely separate client (simulating another worker/session)
        other_client = Client()
        r = other_client.post(
            reverse('accounts:password_reset_verify'),
            {
                'email': 'merchant@example.com',
                'code': otp,
                'new_password': 'NewStrongPassword456!',
                'new_password_confirm': 'NewStrongPassword456!',
            },
        )
        self.assertEqual(r.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewStrongPassword456!'))

        # Reusing the same OTP must be rejected
        r_reuse = other_client.post(
            reverse('accounts:password_reset_verify'),
            {
                'email': 'merchant@example.com',
                'code': otp,
                'new_password': 'AnotherPassword789!',
                'new_password_confirm': 'AnotherPassword789!',
            },
        )
        self.assertEqual(r_reuse.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewStrongPassword456!'))

    def test_otp_expires_after_10_minutes(self):
        otp = self._request_otp()
        PasswordResetOTP.objects.filter(email='merchant@example.com').update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        r = self.client.post(
            reverse('accounts:password_reset_verify'),
            {
                'email': 'merchant@example.com',
                'code': otp,
                'new_password': 'NewStrongPassword456!',
                'new_password_confirm': 'NewStrongPassword456!',
            },
        )
        self.assertEqual(r.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('OldStrongPassword123!'))

    def test_otp_destroyed_after_5_wrong_attempts(self):
        otp = self._request_otp()
        bad = '000000' if otp != '000000' else '111111'
        for _ in range(5):
            self.client.post(
                reverse('accounts:password_reset_verify'),
                {
                    'email': 'merchant@example.com',
                    'code': bad,
                    'new_password': 'NewStrongPassword456!',
                    'new_password_confirm': 'NewStrongPassword456!',
                },
            )
        record = PasswordResetOTP.objects.get(email='merchant@example.com')
        self.assertTrue(record.is_used)
        self.assertEqual(record.code_hash, '')

        # Even correct OTP must now fail
        self.client.post(
            reverse('accounts:password_reset_verify'),
            {
                'email': 'merchant@example.com',
                'code': otp,
                'new_password': 'NewStrongPassword456!',
                'new_password_confirm': 'NewStrongPassword456!',
            },
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('OldStrongPassword123!'))

    def test_rate_limit_max_3_sends_per_10_minutes(self):
        for _ in range(5):
            self.client.post(reverse('accounts:password_reset'), {'email': 'merchant@example.com'})
        self.assertEqual(len(mail.outbox), 3)

    def test_smtp_failure_invalidates_otp_and_keeps_password(self):
        with patch('apps.accounts.views.send_mail', side_effect=RuntimeError('SMTP down')):
            r = self.client.post(reverse('accounts:password_reset'), {'email': 'merchant@example.com'})
            self.assertEqual(r.status_code, 200)
        record = PasswordResetOTP.objects.get(email='merchant@example.com')
        self.assertTrue(record.is_used)
        self.assertEqual(record.code_hash, '')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('OldStrongPassword123!'))

    def test_password_reset_does_not_reveal_unknown_email(self):
        r = self.client.post(reverse('accounts:password_reset'), {'email': 'nobody@example.com'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(mail.outbox), 0)

    def test_signup_creates_shop_and_logs_in_with_multiple_backends(self):
        """Regression test: signup must pass explicit backend when multiple AUTHENTICATION_BACKENDS exist."""
        from apps.tenants.models import ShopSubscription
        r = self.client.post(
            reverse('accounts:signup'),
            {
                'username': 'new_owner_test',
                'email': 'newowner@example.com',
                'password': 'NewOwnerPass123!',
                'password_confirm': 'NewOwnerPass123!',
                'shop_name': 'New Owner Mobile',
                'phone': '777888999',
                'address': 'Sanaa',
                'currency': 'ريال',
                'currency_code': 'YER',
                'invoice_footer': 'شكراً لتعاملكم',
            },
        )
        self.assertEqual(r.status_code, 302)
        user = get_user_model().objects.get(username='new_owner_test')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(Shop.objects.filter(name='New Owner Mobile').exists())
        self.assertTrue(ShopSubscription.objects.filter(shop__name='New Owner Mobile', status=ShopSubscription.Status.TRIAL).exists())
