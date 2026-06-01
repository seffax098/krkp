from decimal import Decimal
from typing import Any

from psycopg2.extras import RealDictCursor

from app.database import Database
from app.logger import get_logger


class Repository:
    def __init__(self):
        self.db = Database()
        self.logger = get_logger(self.__class__.__name__)

    # ─── Клиенты ──────────────────────────────────────────────────────────────

    def list_clients(self) -> list[dict[str, Any]]:
        return self.db.execute(
            """
            SELECT id, full_name, passport_no, address, age, appeal_date::text
            FROM clients
            ORDER BY id
            """,
            fetch="all",
        )

    def create_client(self, data: dict[str, Any]) -> int:
        row = self.db.execute(
            """
            INSERT INTO clients (full_name, passport_no, address, age, appeal_date)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                data["full_name"],
                data["passport_no"],
                data["address"],
                data["age"],
                data["appeal_date"],
            ),
            fetch="one",
        )
        self.logger.info("Добавлен клиент: id=%s, ФИО=%s", row["id"], data["full_name"])
        return row["id"]

    def update_client(self, client_id: int, data: dict) -> None:
        self.db.execute(
            """
            UPDATE clients
            SET full_name=%s, passport_no=%s, address=%s, age=%s, appeal_date=%s
            WHERE id=%s
            """,
            (data["full_name"], data["passport_no"], data["address"],
             data["age"], data["appeal_date"], client_id),
        )
        self.logger.info("Обновлён клиент: id=%s", client_id)

    def delete_client(self, client_id: int) -> None:
        self.db.execute("DELETE FROM clients WHERE id = %s", (client_id,))
        self.logger.info("Удалён клиент: id=%s", client_id)

    def get_client_stats(self, client_id: int) -> dict[str, Any]:
        """Возвращает данные клиента + количество авто и ремонтов."""
        row = self.db.execute(
            """
            SELECT c.full_name, c.passport_no, c.address, c.age, c.appeal_date::text,
                   (SELECT COUNT(*) FROM cars WHERE client_id = c.id) AS cars_count,
                   (SELECT COUNT(*) FROM repairs r
                    JOIN cars ca ON ca.id = r.car_id WHERE ca.client_id = c.id) AS repairs_count
            FROM clients c WHERE c.id = %s
            """,
            (client_id,), fetch="one",
        )
        return dict(row) if row else {}

    # ─── Автомобили ───────────────────────────────────────────────────────────

    def list_cars(self) -> list[dict[str, Any]]:
        return self.db.execute(
            """
            SELECT c.id, c.brand, c.color, c.year, c.state_number,
                   cl.full_name AS owner_name, c.client_id
            FROM cars c
            JOIN clients cl ON cl.id = c.client_id
            ORDER BY c.id
            """,
            fetch="all",
        )

    def update_car(self, car_id: int, data: dict) -> None:
        self.db.execute(
            """
            UPDATE cars
            SET client_id=%s, brand=%s, color=%s, year=%s, state_number=%s
            WHERE id=%s
            """,
            (data["client_id"], data["brand"], data["color"],
             data["year"], data["state_number"], car_id),
        )
        self.logger.info("Обновлён автомобиль: id=%s", car_id)

    def delete_car(self, car_id: int) -> None:
        self.db.execute("DELETE FROM cars WHERE id = %s", (car_id,))
        self.logger.info("Удалён автомобиль: id=%s", car_id)

    def get_car_stats(self, car_id: int) -> dict[str, Any]:
        """Возвращает данные автомобиля + количество ремонтов."""
        row = self.db.execute(
            """
            SELECT c.brand, c.color, c.year, c.state_number,
                   cl.full_name AS owner_name,
                   (SELECT COUNT(*) FROM repairs WHERE car_id = c.id) AS repairs_count,
                   (SELECT COUNT(*) FROM repairs WHERE car_id = c.id
                    AND status = 'completed') AS completed_count
            FROM cars c JOIN clients cl ON cl.id = c.client_id WHERE c.id = %s
            """,
            (car_id,), fetch="one",
        )
        return dict(row) if row else {}

    def create_car(self, data: dict[str, Any]) -> int:
        row = self.db.execute(
            """
            INSERT INTO cars (client_id, brand, color, year, state_number)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                data["client_id"],
                data["brand"],
                data["color"],
                data["year"],
                data["state_number"],
            ),
            fetch="one",
        )
        self.logger.info("Добавлен автомобиль: id=%s, госномер=%s", row["id"], data["state_number"])
        return row["id"]

    # ─── Работники ────────────────────────────────────────────────────────────

    def list_workers(self) -> list[dict[str, Any]]:
        return self.db.execute(
            """
            SELECT id, full_name, specialty, rank
            FROM workers
            ORDER BY id
            """,
            fetch="all",
        )

    def update_worker(self, worker_id: int, data: dict) -> None:
        self.db.execute(
            "UPDATE workers SET full_name=%s, specialty=%s, rank=%s WHERE id=%s",
            (data["full_name"], data["specialty"], data["rank"], worker_id),
        )
        self.logger.info("Обновлён работник: id=%s", worker_id)

    def delete_worker(self, worker_id: int) -> None:
        self.db.execute("DELETE FROM workers WHERE id = %s", (worker_id,))
        self.logger.info("Удалён работник: id=%s", worker_id)

    def get_worker_stats(self, worker_id: int) -> dict[str, Any]:
        """Возвращает данные работника + статистику выработки."""
        row = self.db.execute(
            """
            SELECT w.full_name, w.specialty, w.rank,
                   COUNT(r.id) AS completed_repairs,
                   COALESCE(SUM(rs.price), 0) AS total_output
            FROM workers w
            LEFT JOIN repairs r ON r.worker_id = w.id AND r.status = 'completed'
            LEFT JOIN repair_services rs ON rs.repair_id = r.id
            WHERE w.id = %s
            GROUP BY w.id, w.full_name, w.specialty, w.rank
            """,
            (worker_id,), fetch="one",
        )
        return dict(row) if row else {}

    def create_worker(self, data: dict[str, Any]) -> int:
        row = self.db.execute(
            """
            INSERT INTO workers (full_name, specialty, rank)
            VALUES (%s, %s, %s)
            RETURNING id
            """,
            (data["full_name"], data["specialty"], data["rank"]),
            fetch="one",
        )
        self.logger.info("Добавлен работник: id=%s, ФИО=%s", row["id"], data["full_name"])
        return row["id"]

    # ─── Услуги ───────────────────────────────────────────────────────────────

    def list_services(self) -> list[dict[str, Any]]:
        return self.db.execute(
            """
            SELECT id, name, base_price
            FROM services
            ORDER BY id
            """,
            fetch="all",
        )

    def update_service(self, service_id: int, data: dict) -> None:
        self.db.execute(
            "UPDATE services SET name=%s, base_price=%s WHERE id=%s",
            (data["name"], data["base_price"], service_id),
        )
        self.logger.info("Обновлена услуга: id=%s", service_id)

    def delete_service(self, service_id: int) -> None:
        self.db.execute("DELETE FROM services WHERE id = %s", (service_id,))
        self.logger.info("Удалена услуга: id=%s", service_id)

    def get_service_stats(self, service_id: int) -> dict[str, Any]:
        """Возвращает данные услуги + количество применений."""
        row = self.db.execute(
            """
            SELECT s.name, s.base_price,
                   COUNT(rs.repair_id) AS usage_count,
                   COALESCE(AVG(rs.price), 0) AS avg_price
            FROM services s
            LEFT JOIN repair_services rs ON rs.service_id = s.id
            WHERE s.id = %s
            GROUP BY s.id, s.name, s.base_price
            """,
            (service_id,), fetch="one",
        )
        return dict(row) if row else {}

    def create_service(self, data: dict[str, Any]) -> int:
        row = self.db.execute(
            """
            INSERT INTO services (name, base_price)
            VALUES (%s, %s)
            RETURNING id
            """,
            (data["name"], data["base_price"]),
            fetch="one",
        )
        self.logger.info("Добавлена услуга: id=%s, название=%s", row["id"], data["name"])
        return row["id"]

    # ─── Ремонты ──────────────────────────────────────────────────────────────

    def list_repairs(self) -> list[dict[str, Any]]:
        """
        Возвращает текущие (незавершённые) ремонты.
        services_summary — перечень услуг через запятую.
        total_services   — суммарная стоимость услуг ремонта.
        """
        return self.db.execute(
            """
            SELECT
                r.id,
                cl.full_name  AS owner_name,
                c.brand,
                c.state_number,
                w.full_name   AS worker_name,
                r.start_date::text,
                r.parts_price,
                r.status,
                COALESCE(
                    (SELECT string_agg(s.name, ', ' ORDER BY s.name)
                     FROM repair_services rs
                     JOIN services s ON s.id = rs.service_id
                     WHERE rs.repair_id = r.id),
                    '—'
                ) AS services_summary,
                COALESCE(
                    (SELECT SUM(rs.price)
                     FROM repair_services rs
                     WHERE rs.repair_id = r.id),
                    0
                ) AS total_services
            FROM repairs r
            JOIN cars    c  ON c.id  = r.car_id
            JOIN clients cl ON cl.id = c.client_id
            JOIN workers w  ON w.id  = r.worker_id
            WHERE r.status = 'in_progress'
            ORDER BY r.id
            """,
            fetch="all",
        )

    def create_repair(
        self,
        data: dict[str, Any],
        service_entries: list[dict[str, Any]],
    ) -> int:
        """
        Создаёт ремонт и привязывает к нему список услуг.

        service_entries — список словарей вида:
            {"service_id": int, "price": Decimal}
        """
        conn = self.db.connect()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    INSERT INTO repairs
                        (car_id, worker_id, start_date, parts_price, status)
                    VALUES (%s, %s, %s, %s, 'in_progress')
                    RETURNING id
                    """,
                    (
                        data["car_id"],
                        data["worker_id"],
                        data["start_date"],
                        data["parts_price"],
                    ),
                )
                repair_id = cursor.fetchone()["id"]

                for entry in service_entries:
                    cursor.execute(
                        """
                        INSERT INTO repair_services (repair_id, service_id, price)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (repair_id, service_id) DO UPDATE
                            SET price = EXCLUDED.price
                        """,
                        (repair_id, entry["service_id"], entry["price"]),
                    )
            conn.commit()
            self.logger.info("Создан ремонт: id=%s, услуг=%d", repair_id, len(service_entries))
            return repair_id
        except Exception:
            conn.rollback()
            self.logger.exception("Ошибка создания ремонта")
            raise

    def update_repair(self, repair_id: int, data: dict, service_entries: list) -> None:
        conn = self.db.connect()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    UPDATE repairs
                    SET car_id=%s, worker_id=%s, start_date=%s, parts_price=%s
                    WHERE id=%s
                    """,
                    (data["car_id"], data["worker_id"],
                     data["start_date"], data["parts_price"], repair_id),
                )
                cursor.execute(
                    "DELETE FROM repair_services WHERE repair_id=%s", (repair_id,)
                )
                for entry in service_entries:
                    cursor.execute(
                        """
                        INSERT INTO repair_services (repair_id, service_id, price)
                        VALUES (%s, %s, %s)
                        """,
                        (repair_id, entry["service_id"], entry["price"]),
                    )
            conn.commit()
            self.logger.info("Обновлён ремонт: id=%s", repair_id)
        except Exception:
            conn.rollback()
            self.logger.exception("Ошибка обновления ремонта")
            raise

    def get_repair(self, repair_id: int) -> dict[str, Any] | None:
        rows = self.db.execute(
            """
            SELECT r.id, r.car_id, r.worker_id, r.start_date::text, r.parts_price,
                   COALESCE(
                       json_agg(json_build_object('service_id', rs.service_id, 'price', rs.price))
                       FILTER (WHERE rs.service_id IS NOT NULL), '[]'
                   ) AS services
            FROM repairs r
            LEFT JOIN repair_services rs ON rs.repair_id = r.id
            WHERE r.id = %s
            GROUP BY r.id
            """,
            (repair_id,),
            fetch="all",
        )
        return rows[0] if rows else None

    def get_repair_card(self, repair_id: int) -> dict[str, Any]:
        """Данные для карточки ремонта: авто, клиент, работник, услуги, суммы."""
        row = self.db.execute(
            """
            SELECT
                cl.full_name  AS owner_name,
                c.brand, c.state_number,
                w.full_name   AS worker_name,
                r.start_date::text,
                r.parts_price,
                r.status,
                COALESCE(
                    (SELECT string_agg(s.name || ' — ' || rs.price::text || ' руб.', E'\\n'
                                       ORDER BY s.name)
                     FROM repair_services rs JOIN services s ON s.id = rs.service_id
                     WHERE rs.repair_id = r.id), '—'
                ) AS services_list,
                COALESCE(
                    (SELECT SUM(rs.price) FROM repair_services rs WHERE rs.repair_id = r.id), 0
                ) AS total_services
            FROM repairs r
            JOIN cars c ON c.id = r.car_id
            JOIN clients cl ON cl.id = c.client_id
            JOIN workers w ON w.id = r.worker_id
            WHERE r.id = %s
            """,
            (repair_id,), fetch="one",
        )
        return dict(row) if row else {}

    def get_archive_card(self, archive_id: int) -> dict[str, Any]:
        """Данные для карточки архивной записи."""
        row = self.db.execute(
            """
            SELECT
                cl.full_name  AS owner_name,
                c.brand, c.state_number,
                w.full_name   AS worker_name,
                a.completed_at::text,
                a.summary,
                i.total_services, i.total_parts, i.total_amount
            FROM archive_repairs a
            JOIN clients cl ON cl.id = a.client_id
            JOIN cars c ON c.id = a.car_id
            JOIN workers w ON w.id = a.worker_id
            LEFT JOIN invoices i ON i.repair_id = a.repair_id
            WHERE a.id = %s
            """,
            (archive_id,), fetch="one",
        )
        return dict(row) if row else {}

    def finish_repair(self, repair_id: int) -> dict[str, Any]:
        """
        Завершает ремонт, формирует счёт и переносит запись в архив.

        Итоговая стоимость:
            total_amount = total_services + total_parts
        """
        conn = self.db.connect()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                # Получаем данные ремонта (блокировка строки)
                cursor.execute(
                    """
                    SELECT r.*, c.client_id
                    FROM repairs r
                    JOIN cars c ON c.id = r.car_id
                    WHERE r.id = %s
                    FOR UPDATE
                    """,
                    (repair_id,),
                )
                repair = cursor.fetchone()
                if not repair:
                    raise ValueError("Ремонт не найден")
                if repair["status"] == "completed":
                    raise ValueError("Ремонт уже завершён")

                # Суммируем услуги и формируем строку-итог
                cursor.execute(
                    """
                    SELECT
                        COALESCE(SUM(rs.price), 0) AS total_services,
                        COALESCE(
                            string_agg(
                                s.name || ' — ' || rs.price::text || ' руб.',
                                '; '
                                ORDER BY s.name
                            ),
                            ''
                        ) AS summary
                    FROM repair_services rs
                    JOIN services s ON s.id = rs.service_id
                    WHERE rs.repair_id = %s
                    """,
                    (repair_id,),
                )
                svc_info       = cursor.fetchone()
                total_services = svc_info["total_services"] or Decimal("0")
                total_parts    = repair["parts_price"]
                total_amount   = total_services + total_parts
                summary        = svc_info["summary"] or "Услуги не указаны"

                # Переводим ремонт в статус «завершён»
                cursor.execute(
                    """
                    UPDATE repairs
                    SET status = 'completed', end_date = CURRENT_DATE
                    WHERE id = %s
                    """,
                    (repair_id,),
                )

                # Создаём или обновляем счёт
                cursor.execute(
                    """
                    INSERT INTO invoices
                        (repair_id, total_services, total_parts, total_amount)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (repair_id) DO UPDATE SET
                        total_services = EXCLUDED.total_services,
                        total_parts    = EXCLUDED.total_parts,
                        total_amount   = EXCLUDED.total_amount,
                        created_at     = CURRENT_TIMESTAMP
                    RETURNING id, total_amount
                    """,
                    (repair_id, total_services, total_parts, total_amount),
                )
                invoice = cursor.fetchone()

                # Добавляем запись в архив
                cursor.execute(
                    """
                    INSERT INTO archive_repairs
                        (repair_id, client_id, car_id, worker_id, completed_at, summary)
                    VALUES (%s, %s, %s, %s, CURRENT_DATE, %s)
                    ON CONFLICT (repair_id) DO UPDATE SET
                        completed_at = EXCLUDED.completed_at,
                        summary      = EXCLUDED.summary
                    """,
                    (
                        repair_id,
                        repair["client_id"],
                        repair["car_id"],
                        repair["worker_id"],
                        summary,
                    ),
                )
            conn.commit()
            self.logger.info(
                "Завершён ремонт: id=%s, счёт=%s, сумма=%s",
                repair_id, invoice["id"], invoice["total_amount"],
            )
            return {"invoice_id": invoice["id"], "total": invoice["total_amount"]}
        except Exception:
            conn.rollback()
            self.logger.exception("Ошибка завершения ремонта")
            raise

    def list_archive(self) -> list[dict[str, Any]]:
        return self.db.execute(
            """
            SELECT
                a.id,
                a.repair_id,
                cl.full_name  AS owner_name,
                c.brand,
                c.state_number,
                w.full_name   AS worker_name,
                a.completed_at::text,
                a.summary,
                i.total_services,
                i.total_parts,
                i.total_amount
            FROM archive_repairs a
            JOIN clients cl ON cl.id = a.client_id
            JOIN cars    c  ON c.id  = a.car_id
            JOIN workers w  ON w.id  = a.worker_id
            LEFT JOIN invoices i ON i.repair_id = a.repair_id
            ORDER BY a.completed_at DESC, a.id DESC
            """,
            fetch="all",
        )

