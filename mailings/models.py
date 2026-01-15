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

    @property
    def total_attempts(self):
        """Общее количество попыток отправки этому клиенту"""
        return self.attempts.count()

    @property
    def successful_deliveries(self):
        """Количество успешных доставок этому клиенту"""
        return self.attempts.filter(status=MailingAttempt.STATUS_SUCCESS).count()

    @property
    def delivery_rate(self):
        """Процент успешных доставок этому клиенту"""
        total = self.total_attempts
        if total == 0:
            return 0
        successful = self.successful_deliveries
        return round((successful / total) * 100, 1)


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
    # is_active = models.BooleanField(
    #     default=True,
    #     verbose_name='Активна'
    # )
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

    @property
    def is_active(self):
        """Свойство для обратной совместимости (возвращает True если не заблокирован)"""
        return not self.is_blocked

    def get_active_mailings_count(self):
        """Количество активных рассылок"""
        from django.utils.timezone import now
        current_time = now()
        return self.__class__.objects.filter(
            start_time__lte=current_time,
            end_time__gte=current_time,
            is_blocked=False
        ).count()

    def update_status(self):
        """Динамическое обновление статуса рассылки на основе текущего времени"""
        current_time = timezone.now()

        if current_time < self.start_time:
            new_status = 'Создана'
        elif self.start_time <= current_time <= self.end_time:
            new_status = 'Запущена'
        else:
            new_status = 'Завершена'

        # Обновляем только если статус изменился
        if self.status != new_status:
            self.status = new_status
            self.save(update_fields=['status'])

    @property
    def successful_attempts_count(self):
        """Количество успешных попыток отправки"""
        return self.attempts.filter(status=MailingAttempt.STATUS_SUCCESS).count()

    @property
    def failed_attempts_count(self):
        """Количество неудачных попыток отправки"""
        return self.attempts.filter(status=MailingAttempt.STATUS_FAILED).count()

    @property
    def success_rate(self):
        """Процент успешных отправок"""
        total = self.attempts.count()
        if total == 0:
            return 0
        successful = self.successful_attempts_count
        return round((successful / total) * 100, 1)

    @property
    def status_color(self):
        """Цвет статуса для отображения в интерфейсе"""
        colors = {
            'Создана': 'secondary',  # Серый
            'Запущена': 'primary',  # Синий
            'Завершена': 'success',  # Зеленый
        }
        return colors.get(self.status, 'light')

    def has_attempts(self):
        """Есть ли попытки отправки у этой рассылки"""
        return self.attempts.exists()

    def get_last_attempt_time(self):
        """Время последней попытки отправки"""
        last_attempt = self.attempts.order_by('-attempt_time').first()
        return last_attempt.attempt_time if last_attempt else None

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

    # @property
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

    @property
    def display_name(self):
        """Отображаемое имя рассылки"""
        if hasattr(self, 'message') and self.message:
            return f"#{self.id} - {self.message.subject}"
        return f"Рассылка #{self.id}"


class MailingAttempt(models.Model):
    """Модель попытки отправки email для конкретного клиента в рассылке"""

    # Статусы попыток
    STATUS_SUCCESS = 'success'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_SUCCESS, 'Успешно'),
        (STATUS_FAILED, 'Не успешно'),
    ]

    # Типы ошибок для анализа
    ERROR_TYPES = [
        ('invalid_email', 'Некорректный email'),
        ('mailbox_full', 'Почтовый ящик переполнен'),
        ('spam_filter', 'Заблокировано спам-фильтром'),
        ('greylisting', 'Временная блокировка (greylisting)'),
        ('rate_limit', 'Превышен лимит отправки'),
        ('network_error', 'Сетевая ошибка'),
        ('system_error', 'Системная ошибка'),
        ('unknown', 'Неизвестная ошибка'),
    ]

    # Связи с другими моделями
    mailing = models.ForeignKey(
        'Mailing',
        on_delete=models.CASCADE,
        related_name='attempts',
        verbose_name='Рассылка'
    )

    client = models.ForeignKey(
        'Client',
        on_delete=models.CASCADE,
        related_name='attempts',
        verbose_name='Клиент'
    )

    # Основные поля
    attempt_time = models.DateTimeField(
        default=timezone.now(),
        verbose_name='Дата и время попытки'
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        verbose_name='Статус отправки'
    )

    server_response = models.TextField(
        verbose_name='Ответ сервера',
        help_text='SMTP ответ или описание ошибки'
    )

    error_type = models.CharField(
        max_length=50,
        choices=ERROR_TYPES,
        blank=True,
        null=True,
        verbose_name='Тип ошибки'
    )

    # Дополнительные поля для будущего расширения
    should_retry = models.BooleanField(
        default=False,
        verbose_name='Требуется повторная отправка'
    )

    retry_count = models.PositiveIntegerField(
        default=0,
        verbose_name='Количество повторов'
    )

    class Meta:
        verbose_name = 'Попытка рассылки'
        verbose_name_plural = 'Попытки рассылок'
        ordering = ['-attempt_time']  # Новые попытки сверху
        indexes = [
            models.Index(fields=['mailing', 'status']),
            models.Index(fields=['client', 'attempt_time']),
            models.Index(fields=['error_type', 'status']),
        ]
        # Уникальность не ставим, чтобы можно было делать повторные попытки

    def __str__(self):
        return (f"Попытка #{self.id}: {self.client.email} "
                f"({self.get_status_display()})")

    @property
    def is_successful(self):
        """Была ли попытка успешной"""
        return self.status == self.STATUS_SUCCESS

    @property
    def is_failed(self):
        """Была ли попытка неудачной"""
        return self.status == self.STATUS_FAILED

    def mark_for_retry(self):
        """Пометить попытку для повторной отправки"""
        if self.is_failed:
            self.should_retry = True
            self.retry_count += 1
            self.save(update_fields=['should_retry', 'retry_count'])
            return True
        return False