from django.urls import path

from . import views

app_name = 'accounting'

urlpatterns = [
    path('stock-adjustments/', views.stock_adjustment_list, name='stock_adjustments'),
    path('stock-adjustments/add/', views.stock_adjustment_create, name='stock_adjustment_create'),
]
