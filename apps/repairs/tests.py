from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.tenants.context import SESSION_KEY
from apps.tenants.models import Shop, ShopMembership
from .models import Repair


class RepairTenantIsolationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='repair-user', password='test')
        self.shop_a = Shop.objects.create(name='Repairs A', slug='repairs-a')
        self.shop_b = Shop.objects.create(name='Repairs B', slug='repairs-b')
        membership = ShopMembership.objects.create(shop=self.shop_a, user=self.user, role='owner')
        self.repair_b = Repair.objects.create(shop=self.shop_b, device_model='Private device',
            problem='Private repair', customer_name='Private customer')
        self.client = Client()
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_KEY] = membership.pk
        session.save()

    def test_repair_list_and_details_are_scoped(self):
        response = self.client.get(reverse('repairs:list'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Private device')
        response = self.client.get(reverse('repairs:detail', args=[self.repair_b.pk]))
        self.assertEqual(response.status_code, 404)

    def test_repair_creation_uses_active_shop(self):
        response = self.client.post(reverse('repairs:create'), {
            'phone_and_problem': 'Device A - Fault A', 'labor_charge': '5',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Repair.objects.get(device_model='Device A').shop, self.shop_a)
