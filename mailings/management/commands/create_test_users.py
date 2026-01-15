from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group, Permission
from users.models import UserProfile


class Command(BaseCommand):
    help = 'Создает тестовых пользователей'

    def handle(self, *args, **options):
        # Создаем обычных пользователей
        users_data = [
            {'username': 'user1', 'email': 'user1@example.com', 'password': 'user123'},
            {'username': 'user2', 'email': 'user2@example.com', 'password': 'user123'},
            {'username': 'user3', 'email': 'user3@example.com', 'password': 'user123'},
        ]

        for user_data in users_data:
            user, created = User.objects.get_or_create(
                username=user_data['username'],
                defaults={'email': user_data['email']}
            )

            if created:
                user.set_password(user_data['password'])
                user.save()

                # Создаем профиль
                profile, _ = UserProfile.objects.get_or_create(user=user)
                profile.email_confirmed = True  # Подтверждаем email
                profile.save()

                self.stdout.write(self.style.SUCCESS(f'Создан пользователь: {user.username}'))
            else:
                self.stdout.write(f'Пользователь {user.username} уже существует')

        # Создаем менеджера
        manager, created = User.objects.get_or_create(
            username='manager',
            defaults={'email': 'manager@example.com', 'is_staff': True}
        )

        if created:
            manager.set_password('manager123')
            manager.save()

            # Создаем профиль
            profile, _ = UserProfile.objects.get_or_create(user=manager)
            profile.email_confirmed = True
            profile.save()

            # Добавляем в группу менеджеров
            manager_group, _ = Group.objects.get_or_create(name='Менеджеры')
            manager.groups.add(manager_group)

            self.stdout.write(self.style.SUCCESS('Создан менеджер (логин: manager, пароль: manager123)'))

        self.stdout.write(self.style.SUCCESS(
            f'Создано {User.objects.count()} пользователей'
        ))