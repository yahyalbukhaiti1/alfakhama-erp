from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from apps.tenants.context import SESSION_KEY
from apps.tenants.models import Shop, ShopMembership
from .models import Invoice


class InvoiceTenantIsolationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='invoice-user', password='test')
        self.shop_a = Shop.objects.create(name='Invoices A', slug='invoices-a')
        self.shop_b = Shop.objects.create(name='Invoices B', slug='invoices-b')
        membership = ShopMembership.objects.create(shop=self.shop_a, user=self.user, role='owner')
        self.invoice_a = Invoice.objects.create(shop=self.shop_a, invoice_number=1,
            customer_name='Visible Customer', total_amount='5')
        self.invoice_b = Invoice.objects.create(shop=self.shop_b, invoice_number=1,
            customer_name='Private Customer', total_amount='5')
        self.client = Client()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_KEY] = membership.pk
        session.save()

    def test_invoice_list_and_details_are_shop_scoped(self):
        response = self.client.get(reverse('invoices:list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Visible Customer')
        self.assertNotContains(response, 'Private Customer')
        response = self.client.get(reverse('invoices:detail', args=[self.invoice_b.pk]))
        self.assertEqual(response.status_code, 404)

    def test_invoice_numbers_are_unique_within_shop_only(self):
        Invoice.objects.create(shop=self.shop_b, invoice_number=2,
            customer_name='B2', total_amount='1')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Invoice.objects.create(shop=self.shop_a, invoice_number=1,
                customer_name='Duplicate', total_amount='1')
