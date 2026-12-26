from decimal import Decimal
from datetime import date
import tempfile

from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accessories.models import Accessory, AccessorySale
from apps.customers.models import Customer
from apps.invoices.models import Invoice
from apps.repairs.models import Repair
from apps.suppliers.models import Purchase, PurchaseItem, Supplier
from apps.tenants.models import Shop, ShopMembership

from .models import Account, JournalEntry, JournalLine, MonthlyFinanceReport, PartyPayment
from .services import (
    ensure_chart_of_accounts,
    financial_statements,
    initialize_opening_balances,
    ledger_summary,
    post_journal,
    post_owner_withdrawal,
    post_party_payment,
    post_purchase,
    post_sale,
    post_repair,
    post_service_cost_payment,
    reimburse_capital_from_profit,
    reverse_journal_entry,
)


class DoubleEntryLedgerTests(TestCase):
    def setUp(self):
        self.shop = Shop.objects.create(name='Accounting shop', slug='accounting-shop')
        initialize_opening_balances(
            shop=self.shop,
            phone_capital=Decimal('0'),
            accessory_capital=Decimal('300000'),
            cash=Decimal('300000'),
        )

    def _assert_shop_entries_balanced(self):
        for entry in JournalEntry.objects.filter(shop=self.shop, status=JournalEntry.Status.POSTED):
            totals = entry.lines.aggregate(
                debit_sum=Sum('debit'),
                credit_sum=Sum('credit'),
            )
            self.assertEqual(totals['debit_sum'], totals['credit_sum'])
            self.assertGreaterEqual(entry.lines.count(), 2)

    def test_accessory_purchase_withdrawal_and_reimbursement_example(self):
        supplier = Supplier.objects.create(shop=self.shop, name='Supplier')
        accessory = Accessory.objects.create(
            shop=self.shop,
            name='Charger',
            buy_price=Decimal('1500'),
            sell_price=Decimal('2000'),
            quantity=0,
        )
        purchase = Purchase.objects.create(
            shop=self.shop,
            supplier=supplier,
            payment_method=Purchase.PAYMENT_CASH,
            total_amount=Decimal('4500'),
        )
        PurchaseItem.objects.create(
            shop=self.shop,
            purchase=purchase,
            accessory=accessory,
            quantity=3,
            unit_cost=Decimal('1500'),
        )
        accessory.quantity = 3
        accessory.save(update_fields=('quantity', 'updated_at'))
        purchase_entry, purchase_created = post_purchase(shop=self.shop, purchase=purchase)
        purchase_retry, purchase_retry_created = post_purchase(shop=self.shop, purchase=purchase)
        self.assertTrue(purchase_created)
        self.assertFalse(purchase_retry_created)
        self.assertEqual(purchase_entry.pk, purchase_retry.pk)

        sale = AccessorySale.objects.create(
            shop=self.shop,
            accessory=accessory,
            quantity=3,
            unit_sale_price=Decimal('2000'),
            unit_buy_price=Decimal('1500'),
            payment_method=AccessorySale.PAYMENT_CASH,
            paid_amount=Decimal('6000'),
            remaining_amount=Decimal('0'),
            total_sale=Decimal('6000'),
            total_cost=Decimal('4500'),
            profit=Decimal('1500'),
        )
        post_sale(
            shop=self.shop,
            source_key=f'accessory-sale:{sale.pk}',
            activity=Account.Activity.ACCESSORIES,
            total=Decimal('6000'),
            cost=Decimal('4500'),
            paid=Decimal('6000'),
        )

        state = ledger_summary(self.shop)
        self.assertEqual(state['accessory_profit_available'], Decimal('1500.00'))
        self.assertEqual(state['account_balances']['cogs_accessories'], Decimal('4500.00'))
        withdrawal, created = post_owner_withdrawal(
            shop=self.shop,
            source='accessories',
            amount=Decimal('6000'),
            reason='سحب كامل المتحصل',
            request_key='accessory-withdrawal-example',
        )
        self.assertTrue(created)
        withdrawal_retry, withdrawal_retry_created = post_owner_withdrawal(
            shop=self.shop,
            source='accessories',
            amount=Decimal('6000'),
            reason='إعادة إرسال الطلب نفسه',
            request_key='accessory-withdrawal-example',
        )
        self.assertFalse(withdrawal_retry_created)
        self.assertEqual(withdrawal.pk, withdrawal_retry.pk)
        self.assertEqual(withdrawal.lines.get(account__system_key='capital_draw_accessories').debit, Decimal('4500.00'))
        self.assertEqual(withdrawal.lines.get(account__system_key='profit_draw_accessories').debit, Decimal('1500.00'))
        self.assertEqual(ledger_summary(self.shop)['accessory_deficit'], Decimal('4500.00'))

        profit_entry, created = post_journal(
            shop=self.shop,
            source_key='later-accessory-profit',
            description='ربح لاحق',
            lines=[
                {'account': 'cash', 'debit': Decimal('7000')},
                {
                    'account': 'revenue_accessories',
                    'credit': Decimal('7000'),
                    'activity': Account.Activity.ACCESSORIES,
                },
            ],
        )
        self.assertTrue(created)
        reimbursement, created = reimburse_capital_from_profit(
            shop=self.shop,
            source='accessories',
            amount=Decimal('4500'),
            request_key='accessory-reimbursement-example',
        )
        self.assertTrue(created)
        reimbursement_retry, reimbursement_retry_created = reimburse_capital_from_profit(
            shop=self.shop,
            source='accessories',
            amount=Decimal('4500'),
            request_key='accessory-reimbursement-example',
        )
        self.assertFalse(reimbursement_retry_created)
        self.assertEqual(reimbursement.pk, reimbursement_retry.pk)
        self.assertEqual(
            reimbursement.lines.get(account__system_key='profit_reinvestment_accessories').debit,
            Decimal('4500.00'),
        )
        state = ledger_summary(self.shop)
        self.assertEqual(state['accessory_deficit'], Decimal('0.00'))
        self.assertEqual(state['profit_available'], Decimal('2500.00'))
        self.assertEqual(state['cash'], Decimal('302500.00'))
        self._assert_shop_entries_balanced()

    def test_posting_is_idempotent_and_reuses_reference_only_for_same_entry(self):
        lines = [
            {'account': 'cash', 'debit': Decimal('25')},
            {'account': 'revenue_accessories', 'credit': Decimal('25')},
        ]
        first, created = post_journal(
            shop=self.shop,
            source_key='same-request',
            description='Test sale',
            lines=lines,
        )
        second, created_again = post_journal(
            shop=self.shop,
            source_key='same-request',
            description='Retry',
            lines=lines,
        )
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(first.pk, second.pk)
        with self.assertRaises(ValidationError):
            post_journal(
                shop=self.shop,
                source_key='same-request',
                description='Different sale',
                lines=[
                    {'account': 'cash', 'debit': Decimal('30')},
                    {'account': 'revenue_accessories', 'credit': Decimal('30')},
                ],
            )
        self._assert_shop_entries_balanced()

    def test_activity_withdrawal_does_not_consume_another_activity_profit(self):
        post_journal(
            shop=self.shop,
            source_key='phone-only-profit',
            description='Phone activity profit',
            lines=[
                {'account': 'cash', 'debit': Decimal('1000')},
                {
                    'account': 'revenue_phones',
                    'credit': Decimal('1000'),
                    'activity': Account.Activity.PHONES,
                },
            ],
        )
        withdrawal, created = post_owner_withdrawal(
            shop=self.shop,
            source='accessories',
            amount=Decimal('1000'),
            reason='Accessory capital withdrawal',
            request_key='accessory-without-profit',
        )
        state = ledger_summary(self.shop)
        self.assertTrue(created)
        self.assertEqual(state['phone_profit_available'], Decimal('1000.00'))
        self.assertEqual(state['accessory_profit_available'], Decimal('0.00'))
        self.assertEqual(state['accessory_deficit'], Decimal('1000.00'))
        self.assertFalse(withdrawal.lines.filter(account__system_key='profit_draw_accessories').exists())

    def test_accounts_and_customer_relationships_are_shop_scoped(self):
        other_shop = Shop.objects.create(name='Other shop', slug='other-accounting-shop')
        customer = Customer.objects.create(shop=other_shop, name='Other customer')
        with self.assertRaises(ValidationError):
            post_sale(
                shop=self.shop,
                source_key='cross-tenant-sale',
                activity=Account.Activity.ACCESSORIES,
                total=Decimal('100'),
                cost=Decimal('50'),
                paid=Decimal('0'),
                customer=customer,
            )

        foreign_account = ensure_chart_of_accounts(other_shop)['cash']
        with self.assertRaises(ValidationError):
            post_journal(
                shop=self.shop,
                source_key='cross-tenant-account',
                description='Invalid cross-tenant entry',
                lines=[
                    {'account': foreign_account, 'debit': Decimal('10')},
                    {'account': 'revenue_accessories', 'credit': Decimal('10')},
                ],
            )
        self.assertFalse(JournalEntry.objects.filter(shop=self.shop, source_key='cross-tenant-sale').exists())

    def test_customer_receipt_updates_receivable_and_is_idempotent(self):
        customer = Customer.objects.create(shop=self.shop, name='Customer')
        invoice = Invoice.objects.create(
            shop=self.shop,
            customer=customer,
            customer_name=customer.name,
            payment_method=Invoice.PAYMENT_CREDIT,
            total_amount=Decimal('100'),
            paid_amount=Decimal('0'),
        )
        post_journal(
            shop=self.shop,
            source_key='opening-customer-invoice',
            description='Existing invoice balance',
            lines=[
                {'account': 'receivables', 'debit': Decimal('100'), 'customer': customer},
                {'account': 'revenue_other', 'credit': Decimal('100')},
            ],
        )

        entry, created = post_party_payment(
            shop=self.shop,
            kind=PartyPayment.Kind.CUSTOMER_RECEIPT,
            party=customer,
            amount=Decimal('40'),
            request_key='customer-receipt-once',
        )
        retry, created_again = post_party_payment(
            shop=self.shop,
            kind=PartyPayment.Kind.CUSTOMER_RECEIPT,
            party=customer,
            amount=Decimal('40'),
            request_key='customer-receipt-once',
        )
        invoice.refresh_from_db()
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(entry.pk, retry.pk)
        self.assertEqual(invoice.paid_amount, Decimal('40.00'))
        self.assertEqual(invoice.remaining_amount, Decimal('60.00'))
        self.assertEqual(ledger_summary(self.shop)['receivables'], Decimal('60.00'))
        self.assertEqual(PartyPayment.objects.filter(shop=self.shop).count(), 1)

    def test_reimbursement_cannot_exceed_activity_profit_or_capital_deficit(self):
        with self.assertRaises(ValidationError):
            reimburse_capital_from_profit(
                shop=self.shop,
                source='accessories',
                amount=Decimal('1'),
                request_key='no-deficit',
            )

    def test_repair_cost_is_accrued_and_paid_once_from_cash(self):
        repair = Repair.objects.create(
            shop=self.shop,
            service_type='maintenance',
            device_model='Phone A',
            problem='Screen repair',
            repair_cost=Decimal('200'),
            labor_charge=Decimal('300'),
            paid_amount=Decimal('500'),
        )
        post_repair(shop=self.shop, repair=repair)
        self.assertEqual(ledger_summary(self.shop)['service_cost_payable'], Decimal('200.00'))

        entry, created = post_service_cost_payment(
            shop=self.shop,
            amount=Decimal('200'),
            source_account_key='cash',
            request_key='repair-cost-payment',
        )
        retry, created_again = post_service_cost_payment(
            shop=self.shop,
            amount=Decimal('200'),
            source_account_key='cash',
            request_key='repair-cost-payment',
        )

        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(entry.pk, retry.pk)
        self.assertEqual(ledger_summary(self.shop)['service_cost_payable'], Decimal('0.00'))
        self.assertEqual(ledger_summary(self.shop)['cash'], Decimal('300300.00'))
        with self.assertRaises(ValidationError):
            post_service_cost_payment(
                shop=self.shop,
                amount=Decimal('1'),
                source_account_key='cash',
                request_key='overpayment',
            )

    def test_financial_statements_balance_and_include_period_profit(self):
        post_journal(
            shop=self.shop,
            source_key='statement-period-sale',
            description='Sale for statement test',
            lines=[
                {'account': 'cash', 'debit': Decimal('100')},
                {
                    'account': 'revenue_accessories',
                    'credit': Decimal('100'),
                    'activity': Account.Activity.ACCESSORIES,
                },
            ],
        )
        statements = financial_statements(
            self.shop,
            start_date=date.today(),
            end_date=date.today(),
        )

        self.assertTrue(statements['trial_balance_balanced'])
        self.assertTrue(statements['balance_sheet']['balanced'])
        self.assertEqual(statements['income_statement']['net_income'], Decimal('100.00'))
        self.assertEqual(
            statements['cash_flow']['net_change'],
            statements['cash_flow']['operating']
            + statements['cash_flow']['investing']
            + statements['cash_flow']['financing'],
        )
        self.assertEqual(
            statements['cash_flow']['closing_cash'],
            ledger_summary(self.shop)['cash'],
        )


class FinanceDashboardTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username='ledger-owner', password='test-password')
        self.shop = Shop.objects.create(name='Ledger dashboard shop', slug='ledger-dashboard-shop')
        ShopMembership.objects.create(
            shop=self.shop,
            user=self.user,
            role=ShopMembership.Role.OWNER,
        )
        initialize_opening_balances(
            shop=self.shop,
            phone_capital=Decimal('1000'),
            accessory_capital=Decimal('1000'),
            cash=Decimal('2000'),
        )
        self.client.force_login(self.user)

    def _assert_shop_entries_balanced(self):
        for entry in JournalEntry.objects.filter(shop=self.shop, status=JournalEntry.Status.POSTED):
            totals = entry.lines.aggregate(
                debit_sum=Sum('debit'),
                credit_sum=Sum('credit'),
            )
            self.assertEqual(totals['debit_sum'], totals['credit_sum'])
            self.assertGreaterEqual(entry.lines.count(), 2)

    def test_dashboard_and_finance_forms_render_with_tenant_scoped_routes(self):
        for route_name in (
            'finance:dashboard',
            'finance:withdrawal_form',
            'finance:capital_return_form',
            'finance:customer_receipt',
            'finance:supplier_payment',
            'finance:service_cost_payment',
            'finance:statements',
            'finance:liquidity_transfer',
        ):
            response = self.client.get(reverse(route_name))
            self.assertEqual(response.status_code, 200, route_name)

    def test_financial_statements_excel_export(self):
        response = self.client.get(
            reverse('finance:statements'),
            {'period': 'year', 'year': date.today().year, 'format': 'xlsx'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )

    def test_financial_statements_exclude_other_shop_entries(self):
        other_shop = Shop.objects.create(name='Other statement shop', slug='other-statement-shop')
        post_journal(
            shop=other_shop,
            source_key='other-shop-statement-sale',
            description='Another shop sale',
            lines=[
                {'account': 'cash', 'debit': Decimal('900')},
                {'account': 'revenue_accessories', 'credit': Decimal('900')},
            ],
        )

        statements = financial_statements(
            self.shop,
            start_date=date.today(),
            end_date=date.today(),
        )
        self.assertEqual(statements['income_statement']['net_income'], Decimal('0.00'))

    def test_monthly_excel_is_saved_and_retrievable(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        settings_override = override_settings(MEDIA_ROOT=media.name)
        settings_override.enable()
        self.addCleanup(settings_override.disable)

        url = reverse('finance:independent_report_excel') + '?month=2026-12'
        first = self.client.get(url)
        report = MonthlyFinanceReport.objects.get(
            shop=self.shop,
            period=date(2026, 12, 1),
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first['Content-Type'], 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        self.assertTrue(report.excel_file.name)
        first_content = first.content

        second = self.client.get(url)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.content, first_content)

    def test_supplier_payment_updates_purchase_and_payable_once(self):
        supplier = Supplier.objects.create(shop=self.shop, name='Supplier')
        accessory = Accessory.objects.create(
            shop=self.shop,
            name='Cable',
            buy_price=Decimal('100'),
            sell_price=Decimal('150'),
            quantity=0,
        )
        purchase = Purchase.objects.create(
            shop=self.shop,
            supplier=supplier,
            payment_method=Purchase.PAYMENT_CREDIT,
            total_amount=Decimal('100'),
            paid_amount=Decimal('0'),
        )
        PurchaseItem.objects.create(
            shop=self.shop,
            purchase=purchase,
            accessory=accessory,
            quantity=1,
            unit_cost=Decimal('100'),
        )
        post_purchase(shop=self.shop, purchase=purchase)

        entry, created = post_party_payment(
            shop=self.shop,
            kind=PartyPayment.Kind.SUPPLIER_PAYMENT,
            party=supplier,
            amount=Decimal('40'),
            request_key='supplier-payment-once',
        )
        retry, created_again = post_party_payment(
            shop=self.shop,
            kind=PartyPayment.Kind.SUPPLIER_PAYMENT,
            party=supplier,
            amount=Decimal('40'),
            request_key='supplier-payment-once',
        )
        purchase.refresh_from_db()
        state = ledger_summary(self.shop)
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(entry.pk, retry.pk)
        self.assertEqual(purchase.paid_amount, Decimal('40.00'))
        self.assertEqual(purchase.remaining_amount, Decimal('60.00'))
        self.assertEqual(state['payables'], Decimal('60.00'))
        self.assertEqual(PartyPayment.objects.filter(shop=self.shop).count(), 1)

    def test_posted_journal_is_corrected_by_a_single_reversal(self):
        original, _ = post_journal(
            shop=self.shop,
            source_key='reversible-entry',
            description='Original entry',
            lines=[
                {'account': 'cash', 'debit': Decimal('20')},
                {'account': 'revenue_accessories', 'credit': Decimal('20')},
            ],
        )
        reversal, created = reverse_journal_entry(
            entry=original,
            reason='Correction',
        )
        self.assertTrue(created)
        self.assertEqual(reversal.reversal_of_id, original.pk)
        self.assertEqual(ledger_summary(self.shop)['cash'], Decimal('2000.00'))
        with self.assertRaises(ValidationError):
            reverse_journal_entry(entry=original, reason='Repeated correction')
        self._assert_shop_entries_balanced()
