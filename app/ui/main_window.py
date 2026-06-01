from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHeaderView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.repositories import Repository
from app.services import CatalogService, RepairService, ValidationError

_FORMS_DIR = Path(__file__).parent / "forms"

# ─── Цветовая палитра ────────────────────────────────────────────────────────
HEADER_BG   = "#1e2a3a"
HEADER_FG   = "#ffffff"
SIDEBAR_BG  = "#f0f2f5"
SIDEBAR_ACT = "#2563eb"
SIDEBAR_HOV = "#dde3f0"
CONTENT_BG  = "#ffffff"
TABLE_ALT   = "#f7f9fc"
TABLE_GRID  = "#dde3f0"
BTN_PRIMARY = "#2563eb"
BTN_DANGER  = "#dc2626"
BTN_NEUTRAL = "#64748b"
BTN_SUCCESS = "#16a34a"
CARD_BG     = "#f8fafc"
CARD_BORDER = "#dde3f0"
TEXT_MAIN   = "#1e293b"
TEXT_SUB    = "#64748b"
# ─────────────────────────────────────────────────────────────────────────────

SECTION_TITLES = {
    "clients":  "Сведения о владельцах автомобилей",
    "cars":     "Сведения об автомобилях",
    "workers":  "Сведения о работниках станции",
    "services": "Услуги станции и их стоимость",
    "repairs":  "Текущие ремонты",
    "archive":  "Архив завершённых ремонтов",
}

NAV_ITEMS = [
    ("clients",  "Клиенты"),
    ("cars",     "Автомобили"),
    ("workers",  "Работники"),
    ("services", "Услуги"),
    ("repairs",  "Ремонты"),
    ("archive",  "Архив"),
]


# ─── Простая форма для клиентов, автомобилей, работников, услуг ───────────────

class SimpleFormDialog(QDialog):
    def __init__(self, title: str, fields: list[dict[str, Any]], parent=None,
                 on_accept=None):
        """
        on_accept: callable(values) -> None, вызывается при нажатии OK.
        Если бросает исключение — показывает ошибку внутри диалога, не закрывает его.
        Если None — диалог закрывается как обычно (старое поведение).
        """
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(480)
        self.widgets: dict[str, Any] = {}
        self._on_accept = on_accept

        outer = QVBoxLayout(self)
        outer.setSpacing(10)
        outer.setContentsMargins(20, 16, 20, 16)

        layout = QFormLayout()
        layout.setSpacing(10)
        for field in fields:
            name = field["name"]
            label = field["label"]
            if "choices" in field:
                widget = QComboBox()
                for item_id, item_text in field["choices"]:
                    widget.addItem(str(item_text), item_id)
            else:
                widget = QLineEdit(str(field.get("value", "")))
                widget.setPlaceholderText(field.get("placeholder", ""))
            self.widgets[name] = widget
            layout.addRow(label, widget)
        outer.addLayout(layout)

        self._error_label = QLabel()
        self._error_label.setObjectName("FormErrorLabel")
        self._error_label.setWordWrap(True)
        self._error_label.hide()
        outer.addWidget(self._error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        if on_accept is not None:
            buttons.accepted.connect(self._try_accept)
        else:
            buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

    def _try_accept(self):
        self._error_label.hide()
        try:
            self._on_accept(self.values())
            self.accept()
        except Exception as exc:
            self._error_label.setText(str(exc))
            self._error_label.show()

    def values(self) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for name, widget in self.widgets.items():
            if isinstance(widget, QComboBox):
                result[name] = widget.currentData()
            else:
                result[name] = widget.text().strip()
        return result


# ─── Строка выбора одной услуги в форме ремонта ───────────────────────────────

class ServiceRow(QWidget):
    """
    Одна строка в списке услуг при оформлении ремонта.
    Содержит выпадающий список услуг и поле фактической стоимости.
    """

    def __init__(self, services: list[dict[str, Any]], parent=None):
        super().__init__(parent)
        # Сохраняем список услуг первым — он нужен _fill_price_from_combo и _on_service_changed
        self._services = services

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.combo = QComboBox()
        self.combo.setStyleSheet(
            "QComboBox { background: white; color: #1e293b; border: 1px solid #dde3f0;"
            " border-radius: 4px; padding: 4px 6px; font-size: 12px; }"
            "QComboBox QAbstractItemView { background: white; color: #1e293b; }"
        )
        for svc in services:
            self.combo.addItem(
                f"{svc['name']}  (база: {svc['base_price']} руб.)",
                svc["id"],
            )
        self.combo.currentIndexChanged.connect(self._on_service_changed)

        self.price_edit = QLineEdit()
        self.price_edit.setFixedWidth(100)
        self.price_edit.setPlaceholderText("цена, руб.")
        self.price_edit.setStyleSheet(
            "QLineEdit { background: white; color: #1e293b; border: 1px solid #dde3f0;"
            " border-radius: 4px; padding: 4px 6px; font-size: 12px; }"
        )

        # Подставляем базовую цену первой услуги
        self._fill_price_from_combo()

        layout.addWidget(self.combo, stretch=1)
        price_label = QLabel("Цена:")
        price_label.setStyleSheet("color: #1e293b;")
        layout.addWidget(price_label)
        layout.addWidget(self.price_edit)

        # Кнопка удаления этой строки
        self.remove_btn = QPushButton("✕")
        self.remove_btn.setFixedSize(28, 28)
        self.remove_btn.setToolTip("Удалить эту услугу")
        self.remove_btn.setStyleSheet(
            "QPushButton { background: #dc2626; color: white; border: none;"
            " border-radius: 4px; font-size: 14px; font-weight: bold; }"
            "QPushButton:hover { background: #b91c1c; }"
        )
        layout.addWidget(self.remove_btn)

    def _fill_price_from_combo(self):
        svc_id = self.combo.currentData()
        for svc in self._services:
            if svc["id"] == svc_id:
                self.price_edit.setText(str(svc["base_price"]))
                return
        self.price_edit.setText("0.00")

    def _on_service_changed(self, _index: int):
        svc_id = self.combo.currentData()
        for svc in self._services:
            if svc["id"] == svc_id:
                self.price_edit.setText(str(svc["base_price"]))
                return

    def get_entry(self) -> dict[str, Any]:
        return {
            "service_id": self.combo.currentData(),
            "price":      self.price_edit.text().strip(),
        }


# ─── Форма оформления ремонта ─────────────────────────────────────────────────

class RepairFormDialog(QDialog):
    """
    Диалог оформления ремонта.

    Позволяет выбрать автомобиль, работника, дату начала,
    стоимость запчастей и произвольное количество услуг
    (каждая со своей фактической ценой).
    """

    def __init__(
        self,
        cars: list[dict[str, Any]],
        workers: list[dict[str, Any]],
        services: list[dict[str, Any]],
        parent=None,
        on_accept=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Оформление ремонта")
        self.setMinimumWidth(560)
        self._services = services
        self._on_accept = on_accept

        # Внешний layout диалога
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 12)
        outer.setSpacing(10)

        # ── Основные поля ────────────────────────────────────────────────────
        form = QFormLayout()
        form.setSpacing(8)

        self.car_combo = QComboBox()
        for car in cars:
            self.car_combo.addItem(
                f"{car['brand']} {car['state_number']} — {car['owner_name']}",
                car["id"],
            )
        form.addRow("Автомобиль:", self.car_combo)

        self.worker_combo = QComboBox()
        for worker in workers:
            self.worker_combo.addItem(
                f"{worker['full_name']} — {worker['specialty']}",
                worker["id"],
            )
        form.addRow("Работник:", self.worker_combo)

        self.start_date  = QLineEdit(date.today().isoformat())
        self.parts_price = QLineEdit("0.00")
        form.addRow("Дата начала:", self.start_date)
        form.addRow("Стоимость запчастей:", self.parts_price)

        outer.addLayout(form)

        # ── Блок услуг ───────────────────────────────────────────────────────
        svc_header = QHBoxLayout()
        svc_label  = QLabel("Услуги ремонта:")
        svc_label.setObjectName("RepairServicesLabel")
        add_svc_btn = QPushButton("+ Добавить услугу")
        add_svc_btn.setObjectName("Btn_primary")
        add_svc_btn.clicked.connect(self._add_service_row)
        svc_header.addWidget(svc_label)
        svc_header.addStretch()
        svc_header.addWidget(add_svc_btn)
        outer.addLayout(svc_header)

        # Прокручиваемая область для строк услуг
        self._scroll_area = QScrollArea()
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setMinimumHeight(140)
        self._scroll_area.setMaximumHeight(260)

        self._services_container = QWidget()
        self._services_container.setStyleSheet("background: white;")
        self._services_layout = QVBoxLayout(self._services_container)
        self._services_layout.setContentsMargins(4, 4, 4, 4)
        self._services_layout.setSpacing(4)
        self._services_layout.addStretch()

        self._scroll_area.setWidget(self._services_container)
        outer.addWidget(self._scroll_area)

        # Инициализируем список строк и метку итога ДО первого _add_service_row,
        # потому что _add_service_row → _update_total обращается к обоим атрибутам
        self._service_rows: list[ServiceRow] = []
        self._total_label = QLabel("Итого за услуги: 0.00 руб.")
        self._total_label.setObjectName("RepairTotalLabel")

        # Добавляем одну строку услуги по умолчанию
        if services:
            self._add_service_row()

        outer.addWidget(self._total_label)

        self._error_label = QLabel()
        self._error_label.setObjectName("FormErrorLabel")
        self._error_label.setWordWrap(True)
        self._error_label.hide()
        outer.addWidget(self._error_label)

        # ── Кнопки OK / Отмена ───────────────────────────────────────────────
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._try_accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

    def _add_service_row(self):
        if not self._services:
            return
        row = ServiceRow(self._services, self)
        # Подставляем базовую цену выбранной услуги
        self._set_base_price_for_row(row)
        row.combo.currentIndexChanged.connect(lambda _: self._set_base_price_for_row(row))
        row.price_edit.textChanged.connect(self._update_total)
        row.remove_btn.clicked.connect(lambda: self._remove_service_row(row))

        # Вставляем перед stretch-ом (последний элемент)
        count = self._services_layout.count()
        self._services_layout.insertWidget(count - 1, row)
        self._service_rows.append(row)
        self._update_total()

    def _set_base_price_for_row(self, row: ServiceRow):
        svc_id = row.combo.currentData()
        for svc in self._services:
            if svc["id"] == svc_id:
                row.price_edit.setText(str(svc["base_price"]))
                return

    def _remove_service_row(self, row: ServiceRow):
        self._services_layout.removeWidget(row)
        row.setParent(None)
        self._service_rows.remove(row)
        self._update_total()

    def _update_total(self):
        total = 0.0
        for row in self._service_rows:
            try:
                total += float(row.price_edit.text().replace(",", ".") or "0")
            except ValueError:
                pass
        self._total_label.setText(f"Итого за услуги: {total:.2f} руб.")

    def _try_accept(self):
        self._error_label.hide()
        if self._on_accept is not None:
            try:
                data, entries = self.values()
                self._on_accept(data, entries)
                self.accept()
            except Exception as exc:
                self._error_label.setText(str(exc))
                self._error_label.show()
        else:
            self.accept()

    def values(self) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        data = {
            "car_id":      self.car_combo.currentData(),
            "worker_id":   self.worker_combo.currentData(),
            "start_date":  self.start_date.text().strip(),
            "parts_price": self.parts_price.text().strip(),
        }
        service_entries = [row.get_entry() for row in self._service_rows]
        return data, service_entries


# ─── Главное окно ─────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.repository      = Repository()
        self.catalog_service = CatalogService(self.repository)
        self.repair_service  = RepairService(self.repository)

        self._current_section: str = "clients"
        self._nav_buttons: dict[str, QPushButton] = {}

        # Таблицы
        self.clients_table  = QTableWidget()
        self.cars_table     = QTableWidget()
        self.workers_table  = QTableWidget()
        self.services_table = QTableWidget()
        self.repairs_table  = QTableWidget()
        self.archive_table  = QTableWidget()

        self._build_ui()
        self._apply_style()
        self.refresh_all()
        self._switch_section("clients")

    # ─── Построение UI ────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        # Загружаем каркас из .ui файла (редактируется в Qt Designer)
        uic.loadUi(_FORMS_DIR / "main_window.ui", self)

        # Подключаем навигационные кнопки из .ui к логике
        for key, _ in NAV_ITEMS:
            btn: QPushButton = getattr(self, f"NavBtn_{key}")
            btn.setObjectName("NavBtn")
            btn.setProperty("section", key)
            btn.clicked.connect(lambda checked, k=key: self._switch_section(k))
            self._nav_buttons[key] = btn

        # section_title_label уже есть в .ui как SectionTitle
        self.section_title_label = self.SectionTitle  # type: ignore[attr-defined]

        # Заполняем stack страницами
        self._card_labels: dict[str, dict[str, QLabel]] = {}
        self._pages: dict[str, QWidget] = {}
        for key, _ in NAV_ITEMS:
            page = self._build_page(key)
            self._pages[key] = page
            self.stack.addWidget(page)  # type: ignore[attr-defined]

        # Подключаем карточки к таблицам
        self.clients_table.currentItemChanged.connect(
            lambda: self._on_table_select("clients"))
        self.cars_table.currentItemChanged.connect(
            lambda: self._on_table_select("cars"))
        self.workers_table.currentItemChanged.connect(
            lambda: self._on_table_select("workers"))
        self.services_table.currentItemChanged.connect(
            lambda: self._on_table_select("services"))
        self.repairs_table.currentItemChanged.connect(
            lambda: self._on_table_select("repairs"))
        self.archive_table.currentItemChanged.connect(
            lambda: self._on_table_select("archive"))

    # Конфигурация полей поиска: key -> [(placeholder, col_indices), ...]
    _SEARCH_FIELDS: dict[str, list[tuple[str, list[int]]]] = {
        "clients":  [("ФИО", [1]), ("№ паспорта", [2])],
        "cars":     [("Владелец", [1]), ("Гос. номер", [5])],
        "workers":  [("ФИО", [1]), ("Специальность", [2])],
        "services": [("Название", [1])],
        "repairs":  [("Владелец", [1]), ("Гос. номер", [3]), ("Работник", [4])],
        "archive":  [("Владелец", [2]), ("Гос. номер", [4]), ("Марка", [3]), ("Работник", [5])],
    }

    def _build_page(self, key: str) -> QWidget:
        page = QWidget()
        page.setObjectName("Page")
        outer = QHBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        left = QWidget()
        left.setObjectName("PageLeft")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(24, 16, 16, 16)
        left_layout.setSpacing(10)

        toolbar = self._build_toolbar(key)
        if toolbar:
            left_layout.addWidget(toolbar)

        if key in self._SEARCH_FIELDS:
            left_layout.addWidget(self._build_search_bar(key))
        table = getattr(self, f"{key}_table")
        left_layout.addWidget(table, stretch=1)

        outer.addWidget(left, stretch=1)

        if key in ("clients", "cars", "workers", "services", "repairs", "archive"):
            card = self._build_info_card(key)
            outer.addWidget(card)

        return page

    def _build_search_bar(self, key: str) -> QWidget:
        bar = QWidget()
        bar.setObjectName("SearchBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        lbl = QLabel("Поиск:")
        lbl.setObjectName("SearchLabel")
        layout.addWidget(lbl)

        if not hasattr(self, "_search_edits"):
            self._search_edits: dict[str, list[QLineEdit]] = {}
        self._search_edits[key] = []

        for placeholder, cols in self._SEARCH_FIELDS[key]:
            edit = QLineEdit()
            edit.setPlaceholderText(placeholder)
            edit.setObjectName("SearchEdit")
            edit.setClearButtonEnabled(True)
            table = getattr(self, f"{key}_table")
            edit.textChanged.connect(
                lambda text, t=table, c=cols: self._filter_table(t, text, c)
            )
            self._search_edits[key].append(edit)
            layout.addWidget(edit)

        return bar

    def _build_toolbar(self, key: str) -> QWidget | None:
        toolbar = QWidget()
        toolbar.setObjectName("Toolbar")
        layout = QHBoxLayout(toolbar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        buttons: list[tuple[str, str, Any]] = []

        if key == "clients":
            buttons = [
                ("Добавить клиента",   "primary", self.add_client),
                ("Редактировать",      "neutral", self.edit_client),
                ("Добавить автомобиль","primary", self.add_car_for_selected_client),
                ("Удалить клиента",    "danger",  self.delete_client),
                ("Обновить",           "neutral", self.load_clients),
            ]
        elif key == "cars":
            buttons = [
                ("Добавить автомобиль", "primary", self.add_car),
                ("Редактировать",       "neutral", self.edit_car),
                ("Удалить автомобиль",  "danger",  self.delete_car),
                ("Обновить",            "neutral", self.load_cars),
            ]
        elif key == "workers":
            buttons = [
                ("Добавить работника", "primary", self.add_worker),
                ("Редактировать",      "neutral", self.edit_worker),
                ("Удалить работника",  "danger",  self.delete_worker),
                ("Обновить",           "neutral", self.load_workers),
            ]
        elif key == "services":
            buttons = [
                ("Добавить услугу", "primary", self.add_service),
                ("Редактировать",   "neutral", self.edit_service),
                ("Удалить услугу",  "danger",  self.delete_service),
                ("Обновить",        "neutral", self.load_services),
            ]
        elif key == "repairs":
            buttons = [
                ("Оформить ремонт",  "primary", self.add_repair),
                ("Редактировать",    "neutral", self.edit_repair),
                ("Завершить ремонт", "success", self.finish_repair),
                ("Обновить",         "neutral", self.load_repairs),
            ]
        elif key == "archive":
            buttons = [
                ("Обновить", "neutral", self.load_archive),
            ]
        else:
            return None

        for text, style, handler in buttons:
            btn = QPushButton(text)
            btn.setObjectName(f"Btn_{style}")
            btn.clicked.connect(handler)
            layout.addWidget(btn)

        layout.addStretch()
        return toolbar

    def _filter_table(self, table: QTableWidget, text: str, cols: list[int]) -> None:
        text = text.strip().lower()
        for row in range(table.rowCount()):
            match = not text or any(
                text in (table.item(row, col).text().lower() if table.item(row, col) else "")
                for col in cols
            )
            table.setRowHidden(row, not match)

    def _build_info_card(self, key: str) -> QWidget:
        card = QFrame()
        card.setObjectName("InfoCard")
        card.setFixedWidth(230)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        schema: dict[str, tuple[str, list[tuple[str, str]]]] = {
            "clients": ("Карточка клиента", [
                ("name",     "ФИО"),
                ("passport", "№ паспорта"),
                ("address",  "Адрес"),
                ("age",      "Возраст"),
                ("date",     "Дата обращения"),
                ("cars",     "Автомобилей"),
                ("repairs",  "Ремонтов"),
            ]),
            "cars": ("Карточка автомобиля", [
                ("owner",     "Владелец"),
                ("brand",     "Марка"),
                ("color",     "Цвет"),
                ("year",      "Год выпуска"),
                ("number",    "Гос. номер"),
                ("repairs",   "Всего ремонтов"),
                ("completed", "Завершено"),
            ]),
            "workers": ("Карточка работника", [
                ("name",      "ФИО"),
                ("specialty", "Специальность"),
                ("rank",      "Разряд"),
                ("repairs",   "Завершено ремонтов"),
                ("output",    "Выработка, руб."),
            ]),
            "services": ("Карточка услуги", [
                ("name",   "Название"),
                ("price",  "Базовая цена"),
                ("uses",   "Применений"),
                ("avg",    "Средняя цена"),
            ]),
            "repairs": ("Карточка ремонта", [
                ("owner",    "Клиент"),
                ("car",      "Автомобиль"),
                ("worker",   "Работник"),
                ("date",     "Дата начала"),
                ("parts",    "Запчасти, руб."),
                ("services", "Услуги, руб."),
                ("svc_list", "Состав услуг"),
                ("status",   "Статус"),
            ]),
            "archive": ("Архивная запись", [
                ("owner",    "Клиент"),
                ("car",      "Автомобиль"),
                ("worker",   "Работник"),
                ("date",     "Дата выдачи"),
                ("services", "Услуги, руб."),
                ("parts",    "Запчасти, руб."),
                ("total",    "Итого, руб."),
            ]),
        }

        title_text, fields = schema[key]

        lbl_title = QLabel(title_text)
        lbl_title.setObjectName("CardTitle")
        layout.addWidget(lbl_title)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setObjectName("CardSep")
        layout.addWidget(sep)

        value_labels: dict[str, QLabel] = {}
        for field_key, field_label in fields:
            row_w = QWidget()
            row_layout = QVBoxLayout(row_w)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(1)
            lbl = QLabel(field_label)
            lbl.setObjectName("CardLabel")
            val = QLabel("—")
            val.setObjectName("CardValue")
            val.setWordWrap(True)
            row_layout.addWidget(lbl)
            row_layout.addWidget(val)
            layout.addWidget(row_w)
            value_labels[field_key] = val

        layout.addStretch()

        # Сохраняем виджеты значений для последующего обновления
        if not hasattr(self, "_card_labels"):
            self._card_labels: dict[str, dict[str, QLabel]] = {}
        self._card_labels[key] = value_labels

        return card

    # ─── Карточки ─────────────────────────────────────────────────────────────

    def _set_card(self, key: str, values: dict[str, str]) -> None:
        labels = self._card_labels.get(key, {})
        for field_key, lbl in labels.items():
            lbl.setText(str(values.get(field_key, "—")))

    def _clear_card(self, key: str) -> None:
        for lbl in self._card_labels.get(key, {}).values():
            lbl.setText("—")

    def _on_table_select(self, key: str) -> None:
        table_map = {
            "clients":  self.clients_table,
            "cars":     self.cars_table,
            "workers":  self.workers_table,
            "services": self.services_table,
            "repairs":  self.repairs_table,
            "archive":  self.archive_table,
        }
        table = table_map[key]
        row = table.currentRow()
        if row < 0:
            self._clear_card(key)
            return
        item = table.item(row, 0)
        if not item:
            self._clear_card(key)
            return
        try:
            record_id = int(item.text())
        except ValueError:
            self._clear_card(key)
            return

        try:
            if key == "clients":
                d = self.repository.get_client_stats(record_id)
                self._set_card(key, {
                    "name":     d.get("full_name", "—"),
                    "passport": d.get("passport_no", "—"),
                    "address":  d.get("address", "—"),
                    "age":      str(d.get("age", "—")),
                    "date":     str(d.get("appeal_date", "—")),
                    "cars":     str(d.get("cars_count", "—")),
                    "repairs":  str(d.get("repairs_count", "—")),
                })
            elif key == "cars":
                d = self.repository.get_car_stats(record_id)
                self._set_card(key, {
                    "owner":     d.get("owner_name", "—"),
                    "brand":     d.get("brand", "—"),
                    "color":     d.get("color", "—"),
                    "year":      str(d.get("year", "—")),
                    "number":    d.get("state_number", "—"),
                    "repairs":   str(d.get("repairs_count", "—")),
                    "completed": str(d.get("completed_count", "—")),
                })
            elif key == "workers":
                d = self.repository.get_worker_stats(record_id)
                self._set_card(key, {
                    "name":      d.get("full_name", "—"),
                    "specialty": d.get("specialty", "—"),
                    "rank":      str(d.get("rank", "—")),
                    "repairs":   str(d.get("completed_repairs", "—")),
                    "output":    str(d.get("total_output", "—")),
                })
            elif key == "services":
                d = self.repository.get_service_stats(record_id)
                avg = d.get("avg_price", 0)
                self._set_card(key, {
                    "name":  d.get("name", "—"),
                    "price": str(d.get("base_price", "—")),
                    "uses":  str(d.get("usage_count", "—")),
                    "avg":   f"{float(avg):.2f}" if avg else "—",
                })
            elif key == "repairs":
                d = self.repository.get_repair_card(record_id)
                status_map = {"in_progress": "В процессе", "completed": "Завершён"}
                self._set_card(key, {
                    "owner":    d.get("owner_name", "—"),
                    "car":      f"{d.get('brand', '')} {d.get('state_number', '')}".strip(),
                    "worker":   d.get("worker_name", "—"),
                    "date":     str(d.get("start_date", "—")),
                    "parts":    str(d.get("parts_price", "—")),
                    "services": str(d.get("total_services", "—")),
                    "svc_list": d.get("services_list", "—"),
                    "status":   status_map.get(d.get("status", ""), d.get("status", "—")),
                })
            elif key == "archive":
                d = self.repository.get_archive_card(record_id)
                self._set_card(key, {
                    "owner":    d.get("owner_name", "—"),
                    "car":      f"{d.get('brand', '')} {d.get('state_number', '')}".strip(),
                    "worker":   d.get("worker_name", "—"),
                    "date":     str(d.get("completed_at", "—")),
                    "services": str(d.get("total_services", "—")),
                    "parts":    str(d.get("total_parts", "—")),
                    "total":    str(d.get("total_amount", "—")),
                })
        except Exception:
            self._clear_card(key)

    # ─── Навигация ────────────────────────────────────────────────────────────

    def _switch_section(self, key: str) -> None:
        self._current_section = key
        for k, btn in self._nav_buttons.items():
            btn.setChecked(k == key)
            btn.setProperty("active", k == key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.section_title_label.setText(SECTION_TITLES.get(key, ""))
        self.stack.setCurrentWidget(self._pages[key])

    # ─── Загрузка данных ──────────────────────────────────────────────────────

    def _reset_search(self, key: str) -> None:
        for edit in getattr(self, "_search_edits", {}).get(key, []):
            edit.blockSignals(True)
            edit.clear()
            edit.blockSignals(False)

    def refresh_all(self) -> None:
        self.load_clients()
        self.load_cars()
        self.load_workers()
        self.load_services()
        self.load_repairs()
        self.load_archive()

    def load_clients(self) -> None:
        self._reset_search("clients")
        self._fill_table(
            self.clients_table,
            self.repository.list_clients(),
            ["id", "full_name", "passport_no", "address", "age", "appeal_date"],
            ["ИД", "ФИО", "№ паспорта", "Адрес", "Возраст", "Дата обращения"],
        )

    def load_cars(self) -> None:
        self._reset_search("cars")
        self._fill_table(
            self.cars_table,
            self.repository.list_cars(),
            ["id", "owner_name", "brand", "color", "year", "state_number"],
            ["ИД", "Владелец", "Марка", "Цвет", "Год", "Гос. номер"],
        )

    def load_workers(self) -> None:
        self._reset_search("workers")
        self._fill_table(
            self.workers_table,
            self.repository.list_workers(),
            ["id", "full_name", "specialty", "rank"],
            ["ИД", "ФИО", "Специальность", "Разряд"],
        )

    def load_services(self) -> None:
        self._reset_search("services")
        self._fill_table(
            self.services_table,
            self.repository.list_services(),
            ["id", "name", "base_price"],
            ["ИД", "Услуга", "Базовая стоимость"],
        )

    def load_repairs(self) -> None:
        self._reset_search("repairs")
        _status_ru = {"in_progress": "В процессе", "completed": "Завершён"}
        rows = self.repository.list_repairs()
        for r in rows:
            r["status"] = _status_ru.get(r.get("status", ""), r.get("status", ""))
        self._fill_table(
            self.repairs_table,
            rows,
            [
                "id", "owner_name", "brand", "state_number",
                "worker_name", "services_summary",
                "start_date", "parts_price", "total_services", "status",
            ],
            [
                "ИД", "Владелец", "Марка", "Гос. номер",
                "Работник", "Услуги",
                "Дата", "Запчасти", "Услуги, руб.", "Статус",
            ],
        )

    def load_archive(self) -> None:
        self._reset_search("archive")
        self._fill_table(
            self.archive_table,
            self.repository.list_archive(),
            [
                "id", "repair_id", "owner_name", "brand", "state_number",
                "worker_name", "completed_at", "summary",
                "total_services", "total_parts", "total_amount",
            ],
            [
                "ИД", "Ремонт", "Владелец", "Марка", "Гос. номер",
                "Работник", "Дата выдачи", "Услуги",
                "Услуги, руб.", "Запчасти", "Итого",
            ],
        )

    def _fill_table(
        self,
        table: QTableWidget,
        rows: list[dict[str, Any]],
        keys: list[str],
        headers: list[str],
    ) -> None:
        table.clear()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setRowCount(len(rows))
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        for row_index, row in enumerate(rows):
            for col_index, key in enumerate(keys):
                value = row.get(key, "")
                item = QTableWidgetItem("" if value is None else str(value))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if col_index == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row.get("id"))
                table.setItem(row_index, col_index, item)
        table.resizeColumnsToContents()
        hh = table.horizontalHeader()
        hh.setStretchLastSection(False)
        for col in range(table.columnCount() - 1):
            hh.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(table.columnCount() - 1, QHeaderView.ResizeMode.Stretch)

    # ─── Действия пользователя ────────────────────────────────────────────────

    def _client_fields(self, row: dict | None = None) -> list[dict]:
        return [
            {"name": "full_name",   "label": "ФИО",
             "value": row["full_name"]   if row else ""},
            {"name": "passport_no", "label": "№ паспорта",
             "value": row["passport_no"] if row else ""},
            {"name": "address",     "label": "Адрес",
             "value": row["address"]     if row else ""},
            {"name": "age",         "label": "Возраст",
             "value": row["age"]         if row else ""},
            {"name": "appeal_date", "label": "Дата обращения",
             "value": row["appeal_date"] if row else date.today().isoformat()},
        ]

    def add_client(self) -> None:
        def do_add(vals):
            self.catalog_service.create_client(vals)
            self.refresh_all()
        SimpleFormDialog("Добавление клиента", self._client_fields(),
                         self, on_accept=do_add).exec()

    def edit_client(self) -> None:
        client_id = self._selected_id(self.clients_table)
        if client_id is None:
            self._info("Выберите клиента в таблице")
            return
        row = next((r for r in self.repository.list_clients() if r["id"] == client_id), None)
        def do_edit(vals):
            self.catalog_service.update_client(client_id, vals)
            self.refresh_all()
        SimpleFormDialog("Редактирование клиента", self._client_fields(row),
                         self, on_accept=do_edit).exec()

    def add_car_for_selected_client(self) -> None:
        client_id = self._selected_id(self.clients_table)
        if client_id is None:
            self._info("Выберите клиента в таблице")
            return
        self.add_car(preselected_client_id=client_id)

    def _car_fields(self, clients: list, row: dict | None = None) -> list[dict]:
        choices = [(c["id"], c["full_name"]) for c in clients]
        return [
            {"name": "client_id",    "label": "Владелец",   "choices": choices,
             "_preselect": row["client_id"] if row else None},
            {"name": "brand",        "label": "Марка",
             "value": row["brand"]        if row else ""},
            {"name": "color",        "label": "Цвет",
             "value": row["color"]        if row else ""},
            {"name": "year",         "label": "Год выпуска",
             "value": row["year"]         if row else ""},
            {"name": "state_number", "label": "Гос. номер",
             "value": row["state_number"] if row else ""},
        ]

    def add_car(self, preselected_client_id: int | None = None) -> None:
        clients = self.repository.list_clients()
        if not clients:
            self._info("Сначала добавьте клиента")
            return
        fields = self._car_fields(clients)
        def do_add(vals):
            self.catalog_service.add_car(vals)
            self.refresh_all()
        dialog = SimpleFormDialog("Добавление автомобиля", fields, self, on_accept=do_add)
        if preselected_client_id is not None:
            combo = dialog.widgets["client_id"]
            idx = combo.findData(preselected_client_id)
            if idx >= 0:
                combo.setCurrentIndex(idx)
        dialog.exec()

    def edit_car(self) -> None:
        car_id = self._selected_id(self.cars_table)
        if car_id is None:
            self._info("Выберите автомобиль в таблице")
            return
        clients = self.repository.list_clients()
        row = next((r for r in self.repository.list_cars() if r["id"] == car_id), None)
        fields = self._car_fields(clients, row)
        def do_edit(vals):
            self.catalog_service.update_car(car_id, vals)
            self.refresh_all()
        dialog = SimpleFormDialog("Редактирование автомобиля", fields, self, on_accept=do_edit)
        if row:
            combo = dialog.widgets["client_id"]
            idx = combo.findData(row["client_id"])
            if idx >= 0:
                combo.setCurrentIndex(idx)
        dialog.exec()

    def delete_car(self) -> None:
        car_id = self._selected_id(self.cars_table)
        if car_id is None:
            self._info("Выберите автомобиль в таблице")
            return
        if (QMessageBox.question(self, "Подтверждение",
                                 "Удалить автомобиль вместе с его ремонтами?")
                != QMessageBox.StandardButton.Yes):
            return
        self._safe_action(lambda: self.repository.delete_car(car_id), "Автомобиль удалён")
        self.refresh_all()

    def _worker_fields(self, row: dict | None = None) -> list[dict]:
        return [
            {"name": "full_name", "label": "ФИО",
             "value": row["full_name"] if row else ""},
            {"name": "specialty", "label": "Специальность",
             "value": row["specialty"] if row else ""},
            {"name": "rank",      "label": "Разряд (1–8)",
             "value": row["rank"]      if row else ""},
        ]

    def add_worker(self) -> None:
        def do_add(vals):
            self.catalog_service.create_worker(vals)
            self.refresh_all()
        SimpleFormDialog("Добавление работника", self._worker_fields(),
                         self, on_accept=do_add).exec()

    def edit_worker(self) -> None:
        worker_id = self._selected_id(self.workers_table)
        if worker_id is None:
            self._info("Выберите работника в таблице")
            return
        row = next((r for r in self.repository.list_workers() if r["id"] == worker_id), None)
        def do_edit(vals):
            self.catalog_service.update_worker(worker_id, vals)
            self.refresh_all()
        SimpleFormDialog("Редактирование работника", self._worker_fields(row),
                         self, on_accept=do_edit).exec()

    def delete_worker(self) -> None:
        worker_id = self._selected_id(self.workers_table)
        if worker_id is None:
            self._info("Выберите работника в таблице")
            return
        if (QMessageBox.question(self, "Подтверждение", "Удалить работника?")
                != QMessageBox.StandardButton.Yes):
            return
        self._safe_action(lambda: self.repository.delete_worker(worker_id), "Работник удалён")
        self.refresh_all()

    def _service_fields(self, row: dict | None = None) -> list[dict]:
        return [
            {"name": "name",       "label": "Название услуги",
             "value": row["name"]       if row else ""},
            {"name": "base_price", "label": "Базовая стоимость",
             "value": row["base_price"] if row else ""},
        ]

    def add_service(self) -> None:
        def do_add(vals):
            self.catalog_service.create_service(vals)
            self.refresh_all()
        SimpleFormDialog("Добавление услуги", self._service_fields(),
                         self, on_accept=do_add).exec()

    def edit_service(self) -> None:
        service_id = self._selected_id(self.services_table)
        if service_id is None:
            self._info("Выберите услугу в таблице")
            return
        row = next((r for r in self.repository.list_services() if r["id"] == service_id), None)
        def do_edit(vals):
            self.catalog_service.update_service(service_id, vals)
            self.refresh_all()
        SimpleFormDialog("Редактирование услуги", self._service_fields(row),
                         self, on_accept=do_edit).exec()

    def delete_service(self) -> None:
        service_id = self._selected_id(self.services_table)
        if service_id is None:
            self._info("Выберите услугу в таблице")
            return
        if (QMessageBox.question(self, "Подтверждение", "Удалить услугу?")
                != QMessageBox.StandardButton.Yes):
            return
        self._safe_action(lambda: self.repository.delete_service(service_id), "Услуга удалена")
        self.refresh_all()

    def add_repair(self) -> None:
        cars     = self.repository.list_cars()
        workers  = self.repository.list_workers()
        services = self.repository.list_services()
        if not cars or not workers:
            self._info("Для оформления ремонта нужны автомобили и работники")
            return
        if not services:
            self._info("Сначала добавьте хотя бы одну услугу в справочник")
            return
        def do_add(data, entries):
            self.repair_service.create_repair(data, entries)
            self.refresh_all()
        RepairFormDialog(cars, workers, services, self, on_accept=do_add).exec()

    def edit_repair(self) -> None:
        repair_id = self._selected_id(self.repairs_table)
        if repair_id is None:
            self._info("Выберите ремонт в таблице")
            return
        cars     = self.repository.list_cars()
        workers  = self.repository.list_workers()
        services = self.repository.list_services()
        current  = self.repository.get_repair(repair_id)
        if not current:
            self._info("Ремонт не найден")
            return
        def do_edit(data, entries):
            from app.services import to_int, to_money, validate_date, ValidationError as VE
            if not entries:
                raise VE("Нужно выбрать хотя бы одну услугу")
            prepared = {
                "car_id":      to_int(data.get("car_id"),    "Автомобиль", 1),
                "worker_id":   to_int(data.get("worker_id"), "Работник",   1),
                "start_date":  validate_date(data.get("start_date"), "Дата начала"),
                "parts_price": to_money(data.get("parts_price"), "Стоимость запчастей"),
            }
            seen_ids: set[int] = set()
            prep_svc = []
            for i, e in enumerate(entries, start=1):
                svc_id = to_int(e["service_id"], "Услуга", 1)
                if svc_id in seen_ids:
                    raise VE(
                        "Одна и та же услуга выбрана несколько раз. "
                        "Каждую услугу можно добавить только один раз."
                    )
                seen_ids.add(svc_id)
                prep_svc.append({"service_id": svc_id, "price": to_money(e["price"], "Цена услуги")})
            self.repository.update_repair(repair_id, prepared, prep_svc)
            self.refresh_all()
        dialog = RepairFormDialog(cars, workers, services, self, on_accept=do_edit)
        # Предзаполняем поля текущими значениями
        idx = dialog.car_combo.findData(current["car_id"])
        if idx >= 0: dialog.car_combo.setCurrentIndex(idx)
        idx = dialog.worker_combo.findData(current["worker_id"])
        if idx >= 0: dialog.worker_combo.setCurrentIndex(idx)
        dialog.start_date.setText(current["start_date"] or "")
        dialog.parts_price.setText(str(current["parts_price"]))
        # Убираем дефолтную строку и заполняем из текущего ремонта
        for row in list(dialog._service_rows):
            dialog._services_layout.removeWidget(row)
            row.setParent(None)
        dialog._service_rows.clear()
        dialog._update_total()
        import json
        existing_services = current["services"]
        if isinstance(existing_services, str):
            existing_services = json.loads(existing_services)
        for entry in existing_services:
            dialog._add_service_row()
            last = dialog._service_rows[-1]
            idx = last.combo.findData(entry["service_id"])
            if idx >= 0: last.combo.setCurrentIndex(idx)
            last.price_edit.setText(str(entry["price"]))
        dialog.exec()

    def finish_repair(self) -> None:
        repair_id = self._selected_id(self.repairs_table)
        if repair_id is None:
            self._info("Выберите ремонт в таблице")
            return
        if (
            QMessageBox.question(
                self,
                "Подтверждение",
                "Завершить выбранный ремонт и сформировать счёт?",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        try:
            result = self.repair_service.finish_repair(repair_id)
            self._info(
                f"Ремонт завершён.\n"
                f"Счёт № {result['invoice_id']}.\n"
                f"Итого: {result['total']} руб."
            )
            self.refresh_all()
        except Exception as exc:
            self._error(str(exc))

    def delete_client(self) -> None:
        client_id = self._selected_id(self.clients_table)
        if client_id is None:
            self._info("Выберите клиента в таблице")
            return
        if (
            QMessageBox.question(
                self,
                "Подтверждение",
                "Удалить клиента вместе с его автомобилями и ремонтами?",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self._safe_action(
            lambda: self.repository.delete_client(client_id),
            "Клиент удалён",
        )
        self.refresh_all()

    # ─── Вспомогательные методы ───────────────────────────────────────────────

    def _selected_id(self, table: QTableWidget) -> int | None:
        row = table.currentRow()
        if row < 0:
            return None
        item = table.item(row, 0)
        if item is None:
            return None
        try:
            return int(item.text())
        except ValueError:
            return None

    def _safe_action(self, action, success_message: str) -> None:
        try:
            action()
            self._info(success_message)
        except ValidationError as exc:
            self._error(str(exc))
        except Exception as exc:
            self._error(f"Операция не выполнена: {exc}")

    def _info(self, message: str) -> None:
        QMessageBox.information(self, "Информация", message)

    def _error(self, message: str) -> None:
        QMessageBox.warning(self, "Ошибка", message)

    # ─── Стили ────────────────────────────────────────────────────────────────

    def _apply_style(self) -> None:
        self.setStyleSheet(f"""
/* ── Общий фон ─────────────────────────────────────────── */
QMainWindow, QWidget#Page, QWidget#PageLeft {{
    background: {CONTENT_BG};
}}

/* ── Шапка ──────────────────────────────────────────────── */
QWidget#AppHeader {{
    background: {HEADER_BG};
    border-bottom: 1px solid #0f1825;
}}
QLabel#HeaderTitle {{
    color: {HEADER_FG};
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.3px;
}}
QLabel#HeaderSubtitle {{
    color: #8fa3bc;
    font-size: 12px;
}}

/* ── Боковое меню ───────────────────────────────────────── */
QWidget#Sidebar {{
    background: {SIDEBAR_BG};
    border-right: 1px solid {CARD_BORDER};
}}
QLabel#SidebarSectionLabel {{
    color: {TEXT_SUB};
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.2px;
    padding: 10px 14px 4px 14px;
}}
QLabel#SidebarFooter {{
    color: #aab4c0;
    font-size: 10px;
    padding: 0 14px 4px 14px;
}}
QPushButton#NavBtn {{
    background: transparent;
    color: {TEXT_MAIN};
    font-size: 13px;
    font-weight: 500;
    text-align: left;
    padding: 9px 14px;
    border: none;
    border-radius: 6px;
    margin: 1px 8px;
}}
QPushButton#NavBtn:hover {{
    background: {SIDEBAR_HOV};
}}
QPushButton#NavBtn:checked {{
    background: {SIDEBAR_ACT};
    color: white;
    font-weight: 600;
}}

/* ── Заголовок раздела ──────────────────────────────────── */
QWidget#SectionHeader {{
    background: {CONTENT_BG};
    border-bottom: 1px solid {CARD_BORDER};
}}
QLabel#SectionTitle {{
    color: {TEXT_MAIN};
    font-size: 15px;
    font-weight: 700;
}}

/* ── Кнопки действий ────────────────────────────────────── */
QWidget#Toolbar {{ background: transparent; }}

QPushButton#Btn_primary {{
    background: {BTN_PRIMARY}; color: white;
    font-size: 12px; font-weight: 600;
    padding: 6px 14px; border: none; border-radius: 5px;
}}
QPushButton#Btn_primary:hover {{ background: #1d4ed8; }}

QPushButton#Btn_danger {{
    background: {BTN_DANGER}; color: white;
    font-size: 12px; font-weight: 600;
    padding: 6px 14px; border: none; border-radius: 5px;
}}
QPushButton#Btn_danger:hover {{ background: #b91c1c; }}

QPushButton#Btn_neutral {{
    background: white; color: {TEXT_MAIN};
    font-size: 12px; font-weight: 500;
    padding: 6px 14px; border: 1px solid {CARD_BORDER}; border-radius: 5px;
}}
QPushButton#Btn_neutral:hover {{ background: {SIDEBAR_HOV}; }}

QPushButton#Btn_success {{
    background: {BTN_SUCCESS}; color: white;
    font-size: 12px; font-weight: 600;
    padding: 6px 14px; border: none; border-radius: 5px;
}}
QPushButton#Btn_success:hover {{ background: #15803d; }}

/* ── Таблицы ────────────────────────────────────────────── */
QTableWidget {{
    background: {CONTENT_BG};
    alternate-background-color: {TABLE_ALT};
    gridline-color: {TABLE_GRID};
    border: 1px solid {CARD_BORDER};
    border-radius: 6px;
    font-size: 12px;
    color: {TEXT_MAIN};
    selection-background-color: #dbeafe;
    selection-color: {TEXT_MAIN};
}}
QHeaderView::section {{
    background: #f1f5f9;
    color: {TEXT_SUB};
    font-size: 11px; font-weight: 700;
    letter-spacing: 0.5px;
    padding: 7px 10px;
    border: none;
    border-bottom: 1px solid {CARD_BORDER};
    border-right: 1px solid {CARD_BORDER};
}}
QTableWidget::item {{ padding: 6px 10px; }}
QTableWidget::item:selected {{
    background: #dbeafe; color: {TEXT_MAIN};
}}

/* ── Карточка ───────────────────────────────────────────── */
QFrame#InfoCard {{
    background: {CARD_BG};
    border-left: 1px solid {CARD_BORDER};
}}
QLabel#CardTitle {{
    color: {TEXT_MAIN}; font-size: 13px; font-weight: 700;
}}
QLabel#CardLabel {{
    color: {TEXT_SUB}; font-size: 10px; font-weight: 600;
    letter-spacing: 0.5px;
}}
QLabel#CardValue {{
    color: {TEXT_MAIN}; font-size: 12px; font-weight: 500;
}}
QLabel#CardHint {{ color: #94a3b8; font-size: 10px; }}

/* ── Поля ввода ─────────────────────────────────────────── */
QLineEdit, QComboBox, QPlainTextEdit {{
    background: white;
    border: 1px solid {CARD_BORDER};
    border-radius: 5px;
    padding: 5px 8px;
    font-size: 12px;
    color: {TEXT_MAIN};
}}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{
    border-color: {BTN_PRIMARY};
}}
QComboBox::drop-down {{ border: none; padding-right: 6px; }}

/* ── Диалоги ────────────────────────────────────────────── */
QDialog {{
    background: #ffffff;
    color: {TEXT_MAIN};
}}
QDialog QLabel {{
    color: {TEXT_MAIN};
    font-size: 13px;
    background: transparent;
}}
QLabel#RepairServicesLabel {{
    color: {TEXT_MAIN};
    font-size: 13px;
    font-weight: 600;
}}
QLabel#RepairTotalLabel {{
    color: {BTN_PRIMARY};
    font-size: 13px;
    font-weight: 600;
}}
QDialog QLineEdit,
QDialog QComboBox {{
    background: #ffffff;
    color: {TEXT_MAIN};
    border: 1px solid {CARD_BORDER};
    border-radius: 5px;
    padding: 5px 8px;
    font-size: 13px;
}}
QDialog QLineEdit:focus,
QDialog QComboBox:focus {{ border-color: {BTN_PRIMARY}; }}
QDialog QComboBox::drop-down {{ border: none; }}
QDialog QScrollArea {{
    background: white;
    border: 1px solid {CARD_BORDER};
    border-radius: 5px;
}}
/* ── Строка поиска ──────────────────────────────────────── */
QWidget#SearchBar {{ background: transparent; }}
QLabel#SearchLabel {{
    color: {TEXT_SUB}; font-size: 12px; font-weight: 600;
}}
QLineEdit#SearchEdit {{
    background: white;
    border: 1px solid {CARD_BORDER};
    border-radius: 5px;
    padding: 4px 8px;
    font-size: 12px;
    color: {TEXT_MAIN};
    min-width: 140px;
    max-width: 200px;
}}
QLineEdit#SearchEdit:focus {{ border-color: {BTN_PRIMARY}; }}

QLabel#FormErrorLabel {{
    color: #dc2626;
    font-size: 12px;
    font-weight: 600;
    background: #fef2f2;
    border: 1px solid #fca5a5;
    border-radius: 4px;
    padding: 5px 8px;
}}
QLineEdit:disabled {{
    background: #f1f5f9;
    color: #94a3b8;
}}
QDialogButtonBox QPushButton {{
    background: {BTN_PRIMARY}; color: white;
    padding: 6px 18px; border: none; border-radius: 5px; font-size: 12px;
}}
QDialogButtonBox QPushButton:hover {{ background: #1d4ed8; }}

/* ── Скроллбары ─────────────────────────────────────────── */
QScrollBar:vertical {{
    width: 8px; background: transparent;
}}
QScrollBar::handle:vertical {{
    background: #cbd5e1; border-radius: 4px; min-height: 20px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        """)
