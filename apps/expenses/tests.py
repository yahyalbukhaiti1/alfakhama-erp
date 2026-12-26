from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.tenants.context import SESSION_KEY
from apps.tenants.models import Shop, ShopMembership
from .models import Expense


class ExpenseTenantIsolationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='expense-user', password='test')
        self.shop_a = Shop.objects.create(name='Expenses A', slug='expenses-a')
        self.shop_b = Shop.objects.create(name='Expenses B', slug='expenses-b')
        membership = ShopMembership.objects.create(shop=self.shop_a, user=self.user, role='owner')
        self.expense_b = Expense.objects.create(shop=self.shop_b, name='Private expense', amount='9')
        self.client = Client()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_KEY] = membership.pk
        session.save()

    def test_expense_list_excludes_other_shop(self):
        response = self.client.get(reverse('expenses:list'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Private expense')

    def test_other_shop_expense_cannot_be_updated_or_deleted(self):
        response = self.client.get(reverse('expenses:update', args=[self.expense_b.pk]))
        self.assertEqual(response.status_code, 404)
        response = self.client.post(reverse('expenses:delete', args=[self.expense_b.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Expense.objects.filter(pk=self.expense_b.pk).exists())
