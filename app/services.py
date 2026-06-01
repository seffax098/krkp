from datetime import date as date_type
from decimal import Decimal, InvalidOperation
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from app.repositories import Repository


class ValidationError(Exception):
    pass


# ─── Вспомогательные функции валидации ────────────────────────────────────────

def require_text(value: Any, field_name: str) -> str:
    """Проверяет, что значение является непустой строкой."""
    text = str(value or "").strip()
    if not text:
        raise ValidationError(f"Поле «{field_name}» обязательно для заполнения")
    return text


def to_int(value: Any, field_name: str, min_value: int | None = None, max_value: int | None = None) -> int:
    """Преобразует значение в целое число и проверяет допустимые границы."""
    try:
        number = int(str(value).strip())
    except (ValueError, TypeError):
        raise ValidationError(f"Поле «{field_name}» должно быть целым числом")
    if min_value is not None and number < min_value:
        raise ValidationError(f"Поле «{field_name}» не может быть меньше {min_value}")
    if max_value is not None and number > max_value:
        raise ValidationError(f"Поле «{field_name}» не может быть больше {max_value}")
    return number


def to_money(value: Any, field_name: str) -> Decimal:
    """Преобразует значение в Decimal с двумя знаками после запятой."""
    raw = str(value or "0").strip().replace(",", ".")
    try:
        amount = Decimal(raw).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValidationError(f"Поле «{field_name}» должно быть числом")
    if amount < 0:
        raise ValidationError(f"Поле «{field_name}» не может быть отрицательным")
    return amount


def validate_date(value: Any, field_name: str) -> str:
    """Проверяет, что значение — дата в формате YYYY-MM-DD."""
    text = str(value or "").strip()
    if not text:
        raise ValidationError(f"Поле «{field_name}» обязательно для заполнения")
    try:
        date_type.fromisoformat(text)
    except ValueError:
        raise ValidationError(
            f"Поле «{field_name}»: неверный формат даты. Ожидается YYYY-MM-DD"
        )
    return text


def calculate_total(
    total_services: Decimal,
    total_parts: Decimal,
) -> Decimal:
    """Считает итоговую сумму счёта: услуги + запчасти."""
    return (total_services + total_parts).quantize(Decimal("0.01"))


# ─── Сервисы ──────────────────────────────────────────────────────────────────

class CatalogService:
    """Управляет справочниками: клиенты, автомобили, работники, услуги."""

    def __init__(self, repository: "Repository | None" = None):
        if repository is None:
            from app.repositories import Repository
            repository = Repository()
        self.repository = repository

    def create_client(self, data: dict[str, Any]) -> int:
        prepared = {
            "full_name":   require_text(data.get("full_name"),   "ФИО"),
            "passport_no": require_text(data.get("passport_no"), "№ паспорта"),
            "address":     require_text(data.get("address"),     "Адрес"),
            "age":         to_int(data.get("age"), "Возраст", 0, 120),
            "appeal_date": require_text(data.get("appeal_date"), "Дата обращения"),
        }
        return self.repository.create_client(prepared)

    def add_car(self, data: dict[str, Any]) -> int:
        prepared = {
            "client_id":    to_int(data.get("client_id"), "Владелец", 1),
            "brand":        require_text(data.get("brand"),        "Марка"),
            "color":        require_text(data.get("color"),        "Цвет"),
            "year":         to_int(data.get("year"), "Год выпуска", 1950, 2100),
            "state_number": require_text(data.get("state_number"), "Гос. номер"),
        }
        return self.repository.create_car(prepared)

    def create_worker(self, data: dict[str, Any]) -> int:
        prepared = {
            "full_name": require_text(data.get("full_name"), "ФИО"),
            "specialty": require_text(data.get("specialty"), "Специальность"),
            "rank":      to_int(data.get("rank"), "Разряд", 1, 8),
        }
        return self.repository.create_worker(prepared)

    def create_service(self, data: dict[str, Any]) -> int:
        prepared = {
            "name":       require_text(data.get("name"), "Название услуги"),
            "base_price": to_money(data.get("base_price"), "Базовая стоимость"),
        }
        return self.repository.create_service(prepared)

    def update_client(self, client_id: int, data: dict[str, Any]) -> None:
        prepared = {
            "full_name":   require_text(data.get("full_name"),   "ФИО"),
            "passport_no": require_text(data.get("passport_no"), "№ паспорта"),
            "address":     require_text(data.get("address"),     "Адрес"),
            "age":         to_int(data.get("age"), "Возраст", 0, 120),
            "appeal_date": require_text(data.get("appeal_date"), "Дата обращения"),
        }
        self.repository.update_client(client_id, prepared)

    def update_car(self, car_id: int, data: dict[str, Any]) -> None:
        prepared = {
            "client_id":    to_int(data.get("client_id"), "Владелец", 1),
            "brand":        require_text(data.get("brand"),        "Марка"),
            "color":        require_text(data.get("color"),        "Цвет"),
            "year":         to_int(data.get("year"), "Год выпуска", 1950, 2100),
            "state_number": require_text(data.get("state_number"), "Гос. номер"),
        }
        self.repository.update_car(car_id, prepared)

    def update_worker(self, worker_id: int, data: dict[str, Any]) -> None:
        prepared = {
            "full_name": require_text(data.get("full_name"), "ФИО"),
            "specialty": require_text(data.get("specialty"), "Специальность"),
            "rank":      to_int(data.get("rank"), "Разряд", 1, 8),
        }
        self.repository.update_worker(worker_id, prepared)

    def update_service(self, service_id: int, data: dict[str, Any]) -> None:
        prepared = {
            "name":       require_text(data.get("name"), "Название услуги"),
            "base_price": to_money(data.get("base_price"), "Базовая стоимость"),
        }
        self.repository.update_service(service_id, prepared)


class RepairService:
    """Управляет ремонтами: создание, завершение, формирование счёта."""

    def __init__(self, repository: "Repository | None" = None):
        if repository is None:
            from app.repositories import Repository
            repository = Repository()
        self.repository = repository

    def create_repair(
        self,
        data: dict[str, Any],
        service_entries: list[dict[str, Any]],
    ) -> int:
        """
        Создаёт ремонт.

        data — основные поля ремонта:
            car_id, worker_id, start_date, parts_price

        service_entries — список словарей:
            [{"service_id": int, "price": str | Decimal}, ...]

        Хотя бы одна услуга обязательна.
        """
        if not service_entries:
            raise ValidationError("Нужно выбрать хотя бы одну услугу")

        prepared_data = {
            "car_id":      to_int(data.get("car_id"),    "Автомобиль", 1),
            "worker_id":   to_int(data.get("worker_id"), "Работник",   1),
            "start_date":  validate_date(data.get("start_date"), "Дата начала"),
            "parts_price": to_money(data.get("parts_price"), "Стоимость запчастей"),
        }

        prepared_services: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        for i, entry in enumerate(service_entries, start=1):
            svc_id = to_int(entry.get("service_id"), f"ID услуги #{i}", 1)
            if svc_id in seen_ids:
                raise ValidationError(
                    "Одна и та же услуга выбрана несколько раз. "
                    "Каждую услугу можно добавить только один раз."
                )
            seen_ids.add(svc_id)
            price = to_money(entry.get("price"), f"Стоимость услуги #{i}")
            prepared_services.append({"service_id": svc_id, "price": price})

        return self.repository.create_repair(prepared_data, prepared_services)

    def finish_repair(self, repair_id: int) -> dict[str, Any]:
        return self.repository.finish_repair(to_int(repair_id, "ID ремонта", 1))


