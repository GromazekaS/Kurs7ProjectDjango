import json
import os
from django.core.management.base import BaseCommand
from django.utils import timezone
from mailings.models import Client, Message, Mailing


class Command(BaseCommand):
    help = 'Загружает тестовые данные из JSON файла'

    def add_arguments(self, parser):
        parser.add_argument(
            '--file',
            type=str,
            default='test_data.json',
            help='Путь к JSON файлу с тестовыми данными'
        )

    def handle(self, *args, **options):
        file_path = options['file']

        # Если путь относительный, ищем файл в директории команды
        if not os.path.isabs(file_path):
            base_dir = os.path.dirname(os.path.abspath(__file__))
            file_path = os.path.join(base_dir, file_path)

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except FileNotFoundError:
            self.stdout.write(self.style.ERROR(f'Файл {file_path} не найден'))
            return
        except json.JSONDecodeError:
            self.stdout.write(self.style.ERROR('Ошибка чтения JSON файла'))
            return

        # Создаем клиентов
        clients = []
        for client_data in data['clients']:
            client, created = Client.objects.get_or_create(
                email=client_data['email'],
                defaults={
                    'full_name': client_data['full_name'],
                    'comment': client_data['comment']
                }
            )
            clients.append(client)
            if created:
                self.stdout.write(f'Создан клиент: {client.email}')
            else:
                self.stdout.write(f'Клиент уже существует: {client.email}')

        # Создаем сообщения
        messages = []
        for message_data in data['messages']:
            message = Message.objects.create(
                subject=message_data['subject'],
                body=message_data['body']
            )
            messages.append(message)
            self.stdout.write(f'Создано сообщение: {message.subject}')

        # Создаем рассылки
        for mailing_data in data['mailings']:
            # Преобразуем строки времени в aware datetime
            start_time = timezone.datetime.fromisoformat(
                mailing_data['start_time'].replace('Z', '+00:00')
            )
            end_time = timezone.datetime.fromisoformat(
                mailing_data['end_time'].replace('Z', '+00:00')
            )

            # Получаем сообщение по индексу
            message_index = mailing_data['message_id']
            if message_index < len(messages):
                message = messages[message_index]
            else:
                self.stdout.write(self.style.WARNING(
                    f'Неверный индекс сообщения: {message_index}'
                ))
                continue

            # Создаем рассылку
            mailing = Mailing.objects.create(
                start_time=start_time,
                end_time=end_time,
                message=message
            )

            # Добавляем получателей
            recipients_ids = mailing_data['recipients_ids']
            valid_recipients = []
            for recipient_id in recipients_ids:
                if recipient_id < len(clients):
                    valid_recipients.append(clients[recipient_id])
                else:
                    self.stdout.write(self.style.WARNING(
                        f'Неверный индекс клиента: {recipient_id}'
                    ))

            mailing.recipients.set(valid_recipients)
            self.stdout.write(f'Создана рассылка #{mailing.id} ({mailing.status})')

        self.stdout.write(self.style.SUCCESS(
            f'Загружено: {len(clients)} клиентов, '
            f'{len(messages)} сообщений, '
            f'{len(data["mailings"])} рассылок'
        ))