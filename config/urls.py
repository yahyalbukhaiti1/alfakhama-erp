from django.contrib import admin
from django.urls import include, path


urlpatterns = [

    path(
        'accounts/',
        include('apps.accounts.urls')
    ),

    path(
        'shops/',
        include('apps.tenants.urls')
    ),

    path(
        'admin/',
        admin.site.urls
    ),

    path(
        '',
        include('apps.dashboard.urls')
    ),

    path(
        'products/',
        include('apps.products.urls')
    ),

    path(
        'sales/',
        include('apps.sales.urls')
    ),

    path(
        'accessories/',
        include('apps.accessories.urls')
    ),

    path(
        'invoices/',
        include('apps.invoices.urls')
    ),
path(
    'returns/',
    include('apps.returns.urls')
),
    path(
        'finance/',
        include('apps.finance.urls')
    ),
path(
    'expenses/',
    include('apps.expenses.urls')
),
path(
    'repairs/',
    include('apps.repairs.urls')
),
path(
    'reports/',
    include('apps.reports.urls')
),
path(
    "settings/",
    include("apps.settings_app.urls")
),
    path(
        "suppliers/",
        include("apps.suppliers.urls")
    ),
    path(
        "customers/",
        include("apps.customers.urls")
    ),
    path(
        "notifications/",
        include("apps.notifications.urls")
    ),
    path(
        "backup/",
        include("apps.backup.urls")
    ),
    path(
        "accounting/",
        include("apps.accounting.urls")
    ),
   path(
    "export/",
    include("apps.import_export.urls")
),
]
