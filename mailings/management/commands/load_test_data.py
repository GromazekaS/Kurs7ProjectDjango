import json
import os
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.contrib.auth.models import User
from mailings.models import Client, Message, Mailing
from users.models import UserProfile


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

        # Получаем или создаем тестовых пользователей
        users = []
        user_data = [
            {'username': 'user1', 'email': 'user1@example.com'},
            {'username': 'user2', 'email': 'user2@example.com'},
            {'username': 'user3', 'email': 'user3@example.com'},
        ]

        for user_info in user_data:
            user, created = User.objects.get_or_create(
                username=user_info['username'],
                defaults={
                    'email': user_info['email'],
                    'is_active': True
                }
            )

            if created:
                # Устанавливаем пароль
                user.set_password('testpass123')
                user.save()

                # Создаем профиль
                profile, created_profile = UserProfile.objects.get_or_create(
                    user=user,
                    defaults={'email_confirmed': True}
                )
                self.stdout.write(self.style.SUCCESS(f'Создан пользователь: {user.username}'))
            else:
                self.stdout.write(f'Пользователь {user.username} уже существует')

            users.append(user)

        # Создаем клиентов для каждого пользователя
        all_clients = []
        total_clients = len(data['clients'])
        users_count = len(users)

        # Распределяем клиентов по пользователям
        clients_per_user = total_clients // users_count
        remainder = total_clients % users_count

        for i, user in enumerate(users):
            start_idx = i * clients_per_user + min(i, remainder)
            end_idx = (i + 1) * clients_per_user + min(i + 1, remainder)

            user_clients = []
            for client_data in data['clients'][start_idx:end_idx]:
                # Сначала проверяем, существует ли клиент с таким email
                existing_client = Client.objects.filter(email=client_data['email']).first()

                if existing_client:
                    # Клиент существует, проверяем владельца
                    if existing_client.owner == user:
                        # Уже принадлежит этому пользователю
                        user_clients.append(existing_client)
                        self.stdout.write(f'Клиент уже принадлежит {user.username}: {client_data["email"]}')
                    else:
                        # Принадлежит другому пользователю - не создаем
                        self.stdout.write(f'Клиент {client_data["email"]} уже принадлежит другому пользователю')
                        continue
                else:
                    # Клиента нет - создаем
                    client = Client.objects.create(
                        full_name=client_data['full_name'],
                        email=client_data['email'],
                        comment=client_data['comment'],
                        owner=user
                    )
                    user_clients.append(client)
                    self.stdout.write(f'Создан клиент для {user.username}: {client.email}')

            all_clients.append(user_clients)
            self.stdout.write(f'Пользователь {user.username} имеет {len(user_clients)} клиентов')

        # Создаем сообщения для каждого пользователя
        all_messages = []
        total_messages = len(data['messages'])
        messages_per_user = total_messages // users_count
        remainder_msgs = total_messages % users_count

        for i, user in enumerate(users):
            start_idx = i * messages_per_user + min(i, remainder_msgs)
            end_idx = (i + 1) * messages_per_user + min(i + 1, remainder_msgs)

            user_messages = []
            for message_data in data['messages'][start_idx:end_idx]:
                # Создаем subject для каждого пользователя
                unique_subject = f"{message_data['subject']}"

                message = Message.objects.create(
                    subject=unique_subject,
                    body=message_data['body'],
                    owner=user
                )
                user_messages.append(message)
                self.stdout.write(f'Создано сообщение для {user.username}: {unique_subject[:50]}...')

            all_messages.append(user_messages)
            self.stdout.write(f'Пользователь {user.username} имеет {len(user_messages)} сообщений')

        # Создаем рассылки для каждого пользователя
        total_mailings = len(data['mailings'])
        mailings_per_user = total_mailings // users_count
        remainder_mailings = total_mailings % users_count

        for user_idx, user in enumerate(users):
            start_idx = user_idx * mailings_per_user + min(user_idx, remainder_mailings)
            end_idx = (user_idx + 1) * mailings_per_user + min(user_idx + 1, remainder_mailings)

            user_mailings_data = data['mailings'][start_idx:end_idx]
            user_clients = all_clients[user_idx]
            user_messages = all_messages[user_idx]

            # Проверяем, есть ли у пользователя клиенты
            if not user_clients:
                self.stdout.write(self.style.WARNING(
                    f'У пользователя {user.username} нет клиентов, пропускаем создание рассылок'
                ))
                continue

            # Проверяем, есть ли у пользователя сообщения
            if not user_messages:
                self.stdout.write(self.style.WARNING(
                    f'У пользователя {user.username} нет сообщений, пропускаем создание рассылок'
                ))
                continue

            for mailing_data in user_mailings_data:
                # Преобразуем строки времени в aware datetime
                start_time = timezone.datetime.fromisoformat(
                    mailing_data['start_time'].replace('Z', '+00:00')
                )
                end_time = timezone.datetime.fromisoformat(
                    mailing_data['end_time'].replace('Z', '+00:00')
                )

                # Получаем сообщение по индексу (в пределах сообщений пользователя)
                message_index = mailing_data['message_id'] % len(user_messages)
                if message_index < len(user_messages):
                    message = user_messages[message_index]
                else:
                    self.stdout.write(self.style.WARNING(
                        f'Неверный индекс сообщения: {message_index} для пользователя {user.username}'
                    ))
                    continue

                # Создаем рассылку
                mailing = Mailing.objects.create(
                    start_time=start_time,
                    end_time=end_time,
                    message=message,
                    owner=user
                )

                # Добавляем получателей (только клиентов этого пользователя)
                recipients_ids = mailing_data['recipients_ids']
                valid_recipients = []

                for recipient_id in recipients_ids:
                    # Проверяем, что user_clients не пустой
                    if user_clients:
                        client_index = recipient_id % len(user_clients)
                        if client_index < len(user_clients):
                            valid_recipients.append(user_clients[client_index])
                        else:
                            self.stdout.write(self.style.WARNING(
                                f'Неверный индекс клиента: {recipient_id} для пользователя {user.username}'
                            ))
                    else:
                        self.stdout.write(self.style.WARNING(
                            f'У пользователя {user.username} нет клиентов для добавления в рассылку'
                        ))
                        break

                if valid_recipients:
                    mailing.recipients.set(valid_recipients)
                    self.stdout.write(f'Создана рассылка #{mailing.id} для {user.username} ({mailing.status})')
                else:
                    self.stdout.write(f'Создана пустая рассылка #{mailing.id} для {user.username} ({mailing.status})')

        # Создаем также несколько общих рассылок для демонстрации
        self.stdout.write("\n" + "=" * 50)
        self.stdout.write("Создание демонстрационных рассылок...")

        # Создаем менеджера
        manager_user, created = User.objects.get_or_create(
            username='manager',
            defaults={
                'email': 'manager@example.com',
                'is_staff': True
            }
        )

        if created:
            manager_user.set_password('manager123')
            manager_user.save()
            profile, _ = UserProfile.objects.get_or_create(
                user=manager_user,
                defaults={'email_confirmed': True}
            )
            self.stdout.write(self.style.SUCCESS('Создан менеджер (логин: manager, пароль: manager123)'))

        # Создаем несколько тестовых сообщений для менеджера
        manager_messages = []
        for i in range(3):
            message = Message.objects.create(
                subject=f'Уведомление от менеджера #{i + 1}',
                body=f'Это тестовое сообщение от менеджера системы. #{i + 1}',
                owner=manager_user
            )
            manager_messages.append(message)

        # Создаем демонстрационные рассылки для менеджера
        demo_mailings = [
            {
                'start_time': timezone.now() + timezone.timedelta(days=1),
                'end_time': timezone.now() + timezone.timedelta(days=3),
                'message': manager_messages[0],
                'name': 'Плановое обслуживание'
            },
            {
                'start_time': timezone.now() - timezone.timedelta(days=1),
                'end_time': timezone.now() + timezone.timedelta(days=2),
                'message': manager_messages[1],
                'name': 'Важное уведомление'
            }
        ]

        for demo in demo_mailings:
            mailing = Mailing.objects.create(
                start_time=demo['start_time'],
                end_time=demo['end_time'],
                message=demo['message'],
                owner=manager_user
            )

            # Добавляем некоторых клиентов из разных пользователей
            some_clients = []
            for user_clients in all_clients:
                if user_clients:
                    # Берем первого клиента каждого пользователя
                    some_clients.append(user_clients[0])

            if some_clients:
                mailing.recipients.set(some_clients)
                self.stdout.write(f'Создана демо-рассылка для менеджера: {demo["name"]}')
            else:
                self.stdout.write(f'Создана пустая демо-рассылка для менеджера: {demo["name"]}')

        # Статистика
        total_clients_count = Client.objects.count()
        total_messages_count = Message.objects.count()
        total_mailings_count = Mailing.objects.count()
        total_users_count = User.objects.count()

        self.stdout.write(self.style.SUCCESS(
            f'\nЗагрузка данных завершена!\n'
            f'Статистика:\n'
            f'  • Пользователей: {total_users_count}\n'
            f'  • Клиентов: {total_clients_count}\n'
            f'  • Сообщений: {total_messages_count}\n'
            f'  • Рассылок: {total_mailings_count}\n'
            f'\nРаспределение по пользователям:\n'
        ))

        for i, user in enumerate(users):
            user_clients_count = Client.objects.filter(owner=user).count()
            user_messages_count = Message.objects.filter(owner=user).count()
            user_mailings_count = Mailing.objects.filter(owner=user).count()

            self.stdout.write(
                f'  • {user.username}: {user_clients_count} клиентов, {user_messages_count} сообщений, {user_mailings_count} рассылок')

        self.stdout.write(self.style.SUCCESS(
            f'\nТестовые пользователи:\n'
            f'  • user1 / testpass123\n'
            f'  • user2 / testpass123\n'
            f'  • user3 / testpass123\n'
            f'  • manager / manager123 (менеджер)\n'
        ))
