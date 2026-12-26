from django.urls import path

from . import views


app_name = 'invoices'


urlpatterns = [

    path(
        '',
        views.invoice_list,
        name='list'
    ),

    path(
        'add/',
        views.invoice_create,
        name='add'
    ),

    path(
        '<int:pk>/',
        views.invoice_detail,
        name='detail'
    ),

]