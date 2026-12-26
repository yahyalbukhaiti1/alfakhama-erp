from django.urls import path

from . import views


app_name = 'accessories'


urlpatterns = [

    path(
        '',
        views.accessory_list,
        name='list'
    ),

    path(
        'add/',
        views.accessory_create,
        name='add'
    ),

    path(
        'edit/<int:pk>/',
        views.accessory_update,
        name='edit'
    ),

    path(
        'delete/<int:pk>/',
        views.accessory_delete,
        name='delete'
    ),

    path(
        'sales/',
        views.accessory_sale_list,
        name='sales'
    ),

    path(
        'sales/add/',
        views.accessory_sale_create,
        name='sale_add'
    ),

    path(
        'sales/add/<int:accessory_id>/',
        views.accessory_sale_create,
        name='sale_add_for_accessory'
    ),
]