-- =============================================================
-- Информационная система диспетчера СТО
-- Структура базы данных, ограничения, триггеры, тестовые данные
-- =============================================================

-- -------------------------------------------------------------
-- 1. Клиенты
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS clients (
    id          SERIAL PRIMARY KEY,
    full_name   VARCHAR(180) NOT NULL,
    passport_no VARCHAR(40)  NOT NULL UNIQUE,
    address     TEXT         NOT NULL,
    age         INTEGER      NOT NULL CHECK (age >= 0 AND age <= 120),
    appeal_date DATE         NOT NULL DEFAULT CURRENT_DATE,
    created_at  TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- -------------------------------------------------------------
-- 2. Автомобили
-- -------------------------------------------------------------
-- Хранит только постоянные характеристики автомобиля.
-- Дата приёма в ремонт хранится в repairs.start_date,
-- потому что один автомобиль может приезжать несколько раз.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cars (
    id           SERIAL PRIMARY KEY,
    client_id    INTEGER      NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    brand        VARCHAR(100) NOT NULL,
    color        VARCHAR(80)  NOT NULL,
    year         INTEGER      NOT NULL CHECK (year BETWEEN 1950 AND EXTRACT(YEAR FROM CURRENT_DATE)::INTEGER + 1),
    state_number VARCHAR(20)  NOT NULL UNIQUE,
    created_at   TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- -------------------------------------------------------------
-- 3. Работники
-- -------------------------------------------------------------
-- Хранит ФИО, специальность и разряд сотрудника.
-- Марка автомобиля не хранится здесь: связь работника
-- с автомобилем определяется через: workers → repairs → cars.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS workers (
    id         SERIAL PRIMARY KEY,
    full_name  VARCHAR(180) NOT NULL,
    specialty  VARCHAR(120) NOT NULL,
    rank       INTEGER      NOT NULL CHECK (rank BETWEEN 1 AND 8),
    created_at TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- -------------------------------------------------------------
-- 4. Услуги
-- -------------------------------------------------------------
-- Справочник услуг станции с базовой ценой.
-- base_price — рекомендованная цена; при оформлении ремонта
-- диспетчер может указать фактическую стоимость в repair_services.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS services (
    id         SERIAL PRIMARY KEY,
    name       VARCHAR(160)   NOT NULL UNIQUE,
    base_price NUMERIC(12, 2) NOT NULL CHECK (base_price >= 0),
    created_at TIMESTAMP      NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- -------------------------------------------------------------
-- 5. Ремонты
-- -------------------------------------------------------------
-- Каждая строка — один конкретный визит автомобиля на СТО.
-- start_date — дата приёма автомобиля в ремонт.
-- end_date   — дата выдачи автомобиля клиенту.
-- work_hours и work_price убраны: стоимость работы определяется
-- суммой выбранных услуг (таблица repair_services).
-- service_id убран: у одного ремонта может быть несколько услуг.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS repairs (
    id          SERIAL PRIMARY KEY,
    car_id      INTEGER        NOT NULL REFERENCES cars(id)    ON DELETE CASCADE,
    worker_id   INTEGER        NOT NULL REFERENCES workers(id) ON DELETE RESTRICT,
    start_date  DATE           NOT NULL DEFAULT CURRENT_DATE,
    end_date    DATE,
    parts_price NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (parts_price >= 0),
    status      VARCHAR(20)    NOT NULL DEFAULT 'in_progress'
                               CHECK (status IN ('in_progress', 'completed')),
    created_at  TIMESTAMP      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMP      NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- -------------------------------------------------------------
-- 6. Услуги конкретного ремонта
-- -------------------------------------------------------------
-- Связывает ремонт с выбранными услугами.
-- price — фактическая стоимость услуги в данном ремонте
-- (может отличаться от base_price в справочнике).
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS repair_services (
    id         SERIAL PRIMARY KEY,
    repair_id  INTEGER        NOT NULL REFERENCES repairs(id)  ON DELETE CASCADE,
    service_id INTEGER        NOT NULL REFERENCES services(id) ON DELETE RESTRICT,
    price      NUMERIC(12, 2) NOT NULL CHECK (price >= 0),
    UNIQUE (repair_id, service_id)
);

-- -------------------------------------------------------------
-- 7. Счета
-- -------------------------------------------------------------
-- Один счёт на каждый завершённый ремонт.
-- total_services = сумма цен всех услуг ремонта.
-- total_parts    = стоимость запчастей.
-- total_amount   = total_services + total_parts.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS invoices (
    id             SERIAL PRIMARY KEY,
    repair_id      INTEGER        NOT NULL UNIQUE REFERENCES repairs(id) ON DELETE CASCADE,
    total_services NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (total_services >= 0),
    total_parts    NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (total_parts    >= 0),
    total_amount   NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (total_amount   >= 0),
    created_at     TIMESTAMP      NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- -------------------------------------------------------------
-- 8. Архив ремонтов
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS archive_repairs (
    id           SERIAL PRIMARY KEY,
    repair_id    INTEGER   NOT NULL UNIQUE REFERENCES repairs(id)  ON DELETE CASCADE,
    client_id    INTEGER   NOT NULL        REFERENCES clients(id)  ON DELETE CASCADE,
    car_id       INTEGER   NOT NULL        REFERENCES cars(id)     ON DELETE CASCADE,
    worker_id    INTEGER   NOT NULL        REFERENCES workers(id)  ON DELETE RESTRICT,
    completed_at DATE      NOT NULL DEFAULT CURRENT_DATE,
    summary      TEXT      NOT NULL
);

-- =============================================================
-- Триггеры
-- =============================================================

-- Автоматически обновляет updated_at при изменении ремонта.
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_repairs_set_updated_at ON repairs;
CREATE TRIGGER trg_repairs_set_updated_at
BEFORE UPDATE ON repairs
FOR EACH ROW
EXECUTE FUNCTION set_updated_at();

-- Автоматически устанавливает end_date при завершении ремонта.
CREATE OR REPLACE FUNCTION set_completed_end_date()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.status = 'completed' AND OLD.status <> 'completed' AND NEW.end_date IS NULL THEN
        NEW.end_date = CURRENT_DATE;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_repairs_completed_end_date ON repairs;
CREATE TRIGGER trg_repairs_completed_end_date
BEFORE UPDATE ON repairs
FOR EACH ROW
EXECUTE FUNCTION set_completed_end_date();

-- =============================================================
-- Тестовые данные
-- =============================================================

INSERT INTO clients (id, full_name, passport_no, address, age, appeal_date) VALUES
(1, 'Иванов Сергей Петрович',   '4510 123456', 'г. Москва, ул. Ленина, д. 10',  35, '2026-05-10'),
(2, 'Петров Алексей Игоревич',  '4511 654321', 'г. Москва, ул. Мира, д. 8',     42, '2026-05-11'),
(3, 'Смирнова Анна Викторовна', '4512 111222', 'г. Москва, ул. Садовая, д. 15', 29, '2026-05-12')
ON CONFLICT (id) DO NOTHING;

INSERT INTO cars (id, client_id, brand, color, year, state_number) VALUES
(1, 1, 'Toyota', 'Белый',  2018, 'А111АА77'),
(2, 2, 'Lada',   'Серый',  2020, 'В222ВВ77'),
(3, 3, 'Kia',    'Чёрный', 2019, 'С333СС77')
ON CONFLICT (id) DO NOTHING;

INSERT INTO workers (id, full_name, specialty, rank) VALUES
(1, 'Кузнецов Павел Андреевич',  'Автомеханик', 5),
(2, 'Орлов Дмитрий Сергеевич',   'Диагност',    4),
(3, 'Михайлов Роман Олегович',   'Слесарь',     3),
(4, 'Фёдоров Максим Ильич',      'Электрик',    5)
ON CONFLICT (id) DO NOTHING;

INSERT INTO services (id, name, base_price) VALUES
(1, 'Компьютерная диагностика',  2500.00),
(2, 'Замена тормозных колодок',  4500.00),
(3, 'Ремонт подвески',           7000.00),
(4, 'Замена масла',              1800.00)
ON CONFLICT (id) DO NOTHING;

-- Ремонт 1: в работе (Toyota, Иванов, работник Кузнецов)
INSERT INTO repairs (id, car_id, worker_id, start_date, end_date, parts_price, status) VALUES
(1, 1, 1, '2026-05-10', NULL,         1500.00, 'in_progress'),
(2, 2, 2, '2026-05-11', '2026-05-12', 3200.00, 'completed')
ON CONFLICT (id) DO NOTHING;

-- Услуги ремонта 1: диагностика
INSERT INTO repair_services (id, repair_id, service_id, price) VALUES
(1, 1, 1, 2500.00),
(2, 2, 2, 4500.00),
(3, 2, 4, 1800.00)
ON CONFLICT (repair_id, service_id) DO NOTHING;

-- Счёт для завершённого ремонта 2:
-- услуги: 4500 + 1800 = 6300, запчасти: 3200, итого: 9500
INSERT INTO invoices (id, repair_id, total_services, total_parts, total_amount) VALUES
(1, 2, 6300.00, 3200.00, 9500.00)
ON CONFLICT (id) DO NOTHING;

INSERT INTO archive_repairs (id, repair_id, client_id, car_id, worker_id, completed_at, summary) VALUES
(1, 2, 2, 2, 2, '2026-05-12', 'Замена тормозных колодок — 4500.00 руб.; Замена масла — 1800.00 руб.')
ON CONFLICT (id) DO NOTHING;

-- Сбрасываем счётчики SERIAL
SELECT setval('clients_id_seq',        COALESCE((SELECT MAX(id) FROM clients),        1), true);
SELECT setval('cars_id_seq',           COALESCE((SELECT MAX(id) FROM cars),           1), true);
SELECT setval('workers_id_seq',        COALESCE((SELECT MAX(id) FROM workers),        1), true);
SELECT setval('services_id_seq',       COALESCE((SELECT MAX(id) FROM services),       1), true);
SELECT setval('repairs_id_seq',        COALESCE((SELECT MAX(id) FROM repairs),        1), true);
SELECT setval('repair_services_id_seq',COALESCE((SELECT MAX(id) FROM repair_services),1), true);
SELECT setval('invoices_id_seq',       COALESCE((SELECT MAX(id) FROM invoices),       1), true);
SELECT setval('archive_repairs_id_seq',COALESCE((SELECT MAX(id) FROM archive_repairs),1), true);
