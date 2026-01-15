from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.contrib import messages
from django.core.mail import send_mail
from django.conf import settings
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.contrib.sites.shortcuts import get_current_site
from django.template.loader import render_to_string
from django.contrib.auth.tokens import default_token_generator
from django.views.decorators.http import require_http_methods
from .models import UserProfile


def register(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()

            # Отправляем email для подтверждения
            current_site = get_current_site(request)
            mail_subject = 'Подтверждение регистрации'

            message = render_to_string('mailings/registration/email_confirmation.html', {
                'user': user,
                'domain': current_site.domain,
                'uid': urlsafe_base64_encode(force_bytes(user.pk)),
                'token': default_token_generator.make_token(user),
            })

            try:
                send_mail(
                    mail_subject,
                    message,
                    settings.DEFAULT_FROM_EMAIL,
                    [user.email],
                    fail_silently=False,
                )
                messages.success(
                    request,
                    'Регистрация успешна! Проверьте ваш email для подтверждения.'
                )
            except Exception as e:
                # Логируем ошибку, но не прерываем регистрацию
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f'Ошибка отправки email при регистрации: {e}')
                messages.warning(
                    request,
                    'Регистрация успешна, но не удалось отправить email для подтверждения. '
                    'Обратитесь к администратору.'
                )
            
            return redirect('login')
    else:
        form = UserCreationForm()

    return render(request, 'mailings/registration/register.html', {'form': form})


def confirm_email(request, uidb64, token):
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is not None and default_token_generator.check_token(user, token):
        if hasattr(user, 'profile'):
            profile = user.profile
            profile.email_confirmed = True
            profile.save()
        else:
            # Если профиль не существует, создаем его
            from .models import UserProfile
            profile = UserProfile.objects.create(user=user, email_confirmed=True)

        messages.success(request, 'Email успешно подтвержден!')
        login(request, user)
        return redirect('mailings:index')
    else:
        messages.error(request, 'Ссылка для подтверждения недействительна.')
        return redirect('mailings:index')


@require_http_methods(["GET", "POST"])
def logout_view(request):
    """Кастомное представление для выхода из системы"""
    logout(request)
    messages.success(request, 'Вы успешно вышли из системы.')
    return render(request, 'mailings/registration/logout.html')