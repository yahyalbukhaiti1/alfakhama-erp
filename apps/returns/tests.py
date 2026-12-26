from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.invoices.models import Invoice, InvoiceItem
from apps.products.models import Product
from apps.tenants.context import SESSION_KEY
from apps.tenants.models import Shop, ShopMembership
from .models import Return


class ReturnTenantIsolationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='return-user', password='test')
        self.shop_a = Shop.objects.create(name='Returns A', slug='returns-a')
        self.shop_b = Shop.objects.create(name='Returns B', slug='returns-b')
        membership = ShopMembership.objects.create(shop=self.shop_a, user=self.user, role='owner')
        self.product_b = Product.objects.create(shop=self.shop_b, name='Private return phone',
            color='Black', storage='64GB', buy_price='5', sell_price='10', quantity=1)
        self.invoice_b = Invoice.objects.create(shop=self.shop_b, customer_name='Private Return',
            total_amount='10')
        self.item_b = InvoiceItem.objects.create(shop=self.shop_b, invoice=self.invoice_b,
            product=self.product_b, quantity=1, unit_price='10', total_price='10')
        self.client = Client()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_KEY] = membership.pk
        session.save()

    def test_other_shop_invoice_items_endpoint_is_hidden(self):
        response = self.client.get(reverse('returns:invoice_items', args=[self.invoice_b.pk]))
        self.assertEqual(response.status_code, 404)

    def test_return_list_excludes_other_shop_returns(self):
        Return.objects.create(shop=self.shop_b, invoice=self.invoice_b, invoice_item=self.item_b,
            product=self.product_b, return_type='product', quantity=1, unit_price='10')
        response = self.client.get(reverse('returns:list'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Private Return')

    def test_own_invoice_items_endpoint_returns_items(self):
        invoice = Invoice.objects.create(
            shop=self.shop_a,
            customer_name='Visible Return',
            total_amount='10',
        )
        product = Product.objects.create(
            shop=self.shop_a,
            name='Visible return phone',
            color='Black',
            storage='64GB',
            buy_price='5',
            sell_price='10',
            quantity=2,
        )
        InvoiceItem.objects.create(
            shop=self.shop_a,
            invoice=invoice,
            product=product,
            quantity=1,
            unit_price='10',
            total_price='10',
        )
        response = self.client.get(reverse('returns:invoice_items', args=[invoice.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Visible return phone')
