from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounting.models import AccountingProfile
from apps.accounting.services import ledger_summary
from apps.accessories.models import Accessory, AccessorySale
from apps.finance.models import CashMovement, FinanceAccount, IndependentMovement
from apps.products.models import Product
from apps.repairs.models import Repair
from apps.returns.models import Return
from apps.sales.models import Sale
from apps.tenants.context import SESSION_KEY
from apps.tenants.models import Shop, ShopMembership
from .models import IndependentFinanceAccount
from .services import (
    financial_balances,
    independent_financial_state,
    monthly_activity_profit,
    record_profit_distribution,
    validate_independent_movement,
)


class IndependentFinanceTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username='independent-finance-user', password='test')
        self.shop = Shop.objects.create(name='Independent Finance', slug='independent-finance')
        ShopMembership.objects.create(
            shop=self.shop,
            user=self.user,
            role=ShopMembership.Role.OWNER,
        )
        IndependentFinanceAccount.objects.create(
            shop=self.shop,
            phone_capital_opening=Decimal('1000'),
            accessory_capital_opening=Decimal('500'),
            cash_opening_balance=Decimal('100'),
            is_initialized=True,
        )
        FinanceAccount.objects.create(shop=self.shop, cash_opening_balance=Decimal('100'))

    def test_transfer_between_accessory_profit_and_phone_capital_updates_balances(self):
        movement = IndependentMovement.objects.create(
            shop=self.shop,
            kind=IndependentMovement.BALANCE_TRANSFER,
            source='accessory_profit',
            destination='phone_capital',
            amount=Decimal('25'),
            occurred_at=timezone.now(),
            external_ref='independent-test-transfer',
        )
        state = independent_financial_state(self.shop)
        self.assertEqual(state['phone_capital'], Decimal('1025.00'))
        self.assertEqual(movement.amount, Decimal('25'))

    def test_oversized_personal_withdrawal_is_rejected(self):
        errors = validate_independent_movement(
            self.shop,
            IndependentMovement.PERSONAL_WITHDRAWAL,
            'available_profit',
            'personal',
            Decimal('1'),
        )
        self.assertIn('السحب يتجاوز الأرباح المتاحة.', errors)

    def test_monthly_activity_profit_sums_four_real_activity_sources_and_returns(self):
        product = Product.objects.create(
            shop=self.shop,
            name='Phone',
            color='Black',
            storage='128GB',
            buy_price=Decimal('100'),
            sell_price=Decimal('200'),
            quantity=1,
        )
        Sale.objects.create(
            shop=self.shop,
            product=product,
            quantity=1,
            unit_sale_price=Decimal('200'),
            unit_buy_price=Decimal('100'),
            total_sale=Decimal('200'),
            total_cost=Decimal('100'),
            profit=Decimal('100'),
        )
        accessory = Accessory.objects.create(
            shop=self.shop,
            name='Case',
            buy_price=Decimal('10'),
            sell_price=Decimal('30'),
            quantity=1,
        )
        AccessorySale.objects.create(
            shop=self.shop,
            accessory=accessory,
            quantity=1,
            unit_sale_price=Decimal('30'),
            unit_buy_price=Decimal('10'),
            total_sale=Decimal('30'),
            total_cost=Decimal('10'),
            profit=Decimal('20'),
        )
        Return.objects.create(
            shop=self.shop,
            return_type=Return.RETURN_PRODUCT,
            quantity=1,
            unit_price=Decimal('30'),
            unit_cost=Decimal('10'),
        )
        Return.objects.create(
            shop=self.shop,
            return_type=Return.RETURN_ACCESSORY,
            quantity=1,
            unit_price=Decimal('10'),
            unit_cost=Decimal('5'),
        )
        Repair.objects.create(
            shop=self.shop,
            service_type='maintenance',
            device_model='Phone A',
            problem='Screen',
            repair_cost=Decimal('10'),
            labor_charge=Decimal('40'),
        )
        Repair.objects.create(
            shop=self.shop,
            service_type='software',
            device_model='Phone B',
            problem='Software',
            repair_cost=Decimal('5'),
            labor_charge=Decimal('25'),
        )

        today = timezone.localdate()
        profit = monthly_activity_profit(self.shop, today.year, today.month)

        self.assertEqual(profit['phone_profit'], Decimal('80.00'))
        self.assertEqual(profit['accessory_profit'], Decimal('15.00'))
        self.assertEqual(profit['maintenance_profit'], Decimal('40.00'))
        self.assertEqual(profit['software_profit'], Decimal('25.00'))
        self.assertEqual(profit['total_profit'], Decimal('160.00'))

    def test_profit_transfer_to_capital_reduces_available_profit_without_cash_or_expense(self):
        self._create_phone_profit(Decimal('100'))

        movement, created = self._distribute(
            destination='software_capital',
            amount=Decimal('25'),
        )
        state = independent_financial_state(self.shop)

        self.assertTrue(created)
        self.assertIsNone(movement.expense)
        self.assertEqual(state['phone_profit'], Decimal('75.00'))
        self.assertEqual(state['software_capital'], Decimal('25.00'))
        self.assertEqual(state['profit_available'], Decimal('75.00'))
        self.assertEqual(state['cash'], Decimal('100.00'))
        self.assertEqual(financial_balances(self.shop)['cash'], Decimal('100.00'))
        self.assertEqual(CashMovement.objects.filter(shop=self.shop).count(), 0)

    def test_capital_profit_transfer_is_separate_from_withdrawal_repayment_deficit(self):
        self._create_phone_profit(Decimal('100'))
        self._distribute(destination='software_capital', amount=Decimal('25'))

        IndependentMovement.objects.create(
            shop=self.shop,
            kind=IndependentMovement.CAPITAL_WITHDRAWAL,
            source='software_capital',
            destination='personal',
            amount=Decimal('10'),
            occurred_at=timezone.now(),
            external_ref='software-capital-withdrawal',
        )
        state = independent_financial_state(self.shop)
        self.assertEqual(state['software_capital'], Decimal('15.00'))
        self.assertEqual(state['software_deficit'], Decimal('10.00'))

        IndependentMovement.objects.create(
            shop=self.shop,
            kind=IndependentMovement.CAPITAL_REPAYMENT,
            source='owner_funds',
            destination='software_capital',
            amount=Decimal('5'),
            occurred_at=timezone.now(),
            external_ref='software-capital-repayment',
        )
        state = independent_financial_state(self.shop)
        self.assertEqual(state['software_capital'], Decimal('20.00'))
        self.assertEqual(state['software_deficit'], Decimal('5.00'))
        self.assertEqual(state['profit_available'], Decimal('75.00'))

    def test_operating_expense_is_recorded_once_and_personal_withdrawal_is_not_an_expense(self):
        self._create_phone_profit(Decimal('100'))

        movement, _ = self._distribute(destination='expense', amount=Decimal('20'))
        state = independent_financial_state(self.shop)
        self.assertIsNotNone(movement.expense)
        self.assertEqual(state['phone_profit'], Decimal('80.00'))
        self.assertEqual(state['profit_available'], Decimal('80.00'))
        self.assertEqual(state['cash'], Decimal('80.00'))
        self.assertEqual(CashMovement.objects.filter(shop=self.shop).count(), 1)
        self.assertEqual(financial_balances(self.shop)['cash'], Decimal('80.00'))

        movement, _ = self._distribute(destination='personal', amount=Decimal('10'))
        state = independent_financial_state(self.shop)
        self.assertIsNone(movement.expense)
        self.assertEqual(state['phone_profit'], Decimal('70.00'))
        self.assertEqual(state['profit_available'], Decimal('70.00'))
        self.assertEqual(state['cash'], Decimal('70.00'))
        self.assertEqual(financial_balances(self.shop)['cash'], Decimal('70.00'))
        self.assertEqual(CashMovement.objects.filter(shop=self.shop).count(), 2)

    def test_retained_profit_is_logged_without_creating_profit_or_spending_cash(self):
        self._create_phone_profit(Decimal('100'))

        movement, _ = self._distribute(
            destination='available_profit',
            amount=Decimal('40'),
        )
        state = independent_financial_state(self.shop)

        self.assertEqual(movement.destination, 'available_profit')
        self.assertEqual(state['phone_profit'], Decimal('100.00'))
        self.assertEqual(state['profit_available'], Decimal('100.00'))
        self.assertEqual(state['cash'], Decimal('100.00'))
        self.assertEqual(CashMovement.objects.filter(shop=self.shop).count(), 0)

    def test_distribution_cannot_exceed_available_activity_profit(self):
        self._create_phone_profit(Decimal('100'))

        with self.assertRaises(ValidationError):
            self._distribute(destination='phone_capital', amount=Decimal('101'))

        self.assertFalse(
            IndependentMovement.objects.filter(
                shop=self.shop,
                kind=IndependentMovement.PROFIT_DISTRIBUTION,
            ).exists()
        )

    def test_repeated_distribution_request_does_not_repeat_financial_effects(self):
        self._create_phone_profit(Decimal('100'))
        external_ref = 'repeated-profit-request'
        params = {
            'shop': self.shop,
            'source': 'phone_profit',
            'destination': 'personal',
            'amount': Decimal('20'),
            'reason': 'repeat request',
            'occurred_at': timezone.now(),
            'external_ref': external_ref,
            'created_by': self.user,
        }

        first, created = record_profit_distribution(**params)
        repeated, repeated_created = record_profit_distribution(**params)

        self.assertTrue(created)
        self.assertFalse(repeated_created)
        self.assertEqual(first.pk, repeated.pk)
        self.assertEqual(IndependentMovement.objects.filter(shop=self.shop).count(), 1)
        self.assertEqual(CashMovement.objects.filter(shop=self.shop).count(), 1)
        self.assertEqual(independent_financial_state(self.shop)['profit_available'], Decimal('80.00'))

    def _create_phone_profit(self, amount):
        product = Product.objects.create(
            shop=self.shop,
            name='Phone',
            color='Black',
            storage='128GB',
            buy_price=Decimal('100'),
            sell_price=Decimal('200'),
            quantity=1,
        )
        Sale.objects.create(
            shop=self.shop,
            product=product,
            quantity=1,
            unit_sale_price=Decimal('200'),
            unit_buy_price=Decimal('100'),
            total_sale=Decimal('200'),
            total_cost=Decimal('100'),
            profit=amount,
        )

    def _distribute(self, destination, amount):
        return record_profit_distribution(
            shop=self.shop,
            source='phone_profit',
            destination=destination,
            amount=amount,
            reason='test distribution',
            occurred_at=timezone.now(),
            external_ref=f'test-distribution-{IndependentMovement.objects.count()}',
            created_by=self.user,
        )


class LegacyFinanceCutoverTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='legacy-cutover-owner',
            password='test',
        )
        self.shop = Shop.objects.create(name='Legacy cutover', slug='legacy-cutover')
        self.membership = ShopMembership.objects.create(
            shop=self.shop,
            user=self.user,
            role=ShopMembership.Role.OWNER,
        )
        self.client.force_login(self.user)
        session = self.client.session
        session[SESSION_KEY] = self.membership.pk
        session.save()
        IndependentMovement.objects.create(
            shop=self.shop,
            kind=IndependentMovement.CAPITAL_WITHDRAWAL,
            source='phone_capital',
            destination='personal',
            amount=Decimal('25'),
            occurred_at=timezone.now(),
            external_ref='old-capital-withdrawal',
        )

    def test_cutover_requires_review_and_preserves_legacy_movement_without_replaying_it(self):
        url = reverse('finance:opening')
        data = {
            'phone_capital_opening': '100',
            'accessory_capital_opening': '100',
            'cash_opening_balance': '200',
        }
        blocked = self.client.post(url, data)
        self.assertEqual(blocked.status_code, 200)
        self.assertIsNone(AccountingProfile.objects.get(shop=self.shop).opening_entry_id)
        self.assertTrue(IndependentMovement.objects.filter(shop=self.shop).exists())

        data['legacy_reconciled'] = 'on'
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 302)

        profile = AccountingProfile.objects.get(shop=self.shop)
        self.assertEqual(profile.legacy_snapshot['record_counts']['independent_movements'], 1)
        self.assertEqual(profile.legacy_reviewed_by, self.user)
        self.assertEqual(IndependentMovement.objects.filter(shop=self.shop).count(), 1)
        self.assertEqual(ledger_summary(self.shop)['phone_capital'], Decimal('100.00'))
