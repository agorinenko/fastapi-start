import logging

import uvicorn
from fastapi import FastAPI
from http_misc.errors import InteractionError
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from log_config import init_log
from web_app.api.v1.views import api_v1
from web_app.core.settings import APP_SETTINGS

init_log()

logger = logging.getLogger(__name__)

app = FastAPI(title=APP_SETTINGS.project_name, docs_url='/swagger', debug=APP_SETTINGS.debug)
app.include_router(api_v1)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def http_exception_handler(_, ex: Exception):
    """ Единый формат ошибок сервиса: {'detail': ...}.

    Внутренние детали необработанных ошибок (str(ex)) уходят только в лог, клиенту - общий текст.
    """
    if isinstance(ex, InteractionError):
        status_code = ex.status_code or 400
        response_detail = ex.response.get('detail') if isinstance(ex.response, dict) else None
        detail = response_detail or str(ex)
    else:
        logger.error('Необработанная ошибка запроса', exc_info=ex)
        status_code = 500
        detail = 'Внутренняя ошибка сервиса.'

    return JSONResponse({'detail': detail}, status_code=status_code)


def run_server():
    """Запускает сервер Uvicorn."""
    uvicorn.run('main_app:app', host=APP_SETTINGS.server_host, port=APP_SETTINGS.server_port, reload=True)


if __name__ == '__main__':
    run_server()
