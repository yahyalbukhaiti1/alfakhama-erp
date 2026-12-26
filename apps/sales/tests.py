from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.invoices.models import Invoice
from apps.products.models import Product
from apps.tenants.context import SESSION_KEY
from apps.tenants.models import Shop, ShopMembership
from .models import Sale


class SaleTenantIsolationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='sale-user', password='test')
        self.shop_a = Shop.objects.create(name='Sales A', slug='sales-a')
        self.shop_b = Shop.objects.create(name='Sales B', slug='sales-b')
        membership = ShopMembership.objects.create(shop=self.shop_a, user=self.user, role='owner')
        self.product_a = Product.objects.create(shop=self.shop_a, name='Sale phone A', color='Black',
            storage='64GB', buy_price='10', sell_price='15', quantity=4)
        self.product_b = Product.objects.create(shop=self.shop_b, name='Sale phone B', color='Blue',
            storage='64GB', buy_price='10', sell_price='15', quantity=4)
        self.client = Client()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_KEY] = membership.pk
        session.save()

    def test_sale_history_is_scoped(self):
        invoice_a = Invoice.objects.create(shop=self.shop_a, customer_name='A', total_amount='15')
        invoice_b = Invoice.objects.create(shop=self.shop_b, customer_name='B', total_amount='15')
        Sale.objects.create(shop=self.shop_a, invoice=invoice_a, product=self.product_a, quantity=1,
            unit_sale_price='15', unit_buy_price='10', total_sale='15', total_cost='10', profit='5')
        Sale.objects.create(shop=self.shop_b, invoice=invoice_b, product=self.product_b, quantity=1,
            unit_sale_price='15', unit_buy_price='10', total_sale='15', total_cost='10', profit='5')
        response = self.client.get(reverse('sales:list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Sale phone A')
        self.assertNotContains(response, 'Sale phone B')

    def test_sale_post_rejects_product_from_another_shop(self):
        response = self.client.post(reverse('sales:add'), {
            'product': self.product_b.pk, 'quantity': 1, 'unit_sale_price': '15',
            'customer_name': 'Test', 'payment_method': 'cash',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Invoice.objects.count(), 0)
        self.product_b.refresh_from_db()
        self.assertEqual(self.product_b.quantity, 4)
