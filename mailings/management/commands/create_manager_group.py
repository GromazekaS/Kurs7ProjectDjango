from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from mailings.models import Client, Message, Mailing
from django.contrib.auth.models import User


class Command(BaseCommand):
    help = 'Создает группу "Менеджеры" с необходимыми правами'

    def handle(self, *args, **options):
        # Создаем или получаем группу
        manager_group, created = Group.objects.get_or_create(name='Менеджеры')

        if created:
            self.stdout.write(self.style.SUCCESS('Группа "Менеджеры" создана'))
        else:
            self.stdout.write(self.style.WARNING('Группа "Менеджеры" уже существует'))

        # Получаем разрешения для моделей
        permissions = []

        # Разрешения для клиентов
        permissions.append(Permission.objects.get(
            codename='can_view_all_clients',
            content_type=ContentType.objects.get_for_model(Client)
        ))

        # Разрешения для сообщений
        permissions.append(Permission.objects.get(
            codename='can_view_all_messages',
            content_type=ContentType.objects.get_for_model(Message)
        ))

        permissions.append(Permission.objects.get(
            codename='can_disable_messages',
            content_type=ContentType.objects.get_for_model(Message)
        ))

        # Разрешения для рассылок
        permissions.append(Permission.objects.get(
            codename='can_view_all_mailings',
            content_type=ContentType.objects.get_for_model(Mailing)
        ))

        permissions.append(Permission.objects.get(
            codename='can_disable_mailings',
            content_type=ContentType.objects.get_for_model(Mailing)
        ))

        permissions.append(Permission.objects.get(
            codename='can_block_mailings',
            content_type=ContentType.objects.get_for_model(Mailing)
        ))

        # Добавляем стандартные разрешения Django для работы с пользователями
        user_permissions = Permission.objects.filter(
            content_type=ContentType.objects.get_for_model(User),
            codename__in=['view_user', 'change_user']
        )
        permissions.extend(user_permissions)

        # Добавляем разрешения группе
        manager_group.permissions.set(permissions)

        self.stdout.write(self.style.SUCCESS(
            f'Добавлено {len(permissions)} разрешений для группы "Менеджеры"'
        ))

        # Создаем тестового менеджера (опционально)
        manager_user, created = User.objects.get_or_create(
            username='manager',
            defaults={
                'email': 'manager@example.com',
                'is_staff': True,
            }
        )

        if created:
            manager_user.set_password('manager123')
            manager_user.save()
            manager_user.groups.add(manager_group)
            self.stdout.write(self.style.SUCCESS('Создан тестовый менеджер (логин: manager, пароль: manager123)'))