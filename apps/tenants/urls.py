from django.urls import path

from . import views


app_name = 'tenants'

urlpatterns = [
    path('select/', views.select_shop, name='select-shop'),
    path('manage/', views.manage_shops, name='manage'),
]
