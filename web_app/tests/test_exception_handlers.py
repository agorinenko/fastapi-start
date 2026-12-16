from http_misc.errors import InteractionError


def test_interaction_error_mapped(failing_http_client):
    """ InteractionError: наружу его статус и detail из ответа внешнего сервиса """
    response = failing_http_client(
        InteractionError('Ошибка внешнего сервиса', status_code=403, response={'detail': 'Запрещено'})
    ).get('/api/v1/me/')

    assert response.status_code == 403
    assert response.json() == {'detail': 'Запрещено'}


def test_interaction_error_defaults(failing_http_client):
    """ InteractionError без статуса/ответа: 400 с сообщением исключения """
    response = failing_http_client(InteractionError('Ответ не словарь')).get('/api/v1/me/')

    assert response.status_code == 400
    assert response.json() == {'detail': 'Ответ не словарь'}


def test_unhandled_error_generic_detail(failing_http_client):
    """ Необработанная ошибка: 500 с общим detail, внутренние str(ex) клиенту не видны """
    response = failing_http_client(ValueError('секретная деталь стека')).get('/api/v1/me/')

    assert response.status_code == 500
    assert response.json() == {'detail': 'Внутренняя ошибка сервиса.'}
    assert 'секретная деталь' not in response.text
