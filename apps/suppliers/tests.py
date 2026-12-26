from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.tenants.context import SESSION_KEY
from apps.tenants.models import Shop, ShopMembership
from .models import Supplier


class SupplierTenantIsolationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='supplier-user', password='test')
        self.shop_a = Shop.objects.create(name='Suppliers A', slug='suppliers-a')
        self.shop_b = Shop.objects.create(name='Suppliers B', slug='suppliers-b')
        self.membership = ShopMembership.objects.create(shop=self.shop_a, user=self.user, role='owner')
        self.supplier_a = Supplier.objects.create(shop=self.shop_a, name='Supplier A')
        self.supplier_b = Supplier.objects.create(shop=self.shop_b, name='Supplier B')
        self.client = Client()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_KEY] = self.membership.pk
        session.save()

    def test_supplier_search_is_scoped(self):
        response = self.client.get(reverse('suppliers:supplier_list'), {'search': 'Supplier'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Supplier A')
        self.assertNotContains(response, 'Supplier B')

    def test_other_shop_supplier_cannot_be_opened_or_edited(self):
        response = self.client.get(reverse('suppliers:supplier_detail', args=[self.supplier_b.pk]))
        self.assertEqual(response.status_code, 404)
        response = self.client.post(reverse('suppliers:supplier_edit', args=[self.supplier_b.pk]),
            {'name': 'Tampered'})
        self.assertEqual(response.status_code, 404)
        self.supplier_b.refresh_from_db()
        self.assertEqual(self.supplier_b.name, 'Supplier B')

    def test_supplier_creation_uses_active_shop(self):
        response = self.client.post(reverse('suppliers:supplier_create'), {'name': 'Supplier New'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Supplier.objects.get(name='Supplier New').shop, self.shop_a)
