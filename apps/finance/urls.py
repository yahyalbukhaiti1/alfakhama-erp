from django.urls import path

from . import views

app_name = 'finance'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('profits/', views.profits_page, name='profits_page'),
    path('months/', views.months_archive_page, name='months_archive'),
    path('months/close/', views.close_month_action, name='close_month_action'),
    path('capital/phones/', views.capital_phones_page, name='capital_phones_page'),
    path('capital/accessories/', views.capital_accessories_page, name='capital_accessories_page'),
    path('quick-action/', views.quick_capital_action, name='quick_action'),
    path('where-profits-went/', views.where_profits_went, name='where_profits_went'),
    path('opening/', views.opening_balances, name='opening'),
    path('withdrawals/', views.ledger_withdrawal_form, name='withdrawal_form'),
    path('withdrawals/add/', views.ledger_withdrawal_create, name='withdrawal_create'),
    path('independent/opening/', views.opening_balances, name='independent_opening'),
    path('independent/movement/', views.liquidity_transfer_form, name='independent_movement_form'),
    path('independent/movement/add/', views.liquidity_transfer_create, name='independent_movement_create'),
    path('profits/distribute/', views.ledger_profit_withdrawal_form, name='profit_distribution_form'),
    path('profits/distribute/add/', views.ledger_withdrawal_create, name='profit_distribution_create'),
    path('reports/excel/', views.ledger_monthly_report_download, name='independent_report_excel'),
    path('reports/statements/', views.financial_statements_view, name='statements'),
    path('capital/withdraw/', views.ledger_withdrawal_form, name='capital_withdrawal_form'),
    path('capital/withdraw/add/', views.ledger_withdrawal_create, name='capital_withdrawal_create'),
    path('capital/return/', views.ledger_reimbursement_form, name='capital_return_form'),
    path('capital/return/add/', views.ledger_reimbursement_create, name='capital_return_create'),
    path('journal/<int:pk>/reverse/', views.journal_reverse, name='journal_reverse'),
    path('transfers/', views.liquidity_transfer_form, name='liquidity_transfer'),
    path('transfers/add/', views.liquidity_transfer_create, name='liquidity_transfer_create'),
    path('payments/customer/', views.customer_receipt_form, name='customer_receipt'),
    path('payments/customer/add/', views.customer_receipt_create, name='customer_receipt_create'),
    path('payments/supplier/', views.supplier_payment_form, name='supplier_payment'),
    path('payments/supplier/add/', views.supplier_payment_create, name='supplier_payment_create'),
    path('payments/service-costs/', views.service_cost_payment_form, name='service_cost_payment'),
    path('payments/service-costs/add/', views.service_cost_payment_create, name='service_cost_payment_create'),
]
