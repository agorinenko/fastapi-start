import aiohttp
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from http_misc.transports import ServiceResponse

from web_app.core import dependencies
from web_app.core.dependencies import get_current_user
from web_app.core.settings import APP_SETTINGS
from web_app.tests.conftest import READ_EMAIL, READ_USER_ID, create_current_user

BEARER_CREDENTIALS = HTTPAuthorizationCredentials(scheme='Bearer', credentials='test-access-token')


@pytest.fixture
def introspection_response() -> dict:
    """ Тело успешного ответа интроспекции IAM (контракт: сервис IAM, web_app/views.py:540-577) """
    return create_current_user().model_dump()


@pytest.fixture
def mock_send_request(mocker):
    """ Подмена HTTP-вызова к серверу интроспекции IAM """
    return mocker.patch.object(dependencies.service, 'send_request', new_callable=mocker.AsyncMock)


async def test_get_current_user_active_token(mock_send_request, introspection_response):
    """ Активный токен: возвращается типизированный пользователь, запрос уходит POST на introspection_url """
    mock_send_request.return_value = ServiceResponse(status=200, response_data=introspection_response)

    user = await get_current_user(BEARER_CREDENTIALS)

    assert user.username == READ_EMAIL
    assert user.extra_data.user_id == READ_USER_ID
    assert user.extra_data.is_verified is True

    request_kwargs = mock_send_request.call_args.kwargs
    assert request_kwargs['method'] == 'POST'
    assert request_kwargs['url'] == APP_SETTINGS.introspection_url
    assert request_kwargs['cfg']['timeout'].total == APP_SETTINGS.iam_timeout


async def test_get_current_user_broken_payload(mock_send_request):
    """ Невалидный ответ IAM (не-JSON от прокси при HTTP 200) -> 401, без 500 и утечки тела """
    mock_send_request.return_value = ServiceResponse(status=200, response_data='<html>bad gateway</html>')

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(BEARER_CREDENTIALS)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == 'Произошла ошибка на сервере проверки реквизитов входа.'
    assert '<html>' not in str(exc_info.value.detail)


async def test_get_current_user_inactive_token(mock_send_request):
    """ Неактивный токен (IAM отвечает active=false) -> 401 """
    mock_send_request.return_value = ServiceResponse(status=200, response_data={'active': False})

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(BEARER_CREDENTIALS)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == 'Реквизиты входа не действительны.'


async def test_get_current_user_iam_error_status(mock_send_request):
    """ Ошибочный статус ответа IAM (не 200) -> 401 с текстом про сервер проверки """
    mock_send_request.return_value = ServiceResponse(status=401, response_data={'detail': 'Bad client'})

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(BEARER_CREDENTIALS)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == 'Произошла ошибка на сервере проверки реквизитов входа.'


async def test_get_current_user_iam_unavailable(mock_send_request):
    """ Недоступность IAM (сетевая ошибка) -> 401 вместо 500 """
    mock_send_request.side_effect = aiohttp.ClientConnectionError('IAM недоступен')

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(BEARER_CREDENTIALS)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == 'Произошла ошибка на сервере проверки реквизитов входа.'


async def test_get_current_user_no_credentials():
    """ Отсутствие реквизитов -> 403 до обращения к IAM """
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(None)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == 'Доступ запрещен.'
