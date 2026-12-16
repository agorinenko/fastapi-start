import logging

import aiohttp
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.security.utils import get_authorization_scheme_param
from http_misc import retry_policy, services
from http_misc.transformers import SetBasicAuthorization
from pydantic import BaseModel, ValidationError
from starlette import status
from starlette.requests import Request
from starlette.status import HTTP_403_FORBIDDEN

from web_app.core.settings import APP_SETTINGS

logger = logging.getLogger(__name__)

# Аутентификация на пути каждого запроса: долгие повторы с backoff неприемлемы,
# деградация IAM не должна удерживать запрос ~2 минуты (дефолт HttpService)
policy = retry_policy.AsyncRetryPolicy(max_retry=2)
service = services.HttpService(request_preproc=[
    SetBasicAuthorization(APP_SETTINGS.introspection_client_id, APP_SETTINGS.introspection_client_secret)
])


class IamBearerAuth(HTTPBearer):
    def __init__(self, auto_error: bool | None = True):
        super().__init__(scheme_name='Bearer', auto_error=auto_error)

    async def __call__(self, request: Request) -> HTTPAuthorizationCredentials | None:
        authorization = request.headers.get('Authorization')
        scheme, credentials = get_authorization_scheme_param(authorization)
        if not (authorization and scheme and credentials):
            if self.auto_error:
                raise HTTPException(status_code=HTTP_403_FORBIDDEN, detail='Not authenticated')
            return None
        if scheme.lower() != 'bearer':
            if self.auto_error:
                raise HTTPException(status_code=HTTP_403_FORBIDDEN, detail='Invalid authentication credentials')
            return None
        return HTTPAuthorizationCredentials(scheme=scheme, credentials=credentials)


iam_security = IamBearerAuth()


class IntrospectionUserExtraData(BaseModel):
    """ Профиль пользователя в ответе интроспекции (сервис IAM, web_app/views.py:514-533) """
    first_name: str = ''
    last_name: str = ''
    email: str = ''
    user_id: str | None = None
    is_verified: bool = False
    is_service: bool = False
    is_staff: bool = False
    is_superuser: bool = False


class CurrentUser(BaseModel):
    """ Результат интроспекции токена в IAM.
    client_id отдается только для токенов с приложением, username/extra_data — только при наличии пользователя.
    Контракт: сервис IAM, web_app/views.py:540-577.
    """
    active: bool = False
    scope: str = ''
    exp: int | None = None
    client_id: str | None = None
    username: str | None = None
    extra_data: IntrospectionUserExtraData | None = None


async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(iam_security)) -> CurrentUser:
    """ Проверка токена доступа через интроспекцию в IAM.

    Схема Bearer гарантируется зависимостью iam_security (auto_error), поэтому схема здесь не перепроверяется.
    Любая проблема проверки токена (сеть, статус, формат ответа, not active) -> HTTPException, без 500.
    """
    if not credentials:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Доступ запрещен.',
                            headers={'WWW-Authenticate': 'Bearer'})

    form = aiohttp.FormData(quote_fields=True)
    form.add_field('token', credentials.credentials)
    request = {
        'method': 'POST',
        'url': APP_SETTINGS.introspection_url,
        'cfg': {
            'data': form,
            'timeout': aiohttp.ClientTimeout(total=APP_SETTINGS.iam_timeout),
        }
    }
    try:
        response = await policy.apply(service.send_request, **request)
    except Exception as exc:
        logger.exception('Ошибка обращения к серверу проверки реквизитов входа.')
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail='Произошла ошибка на сервере проверки реквизитов входа.',
                            headers={'WWW-Authenticate': 'Bearer'}) from exc

    if response.status != 200:
        logger.error('Сервер проверки реквизитов входа ответил статусом %s: %r',
                     response.status, response.response_data)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail='Произошла ошибка на сервере проверки реквизитов входа.',
                            headers={'WWW-Authenticate': 'Bearer'})

    try:
        user = CurrentUser.model_validate(response.response_data)
    except ValidationError as exc:
        logger.error('Некорректный ответ сервера проверки реквизитов входа: %r', response.response_data)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail='Произошла ошибка на сервере проверки реквизитов входа.',
                            headers={'WWW-Authenticate': 'Bearer'}) from exc

    if not user.active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail='Реквизиты входа не действительны.',
                            headers={'WWW-Authenticate': 'Bearer'})

    return user
