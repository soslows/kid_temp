# test_storage.py — проверки слоя хранения (запуск: python test_storage.py).
# Простые проверки на assert, без pytest и без эмулятора: база — временный файл.

import json
import os
import shutil
import sqlite3
import sys
import tempfile

from storage import DB_FILENAME, MIGRATION_FLAG, SCHEMA_VERSION, Storage, normalize_record

# чтобы русские буквы печатались в консоль Windows без ошибок
sys.stdout.reconfigure(encoding="utf-8")


def check(name, condition):
    """Печатает ОК или ошибку и останавливает тест при провале."""
    assert condition, "ПРОВАЛ: " + name
    print("OK:", name)


TMP_DIR = tempfile.mkdtemp(prefix="kidtemp-test-")
DB_PATH = os.path.join(TMP_DIR, DB_FILENAME)


def fresh_db():
    """Новая пустая база на всё том же временном файле."""
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    for suffix in ("-wal", "-shm"):
        if os.path.exists(DB_PATH + suffix):
            os.remove(DB_PATH + suffix)
    return Storage.open(DB_PATH)


def raw_created_at(db, dt, temp):
    """created_at напрямую из базы — тесту нужен служебный столбец."""
    with db._lock:
        row = db._conn.execute(
            "SELECT created_at FROM entries WHERE dt = ? AND temp = ? ORDER BY id LIMIT 1",
            (dt, float(temp)),
        ).fetchone()
    return row[0] if row else None


# --- 1. Схема и версия ---
db = fresh_db()
check("база создана по указанному пути", os.path.exists(DB_PATH))
check("имя файла базы — kidtemp.db", DB_FILENAME == "kidtemp.db")
check("флаг миграции — sqlite_migrated", MIGRATION_FLAG == "sqlite_migrated")
with db._lock:
    tables = {r[0] for r in db._conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    indexes = {r[0] for r in db._conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
    version = db._conn.execute("PRAGMA user_version").fetchone()[0]
check("таблица entries есть", "entries" in tables)
check("индекс idx_entries_dt есть", "idx_entries_dt" in indexes)
check("PRAGMA user_version = 2", version == 2 == SCHEMA_VERSION)
with db._lock:
    columns = {r["name"] for r in db._conn.execute("PRAGMA table_info(entries)")}
check("колонка med_name есть", "med_name" in columns)
check("пустая база отдаёт пустой список", db.load_all() == [] and db.count() == 0)

# --- 2. Добавление и чтение ---
check("add возвращает запись", db.add({"dt": "2026-11-20 06:36", "t": 38.5, "note": "утро"}) is not None)
db.add({"dt": "2026-11-20 14:10", "t": 37.2, "note": ""})
db.add({"dt": "2026-11-20 19:00", "t": 39.0, "note": "после нурофена"})
rows = db.load_all()
check("три записи прочитались", len(rows) == 3 and db.count() == 3)
check("порядок: свежие сверху", [r["dt"] for r in rows] == ["2026-11-20 19:00", "2026-11-20 14:10", "2026-11-20 06:36"])
check("ключи записи — ровно dt/t/med/med_name/note", all(set(r) == {"dt", "t", "med", "med_name", "note"} for r in rows))
check("t — число (для logic.py)", all(isinstance(r["t"], float) for r in rows))
check("med пока пустой (None)", all(r["med"] is None for r in rows))
check("заметка сохранилась", rows[2]["note"] == "утро")

# --- 3. Одна минута: позже добавленная — выше ---
db.add({"dt": "2026-11-20 19:00", "t": 38.1, "note": "вторая за минуту"})
rows = db.load_all()
check("запись той же минуты встала выше", rows[0]["dt"] == "2026-11-20 19:00" and rows[0]["t"] == 38.1)
check("старая запись той минуты осталась ниже", rows[1]["t"] == 39.0)

# --- 4. Правка ---
check("update нашёл запись", db.update("2026-11-20 14:10", 37.2, {"dt": "2026-11-20 14:15", "t": 37.8, "note": "поправили"}) is True)
check("update не тронул количество", db.count() == 4)
rows = db.load_all()
check("новое время на месте", any(r["dt"] == "2026-11-20 14:15" and r["t"] == 37.8 and r["note"] == "поправили" for r in rows))
check("старое время исчезло", not any(r["dt"] == "2026-11-20 14:10" for r in rows))
check("update по несуществующей записи -> False", db.update("2020-01-01 00:00", 36.6, {"dt": "2020-01-01 00:01", "t": 36.6}) is False)

# --- 5. Удаление одной ---
check("delete_one удалил запись", db.delete_one("2026-11-20 14:15", 37.8) is True)
check("delete_one уменьшил количество", db.count() == 3)
check("delete_one по несуществующей -> False", db.delete_one("2020-01-01 00:00", 36.6) is False)

# --- 6. save_all: список с экрана заменяет всё ---
records = db.load_all()
records.insert(0, {"dt": "2026-11-21 08:00", "t": 36.9, "note": "новое утро"})
saved = db.save_all(records)
check("save_all вернул число записей", saved == 4 == db.count())
check("save_all сохранил порядок", [r["dt"] for r in db.load_all()] == [r["dt"] for r in records])

# created_at неизменившихся записей не теряется (сопоставление dt+temp+note)
before = raw_created_at(db, "2026-11-20 06:36", 38.5)
db.save_all(db.load_all())
check("created_at повторно сохранённой записи тот же", raw_created_at(db, "2026-11-20 06:36", 38.5) == before)

# правка через save_all (как в main.py: берём список, меняем элемент, сохраняем)
records = db.load_all()
records[0]["note"] = "правка заметки"
db.save_all(records)
check("правка заметки через save_all", db.load_all()[0]["note"] == "правка заметки")

# --- 7. Одна минута после save_all: порядок не перевернулся ---
db.save_all([
    {"dt": "2026-11-22 10:00", "t": 38.0, "note": "первая"},
    {"dt": "2026-11-22 10:00", "t": 38.2, "note": "вторая"},
])
check("save_all сохранил порядок записей одной минуты",
      [r["note"] for r in db.load_all()] == ["первая", "вторая"])

# --- 8. med: колонка работает уже сейчас ---
db.save_all([{"dt": "2026-11-22 11:00", "t": 37.5, "med": "нурофен", "note": ""}])
check("med пишется и читается", db.load_all()[0]["med"] == "нурофен")
db.save_all([{"dt": "2026-11-22 11:00", "t": 37.5, "note": ""}])
check("med не теряется, если UI его не передал", db.load_all()[0]["med"] == "нурофен")

# --- 8б. med_name: текст из поля «Другое» ---
db.save_all([{"dt": "2026-11-22 11:30", "t": 37.8, "med": "другое", "med_name": "нальдим", "note": ""}])
row = db.load_all()[0]
check("med_name пишется и читается", row["med"] == "другое" and row["med_name"] == "нальдим")
db.save_all([{"dt": "2026-11-22 11:30", "t": 37.8, "med": "другое", "note": ""}])
check("med_name не теряется, если UI его не передал", db.load_all()[0]["med_name"] == "нальдим")
check("normalize_record проносит med_name",
      normalize_record({"dt": "2026-11-22 11:45", "t": 37.6, "med": "другое", "med_name": "панадол"})["med_name"] == "панадол")
check("normalize_record: пустой med_name -> None",
      normalize_record({"dt": "2026-11-22 11:45", "t": 37.6, "med": "другое", "med_name": "   "})["med_name"] is None)

# --- 9. «Очистить всё» ---
check("clear вернул число удалённых", db.clear() == 1)
check("после clear пусто", db.load_all() == [] and db.count() == 0)

# --- 10. Битые записи не ломают сохранение ---
db.save_all([
    {"dt": "2026-11-23 09:00", "t": "37,0", "note": "строка вместо числа -> пропуск"},
    {"dt": "23.11.2026 09:00", "t": 37.0, "note": "не тот формат даты -> пропуск"},
    {"t": 37.0, "note": "нет даты -> пропуск"},
    {"dt": "2026-11-23 09:30", "t": 37.0, "note": "правильная"},
])
check("битые записи пропущены, правильная сохранена", db.count() == 1 and db.load_all()[0]["note"] == "правильная")
check("normalize_record: не-dict -> None", normalize_record("мусор") is None)
check("normalize_record: nan -> None", normalize_record({"dt": "2026-11-23 09:00", "t": float("nan")}) is None)
db.clear()

# --- 11. Миграция из JSON: порядок и содержимое ---
legacy = [
    {"dt": "2026-11-19 21:00", "t": 39.0, "note": "вечер"},
    {"dt": "2026-11-19 13:00", "t": 38.6, "note": "день"},
    {"dt": "2026-11-18 10:00", "t": 37.4, "note": "прошлый день"},
]
added = db.import_json(json.dumps(legacy, ensure_ascii=False))
rows = db.load_all()
check("миграция перенесла все записи", added == 3 == db.count())
check("миграция сохранила порядок «свежие сверху»", [r["dt"] for r in rows] == ["2026-11-19 21:00", "2026-11-19 13:00", "2026-11-18 10:00"])
check("миграция сохранила заметки", [r["note"] for r in rows] == ["вечер", "день", "прошлый день"])

# --- 12. Повторный запуск миграции не задваивает ---
check("повторная миграция ничего не добавила", db.import_json(json.dumps(legacy, ensure_ascii=False)) == 0)
check("количество не изменилось", db.count() == 3)

# дубликаты внутри самого JSON
db.clear()
with_dupes = [
    {"dt": "2026-11-19 21:00", "t": 39.0, "note": "первая копия"},
    {"dt": "2026-11-19 21:00", "t": 39.0, "note": "вторая копия"},
    {"dt": "2026-11-19 21:00", "t": 38.9, "note": "другая температура — не дубликат"},
]
check("дубликаты внутри JSON не задвоились", db.import_json(json.dumps(with_dupes, ensure_ascii=False)) == 2)
check("осталась первая копия, температура другая запись", db.count() == 2 and "первая копия" in [r["note"] for r in db.load_all()])

# --- 13. Битый и пустой JSON: пустая таблица, без падения ---
for bad in ("{битый json", "[1, 2, 3", '{"dt": "2026-11-19 21:00"}', "", None):
    db.clear()
    check("битый JSON не роняет и даёт 0: {!r}".format(bad), db.import_json(bad) == 0)
    check("после битого JSON таблица пуста: {!r}".format(bad), db.count() == 0)

check("пустой список [] в JSON -> 0 записей", db.import_json("[]") == 0)

db.clear()
partial = json.dumps([
    {"dt": "2026-11-19 21:00", "t": 39.0, "note": "нормальная"},
    {"dt": "мусор", "t": 39.0, "note": "битая"},
    "строка вместо записи",
], ensure_ascii=False)
check("в JSON битые элементы пропущены", db.import_json(partial) == 1 and db.count() == 1)

# --- 14. Данные переживают переоткрытие файла (как после перезапуска приложения) ---
db.save_all([{"dt": "2026-11-24 07:45", "t": 38.4, "note": "до перезапуска"}])
db.close()
db = Storage.open(DB_PATH)
rows = db.load_all()
check("после переоткрытия файла запись на месте", len(rows) == 1 and rows[0]["note"] == "до перезапуска")
check("после переоткрытия схемы не сломалась", db._conn.execute("PRAGMA user_version").fetchone()[0] == 2)

# --- 15. Второе открытие того же файла не создаёт дублей таблицы ---
db.close()
db = Storage.open(DB_PATH)
check("повторное открытие сохранило данные", db.count() == 1)
db.close()

# --- 16. Живая база v1 -> v2 (как после обновления APK: данные на месте) ---
OLD_DB = os.path.join(TMP_DIR, "kidtemp-v1.db")
conn = sqlite3.connect(OLD_DB)
conn.executescript(
    "CREATE TABLE entries ("
    " id INTEGER PRIMARY KEY AUTOINCREMENT,"
    " dt TEXT NOT NULL, temp REAL NOT NULL, med TEXT,"
    " note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL"
    ");"
    "CREATE INDEX idx_entries_dt ON entries(dt);"
    "PRAGMA user_version = 1;"
    "INSERT INTO entries (dt, temp, med, note, created_at)"
    " VALUES ('2026-11-10 08:00', 38.2, 'нурофен', 'старая база', '2026-11-10 08:01:00');"
)
conn.commit()
conn.close()

old_db = Storage.open(OLD_DB)
with old_db._lock:
    old_version = old_db._conn.execute("PRAGMA user_version").fetchone()[0]
    old_columns = {r["name"] for r in old_db._conn.execute("PRAGMA table_info(entries)")}
check("старая база v1 поднята до v2", old_version == 2)
check("в старой базе появилась колонка med_name", "med_name" in old_columns)
old_rows = old_db.load_all()
check("старые записи при миграции не потерялись",
      len(old_rows) == 1 and old_rows[0]["note"] == "старая база" and old_rows[0]["med"] == "нурофен")
check("старая запись читается с пустым med_name", old_rows[0]["med_name"] is None)
check("в мигрированную базу пишется med_name",
      old_db.add({"dt": "2026-11-10 09:00", "t": 37.9, "med": "другое",
                  "med_name": "нальдим", "note": ""}) is not None)
check("med_name читается из мигрированной базы", old_db.load_all()[0]["med_name"] == "нальдим")
old_db.close()

old_db = Storage.open(OLD_DB)
check("повторное открытие мигрированной базы не падает и не задваивает",
      old_db.count() == 2 and old_db.load_all()[0]["med_name"] == "нальдим")
old_db.close()

# уборка: файлы базы во временном каталоге
shutil.rmtree(TMP_DIR, ignore_errors=True)
check("временный каталог убран", not os.path.exists(TMP_DIR))

print()
print("Все проверки пройдены.")
