from django.urls import path

from . import views


app_name = 'reports'


urlpatterns = [

    path(
        '',
        views.reports_dashboard,
        name='dashboard'
    ),

    path(
        'sales/',
        views.sales_report,
        name='sales'
    ),

    path(
        'profits/',
        views.profit_report,
        name='profits'
    ),

    path(
        'stock/',
        views.stock_report,
        name='stock'
    ),

    path(
        'repairs/',
        views.repairs_report,
        name='repairs'
    ),

    path(
        'expenses/',
        views.expenses_report,
        name='expenses'
    ),

    path(
        'financial/',
        views.financial_report,
        name='financial'
    ),

]