from django.urls import path

from . import views


app_name = "import_export"


urlpatterns = [

    # صفحة التصدير الرئيسية
    path(
        "",
        views.export_dashboard,
        name="dashboard",
    ),

    # تصدير الجوالات
    path(
        "products/",
        views.export_products_excel,
        name="export_products",
    ),

    # جميع المبيعات
    path(
        "sales/",
        views.export_sales_excel,
        name="export_sales",
    ),

    # مبيعات اليوم
    path(
        "sales/today/",
        views.export_sales_today_excel,
        name="export_sales_today",
    ),

    # مبيعات الشهر
    path(
        "sales/month/",
        views.export_sales_month_excel,
        name="export_sales_month",
    ),

    # مبيعات السنة
    path(
        "sales/year/",
        views.export_sales_year_excel,
        name="export_sales_year",
    ),

    # من تاريخ إلى تاريخ
    path(
        "sales/date-range/",
        views.export_sales_date_range_excel,
        name="export_sales_date_range",
    ),
]