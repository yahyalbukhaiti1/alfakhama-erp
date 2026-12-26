from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import AccountLoginView, signup_view


app_name = 'accounts'

urlpatterns = [
    path('login/', AccountLoginView.as_view(), name='login'),
    path('signup/', signup_view, name='signup'),
    path('logout/', LogoutView.as_view(), name='logout'),
]
