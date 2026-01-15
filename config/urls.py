"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import path, include, reverse_lazy
from django.contrib.auth import views as auth_views
from mailings.views import IndexView
from users.views import register, confirm_email, logout_view

urlpatterns = [
    path('admin/', admin.site.urls),

    # Аутентификация
    path('accounts/login/', auth_views.LoginView.as_view(
        template_name='mailings/registration/login.html',
        redirect_authenticated_user=True
    ), name='login'),

    path('accounts/logout/', logout_view, name='logout'),

    path('accounts/password_reset/', auth_views.PasswordResetView.as_view(
        template_name='mailings/registration/password_reset.html',
        email_template_name='mailings/registration/password_reset_email.html',
        subject_template_name='mailings/registration/password_reset_subject.txt',
        success_url=reverse_lazy('password_reset_done')
    ), name='password_reset'),

    path('accounts/password_reset/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='mailings/registration/password_reset_done.html'
    ), name='password_reset_done'),

    path('accounts/reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='mailings/registration/password_reset_confirm.html',
        success_url=reverse_lazy('password_reset_complete')
    ), name='password_reset_confirm'),

    path('accounts/reset/done/', auth_views.PasswordResetCompleteView.as_view(
        template_name='mailings/registration/password_reset_complete.html'
    ), name='password_reset_complete'),

    # Регистрация
    path('accounts/register/', register, name='register'),
    path('accounts/confirm/<uidb64>/<token>/', confirm_email, name='confirm_email'),
    
    # Основное приложение
    path('', IndexView.as_view(), name='home'),
    path('mailings/', include('mailings.urls')),
]