from django.shortcuts import render
from django.views.generic import ListView
from django.contrib.auth.models import User
from django.utils import timezone
from .models import Client, Message, Mailing


class IndexView(ListView):
    template_name = 'mailings/index.html'
    context_object_name = 'mailings'

    def get_queryset(self):
        return Mailing.objects.all().select_related('message').prefetch_related('recipients')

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