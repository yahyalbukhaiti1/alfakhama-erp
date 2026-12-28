from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.tenants.models import Shop, ShopAccessAudit, ShopMembership, ShopSubscription


class CentralPasswordManagementTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser('platform_admin', 'admin@example.com', 'AdminPass123!')
        self.owner = User.objects.create_user('shop_owner', 'owner@example.com', 'OldPass123!')
        self.shop = Shop.objects.create(name='Test Shop', slug='test-shop', is_active=True)
        ShopMembership.objects.create(
            shop=self.shop, user=self.owner, role=ShopMembership.Role.OWNER, is_active=True
        )
        self.client = Client()

    def test_forgot_password_page_shows_admin_phone_and_buttons(self):
        r = self.client.get(reverse('accounts:password_reset'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, '772922525')
        self.assertContains(r, 'tel:772922525')
        self.assertContains(r, 'اتصال بالإدارة')
        self.assertContains(r, reverse('accounts:login'))

    def test_owner_cannot_reset_password_via_platform_panel(self):
        self.client.force_login(self.owner)
        r = self.client.post(
            reverse('tenants:manage'),
            {
                'action': 'reset_user_password',
                'shop_id': self.shop.pk,
                'user_id': self.owner.pk,
                'new_password': 'HackedPassword123!',
                'new_password_confirm': 'HackedPassword123!',
            },
        )
        self.assertEqual(r.status_code, 403)
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password('OldPass123!'))

    def test_admin_reset_audit_log_and_forced_password_change_on_first_login(self):
        admin_client = Client()
        admin_client.force_login(self.admin)
        temp_pw = 'TempResetPass@99!'
        r = admin_client.post(
            reverse('tenants:manage'),
            {
                'action': 'reset_user_password',
                'shop_id': self.shop.pk,
                'user_id': self.owner.pk,
                'new_password': temp_pw,
                'new_password_confirm': temp_pw,
            },
        )
        self.assertEqual(r.status_code, 302)
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password(temp_pw))

        # Audit log records action WITHOUT storing password or hash
        audits = list(ShopAccessAudit.objects.filter(shop=self.shop).values_list('action', flat=True))
        self.assertIn('admin_password_reset_required', audits)
        self.assertIn(f'password_reset_by_admin:uid={self.owner.pk}', audits)
        for a in audits:
            self.assertNotIn(temp_pw, a)
            self.assertNotIn(self.owner.password, a)

        # User logs in with temp password -> forced to /accounts/change-password/
        owner_client = Client()
        owner_client.post(reverse('accounts:login'), {'username': 'shop_owner', 'password': temp_pw})
        dash_resp = owner_client.get(reverse('dashboard:home'))
        self.assertEqual(dash_resp.status_code, 302)
        self.assertIn(reverse('accounts:force_password_change'), dash_resp['Location'])

        # After setting own password -> normal access restored
        owner_client.post(
            reverse('accounts:force_password_change'),
            {'new_password1': 'FinalOwnerPass@2026!', 'new_password2': 'FinalOwnerPass@2026!'},
        )
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password('FinalOwnerPass@2026!'))
        self.assertEqual(owner_client.get(reverse('dashboard:home')).status_code, 200)

    def test_login_with_username_and_email_still_works(self):
        self.assertEqual(
            self.client.post(reverse('accounts:login'), {'username': 'shop_owner', 'password': 'OldPass123!'}).status_code,
            302,
        )
        self.client.logout()
        self.assertEqual(
            self.client.post(reverse('accounts:login'), {'username': 'OWNER@EXAMPLE.COM', 'password': 'OldPass123!'}).status_code,
            302,
        )
