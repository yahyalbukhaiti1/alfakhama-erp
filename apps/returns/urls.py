from django.urls import path

from . import views


app_name = 'returns'


urlpatterns = [

    path(
        '',
        views.return_list,
        name='list'
    ),

    path(
        'add/',
        views.return_create,
        name='create'
    ),

    # Keep the earlier public route aliases used by bookmarks and older forms.
    path('create/', views.return_create, name='add'),
    path('register/', views.return_create, name='register'),
    path('accessory-sales/<int:sale_id>/', views.accessory_sale_info, name='accessory_sale_info'),

    path(
        'invoice-items/<int:invoice_id>/',
        views.invoice_items,
        name='invoice_items'
    ),

]
