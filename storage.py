# storage.py — записи измерений в SQLite (вместо JSON-строки в SharedPreferences).
#
# Зачем: сейчас все записи лежат одной JSON-строкой под ключом kidtemp_entries.
# Такой формат теряет данные, когда история растёт и схема меняется: одна большая
# строка перезаписывается целиком, а SharedPreferences на Android — не база данных.
# SQLite даёт атомарную запись и индекс по дате.
#
# Наружу — те же list[dict], что были: {"dt": "2026-11-20 06:36", "t": 38.5,
# "med": None, "med_name": None, "note": "..."}. Ключ t (температура) сохранён
# специально, чтобы logic.py и test_logic.py не переписывать. med_name — текст
# из поля «Другое» (вариант A, 0.3.5).
#
# Модуль ничего не знает про Flet: путь к файлу передаёт main.py. Поэтому
# test_storage.py гоняется обычным python на временном файле, без эмулятора.

import json
import math
import os
import re
import sqlite3
import threading
from datetime import datetime

# Имя файла базы. Лежит в каталоге документов приложения (путь передаёт main.py),
# поэтому переживает обновление APK (adb install -r): данные приложения сохраняются.
DB_FILENAME = "kidtemp.db"

# Флаг в SharedPreferences: «старые записи из JSON уже перенесены в базу».
MIGRATION_FLAG = "sqlite_migrated"

# Версия схемы (PRAGMA user_version). 1 — entries + индекс по dt и колонка med;
# 2 — добавлена колонка med_name (текст «Другого»).
SCHEMA_VERSION = 2

_DT_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dt TEXT NOT NULL,            -- 'YYYY-MM-DD HH:MM' (как раньше в JSON)
    temp REAL NOT NULL,
    med TEXT,                    -- 'парацетамол' | 'нурофен' | 'другое' | 'нет' | NULL
    med_name TEXT,               -- название из поля «Другое» (для med = 'другое')
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_entries_dt ON entries(dt);
"""

_SELECT_ALL = "SELECT dt, temp, med, med_name, note FROM entries ORDER BY dt DESC, id DESC"


def _has_column(conn, table, column):
    """Есть ли колонка: ALTER TABLE ... ADD COLUMN нельзя выполнить повторно."""
    return any(
        row["name"] == column
        for row in conn.execute("PRAGMA table_info({})".format(table))
    )


def _now_text():
    """Текущее время для created_at: «2026-12-01 14:30:05»."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def normalize_record(record):
    """dict из UI -> запись в чистом виде {dt, t, med, note} или None, если битая.

    Битые записи не роняют приложение: их просто пропускаем (старый JSON мог
    прийти из ручной правки или обрезаться).
    """
    if not isinstance(record, dict):
        return None

    dt = record.get("dt")
    if not isinstance(dt, str) or not _DT_RE.match(dt.strip()):
        return None
    dt = dt.strip()

    try:
        temp = float(record.get("t"))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(temp):
        return None

    med = record.get("med")
    if med is not None:
        med = str(med).strip() or None

    med_name = record.get("med_name")
    if med_name is not None:
        med_name = str(med_name).strip() or None

    note = record.get("note")
    note = "" if note is None else str(note)

    return {"dt": dt, "t": temp, "med": med, "med_name": med_name, "note": note}


class Storage:
    """Одно соединение с базой и все операции над записями.

    Соединение одно на приложение (open() вызывается один раз): SQLite не любит
    открывать файл на каждую перерисовку экрана. Методы синхронные — main.py
    вызывает их через asyncio.to_thread, чтобы не блокировать интерфейс.
    """

    def __init__(self, db_path, conn):
        self.db_path = db_path
        self._conn = conn
        # Flet зовёт код из разных потоков (asyncio.to_thread) — одна блокировка
        # на соединение, чтобы запросы не наложились друг на друга.
        self._lock = threading.RLock()

    # --- открытие / закрытие ---

    @classmethod
    def open(cls, db_path):
        """Открывает (или создаёт) базу и приводит схему к версии SCHEMA_VERSION."""
        directory = os.path.dirname(os.path.abspath(db_path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode = WAL")   # безопаснее при внезапном закрытии
            conn.execute("PRAGMA synchronous = NORMAL")
            conn.executescript(_SCHEMA)
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version < SCHEMA_VERSION:
                # v1 -> v2: колонка под текст «Другого». Проверка колонки делает
                # миграцию безопасной и для новой базы, где CREATE уже всё создал.
                if not _has_column(conn, "entries", "med_name"):
                    conn.execute("ALTER TABLE entries ADD COLUMN med_name TEXT")
                conn.execute("PRAGMA user_version = {}".format(SCHEMA_VERSION))
            conn.commit()
        except Exception:
            conn.close()
            raise
        return cls(db_path, conn)

    def close(self):
        with self._lock:
            self._conn.close()

    # --- чтение ---

    def load_all(self):
        """Все записи: свежие сверху. При одинаковой минуте выше добавленная позже.

        dt DESC — как sort_records() в logic.py; id DESC — «позже добавленная выше»:
        id растёт при вставке, значит у более поздней записи он больше.
        """
        with self._lock:
            rows = self._conn.execute(_SELECT_ALL).fetchall()
        return [
            {
                "dt": row["dt"],
                "t": row["temp"],
                "med": row["med"],
                "med_name": row["med_name"],
                "note": row["note"],
            }
            for row in rows
        ]

    def count(self):
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]

    # --- запись ---

    def add(self, record):
        """Добавляет одну запись. Возвращает нормализованную запись или None."""
        clean = normalize_record(record)
        if clean is None:
            return None
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO entries (dt, temp, med, med_name, note, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (clean["dt"], clean["t"], clean["med"], clean["med_name"],
                 clean["note"], _now_text()),
            )
        return clean

    def update(self, old_dt, old_temp, record):
        """Правит первую запись с парой dt+temp. Возвращает True, если нашлась.

        Пара «дата-время + температура» — тот же ключ, по которому main.py ищет
        запись при правке и удалении (других стабильных полей у записей нет).
        """
        clean = normalize_record(record)
        if clean is None:
            return False
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "UPDATE entries SET dt = ?, temp = ?, med = ?, med_name = ?, note = ? "
                "WHERE id = (SELECT id FROM entries WHERE dt = ? AND temp = ? ORDER BY id LIMIT 1)",
                (clean["dt"], clean["t"], clean["med"], clean["med_name"],
                 clean["note"], old_dt, float(old_temp)),
            )
            return cursor.rowcount > 0

    def delete_one(self, dt, temp):
        """Удаляет первую запись с парой dt+temp. Возвращает True, если удалила."""
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "DELETE FROM entries WHERE id = "
                "(SELECT id FROM entries WHERE dt = ? AND temp = ? ORDER BY id LIMIT 1)",
                (dt, float(temp)),
            )
            return cursor.rowcount > 0

    def clear(self):
        """Удаляет все записи. Возвращает, сколько было."""
        with self._lock, self._conn:
            cursor = self._conn.execute("DELETE FROM entries")
            return cursor.rowcount

    def save_all(self, records):
        """Заменяет все записи списком с экрана — то, что раньше делал save_records().

        Пишет одной транзакцией: либо новый список целиком, либо старый как был.
        created_at у неизменившихся записей сохраняется (сопоставление по
        dt+temp+note), чтобы «когда записали» не терялось при каждой правке.

        Вставляем в обратном порядке: id растёт к концу списка «свежие сверху»,
        тогда load_all() отдаёт ровно тот порядок, что был на экране, — в том числе
        для нескольких записей одной минуты.
        """
        prepared = []
        for record in records or []:
            clean = normalize_record(record)
            if clean is not None:
                prepared.append(clean)

        with self._lock, self._conn:
            old = {}
            for row in self._conn.execute(
                "SELECT dt, temp, med, med_name, note, created_at FROM entries ORDER BY id"
            ):
                key = (row["dt"], float(row["temp"]), row["note"])
                old.setdefault(key, []).append(
                    (row["created_at"], row["med"], row["med_name"])
                )

            self._conn.execute("DELETE FROM entries")
            now = _now_text()
            rows = []
            for record in reversed(prepared):
                key = (record["dt"], record["t"], record["note"])
                remembered = old.get(key)
                if remembered:
                    created_at, med, med_name = remembered.pop(0)
                else:
                    created_at, med, med_name = now, None, None
                if record["med"] is None:
                    record["med"] = med   # препарат, записанный раньше, не теряем
                if record["med"] == "другое" and not record["med_name"]:
                    record["med_name"] = med_name   # текст «Другого» тоже
                rows.append((record["dt"], record["t"], record["med"],
                             record["med_name"], record["note"], created_at))

            self._conn.executemany(
                "INSERT INTO entries (dt, temp, med, med_name, note, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
        return len(rows)

    # --- миграция со старого JSON ---

    def import_json(self, raw):
        """Переносит записи из старой JSON-строки SharedPreferences в таблицу.

        Требования наряда: дубликаты по dt+temp не задваивать, битый/пустой JSON —
        это пустая таблица, а не падение. Возвращает количество добавленных записей.

        Вставляем в обратном порядке: в prefs список лежал «свежие сверху», а id
        должен расти по времени добавления — иначе записи одной минуты развернутся.
        """
        if not raw:
            return 0
        try:
            data = json.loads(raw)
        except ValueError:
            return 0                     # битый JSON — стартуем с пустой таблицей
        if not isinstance(data, list):
            return 0

        with self._lock, self._conn:
            known = {
                (row[0], float(row[1]))
                for row in self._conn.execute("SELECT dt, temp FROM entries")
            }
            accepted = []
            # Идём сверху вниз («свежие сверху»): при дубликате каноном остаётся
            # первая встреченная запись списка.
            for record in data:
                clean = normalize_record(record)
                if clean is None:
                    continue
                key = (clean["dt"], clean["t"])
                if key in known:              # дубликат — не задваиваем
                    continue
                known.add(key)
                accepted.append(clean)

            now = _now_text()
            rows = [
                (clean["dt"], clean["t"], clean["med"], clean["med_name"],
                 clean["note"], now)
                for clean in reversed(accepted)   # id растёт по времени добавления
            ]

            self._conn.executemany(
                "INSERT INTO entries (dt, temp, med, med_name, note, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
        return len(rows)
