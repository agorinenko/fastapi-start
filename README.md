# Типовой шаблон FastAPI проекта

## Окружение

Python

alembic

sqlalchemy

fastapi

pydantic

asyncpg

celery

## Описание

## Первый запуск и развертывание

### Запуск приложения

#### Создать .env файл на основе ``.env.example``

#### Запуск окружения

``` bash
docker-compose -f docker-compose.dev.yml up -d --build --force-recreate
```

#### Установка зависимостей

``` bash
pip install -r requirements.dev.txt
```

#### Применение миграций

``` bash
python -m db upgrade head
```

#### Создание конфигурации запуска

Создать python конфигурацию, указав запуск скрипта /{full_root_path}/main_app.py с рабочей директорией full_root_path

### Хранение состояния

Миграции применяются при старте сервера.

Создание миграций

```
python -m db revision --autogenerate 
```

Откат всех миграций

```
python -m db  downgrade base 
```

Применение миграций

```
python -m db upgrade head
```

История миграций

```
python -m db history
```

Откат одной миграции

```
python -m db downgrade -1
```

### Запуск тестов

```
pytest -m "not integration" -vv
```

## Аутентификация через сервис IAM

Токены доступа проверяются интроспекцией: `POST {IAM_BASE_URL}/api/v2/oauth/introspect/`
(форма `token=<токен>`, Basic-авторизация клиента интроспекции). Для корректного запроса IAM
всегда отвечает HTTP 200 с `{'active': bool}`; при `active=true` добавляются `scope`, `exp`,
`client_id` (для токенов с приложением), `username` и `extra_data` (при наличии пользователя).
Контракт зафиксирован типами `CurrentUser` / `IntrospectionUserExtraData` в `web_app/core/dependencies.py`.

Подключение аутентификации к эндпоинтам — через зависимость `get_current_user`
(эталон — `GET /api/v1/me/` в `web_app/api/v1/views.py`):

```python
@api_v1.get('/me/', response_model=schemas.UserResponse)
async def current_user(user: CurrentUser = Depends(get_current_user)):
```

Отсутствие заголовка `Authorization: Bearer ...` или не-Bearer схема -> `403`; сетевая ошибка,
не-200 ответ IAM, невалидный формат или `active=false` -> `401` (тело ответа IAM наружу не отдаётся).
Не более 2 повторов интроспекции, таймаут `IAM_TIMEOUT` (5 c по умолчанию).

Переменные (см. `.env.example`): `IAM_BASE_URL`, `INTROSPECTION_CLIENT_ID`,
`INTROSPECTION_CLIENT_SECRET` — креды OAuth-приложения "Introspection app" из таблицы
`oauth2_provider_application` БД сервиса IAM; `IAM_TIMEOUT`. Пустые креды -> `401` на всех
защищённых запросах (fail-closed).

### Ручная проверка интеграции (e2e)

```bash
# 1. Сервис IAM поднят и инициализирован (веб на :8000, миграции, manage.py create_data)
# 2. Запуск этого сервиса (порт из .env SERVER_PORT, например 8001):
.venv/bin/fastapi dev main_app.py
# 3. Пользовательский токен (password-grant, приложение "User context"):
curl -s -X POST http://localhost:8000/api/v1/oauth/token/ \
  -u "<client_id>:<client_secret>" \
  -d 'grant_type=password&username=<user>&password=<pass>'
# 4. Проверка /me/:
curl -s -H "Authorization: Bearer <access_token>" http://localhost:8001/api/v1/me/
# ожидания: 200 {'username','userId','email'}; без токена -> 403; недействительный токен -> 401
```

Автотесты внешнего IAM не требуют (интроспекция замокана на уровне `HttpService`):

```bash
.venv/bin/python -m pytest web_app/tests
```
