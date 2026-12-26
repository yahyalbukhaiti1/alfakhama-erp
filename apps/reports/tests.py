from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from openpyxl import load_workbook

from apps.products.models import Product
from apps.sales.models import Sale
from apps.tenants.context import SESSION_KEY
from apps.tenants.models import Shop, ShopMembership


class TenantReportIsolationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='report-user', password='test')
        self.shop_a = Shop.objects.create(name='Report A', slug='report-a')
        self.shop_b = Shop.objects.create(name='Report B', slug='report-b')
        self.membership = ShopMembership.objects.create(shop=self.shop_a, user=self.user, role='owner')
        for shop, product_name, sale_amount in (
            (self.shop_a, 'Visible report phone', '101'),
            (self.shop_b, 'Private report phone', '902'),
        ):
            product = Product.objects.create(
                shop=shop, name=product_name, color='Black', storage='128GB',
                buy_price='10', sell_price='20', quantity=1,
            )
            Sale.objects.create(
                shop=shop, product=product, quantity=1, unit_sale_price=sale_amount,
                unit_buy_price='10', total_sale=sale_amount, total_cost='10',
                profit=str(int(sale_amount) - 10),
            )
        self.client = Client()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_KEY] = self.membership.pk
        session.save()

    def test_reports_only_show_active_shop_sales_and_stock(self):
        response = self.client.get(reverse('reports:sales'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Visible report phone')
        self.assertNotContains(response, 'Private report phone')
        response = self.client.get(reverse('reports:stock'))
        self.assertContains(response, 'Visible report phone')
        self.assertNotContains(response, 'Private report phone')

    def test_dashboard_and_exports_require_and_scope_active_shop(self):
        response = self.client.get(reverse('dashboard:home'))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse('import_export:export_products'))
        self.assertEqual(response.status_code, 200)
        sheet = load_workbook(BytesIO(response.content), read_only=True).active
        exported_names = [row[1] for row in sheet.iter_rows(min_row=2, values_only=True)]
        self.assertIn('Visible report phone', exported_names)
        self.assertNotIn('Private report phone', exported_names)
