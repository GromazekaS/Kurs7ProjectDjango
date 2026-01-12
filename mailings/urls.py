from django.urls import path
from .views import (
    IndexView,
    # Работа с рассылками
    MailingListView, MailingCreateView, MailingUpdateView, MailingDeleteView, MailingDetailView,
    # Работа с сообщениями
    MessageListView, MessageCreateView, MessageUpdateView, MessageDeleteView,
    # Работа с клиентами
    ClientListView, ClientCreateView, ClientUpdateView, ClientDeleteView, ClientDetailView
)
app_name = 'mailings'

urlpatterns = [
    # Главная страница
    path('', IndexView.as_view(), name='index'),

    # Работа с рассылками
    path('mailings/', MailingListView.as_view(), name='mailings'),
    path('mailings/create/', MailingCreateView.as_view(), name='mailing_create'),
    path('mailings/<int:pk>/', MailingDetailView.as_view(), name='mailing_detail'),
    path('mailings/<int:pk>/update/', MailingUpdateView.as_view(), name='mailing_update'),
    path('mailings/<int:pk>/delete/', MailingDeleteView.as_view(), name='mailing_delete'),

    # Работа с сообщениями
    path('messages/', MessageListView.as_view(), name='messages'),
    path('messages/create/', MessageCreateView.as_view(), name='message_create'),
    path('messages/<int:pk>/update/', MessageUpdateView.as_view(), name='message_update'),
    path('messages/<int:pk>/delete/', MessageDeleteView.as_view(), name='message_delete'),

    # Работа с клиентами
    path('clients/', ClientListView.as_view(), name='clients'),
    path('clients/create/', ClientCreateView.as_view(), name='client_create'),
    path('clients/<int:pk>/', ClientDetailView.as_view(), name='client_detail'),
    path('clients/<int:pk>/update/', ClientUpdateView.as_view(), name='client_update'),
    path('clients/<int:pk>/delete/', ClientDeleteView.as_view(), name='client_delete'),
]