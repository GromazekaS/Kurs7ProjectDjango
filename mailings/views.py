from django.shortcuts import render, get_object_or_404, redirect
from django.views.generic import TemplateView, ListView, CreateView, UpdateView, DeleteView, DetailView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.contrib.auth.models import User
from django.utils import timezone
from django.db.models import Count, Q
from django.contrib import messages as django_messages
from .models import Client, Message, Mailing


class IndexView(TemplateView):
    template_name = 'mailings/index.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Получаем текущее время для вычисления активных рассылок
        now = timezone.now()

        # Общая статистика
        context['total_mailings'] = Mailing.objects.count()
        context['total_clients'] = Client.objects.count()
        context['total_messages'] = Message.objects.count()

        # Активные рассылки (статус "Запущена")
        context['active_mailings'] = Mailing.objects.filter(
            start_time__lte=now,
            end_time__gte=now
        ).count()

        # Уникальные получатели (клиенты, которые есть хотя бы в одной рассылке)
        # Получаем все рассылки и собираем уникальных клиентов
        mailings = Mailing.objects.all().prefetch_related('recipients')
        unique_client_ids = set()
        for mailing in mailings:
            for client in mailing.recipients.all():
                unique_client_ids.add(client.id)
        context['unique_recipients'] = len(unique_client_ids)

        # Количество пользователей (стандартные пользователи Django)
        context['total_users'] = Client.objects.count()

        return context


# Блок CRUD для Mailing

class MailingListView(ListView):
    """Список всех рассылок"""
    model = Mailing
    template_name = 'mailings/mailings/list.html'
    context_object_name = 'mailings'
    paginate_by = 20

    def get_queryset(self):
        # Аннотируем количество получателей для каждой рассылки
        queryset = Mailing.objects.annotate(
            recipients_count=Count('recipients')
        ).select_related('message').prefetch_related('recipients')

        # Фильтрация по статусу, если указан в параметрах
        status = self.request.GET.get('status')
        if status:
            now = timezone.now()
            if status == 'created':
                queryset = queryset.filter(start_time__gt=now)
            elif status == 'active':
                queryset = queryset.filter(start_time__lte=now, end_time__gte=now)
            elif status == 'completed':
                queryset = queryset.filter(end_time__lt=now)

        return queryset.order_by('-start_time')


class MailingCreateView(CreateView):
    """Создание новой рассылки"""
    model = Mailing
    template_name = 'mailings/mailings/create.html'
    fields = ['start_time', 'end_time', 'message', 'recipients']
    success_url = reverse_lazy('mailings:mailings')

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
        return form

    def form_valid(self, form):
        # Дополнительная валидация
        mailing = form.save(commit=False)

        # Проверка дат
        if mailing.start_time < timezone.now():
            form.add_error('start_time', 'Дата начала не может быть в прошлом.')
            return self.form_invalid(form)

        if mailing.start_time >= mailing.end_time:
            form.add_error('end_time', 'Дата окончания должна быть позже даты начала.')
            return self.form_invalid(form)

        response = super().form_valid(form)
        django_messages.success(self.request, 'Рассылка успешно создана!')
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['clients'] = Client.objects.all()
        context['message_templates'] = Message.objects.all()
        return context


class MailingUpdateView(UpdateView):
    """Редактирование рассылки"""
    model = Mailing
    template_name = 'mailings/mailings/update.html'
    fields = ['start_time', 'end_time', 'message', 'recipients']

    def get_success_url(self):
        return reverse_lazy('mailings:mailings')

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
        return form

    def form_valid(self, form):
        mailing = form.save(commit=False)

        # Проверка дат
        if mailing.start_time < timezone.now():
            form.add_error('start_time', 'Дата начала не может быть в прошлом.')
            return self.form_invalid(form)

        if mailing.start_time >= mailing.end_time:
            form.add_error('end_time', 'Дата окончания должна быть позже даты начала.')
            return self.form_invalid(form)

        response = super().form_valid(form)
        django_messages.success(self.request, 'Рассылка успешно обновлена!')
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['clients'] = Client.objects.all()
        context['message_templates'] = Message.objects.all()
        return context


class MailingDeleteView(DeleteView):
    """Удаление рассылки"""
    model = Mailing
    template_name = 'mailings/mailings/delete.html'
    success_url = reverse_lazy('mailings:mailings')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Добавляем информацию о связанных объектах
        context['recipients_count'] = self.object.recipients.count()
        return context

    def form_valid(self, form):
        django_messages.success(self.request, 'Рассылка успешно удалена!')
        return super().form_valid(form)


# Опционально: Детальный просмотр рассылки
class MailingDetailView(DetailView):
    """Детальный просмотр рассылки"""
    model = Mailing
    template_name = 'mailings/mailings/detail.html'
    context_object_name = 'mailing'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        mailing = self.object

        # Добавляем дополнительную информацию
        context['recipients_list'] = mailing.recipients.all()
        context['mailing_status'] = mailing.status

        # Статистика по получателям
        context['total_recipients'] = mailing.recipients.count()

        return context

# Блок CRUD для сообщений

class MessageListView(ListView):
    model = Message
    template_name = 'mailings/messages/list.html'
    context_object_name = 'messages_list'

    def get_queryset(self):
        # Аннотируем количество связанных рассылок для каждого сообщения
        return Message.objects.annotate(
            mailing_count=Count('mailings')
        ).order_by('-id')


class MessageCreateView(CreateView):
    model = Message
    template_name = 'mailings/messages/create.html'
    fields = ['subject', 'body']
    success_url = reverse_lazy('mailings:messages')

    def form_valid(self, form):
        # Можно добавить дополнительную логику при сохранении
        return super().form_valid(form)


class MessageUpdateView(UpdateView):
    model = Message
    template_name = 'mailings/messages/create.html'
    fields = ['subject', 'body']
    success_url = reverse_lazy('mailings:messages')

    def get_object(self, queryset=None):
        return get_object_or_404(Message, pk=self.kwargs.get('pk'))


class MessageDeleteView(DeleteView):
    model = Message
    template_name = 'mailings/messages/delete.html'
    success_url = reverse_lazy('mailings:messages')

    def get_object(self, queryset=None):
        return get_object_or_404(Message, pk=self.kwargs.get('pk'))


class ClientListView(ListView):
    """Список всех клиентов"""
    model = Client
    template_name = 'mailings/clients/list.html'
    context_object_name = 'clients'
    paginate_by = 20

    def get_queryset(self):
        queryset = Client.objects.all()

        # Поиск по имени или email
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
        context['total_clients'] = Client.objects.count()

        # Статистика: клиенты участвующие в рассылках
        context['active_clients'] = Client.objects.filter(
            mailings__isnull=False
        ).distinct().count()

        return context


class ClientCreateView(CreateView):
    """Создание нового клиента"""
    model = Client
    template_name = 'mailings/clients/create.html'
    fields = ['email', 'full_name', 'comment']
    success_url = reverse_lazy('mailings:clients')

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
        # Проверка уникальности email
        email = form.cleaned_data.get('email')
        if Client.objects.filter(email=email).exists():
            form.add_error('email', 'Клиент с таким email уже существует.')
            return self.form_invalid(form)

        response = super().form_valid(form)
        django_messages.success(self.request, 'Клиент успешно создан!')
        return response


class ClientUpdateView(UpdateView):
    """Редактирование клиента"""
    model = Client
    template_name = 'mailings/clients/update.html'
    fields = ['email', 'full_name', 'comment']

    def get_success_url(self):
        return reverse_lazy('mailings:clients')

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


class ClientDeleteView(DeleteView):
    """Удаление клиента"""
    model = Client
    template_name = 'mailings/clients/delete.html'
    success_url = reverse_lazy('mailings:clients')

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


class ClientDetailView(DetailView):
    """Детальный просмотр клиента"""
    model = Client
    template_name = 'mailings/clients/detail.html'
    context_object_name = 'client'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        client = self.object

        # Получаем связанные рассылки
        context['mailings'] = client.mailings.all().select_related('message')
        context['total_mailings'] = client.mailings.count()

        # Статистика
        now = timezone.now()
        context['active_mailings'] = client.mailings.filter(
            start_time__lte=now,
            end_time__gte=now
        ).count()

        return context