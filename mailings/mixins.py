from django.contrib.auth.mixins import UserPassesTestMixin, LoginRequiredMixin
from django.shortcuts import redirect
from django.contrib import messages
from django.urls import reverse_lazy


class OwnerRequiredMixin(LoginRequiredMixin):
    """Миксин для проверки владельца объекта"""

    def get_queryset(self):
        queryset = super().get_queryset()

        # Если пользователь менеджер, показываем все объекты
        if self.request.user.has_perm('mailings.can_view_all_mailings'):
            return queryset

        # Иначе показываем только свои объекты
        return queryset.filter(owner=self.request.user)


class ManagerRequiredMixin(UserPassesTestMixin):
    """Миксин для проверки прав менеджера"""

    def test_func(self):
        return self.request.user.has_perm('mailings.can_view_all_mailings')

    def handle_no_permission(self):
        messages.error(self.request, 'У вас нет прав для доступа к этой странице.')
        return redirect('mailings:index')


class UserAccessMixin(LoginRequiredMixin):
    """Миксин для контроля доступа пользователей"""

    def dispatch(self, request, *args, **kwargs):
        # Проверяем, не заблокирован ли пользователь
        if hasattr(request.user, 'profile') and request.user.profile.blocked:
            messages.error(request, 'Ваш аккаунт заблокирован.')
            # Используем абсолютный URL для logout, чтобы избежать редиректов
            from django.contrib.auth import logout
            logout(request)
            return redirect('mailings:index')

        # Проверяем, подтвержден ли email
        if hasattr(request.user, 'profile') and not request.user.profile.email_confirmed:
            messages.warning(request, 'Подтвердите ваш email для полного доступа.')

        return super().dispatch(request, *args, **kwargs)