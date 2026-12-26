from django.urls import path

from . import views


app_name = "suppliers"


urlpatterns = [

    # =========================
    # الموردين
    # =========================

    path(
        "",
        views.supplier_list,
        name="supplier_list"
    ),

    path(
        "add/",
        views.supplier_create,
        name="supplier_create"
    ),

    path(
        "<int:pk>/",
        views.supplier_detail,
        name="supplier_detail"
    ),

    path(
        "<int:pk>/edit/",
        views.supplier_edit,
        name="supplier_edit"
    ),

    path(
        "<int:pk>/delete/",
        views.supplier_delete,
        name="supplier_delete"
    ),

    # =========================
    # المشتريات
    # =========================

    path(
        "purchases/",
        views.purchase_list,
        name="purchase_list"
    ),

    path(
        "purchases/add/",
        views.purchase_create,
        name="purchase_create"
    ),

    path(
        "purchases/<int:pk>/",
        views.purchase_detail,
        name="purchase_detail"
    ),
]