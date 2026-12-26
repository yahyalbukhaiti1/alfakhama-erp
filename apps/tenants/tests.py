from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import Client, RequestFactory, TestCase
from django.contrib.sessions.middleware import SessionMiddleware
from django.urls import reverse

from apps.tenants.models import Shop, ShopAccessAudit, ShopMembership, ShopSettings
from .context import (
    SESSION_KEY,
    get_active_membership,
    membership_allows,
    require_same_shop,
    select_active_shop,
    shop_queryset,
)


class TenantFoundationTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user_a = user_model.objects.create_user(username='tenant-user-a', password='unused')
        self.user_b = user_model.objects.create_user(username='tenant-user-b', password='unused')
        self.shop_a = Shop.objects.create(name='Shop A', slug='shop-a')
        self.shop_b = Shop.objects.create(name='Shop B', slug='shop-b')
        self.member_a = ShopMembership.objects.create(
            shop=self.shop_a, user=self.user_a, role=ShopMembership.Role.OWNER
        )
        self.member_b = ShopMembership.objects.create(
            shop=self.shop_b, user=self.user_a, role=ShopMembership.Role.ACCOUNTANT
        )
        self.other_member = ShopMembership.objects.create(
            shop=self.shop_b, user=self.user_b, role=ShopMembership.Role.OWNER
        )

    def request(self, user):
        request = RequestFactory().get('/')
        request.user = user
        SessionMiddleware(lambda req: None).process_request(request)
        request.session.save()
        return request

    def test_user_can_have_memberships_in_two_shops_with_different_roles(self):
        self.assertEqual(self.user_a.shop_memberships.count(), 2)
        self.assertEqual(self.member_a.role, ShopMembership.Role.OWNER)
        self.assertEqual(self.member_b.role, ShopMembership.Role.ACCOUNTANT)

    def test_shop_selection_requires_membership_of_authenticated_user(self):
        request = self.request(self.user_a)
        selected = select_active_shop(request, self.member_a.pk)
        self.assertEqual(get_active_membership(request).shop, self.shop_a)
        self.assertEqual(selected, self.member_a)
        self.assertTrue(
            ShopAccessAudit.objects.filter(
                shop=self.shop_a, user=self.user_a, action='shop.select'
            ).exists()
        )
        with self.assertRaises(PermissionDenied):
            select_active_shop(request, self.other_member.pk)

    def test_selection_endpoint_ignores_client_shop_id(self):
        client = Client()
        client.force_login(self.user_a)
        response = client.post(
            reverse('tenants:select-shop'),
            {'membership_id': self.member_b.pk, 'shop_id': self.shop_a.pk},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(client.session[SESSION_KEY], self.member_b.pk)
        self.assertTrue(
            ShopAccessAudit.objects.filter(
                shop=self.shop_b, user=self.user_a, action='shop.select'
            ).exists()
        )

    def test_tenant_queryset_scope_returns_only_active_shop_settings(self):
        settings_a = ShopSettings.objects.create(shop=self.shop_a, shop_name='Private A')
        settings_b = ShopSettings.objects.create(shop=self.shop_b, shop_name='Private B')
        request = self.request(self.user_a)
        select_active_shop(request, self.member_a.pk)

        queryset = ShopSettings.objects.filter(pk__in=[settings_a.pk, settings_b.pk])
        visible_names = list(
            shop_queryset(queryset, request).values_list('shop_name', flat=True)
        )
        self.assertEqual(visible_names, ['Private A'])

    def test_unselected_or_invalid_membership_is_denied(self):
        request = self.request(self.user_a)
        with self.assertRaises(PermissionDenied):
            get_active_membership(request)

        request.session[SESSION_KEY] = self.other_member.pk
        with self.assertRaises(PermissionDenied):
            get_active_membership(request)

    def test_inactive_membership_or_shop_cannot_be_selected(self):
        self.member_a.is_active = False
        self.member_a.save(update_fields=('is_active',))
        request = self.request(self.user_a)
        with self.assertRaises(PermissionDenied):
            select_active_shop(request, self.member_a.pk)

        self.member_a.is_active = True
        self.member_a.save(update_fields=('is_active',))
        self.shop_a.is_active = False
        self.shop_a.save(update_fields=('is_active',))
        with self.assertRaises(PermissionDenied):
            select_active_shop(request, self.member_a.pk)

    def test_cross_shop_relations_are_rejected_and_roles_are_checked(self):
        settings_a = ShopSettings.objects.create(shop=self.shop_a)
        settings_b = ShopSettings.objects.create(shop=self.shop_b)
        with self.assertRaises(PermissionDenied):
            require_same_shop(settings_a, settings_b)

        self.assertTrue(membership_allows(self.member_a, 'expenses.delete'))
        self.assertFalse(membership_allows(self.member_b, 'sales.create'))


class TenantSettingsViewTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username='settings-owner', password='unused')
        self.other_user = user_model.objects.create_user(username='settings-other', password='unused')
        self.shop_a = Shop.objects.create(name='Settings A', slug='settings-a')
        self.shop_b = Shop.objects.create(name='Settings B', slug='settings-b')
        self.owner_membership = ShopMembership.objects.create(
            shop=self.shop_a, user=self.owner, role=ShopMembership.Role.OWNER
        )
        ShopMembership.objects.create(
            shop=self.shop_b, user=self.other_user, role=ShopMembership.Role.OWNER
        )
        self.settings_a = ShopSettings.objects.create(shop=self.shop_a, shop_name='Settings A')
        self.settings_b = ShopSettings.objects.create(shop=self.shop_b, shop_name='Private B')

    def activate_membership(self, client):
        client.force_login(self.owner)
        session = client.session
        session[SESSION_KEY] = self.owner_membership.pk
        session.save()

    def test_settings_page_updates_only_the_active_shop(self):
        client = Client()
        self.activate_membership(client)
        response = client.post(
            reverse('settings_app:dashboard'),
            {
                'shop_name': 'Updated A',
                'phone': '12345',
                'address': 'Address A',
                'email': 'a@example.test',
                'currency': 'ريال',
                'currency_code': 'SAR',
                'timezone': 'Asia/Riyadh',
                'invoice_footer': 'Thank you',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.settings_a.refresh_from_db()
        self.settings_b.refresh_from_db()
        self.shop_a.refresh_from_db()
        self.assertEqual(self.settings_a.shop_name, 'Updated A')
        self.assertEqual(self.shop_a.name, 'Updated A')
        self.assertEqual(self.settings_b.shop_name, 'Private B')

    def test_non_manager_role_cannot_edit_shop_settings(self):
        accountant = get_user_model().objects.create_user(username='settings-accountant', password='unused')
        membership = ShopMembership.objects.create(
            shop=self.shop_a, user=accountant, role=ShopMembership.Role.ACCOUNTANT
        )
        client = Client()
        client.force_login(accountant)
        session = client.session
        session[SESSION_KEY] = membership.pk
        session.save()

        response = client.get(reverse('settings_app:dashboard'))
        self.assertEqual(response.status_code, 403)

    def test_settings_page_requires_an_active_membership(self):
        self.owner_membership.is_active = False
        self.owner_membership.save(update_fields=('is_active',))
        client = Client()
        client.force_login(self.owner)
        response = client.get(reverse('settings_app:dashboard'))
        self.assertEqual(response.status_code, 403)
