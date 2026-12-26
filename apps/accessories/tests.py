from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.accounting.models import AccountingProfile, StockAdjustment
from apps.accounting.services import initialize_opening_balances, ledger_summary
from apps.tenants.context import SESSION_KEY
from apps.tenants.models import Shop, ShopMembership
from apps.invoices.models import Invoice
from .models import Accessory, AccessorySale


class AccessoryTenantIsolationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='accessory-user', password='test')
        self.shop_a = Shop.objects.create(name='Accessories A', slug='accessories-a')
        self.shop_b = Shop.objects.create(name='Accessories B', slug='accessories-b')
        membership = ShopMembership.objects.create(shop=self.shop_a, user=self.user, role='owner')
        self.accessory_a = Accessory.objects.create(shop=self.shop_a, name='Cable A',
            buy_price='2', sell_price='4', quantity=5)
        self.accessory_b = Accessory.objects.create(shop=self.shop_b, name='Cable B',
            buy_price='3', sell_price='5', quantity=6)
        self.client = Client()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_KEY] = membership.pk
        session.save()

    def test_accessory_search_is_scoped(self):
        response = self.client.get(reverse('accessories:list'), {'search': 'Cable'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Cable A')
        self.assertNotContains(response, 'Cable B')

    def test_other_shop_accessory_cannot_be_updated_or_deleted(self):
        response = self.client.get(reverse('accessories:edit', args=[self.accessory_b.pk]))
        self.assertEqual(response.status_code, 404)
        response = self.client.post(reverse('accessories:delete', args=[self.accessory_b.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Accessory.objects.filter(pk=self.accessory_b.pk).exists())

    def test_accessory_creation_uses_active_shop(self):
        response = self.client.post(reverse('accessories:add'),
            {'name': 'New Cable', 'buy_price': '2', 'sell_price': '4', 'quantity': 1})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Accessory.objects.get(name='New Cable').shop, self.shop_a)

    def test_manual_accessory_quantity_change_posts_inventory_adjustment(self):
        initialize_opening_balances(
            shop=self.shop_a,
            phone_capital=Decimal('0'),
            accessory_capital=Decimal('30'),
            cash=Decimal('20'),
        )
        self.assertIsNotNone(AccountingProfile.objects.get(shop=self.shop_a).opening_entry_id)
        response = self.client.post(
            reverse('accessories:edit', args=[self.accessory_a.pk]),
            {
                'name': self.accessory_a.name,
                'buy_price': '2',
                'sell_price': '4',
                'quantity': 3,
                'notes': '',
            },
        )

        self.assertEqual(response.status_code, 302)
        self.accessory_a.refresh_from_db()
        self.assertEqual(self.accessory_a.quantity, 3)
        self.assertEqual(StockAdjustment.objects.filter(shop=self.shop_a).count(), 1)
        state = ledger_summary(self.shop_a)
        self.assertEqual(state['inventory_accessories'], Decimal('6.00'))
        self.assertEqual(state['accessory_profit'], Decimal('-4.00'))
        adjustment = StockAdjustment.objects.get(shop=self.shop_a)
        self.assertEqual(adjustment.quantity_delta, -2)
        self.assertEqual(adjustment.value_delta, Decimal('-4.00'))

    def test_accessory_with_on_hand_stock_cannot_be_deleted(self):
        response = self.client.post(reverse('accessories:delete', args=[self.accessory_a.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Accessory.objects.filter(pk=self.accessory_a.pk).exists())

    def test_accessory_sale_is_standalone_and_needs_no_customer(self):
        response = self.client.post(reverse('accessories:sale_add'), {
            'accessory': self.accessory_a.pk,
            'quantity': 1,
            'unit_sale_price': '4',
            'payment_method': 'cash',
        })
        self.assertEqual(response.status_code, 302)
        sale = AccessorySale.objects.get(accessory=self.accessory_a)
        self.assertIsNone(sale.invoice)
        self.assertEqual(Invoice.objects.filter(shop=self.shop_a).count(), 0)
