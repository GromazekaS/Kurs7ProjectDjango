from django.urls import path
from .views import (
    IndexView, ContactView, ProfileView,
    # Работа с рассылками
    MailingListView, MailingCreateView, MailingUpdateView, MailingDeleteView, MailingDetailView, MailingStartView,
    # Работа с сообщениями
    MessageListView, MessageCreateView, MessageUpdateView, MessageDeleteView,
    # Работа с клиентами
    ClientListView, ClientCreateView, ClientUpdateView, ClientDeleteView, ClientDetailView,

    # Для менеджеров
    UserListView, UserBlockView, MailingDisableView, MailingToggleBlockView, MailingAttemptListView
)
app_name = 'mailings'

urlpatterns = [
    # Главная страница
    path('', IndexView.as_view(), name='index'),

    # Профиль и контакты
    path('profile/', ProfileView.as_view(), name='profile'),
    path('contact/', ContactView.as_view(), name='contact'),

    # Работа с рассылками
    path('mailings/', MailingListView.as_view(), name='mailings'),
    path('mailings/create/', MailingCreateView.as_view(), name='mailing_create'),
    path('mailings/<int:pk>/', MailingDetailView.as_view(), name='mailing_detail'),
    path('mailings/<int:pk>/update/', MailingUpdateView.as_view(), name='mailing_update'),
    path('mailings/<int:pk>/delete/', MailingDeleteView.as_view(), name='mailing_delete'),

    # Работа с сообщениями
    path('messages/', MessageListView.as_view(), name='message_list'),
    path('messages/create/', MessageCreateView.as_view(), name='message_create'),
    path('messages/<int:pk>/update/', MessageUpdateView.as_view(), name='message_update'),
    path('messages/<int:pk>/delete/', MessageDeleteView.as_view(), name='message_delete'),

    # Работа с клиентами
    path('clients/', ClientListView.as_view(), name='clients'),
    path('clients/create/', ClientCreateView.as_view(), name='client_create'),
    path('clients/<int:pk>/', ClientDetailView.as_view(), name='client_detail'),
    path('clients/<int:pk>/update/', ClientUpdateView.as_view(), name='client_update'),
    path('clients/<int:pk>/delete/', ClientDeleteView.as_view(), name='client_delete'),

    # Для менеджеров
    path('users/', UserListView.as_view(), name='user_list'),
    path('users/<int:pk>/block/', UserBlockView.as_view(), name='user_block'),
    path('mailings/<int:pk>/disable/', MailingDisableView.as_view(), name='mailing_disable'),

    path('mailings/<int:pk>/toggle-block/', MailingToggleBlockView.as_view(), name='mailing_toggle_block'),

    path('attempts/', MailingAttemptListView.as_view(), name='attempts'),
    path('mailings/<int:pk>/start/',MailingStartView.as_view(), name='mailing_start'),
]