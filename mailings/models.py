from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.conf import settings


class Client(models.Model):
    email = models.EmailField(
        unique=True,
        verbose_name='e-mail'
    )
    full_name = models.CharField(
        max_length=255,
        verbose_name='ФИО'
    )
    comment = models.TextField(
        blank=True,
        verbose_name='Комментарий'
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='clients',
        null=True,
        blank=True,
        verbose_name='Добавил'
    )

    class Meta:
        verbose_name = 'Адресат'
        verbose_name_plural = 'Адресаты'
        permissions = [
            ("can_view_all_clients", "Может просматривать всех клиентов"),
            ("can_block_clients", "Может блокировать адрес клиента"),
        ]

    def __str__(self):
        return f'{self.full_name} ({self.email})'

    def save(self, *args, **kwargs):
        # Если владелец не указан и есть текущий пользователь
        if not self.owner and hasattr(self, '_current_user'):
            self.owner = self._current_user
        super().save(*args, **kwargs)

class Message(models.Model):
    subject = models.CharField(
        max_length=255,
        verbose_name='Тема письма'
    )
    body = models.TextField(
        verbose_name='Тело письма'
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='messages',
        null=True,
        blank=True,
        verbose_name='Владелец'
    )

    class Meta:
        verbose_name = 'Сообщение'
        verbose_name_plural = 'Сообщения'
        permissions = [
            ("can_view_all_messages", "Может просматривать все сообщения"),
            ("can_disable_messages", "Может отключать сообщения"),
        ]

    def __str__(self):
        return self.subject

class Mailing(models.Model):
    STATUS_BLOCKED = 'Заблокирована'
    STATUS_CREATED = 'Создана'
    STATUS_STARTED = 'Запущена'
    STATUS_COMPLETED = 'Завершена'

    STATUS_CHOICES = [
        (STATUS_CREATED, 'Создана'),
        (STATUS_STARTED, 'Запущена'),
        (STATUS_COMPLETED, 'Завершена'),
    ]

    start_time = models.DateTimeField(
        verbose_name='Дата и время начала отправки'
    )
    end_time = models.DateTimeField(
        verbose_name='Дата и время окончания отправки'
    )
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name='mailings',
        verbose_name='Сообщение'
    )
    recipients = models.ManyToManyField(
        Client,
        related_name='mailings',
        verbose_name='Получатели'
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='mailings',
        null=True,
        blank=True,
        verbose_name='Владелец'
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name='Активна'
    )
    is_blocked = models.BooleanField(
        default=False,
        verbose_name='Заблокирована менеджером'
    )

    class Meta:
        verbose_name = 'Рассылка'
        verbose_name_plural = 'Рассылки'
        permissions = [
            ("can_view_all_mailings", "Может просматривать все рассылки"),
            ("can_disable_mailings", "Может отключать рассылки"),
            ("can_block_mailings", "Может блокировать рассылки"),
        ]

    def __str__(self):
        return f'Рассылка от {self.start_time}'

    def clean(self):
        if self.start_time < timezone.now():
            raise ValidationError({
                'start_time': 'Дата начала не может быть в прошлом.'
            })

        if self.start_time >= self.end_time:
            raise ValidationError({
                'start_time': 'Дата начала должна быть раньше даты окончания.',
                'end_time': 'Дата окончания должна быть позже даты начала.'
            })

    @property
    def status(self):
        if self.is_blocked:
            return self.STATUS_BLOCKED
        now = timezone.now()
        if now < self.start_time:
            return self.STATUS_CREATED
        elif self.start_time <= now <= self.end_time:
            return self.STATUS_STARTED
        else:
            return self.STATUS_COMPLETED