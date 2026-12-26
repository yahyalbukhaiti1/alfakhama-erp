from django.urls import path

from . import views

app_name = 'backup'

urlpatterns = [
    path('', views.backup_dashboard, name='dashboard'),
    path('create/', views.backup_create, name='create'),
    path('download/<str:filename>/', views.backup_download, name='download'),
]
