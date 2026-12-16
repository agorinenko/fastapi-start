from starlette.testclient import TestClient

from main_app import app
from web_app.core import health_utils
from web_app.tests.conftest import READ_EMAIL, READ_USER_ID, create_current_user


def test_me_success(read_current_user, auth_http_client):
    """ Успешный запрос /me/: данные пользователя из результата интроспекции, camelCase в ответе """
    response = auth_http_client(read_current_user).get('/api/v1/me/')

    assert response.status_code == 200
    assert response.json() == {'username': READ_EMAIL, 'userId': READ_USER_ID, 'email': READ_EMAIL}


def test_me_service_token_without_user(auth_http_client):
    """ /me/ по сервисному токену без пользователя IAM: поля пустые """
    service_user = create_current_user(username=None, extra_data=None)

    response = auth_http_client(service_user).get('/api/v1/me/')

    assert response.status_code == 200
    assert response.json() == {'username': None, 'userId': None, 'email': None}


def test_me_without_credentials():
    """ /me/ без заголовка Authorization: 403 до обращения к IAM """
    response = TestClient(app).get('/api/v1/me/')

    assert response.status_code == 403
    assert response.json() == {'detail': 'Not authenticated'}


def test_me_wrong_auth_scheme():
    """ /me/ с не-Bearer схемой авторизации: 403 """
    client = TestClient(app, headers={'Authorization': 'token abc123'})

    response = client.get('/api/v1/me/')

    assert response.status_code == 403
    assert response.json() == {'detail': 'Invalid authentication credentials'}


def test_health_open(mocker):
    """ Healthcheck остается открытым (без токена) и отчитывается по состоянию зависимостей """
    mocker.patch.object(health_utils, 'ping_database', new_callable=mocker.AsyncMock, return_value=(True, ''))
    mocker.patch.object(health_utils, 'ping_redis', new_callable=mocker.AsyncMock, return_value=(True, ''))
    mocker.patch.object(health_utils, 'ping_celery', return_value=(True, ''))

    response = TestClient(app).get('/api/v1/health/')

    assert response.status_code == 200
    assert response.json() == {'services': {'database': True, 'ping_redis': True, 'ping_celery': True},
                               'status': True}
