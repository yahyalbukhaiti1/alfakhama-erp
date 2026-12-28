from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import (
    AccountLoginView,
    force_password_change_view,
    password_reset_request_view,
    password_reset_verify_view,
    signup_view,
)


app_name = 'accounts'

urlpatterns = [
    path('login/', AccountLoginView.as_view(), name='login'),
    path('signup/', signup_view, name='signup'),
    path('password-reset/', password_reset_request_view, name='password_reset'),
    path('password-reset/verify/', password_reset_verify_view, name='password_reset_verify'),
    path('change-password/', force_password_change_view, name='force_password_change'),
    path('logout/', LogoutView.as_view(), name='logout'),
]
