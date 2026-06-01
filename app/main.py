from pathlib import Path
import sys

# Позволяет запускать приложение и как `python -m app.main`, и как `python app/main.py`.
if __package__ is None or __package__ == "":
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from PyQt6.QtWidgets import QApplication, QMessageBox

from app.database import Database
from app.logger import get_logger
from app.ui.main_window import MainWindow


def main() -> int:
    logger = get_logger("main")
    app = QApplication(sys.argv)

    try:
        Database().ping()
    except Exception as exc:
        logger.exception("Не удалось подключиться к базе данных")
        QMessageBox.critical(
            None,
            "Ошибка подключения к базе данных",
            "Приложение не смогло подключиться к PostgreSQL.\n\n"
            "Проверьте, что Docker-контейнер запущен командой:\n"
            "docker compose up -d\n\n"
            f"Техническая ошибка: {exc}",
        )
        return 1

    window = MainWindow()
    window.show()
    logger.info("Приложение запущено")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
