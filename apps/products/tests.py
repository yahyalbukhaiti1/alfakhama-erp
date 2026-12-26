from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from apps.accounting.models import AccountingProfile, StockAdjustment
from apps.accounting.services import initialize_opening_balances, ledger_summary, post_stock_adjustment
from apps.tenants.context import SESSION_KEY
from apps.tenants.models import Shop, ShopMembership
from .models import Brand, Product


class ProductTenantIsolationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='product-user', password='test')
        self.shop_a = Shop.objects.create(name='Products A', slug='products-a')
        self.shop_b = Shop.objects.create(name='Products B', slug='products-b')
        self.membership = ShopMembership.objects.create(shop=self.shop_a, user=self.user, role='owner')
        self.brand_a = Brand.objects.create(shop=self.shop_a, name='Brand A')
        self.brand_b = Brand.objects.create(shop=self.shop_b, name='Brand B')
        self.product_a = Product.objects.create(shop=self.shop_a, name='Phone A', brand=self.brand_a,
            color='Black', storage='128GB', buy_price='10', sell_price='15', quantity=2)
        self.product_b = Product.objects.create(shop=self.shop_b, name='Phone B', brand=self.brand_b,
            color='Blue', storage='256GB', buy_price='20', sell_price='25', quantity=3)
        self.client = Client()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_KEY] = self.membership.pk
        session.save()

    def test_product_search_is_scoped_to_active_shop(self):
        response = self.client.get(reverse('products:list'), {'search': 'Phone'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Phone A')
        self.assertNotContains(response, 'Phone B')

    def test_other_shop_product_cannot_be_viewed_or_updated_by_pk(self):
        response = self.client.get(reverse('products:edit', args=[self.product_b.pk]))
        self.assertEqual(response.status_code, 404)
        response = self.client.post(reverse('products:edit', args=[self.product_b.pk]),
            {'name': 'Tampered', 'color': 'Blue', 'storage': '256GB', 'buy_price': '20',
             'sell_price': '25', 'quantity': 3, 'condition': 'new'})
        self.assertEqual(response.status_code, 404)
        self.product_b.refresh_from_db()
        self.assertEqual(self.product_b.name, 'Phone B')

    def test_product_creation_uses_active_shop(self):
        response = self.client.post(reverse('products:add'),
            {'name': 'Phone New', 'color': 'Silver', 'storage': '64GB', 'buy_price': '8',
             'sell_price': '12', 'quantity': 1, 'condition': 'new'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Product.objects.get(name='Phone New').shop, self.shop_a)

    def test_manual_quantity_reduction_posts_one_inventory_loss(self):
        initialize_opening_balances(
            shop=self.shop_a,
            phone_capital=Decimal('40'),
            accessory_capital=Decimal('0'),
            cash=Decimal('20'),
        )
        self.assertIsNotNone(AccountingProfile.objects.get(shop=self.shop_a).opening_entry_id)
        with patch('apps.products.views.post_stock_adjustment', wraps=post_stock_adjustment) as adjustment_call:
            response = self.client.post(
                reverse('products:edit', args=[self.product_a.pk]),
                {
                    'name': self.product_a.name,
                    'color': self.product_a.color,
                    'storage': self.product_a.storage,
                    'buy_price': '10',
                    'sell_price': '15',
                    'quantity': 1,
                    'condition': self.product_a.condition,
                    'notes': '',
                },
            )

        self.assertEqual(response.status_code, 302)
        adjustment_call.assert_called_once()
        self.assertEqual(
            (adjustment_call.call_args.kwargs['quantity_before'], adjustment_call.call_args.kwargs['quantity_after']),
            (2, 1),
            adjustment_call.call_args,
        )
        self.product_a.refresh_from_db()
        self.assertEqual(self.product_a.quantity, 1)
        self.assertEqual(StockAdjustment.objects.filter(shop=self.shop_a).count(), 1)
        state = ledger_summary(self.shop_a)
        self.assertEqual(state['inventory_phones'], Decimal('10.00'))
        self.assertEqual(state['phone_profit'], Decimal('-10.00'))

        self.client.post(
            reverse('products:edit', args=[self.product_a.pk]),
            {
                'name': self.product_a.name,
                'color': self.product_a.color,
                'storage': self.product_a.storage,
                'buy_price': '10',
                'sell_price': '15',
                'quantity': 1,
                'condition': self.product_a.condition,
                'notes': '',
            },
        )
        self.assertEqual(StockAdjustment.objects.filter(shop=self.shop_a).count(), 1)

    def test_product_with_on_hand_stock_cannot_be_deleted(self):
        response = self.client.post(reverse('products:delete', args=[self.product_a.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Product.objects.filter(pk=self.product_a.pk).exists())

    def test_brand_name_can_repeat_across_shops(self):
        Brand.objects.create(shop=self.shop_b, name='Shared Name')
        Brand.objects.create(shop=self.shop_a, name='Shared Name')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Brand.objects.create(shop=self.shop_a, name='Brand A')

    def test_product_cannot_reference_brand_from_another_shop(self):
        with self.assertRaises(ValidationError):
            Product.objects.create(
                shop=self.shop_a,
                name='Cross shop phone',
                brand=self.brand_b,
                color='Black',
                storage='128GB',
                buy_price='10',
                sell_price='15',
                quantity=1,
            )
