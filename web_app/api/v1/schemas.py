from typing import TypeVar, Generic

from pydantic import BaseModel

from web_app.core import utils


class CamelModel(BaseModel):
    class Config:
        alias_generator = utils.camelize
        validate_by_name = True


class UserResponse(CamelModel):
    """ Схема описания ответа о текущем пользователе (по результатам интроспекции IAM) """
    username: str | None = None
    user_id: str | None = None
    email: str | None = None


class HealthCheckResponse(CamelModel):
    """ Схема описания ответа запроса на проверку статуса сервиса """
    services: dict
    status: bool




T = TypeVar('T')  # Обобщённый тип

class Meta(CamelModel):
    count: int | None = 0
    total_count: int | None = 0


class ListResponse(BaseModel, Generic[T]):
    meta: Meta | None = None
    list: list[T]
