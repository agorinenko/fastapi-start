import pytest
from starlette.testclient import TestClient

from main_app import app
from web_app.core.dependencies import CurrentUser, get_current_user

READ_EMAIL = 'read@mail.com'
READ_USER_ID = '67e06366-6968-4b0c-9b56-f20ad0846bc8'


def create_current_user(**overrides) -> CurrentUser:
    """ Сборка типизированного результата интроспекции IAM для тестов """
    data = {
        'active': True,
        'scope': 'read write',
        'exp': 1753457299,
        'client_id': 'test-client-id',
        'username': READ_EMAIL,
        'extra_data': {
            'first_name': 'Митрофан',
            'last_name': 'Воронежский',
            'email': READ_EMAIL,
            'user_id': READ_USER_ID,
            'is_verified': True,
        },
    }
    data.update(overrides)
    return CurrentUser.model_validate(data)


@pytest.fixture
def read_current_user() -> CurrentUser:
    """ Пользователь с правами чтения """
    return create_current_user()


@pytest.fixture
def auth_http_client():
    """ HTTP клиент с переопределенной интроспекцией IAM на переданного пользователя """
    def _client(user: CurrentUser) -> TestClient:
        async def _get_current_user():
            return user

        app.dependency_overrides[get_current_user] = _get_current_user
        return TestClient(app, headers={'Authorization': 'bearer test-access-token',
                                        'Content-Type': 'application/json'})

    yield _client
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def failing_http_client():
    """ HTTP клиент, у которого зависимость get_current_user бросает переданное исключение.

    raise_server_exceptions=False: ServerErrorMiddleware формирует ответ хендлером и пробрасывает
    исключение дальше (для логов ASGI-сервера), TestClient по умолчанию превращает его в ошибку теста.
    """
    def _client(exc: Exception) -> TestClient:
        async def _get_current_user():
            raise exc

        app.dependency_overrides[get_current_user] = _get_current_user
        return TestClient(app, headers={'Authorization': 'bearer test-access-token',
                                        'Content-Type': 'application/json'},
                          raise_server_exceptions=False)

    yield _client
    app.dependency_overrides.pop(get_current_user, None)
