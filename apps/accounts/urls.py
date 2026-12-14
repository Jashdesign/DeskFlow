"""Authentication API, mounted at /api/v1/auth/ by config/urls.py."""

from django.urls import path

from . import views

urlpatterns = [
    path('login/', views.LoginView.as_view(), name='token-login'),
    path('refresh/', views.RefreshView.as_view(), name='token-refresh'),
    path('logout/', views.LogoutView.as_view(), name='token-logout'),
    path('password-reset/', views.PasswordResetRequestView.as_view(), name='password-reset'),
    path(
        'password-reset/confirm/',
        views.PasswordResetConfirmView.as_view(),
        name='password-reset-confirm',
    ),
    path('me/', views.CurrentUserView.as_view(), name='current-user'),
]
