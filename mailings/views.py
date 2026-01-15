from django.shortcuts import render, get_object_or_404, redirect
from django.views.generic import TemplateView, ListView, CreateView, UpdateView, DeleteView, DetailView, View
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.utils import timezone
from django.db.models import Count, Q
from django.contrib import messages as django_messages
from django.core.exceptions import PermissionDenied, ValidationError
from .models import Client, Message, Mailing, MailingAttempt
from .mixins import OwnerRequiredMixin, ManagerRequiredMixin, UserAccessMixin
import threading
from .services.mail_simulator import MailSimulator
from users.models import CustomUser
from django.views.decorators.http import require_POST
from django.utils.decorators import method_decorator
from django.core.cache import cache



class IndexView(TemplateView):
    """Главная страница со статистикой"""
    template_name = 'mailings/index.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        cache_key = f'index_stats_{self.request.user.id if self.request.user.is_authenticated else "anon"}'

        # Пытаемся получить данные из кеша
        cached_stats = cache.get(cache_key)
        if cached_stats is not None:
            return {**context, **cached_stats}

        # Для неавторизованных пользователей показываем общую статистику
        if not self.request.user.is_authenticated:
            context['total_mailings'] = Mailing.objects.count()
            context['total_clients'] = Client.objects.count()
            context['total_messages'] = Message.objects.count()
            context['total_users'] = CustomUser.objects.count()
            context['active_mailings'] = Mailing.objects.filter(
                start_time__lte=now,
                end_time__gte=now,
                is_blocked=False
            ).count()

            # Уникальные получатели
            context['unique_recipients'] = Client.objects.filter(
                mailings__isnull=False
            ).distinct().count()

            stats_to_cache = {
                'total_mailings': context['total_mailings'],
                'active_mailings': context['active_mailings'],
                # ... другие статистические поля ...
            }
            # Сохраняем в кеш на 5 минут (300 секунд)
            cache.set(cache_key, stats_to_cache, timeout=300)
            return context

        # Проверяем, заблокирован ли пользователь (прямое поле в CustomUser)
        if self.request.user.is_authenticated and self.request.user.blocked:
            context['user_blocked'] = True
            return context

        # Для менеджеров показываем всю статистику
        if self.request.user.has_perm('mailings.can_view_all_mailings'):
            context['total_mailings'] = Mailing.objects.count()
            context['total_clients'] = Client.objects.count()
            context['total_messages'] = Message.objects.count()
            context['total_users'] = CustomUser.objects.count()
            context['active_mailings'] = Mailing.objects.filter(
                start_time__lte=now,
                end_time__gte=now,
                is_blocked=False
            ).count()
            context['unique_recipients'] = Client.objects.filter(
                mailings__isnull=False
            ).distinct().count()

            # Дополнительная статистика для менеджеров
            # Используем прямые поля CustomUser вместо profile
            context['blocked_users'] = CustomUser.objects.filter(
                blocked=True
            ).count()
            context['disabled_mailings'] = Mailing.objects.filter(
                is_blocked=True
            ).count()
            context['unconfirmed_users'] = CustomUser.objects.filter(
                email_confirmed=False
            ).count()
        else:
            # Для обычных пользователей показываем только их статистику
            user_mailings = Mailing.objects.filter(owner=self.request.user)
            user_clients = Client.objects.filter(owner=self.request.user)
            user_messages = Message.objects.filter(owner=self.request.user)

            context['total_mailings'] = user_mailings.count()
            context['total_clients'] = user_clients.count()
            context['total_messages'] = user_messages.count()
            context['total_users'] = CustomUser.objects.count()

            context['active_mailings'] = user_mailings.filter(
                start_time__lte=now,
                end_time__gte=now,
                is_blocked=False
            ).count()

            # Уникальные получатели пользователя (более эффективный запрос)
            context['unique_recipients'] = Client.objects.filter(
                mailings__in=user_mailings
            ).distinct().count()

            # Статистика по статусам для пользователя
            context['created_mailings'] = user_mailings.filter(
                start_time__gt=now,
                is_blocked=False
            ).count()
            context['completed_mailings'] = user_mailings.filter(
                end_time__lt=now,
                is_blocked=False
            ).count()
            context['disabled_mailings'] = user_mailings.filter(
                is_blocked=True
            ).count()

        return context


# ============ РАБОТА С РАССЫЛКАМИ ============

class MailingListView(UserAccessMixin, ListView):
    """Список рассылок"""
    model = Mailing
    template_name = 'mailings/mailings/list.html'
    context_object_name = 'mailing_list'
    paginate_by = 20

    def get_queryset(self):
        # Для менеджеров показываем все рассылки
        if self.request.user.has_perm('mailings.can_view_all_mailings'):
            queryset = Mailing.objects.all()
        else:
            # Для обычных пользователей показываем только их рассылки
            queryset = Mailing.objects.filter(owner=self.request.user)

        # Аннотируем количество получателей
        queryset = queryset.annotate(
            recipients_count=Count('recipients')
        ).select_related('message', 'owner').prefetch_related('recipients')

        # Фильтрация по статусу
        status = self.request.GET.get('status')
        now = timezone.now()

        if status:
            if status == 'created':
                queryset = queryset.filter(start_time__gt=now, is_blocked=False)
            elif status == 'active':
                queryset = queryset.filter(start_time__lte=now, end_time__gte=now, is_blocked=False)
            elif status == 'completed':
                queryset = queryset.filter(end_time__lt=now, is_blocked=False)
            elif status == 'disabled':
                queryset = queryset.filter(is_blocked=True)

        return queryset.order_by('-start_time')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()

        # Определяем набор рассылок для статистики
        if self.request.user.has_perm('mailings.can_view_all_mailings'):
            mailings = Mailing.objects.all()
        else:
            mailings = Mailing.objects.filter(owner=self.request.user)

        context['total_mailings'] = mailings.count()
        context['created_mailings'] = mailings.filter(
            start_time__gt=now,
            is_blocked=False
        ).count()
        context['active_mailings'] = mailings.filter(
            start_time__lte=now,
            end_time__gte=now,
            is_blocked=False
        ).count()
        context['completed_mailings'] = mailings.filter(
            end_time__lt=now,
            is_blocked=False
        ).count()
        context['disabled_mailings'] = mailings.filter(
            is_blocked=True
        ).count()

        context['is_manager'] = self.request.user.has_perm('mailings.can_view_all_mailings')
        return context


class MailingCreateView(UserAccessMixin, CreateView):
    """Создание новой рассылки"""
    model = Mailing
    template_name = 'mailings/mailings/create.html'
    fields = ['start_time', 'end_time', 'message', 'recipients']

    def get_success_url(self):
        return reverse_lazy('mailings:mailings')

    def get_form(self, form_class=None):
        form = super().get_form(form_class)

        # Настраиваем виджеты для полей
        form.fields['start_time'].widget.attrs.update({
            'class': 'form-control datetimepicker',
            'placeholder': 'Выберите дату и время начала'
        })
        form.fields['end_time'].widget.attrs.update({
            'class': 'form-control datetimepicker',
            'placeholder': 'Выберите дату и время окончания'
        })
        form.fields['message'].widget.attrs.update({
            'class': 'form-control'
        })
        form.fields['recipients'].widget.attrs.update({
            'class': 'form-control',
            'style': 'height: 150px;'
        })

        # Показываем только клиентов текущего пользователя
        if not self.request.user.has_perm('mailings.can_view_all_clients'):
            form.fields['recipients'].queryset = Client.objects.filter(owner=self.request.user)
        # Показываем только сообщения текущего пользователя
        if not self.request.user.has_perm('mailings.can_view_all_messages'):
            form.fields['message'].queryset = Message.objects.filter(owner=self.request.user)

        return form

    def form_valid(self, form):
        # Устанавливаем владельца
        mailing = form.save(commit=False)
        mailing.owner = self.request.user

        # Вызываем полную валидацию модели (включая clean())
        try:
            mailing.full_clean()
        except ValidationError as e:
            # Добавляем ошибки валидации в форму
            for field, errors in e.error_dict.items():
                for error in errors:
                    form.add_error(field, error)
            return self.form_invalid(form)

        response = super().form_valid(form)
        django_messages.success(self.request, 'Рассылка успешно создана!')
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Для выбора клиентов и сообщений
        context['clients'] = Client.objects.filter(owner=self.request.user)
        context['message_templates'] = Message.objects.filter(owner=self.request.user)
        return context


class MailingUpdateView(UserAccessMixin, UpdateView):
    """Редактирование рассылки"""
    model = Mailing
    template_name = 'mailings/mailings/update.html'

    def get_success_url(self):
        return reverse_lazy('mailings:mailings')

    def get_fields(self):
        # Менеджеры могут менять статус активности
        if self.request.user.has_perm('mailings.can_disable_mailings'):
            return ['start_time', 'end_time', 'message', 'recipients', 'is_active']
        return ['start_time', 'end_time', 'message', 'recipients']

    def get_form(self, form_class=None):
        form = super().get_form(form_class)

        # Настраиваем виджеты
        form.fields['start_time'].widget.attrs.update({
            'class': 'form-control datetimepicker'
        })
        form.fields['end_time'].widget.attrs.update({
            'class': 'form-control datetimepicker'
        })
        form.fields['message'].widget.attrs.update({
            'class': 'form-control'
        })
        form.fields['recipients'].widget.attrs.update({
            'class': 'form-control',
            'style': 'height: 150px;'
        })

        # Проверяем права доступа
        if not self.request.user.has_perm('mailings.can_view_all_mailings'):
            # Проверяем, что пользователь является владельцем
            if self.object.owner != self.request.user:
                raise PermissionDenied("У вас нет прав для редактирования этой рассылки")

            # Показываем только клиентов текущего пользователя
            form.fields['recipients'].queryset = Client.objects.filter(owner=self.request.user)
            # Показываем только сообщения текущего пользователя
            form.fields['message'].queryset = Message.objects.filter(owner=self.request.user)

        return form

    def form_valid(self, form):
        mailing = form.save(commit=False)

        # Вызываем полную валидацию модели (включая clean())
        try:
            mailing.full_clean()
        except ValidationError as e:
            # Добавляем ошибки валидации в форму
            for field, errors in e.error_dict.items():
                for error in errors:
                    form.add_error(field, error)
            return self.form_invalid(form)

        response = super().form_valid(form)
        django_messages.success(self.request, 'Рассылка успешно обновлена!')
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Для выбора клиентов и сообщений
        if not self.request.user.has_perm('mailings.can_view_all_clients'):
            context['clients'] = Client.objects.filter(owner=self.request.user)
        else:
            context['clients'] = Client.objects.all()

        if not self.request.user.has_perm('mailings.can_view_all_messages'):
            context['message_templates'] = Message.objects.filter(owner=self.request.user)
        else:
            context['message_templates'] = Message.objects.all()

        context['can_disable'] = self.request.user.has_perm('mailings.can_disable_mailings')
        return context


class MailingDeleteView(UserAccessMixin, DeleteView):
    """Удаление рассылки"""
    model = Mailing
    template_name = 'mailings/mailings/delete.html'
    success_url = reverse_lazy('mailings:mailings')

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        # Проверяем права доступа
        if not self.request.user.has_perm('mailings.can_view_all_mailings') and obj.owner != self.request.user:
            raise PermissionDenied("У вас нет прав для удаления этой рассылки")
        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Добавляем информацию о связанных объектах
        context['recipients_count'] = self.object.recipients.count()
        return context

    def form_valid(self, form):
        django_messages.success(self.request, 'Рассылка успешно удалена!')
        return super().form_valid(form)

# class MailingDetailView(LoginRequiredMixin, DetailView):
#     """Детальное представление рассылки с её попытками"""
#     model = Mailing
#     template_name = 'mailings/mailings/detail.html'
#     context_object_name = 'mailing'
#
#     def get_queryset(self):
#         """Только рассылки текущего пользователя"""
#         return Mailing.objects.filter(owner=self.request.user)
#
#     def get_context_data(self, **kwargs):
#         """Добавляем попытки отправки для этой рассылки"""
#         context = super().get_context_data(**kwargs)
#         mailing = self.object
#
#         # Обновляем статус рассылки при каждом просмотре
#         mailing.update_status()
#
#         # Получаем все попытки для этой рассылки
#         attempts = mailing.attempts.select_related('client').order_by('-attempt_time')
#
#         # Группируем ошибки по типам для анализа
#         error_stats = attempts.filter(
#             status=MailingAttempt.STATUS_FAILED
#         ).values('error_type').annotate(
#             count=Count('id')
#         ).order_by('-count')
#
#         context.update({
#             'attempts': attempts,
#             'error_stats': error_stats,
#             'clients_count': mailing.clients.count(),
#             'is_active': mailing.is_active,
#         })
#
#         return context
#
#     def post(self, request, *args, **kwargs):
#         """Обработка запуска рассылки из детального представления"""
#         mailing = self.get_object()
#
#         # Проверяем, активна ли рассылка
#         if not mailing.is_active:
#             from django.contrib import messages
#             messages.error(request, 'Рассылка не активна. Невозможно запустить.')
#             return self.get(request, *args, **kwargs)
#
#         # Запускаем имитацию рассылки в отдельном потоке
#         thread = threading.Thread(
#             target=MailSimulator.simulate_mailing,
#             args=(mailing.id, request.user.id),
#             daemon=True
#         )
#         thread.start()
#
#         # Сообщение пользователю
#         from django.contrib import messages
#         messages.info(
#             request,
#             f'Рассылка "{mailing.name}" запущена. '
#             f'Статистика обновится через несколько секунд.'
#         )
#
#         return self.get(request, *args, **kwargs)

class MailingDetailView(UserAccessMixin, DetailView):
    """Детальный просмотр рассылки"""
    model = Mailing
    template_name = 'mailings/mailings/detail.html'
    context_object_name = 'mailing'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        # Проверяем права доступа
        if not self.request.user.has_perm('mailings.can_view_all_mailings') and obj.owner != self.request.user:
            raise PermissionDenied("У вас нет прав для просмотра этой рассылки")
        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        mailing = self.object

        # Добавляем дополнительную информацию
        context['recipients_list'] = mailing.recipients.all()
        context['mailing_status'] = mailing.status
        context['total_recipients'] = mailing.recipients.count()

        # Проверяем, может ли пользователь редактировать/удалять
        context['can_edit'] = (
                self.request.user.has_perm('mailings.can_view_all_mailings') or
                mailing.owner == self.request.user
        )
        context['is_manager'] = self.request.user.has_perm('mailings.can_view_all_mailings')

        return context


# ============ РАБОТА С КЛИЕНТАМИ ============

class ClientListView(UserAccessMixin, ListView):
    """Список всех клиентов"""
    model = Client
    template_name = 'mailings/clients/list.html'
    context_object_name = 'clients'
    paginate_by = 20

    def get_queryset(self):
        # Для менеджеров показываем всех клиентов
        if self.request.user.has_perm('mailings.can_view_all_clients'):
            queryset = Client.objects.all()
        else:
            # Для обычных пользователей показываем только их клиентов
            queryset = Client.objects.filter(owner=self.request.user)

        # Поиск по имени, email или комментарию
        search_query = self.request.GET.get('search')
        if search_query:
            queryset = queryset.filter(
                Q(full_name__icontains=search_query) |
                Q(email__icontains=search_query) |
                Q(comment__icontains=search_query)
            )

        return queryset.order_by('full_name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('search', '')

        # Статистика
        if self.request.user.has_perm('mailings.can_view_all_clients'):
            context['total_clients'] = Client.objects.count()
            context['active_clients'] = Client.objects.filter(
                mailings__isnull=False
            ).distinct().count()
        else:
            user_clients = Client.objects.filter(owner=self.request.user)
            context['total_clients'] = user_clients.count()
            context['active_clients'] = user_clients.filter(
                mailings__isnull=False
            ).distinct().count()

        context['is_manager'] = self.request.user.has_perm('mailings.can_view_all_clients')
        return context


class ClientCreateView(UserAccessMixin, CreateView):
    """Создание нового клиента"""
    model = Client
    template_name = 'mailings/clients/create.html'
    fields = ['email', 'full_name', 'comment']

    def get_success_url(self):
        return reverse_lazy('mailings:client_list')

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        # Настраиваем виджеты
        form.fields['email'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'example@domain.com'
        })
        form.fields['full_name'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Иванов Иван Иванович'
        })
        form.fields['comment'].widget.attrs.update({
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Дополнительная информация о клиенте'
        })
        return form

    def form_valid(self, form):
        # Устанавливаем владельца
        client = form.save(commit=False)
        client.owner = self.request.user

        # Проверка уникальности email
        email = form.cleaned_data.get('email')
        if Client.objects.filter(email=email).exists():
            form.add_error('email', 'Клиент с таким email уже существует.')
            return self.form_invalid(form)

        response = super().form_valid(form)
        django_messages.success(self.request, 'Клиент успешно создан!')
        return response


class ClientUpdateView(UserAccessMixin, UpdateView):
    """Редактирование клиента"""
    model = Client
    template_name = 'mailings/clients/update.html'
    fields = ['email', 'full_name', 'comment']

    def get_success_url(self):
        return reverse_lazy('mailings:client_list')

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        # Проверяем права доступа
        if not self.request.user.has_perm('mailings.can_view_all_clients') and obj.owner != self.request.user:
            raise PermissionDenied("У вас нет прав для редактирования этого клиента")
        return obj

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        # Настраиваем виджеты
        form.fields['email'].widget.attrs.update({
            'class': 'form-control'
        })
        form.fields['full_name'].widget.attrs.update({
            'class': 'form-control'
        })
        form.fields['comment'].widget.attrs.update({
            'class': 'form-control',
            'rows': 3
        })
        return form

    def form_valid(self, form):
        # Проверка уникальности email (кроме текущего клиента)
        email = form.cleaned_data.get('email')
        if Client.objects.filter(email=email).exclude(pk=self.object.pk).exists():
            form.add_error('email', 'Клиент с таким email уже существует.')
            return self.form_invalid(form)

        response = super().form_valid(form)
        django_messages.success(self.request, 'Данные клиента успешно обновлены!')
        return response


class ClientDeleteView(UserAccessMixin, DeleteView):
    """Удаление клиента"""
    model = Client
    template_name = 'mailings/clients/delete.html'
    success_url = reverse_lazy('mailings:client_list')

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        # Проверяем права доступа
        if not self.request.user.has_perm('mailings.can_view_all_clients') and obj.owner != self.request.user:
            raise PermissionDenied("У вас нет прав для удаления этого клиента")
        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Добавляем информацию о связанных рассылках
        client = self.object
        context['mailings_count'] = client.mailings.count()
        context['mailings_list'] = client.mailings.all()[:5]  # Первые 5 рассылок
        return context

    def form_valid(self, form):
        django_messages.success(self.request, 'Клиент успешно удален!')
        return super().form_valid(form)


class ClientDetailView(UserAccessMixin, DetailView):
    """Детальный просмотр клиента"""
    model = Client
    template_name = 'mailings/clients/detail.html'
    context_object_name = 'client'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        # Проверяем права доступа
        if not self.request.user.has_perm('mailings.can_view_all_clients') and obj.owner != self.request.user:
            raise PermissionDenied("У вас нет прав для просмотра этого клиента")
        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        client = self.object

        # Получаем связанные рассылки
        context['mailings'] = client.mailings.all().select_related('message', 'owner')
        context['total_mailings'] = client.mailings.count()

        # Статистика
        now = timezone.now()
        context['active_mailings'] = client.mailings.filter(
            start_time__lte=now,
            end_time__gte=now,
            is_active=True
        ).count()

        # Проверяем, может ли пользователь редактировать/удалять
        context['can_edit'] = (
                self.request.user.has_perm('mailings.can_view_all_clients') or
                client.owner == self.request.user
        )
        context['is_manager'] = self.request.user.has_perm('mailings.can_view_all_clients')

        return context


# ============ РАБОТА С СООБЩЕНИЯМИ ============

class MessageListView(UserAccessMixin, ListView):
    """Список всех сообщений"""
    model = Message
    template_name = 'mailings/messages/list.html'
    context_object_name = 'message_list'
    paginate_by = 20

    def get_queryset(self):
        # Для менеджеров показываем все сообщения
        if self.request.user.has_perm('mailings.can_view_all_messages'):
            queryset = Message.objects.all()
        else:
            # Для обычных пользователей показываем только их сообщения
            queryset = Message.objects.filter(owner=self.request.user)

        return queryset.annotate(
            mailing_count=Count('mailings')
        ).order_by('-id')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['is_manager'] = self.request.user.has_perm('mailings.can_view_all_messages')
        return context


class MessageCreateView(UserAccessMixin, CreateView):
    """Создание нового сообщения"""
    model = Message
    template_name = 'mailings/messages/create.html'
    fields = ['subject', 'body']

    def get_success_url(self):
        return reverse_lazy('mailings:message_list')

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        # Настраиваем виджеты
        form.fields['subject'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Введите тему письма'
        })
        form.fields['body'].widget.attrs.update({
            'class': 'form-control',
            'rows': 8,
            'placeholder': 'Введите текст письма'
        })
        return form

    def form_valid(self, form):
        # Устанавливаем владельца
        message = form.save(commit=False)
        message.owner = self.request.user

        response = super().form_valid(form)
        django_messages.success(self.request, 'Сообщение успешно создано!')
        return response


class MessageUpdateView(UserAccessMixin, UpdateView):
    """Редактирование сообщения"""
    model = Message
    template_name = 'mailings/messages/create.html'
    fields = ['subject', 'body']

    def get_success_url(self):
        return reverse_lazy('mailings:message_list')

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        # Проверяем права доступа
        if not self.request.user.has_perm('mailings.can_view_all_messages') and obj.owner != self.request.user:
            raise PermissionDenied("У вас нет прав для редактирования этого сообщения")
        return obj

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        # Настраиваем виджеты
        form.fields['subject'].widget.attrs.update({
            'class': 'form-control'
        })
        form.fields['body'].widget.attrs.update({
            'class': 'form-control',
            'rows': 8
        })
        return form

    def form_valid(self, form):
        response = super().form_valid(form)
        django_messages.success(self.request, 'Сообщение успешно обновлено!')
        return response


class MessageDeleteView(UserAccessMixin, DeleteView):
    """Удаление сообщения"""
    model = Message
    template_name = 'mailings/messages/delete.html'
    success_url = reverse_lazy('mailings:message_list')

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        # Проверяем права доступа
        if not self.request.user.has_perm('mailings.can_view_all_messages') and obj.owner != self.request.user:
            raise PermissionDenied("У вас нет прав для удаления этого сообщения")
        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Добавляем информацию о связанных рассылках
        context['mailings_count'] = self.object.mailings.count()
        return context

    def form_valid(self, form):
        django_messages.success(self.request, 'Сообщение успешно удалено!')
        return super().form_valid(form)


# ============ РАБОТА ДЛЯ МЕНЕДЖЕРОВ ============

class UserListView(LoginRequiredMixin, ManagerRequiredMixin, ListView):
    """Список пользователей для менеджеров"""
    model = CustomUser
    template_name = 'users/user_list.html'
    context_object_name = 'users'
    permission_required = 'mailings.can_view_all_mailings'

    def get_queryset(self):
        # Все пользователи, кроме суперпользователя (опционально)
        queryset = CustomUser.objects.all().exclude(is_superuser=True)
        return queryset.order_by('-date_joined')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Статистика
        context['total_users'] = CustomUser.objects.count()
        context['blocked_users'] = CustomUser.objects.filter(blocked=True).count()
        context['unconfirmed_users'] = CustomUser.objects.filter(email_confirmed=False).count()
        context['staff_users'] = CustomUser.objects.filter(is_staff=True).count()
        return context


class UserBlockView(ManagerRequiredMixin, UserAccessMixin, UpdateView):
    """Блокировка пользователя"""
    model = CustomUser
    template_name = 'mailings/managers/user_block.html'
    fields = []

    def get_success_url(self):
        return reverse_lazy('mailings:user_list')

    def form_valid(self, form):
        user = self.object
        user.profile.blocked = not user.profile.blocked
        user.profile.save()

        action = 'заблокирован' if user.profile.blocked else 'разблокирован'
        django_messages.success(self.request, f'Пользователь {user.username} {action}.')
        return redirect(self.get_success_url())


class MailingDisableView(ManagerRequiredMixin, UserAccessMixin, UpdateView):
    """Отключение рассылки менеджером"""
    model = Mailing
    template_name = 'mailings/managers/mailing_disable.html'
    fields = []

    def get_success_url(self):
        return reverse_lazy('mailings:mailings')

    def form_valid(self, form):
        mailing = self.object
        mailing.is_active = not mailing.is_active
        mailing.save()

        action = 'отключена' if not mailing.is_active else 'включена'
        django_messages.success(self.request, f'Рассылка #{mailing.id} {action}.')
        return redirect(self.get_success_url())


class MailingToggleBlockView(ManagerRequiredMixin, View):
    permission_required = 'mailing.can_block_mailings'
    def post(self, request, pk):
        mailing = get_object_or_404(Mailing, pk=pk)
        mailing.is_blocked = not mailing.is_blocked
        mailing.save()
        action = "заблокирована" if mailing.is_blocked else "разблокирована"
        django_messages.success(request, f'Рассылка #{pk} успешно {action}.')
        return redirect('mailings:mailings')
# ============ ОБЩИЕ ПРЕДСТАВЛЕНИЯ ============

class ProfileView(UserAccessMixin, TemplateView):
    """Профиль пользователя"""
    template_name = 'mailings/profile.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        context['user'] = user
        if hasattr(user, 'profile'):
            context['profile'] = user.profile

        # Статистика пользователя
        context['user_mailings'] = Mailing.objects.filter(owner=user).count()
        context['user_clients'] = Client.objects.filter(owner=user).count()
        context['user_messages'] = Message.objects.filter(owner=user).count()

        # Активные рассылки
        now = timezone.now()
        context['active_user_mailings'] = Mailing.objects.filter(
            owner=user,
            start_time__lte=now,
            end_time__gte=now,
            is_active=True
        ).count()

        return context


class ContactView(TemplateView):
    """Страница контактов"""
    template_name = 'mailings/contact.html'

class MailingAttemptListView(LoginRequiredMixin, ListView):
    """Список всех попыток отправки для текущего пользователя"""
    model = MailingAttempt
    template_name = 'mailings/attempts/list.html'
    context_object_name = 'attempts'
    paginate_by = 20

    def get_queryset(self):
        """Фильтруем попытки по рассылкам текущего пользователя"""
        queryset = super().get_queryset()

        # Получаем только попытки по рассылкам текущего пользователя
        queryset = queryset.filter(
            mailing__owner=self.request.user
        ).select_related(
            'mailing', 'mailing__message', 'client'
        ).order_by('-attempt_time')

        # Фильтрация по статусу (если передан параметр)
        status = self.request.GET.get('status')
        if status in ['success', 'failed']:
            queryset = queryset.filter(status=status)

        # Фильтрация по рассылке (если передан mailing_id)
        mailing_id = self.request.GET.get('mailing_id')
        if mailing_id and mailing_id.isdigit():
            queryset = queryset.filter(mailing_id=int(mailing_id))

        # Фильтрация по клиенту (если передан client_id)
        client_id = self.request.GET.get('client_id')
        if client_id and client_id.isdigit():
            queryset = queryset.filter(client_id=int(client_id))

        return queryset

    def get_context_data(self, **kwargs):
        """Добавляем дополнительный контекст"""
        context = super().get_context_data(**kwargs)

        # Статистика для текущего пользователя
        attempts_queryset = self.get_queryset()

        # Получаем рассылки пользователя с предзагрузкой сообщений
        user_mailings = Mailing.objects.filter(
            owner=self.request.user
        ).select_related('message').order_by('-id')  # Сортируем по ID вместо name

        context.update({
            'total_attempts': attempts_queryset.count(),
            'success_attempts': attempts_queryset.filter(
                status=MailingAttempt.STATUS_SUCCESS
            ).count(),
            'failed_attempts': attempts_queryset.filter(
                status=MailingAttempt.STATUS_FAILED
            ).count(),
            'user_mailings': user_mailings,
            'user_clients': Client.objects.filter(
                owner=self.request.user
            ).order_by('email'),
            # Параметры фильтрации для сохранения в шаблоне
            'current_status': self.request.GET.get('status', ''),
            'current_mailing_id': self.request.GET.get('mailing_id', ''),
            'current_client_id': self.request.GET.get('client_id', ''),
        })

        return context


class MailingStartView(LoginRequiredMixin, View):
    """Запуск имитации рассылки"""

    @method_decorator(require_POST)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def post(self, request, pk):
        # Получаем рассылку с проверкой владельца
        mailing = get_object_or_404(
            Mailing,
            pk=pk,
            owner=request.user  # Только владелец может запустить
        )

        # Проверяем, активна ли рассылка
        if not mailing.is_active:
            django_messages.error(
                request,
                'Рассылка не активна. Запуск невозможен.'
            )
            return redirect('mailings:mailings')

        # Проверяем, не заблокирована ли рассылка
        if mailing.is_blocked:
            django_messages.error(
                request,
                'Рассылка заблокирована. Запуск невозможен.'
            )
            return redirect('mailings:mailings')

        # Запускаем рассылку в фоновом потоке
        thread = threading.Thread(
            target=MailSimulator.simulate_mailing,
            args=(mailing.id, request.user.id),
            daemon=True
        )
        thread.start()

        # Сообщение пользователю
        mailing_name = f"#{mailing.id}"
        if hasattr(mailing, 'message') and mailing.message:
            mailing_name = f"#{mailing.id} - {mailing.message.subject}"

        django_messages.success(
            request,
            f'Рассылка "{mailing_name}" запущена. '
            f'Статистика обновится через несколько секунд.'
        )

        return redirect('mailings:mailings')