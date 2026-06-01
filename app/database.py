from typing import Any, Iterable
import psycopg2
from psycopg2.extras import RealDictCursor

from app.config import get_settings
from app.logger import get_logger


class Database:
    """Единая точка подключения к PostgreSQL.

    В проекте это простой Singleton: все репозитории используют одно подключение,
    чтобы не размазывать параметры БД по коду приложения.
    """

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._connection = None
            cls._instance._settings = get_settings()
            cls._instance._logger = get_logger(cls.__name__)
        return cls._instance

    def connect(self):
        if self._connection is None or self._connection.closed:
            self._logger.info("Подключение к PostgreSQL: %s:%s/%s", self._settings.db_host, self._settings.db_port, self._settings.db_name)
            self._connection = psycopg2.connect(self._settings.dsn)
            self._connection.set_client_encoding("UTF8")
        return self._connection

    def ping(self) -> bool:
        with self.connect().cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone()[0] == 1

    def execute(self, sql: str, params: Iterable[Any] | None = None, fetch: str | None = None):
        conn = self.connect()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(sql, params or tuple())
                result = None
                if fetch == "one":
                    row = cursor.fetchone()
                    result = dict(row) if row else None
                elif fetch == "all":
                    result = [dict(row) for row in cursor.fetchall()]
            conn.commit()
            return result
        except Exception:
            conn.rollback()
            self._logger.exception("Ошибка выполнения SQL-запроса")
            raise

    def close(self) -> None:
        if self._connection and not self._connection.closed:
            self._connection.close()
            self._logger.info("Соединение с PostgreSQL закрыто")
