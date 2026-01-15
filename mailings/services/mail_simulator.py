import random
import time
from typing import Dict, Tuple
from django.utils.timezone import now
from django.db import connection
from ..models import Mailing, MailingAttempt


class MailSimulator:
    """Сервис имитации отправки рассылок с реалистичными ошибками"""

    # Вероятности разных типов результатов отправки (в сумме 100%)
    ERROR_PROBABILITIES = {
        'success': 0.80,  # 80% - успешная отправка
        'invalid_email': 0.05,  # 5% - некорректный email
        'mailbox_full': 0.04,  # 4% - ящик переполнен
        'spam_filter': 0.04,  # 4% - спам-фильтр
        'greylisting': 0.03,  # 3% - временная блокировка
        'rate_limit': 0.02,  # 2% - превышен лимит
        'network_error': 0.02,  # 2% - сетевая ошибка
    }

    # Реалистичные SMTP ответы для каждого типа результата
    SMTP_RESPONSES = {
        'success': [
            '250 2.0.0 OK: queued as {message_id}',
            '250 2.1.5 Recipient OK',
            '250 2.6.0 Message accepted for delivery',
        ],
        'invalid_email': [
            '550 5.1.1 <{email}>: Recipient address rejected: User unknown',
            '550 5.1.1 User does not exist',
            '550 5.1.3 Bad destination system address',
        ],
        'mailbox_full': [
            '552 5.2.2 Mailbox full',
            '552 5.3.4 Message too large for system',
            '452 4.2.2 Mailbox disk quota exceeded',
        ],
        'spam_filter': [
            '554 5.7.1 Message rejected due to spam content',
            '550 5.7.1 Message blocked by spam filter',
            '571 5.7.1 This message is classified as spam',
        ],
        'greylisting': [
            '450 4.7.1 <{email}>: Recipient address rejected: Greylisted',
            '451 4.7.1 Please try again later',
            '450 4.2.0 Temporary lookup failure',
        ],
        'rate_limit': [
            '421 4.7.0 Too many connections from your host',
            '450 4.7.0 Rate limit exceeded',
            '421 4.7.0 Connection frequency limited',
        ],
        'network_error': [
            '421 4.4.2 Timeout - closing connection',
            '451 4.4.0 Temporary network error',
            '421 4.3.2 System not accepting network messages',
        ],
    }

    # Проблемные домены с повышенным шансом ошибок
    PROBLEMATIC_DOMAINS = {
        'test.com': {'success_rate': 0.3, 'common_error': 'invalid_email'},
        'example.com': {'success_rate': 0.4, 'common_error': 'spam_filter'},
        'invalid-domain.com': {'success_rate': 0.1, 'common_error': 'invalid_email'},
    }

    @classmethod
    def simulate_single_send(cls, client_email: str) -> Tuple[bool, str, str]:
        """
        Имитация отправки одного письма

        Args:
            client_email: Email адрес клиента

        Returns:
            Tuple[success, smtp_response, error_type]
        """
        # Извлекаем домен для специальной обработки
        domain = client_email.split('@')[-1] if '@' in client_email else ''

        # Определяем тип результата
        result_type = cls._determine_result_type(domain, client_email)

        # Генерируем SMTP ответ
        smtp_response = cls._generate_smtp_response(result_type, client_email)

        # Имитация сетевой задержки (от 50 до 200 мс)
        time.sleep(random.uniform(0.05, 0.2))

        # Определяем успешность
        success = result_type == 'success'
        error_type = None if success else result_type

        return success, smtp_response, error_type

    @classmethod
    def _determine_result_type(cls, domain: str, email: str) -> str:
        """
        Определение типа результата отправки на основе вероятностей

        Args:
            domain: Домен email адреса
            email: Полный email адрес

        Returns:
            Тип результата (один из ключей ERROR_PROBABILITIES)
        """
        # Проверяем проблемные домены
        if domain in cls.PROBLEMATIC_DOMAINS:
            config = cls.PROBLEMATIC_DOMAINS[domain]
            if random.random() < config['success_rate']:
                return 'success'
            else:
                # Для проблемных доменов чаще возвращаем определенную ошибку
                if random.random() < 0.7:
                    return config['common_error']

        # Общая случайность на основе вероятностей
        r = random.random()
        cumulative = 0

        for error_type, probability in cls.ERROR_PROBABILITIES.items():
            cumulative += probability
            if r <= cumulative:
                return error_type

        return 'success'  # fallback

    @classmethod
    def _generate_smtp_response(cls, result_type: str, email: str) -> str:
        """
        Генерация реалистичного SMTP ответа

        Args:
            result_type: Тип результата (success, invalid_email, и т.д.)
            email: Email адрес для подстановки в шаблон

        Returns:
            SMTP ответ в виде строки
        """
        responses = cls.SMTP_RESPONSES.get(result_type, cls.SMTP_RESPONSES['success'])
        response = random.choice(responses)

        # Заменяем плейсхолдеры
        if '{email}' in response:
            response = response.format(email=email)
        if '{message_id}' in response:
            message_id = ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', k=16))
            response = response.format(message_id=message_id)

        return response

    @classmethod
    def simulate_mailing(cls, mailing_id: int, user_id: int) -> Dict:
        """
        Имитация отправки всей рассылки с записью попыток в БД

        Args:
            mailing_id: ID рассылки
            user_id: ID пользователя (для проверки прав)

        Returns:
            Словарь со статистикой отправки
        """
        try:
            # Получаем рассылку с проверкой владельца
            mailing = Mailing.objects.select_related('message').get(
                id=mailing_id,
                owner_id=user_id
            )

            # Проверяем активность рассылки
            if not mailing.is_active: #1
                return {
                    'success': False,
                    'message': 'Рассылка не активна',
                    'stats': {'total': 0, 'success': 0, 'failed': 0}
                }

            # Получаем всех клиентов рассылки
            clients = mailing.recipients.all()

            # Логирование начала рассылки в консоль
            cls._log_mailing_start(mailing, clients.count())

            # Статистика
            stats = {
                'total': len(clients),
                'success': 0,
                'failed': 0,
                'errors_by_type': {},
                'start_time': now(),
            }

            # Имитация отправки каждому клиенту
            for i, client in enumerate(clients, 1):
                success, smtp_response, error_type = cls.simulate_single_send(client.email)

                # Создаем запись о попытке в БД
                attempt = MailingAttempt.objects.create(
                    mailing=mailing,
                    client=client,
                    status=MailingAttempt.STATUS_SUCCESS if success else MailingAttempt.STATUS_FAILED,
                    server_response=smtp_response,
                    error_type=error_type,
                )

                # Обновляем статистику и логируем
                if success:
                    stats['success'] += 1
                    cls._log_success(i, stats['total'], client.email, smtp_response)
                else:
                    stats['failed'] += 1
                    stats['errors_by_type'][error_type] = stats['errors_by_type'].get(error_type, 0) + 1
                    cls._log_failure(i, stats['total'], client.email, smtp_response)

            # Завершаем сбор статистики
            stats['end_time'] = now()
            stats['duration'] = (stats['end_time'] - stats['start_time']).total_seconds()

            # Логируем итоговую статистику
            cls._log_mailing_summary(stats)

            # Обновляем статус рассылки
            # mailing.update_status()

            # Закрываем соединение с БД (важно при работе в потоке)
            connection.close()

            return {
                'success': True,
                'message': f'Рассылка завершена. Успешно: {stats["success"]}/{stats["total"]}',
                'stats': stats
            }

        except Mailing.DoesNotExist:
            cls._log_error(f"Рассылка #{mailing_id} не найдена или нет прав доступа")
            return {
                'success': False,
                'message': 'Рассылка не найдена или нет прав доступа',
            }
        except Exception as e:
            cls._log_error(f"Критическая ошибка: {str(e)}")
            return {
                'success': False,
                'message': f'Системная ошибка: {str(e)}',
            }

    @classmethod
    def _log_mailing_start(cls, mailing: Mailing, client_count: int):
        """Логирование начала рассылки"""
        print(f"\n{'=' * 60}")
        print(f"🚀 ЗАПУСК РАССЫЛКИ #{mailing.id}")
        print(f"{'=' * 60}")
        print(f"Название: {mailing.display_name}")
        print(f"Тема: {mailing.message.subject}")
        print(f"Клиентов: {client_count}")
        print(f"Владелец: {mailing.owner.email}")
        print(f"{'=' * 60}\n")

    @classmethod
    def _log_success(cls, current: int, total: int, email: str, response: str):
        """Логирование успешной отправки"""
        print(f"  ✅ [{current:3d}/{total}] {email:<35} | {response}")

    @classmethod
    def _log_failure(cls, current: int, total: int, email: str, response: str):
        """Логирование неудачной отправки"""
        print(f"  ❌ [{current:3d}/{total}] {email:<35} | {response}")

    @classmethod
    def _log_mailing_summary(cls, stats: Dict):
        """Логирование итоговой статистики"""
        print(f"\n{'=' * 60}")
        print(f"📊 ИТОГОВАЯ СТАТИСТИКА")
        print(f"{'=' * 60}")
        print(f"Всего отправлено: {stats['total']}")

        if stats['total'] > 0:
            success_percent = (stats['success'] / stats['total']) * 100
            failed_percent = (stats['failed'] / stats['total']) * 100
            print(f"Успешно: {stats['success']} ({success_percent:.1f}%)")
            print(f"Ошибок: {stats['failed']} ({failed_percent:.1f}%)")

        print(f"Время выполнения: {stats['duration']:.2f} сек")

        if stats['errors_by_type']:
            print(f"\nРаспределение ошибок:")
            for error_type, count in stats['errors_by_type'].items():
                print(f"  - {error_type}: {count}")

        print(f"{'=' * 60}")

    @classmethod
    def _log_error(cls, message: str):
        """Логирование ошибки"""
        print(f"✗ {message}")