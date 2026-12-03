# test_logic.py — проверки вычислений (запуск: python test_logic.py).
# Простые проверки на assert, без pytest — как договорились в контракте.

import os
import sys

from logic import compute_stats, format_datetime, format_temperature, parse_temperature, sort_records

# чтобы русские буквы печатались в консоль Windows без ошибок
sys.stdout.reconfigure(encoding="utf-8")


def check(name, condition):
    """Печатает ОК или ошибку и останавливает тест при провале."""
    assert condition, "ПРОВАЛ: " + name
    print("OK:", name)


# --- parse_temperature ---
check("«36,6» -> 36.6", parse_temperature("36,6") == 36.6)
check("«36.6» -> 36.6", parse_temperature("36.6") == 36.6)
check("пробелы игнорируются", parse_temperature("  37,2  ") == 37.2)
check("«abc» -> None", parse_temperature("abc") is None)
check("пусто -> None", parse_temperature("") is None)
check("29,9 слишком низко -> None", parse_temperature("29,9") is None)
check("45,1 слишком высоко -> None", parse_temperature("45,1") is None)
check("«3,66» -> None (такого не бывает, поле такое и не даст набрать)", parse_temperature("3,66") is None)

# --- слитная запись без разделителя: так приходит текст с цифровой клавиатуры ---
check("«366» -> 36.6 (три цифры читаем как xx,x)", parse_temperature("366") == 36.6)
check("«385» -> 38.5", parse_temperature("385") == 38.5)
check("«38» -> 38.0 (две цифры — целое)", parse_temperature("38") == 38.0)
check("«3665» -> None (четыре цифры не угадываем)", parse_temperature("3665") is None)
check("«999» -> None", parse_temperature("999") is None)
check("«36,» -> 36.0 (разделитель без дробной части)", parse_temperature("36,") == 36.0)

# --- живая нормализация поля температуры: точка -> запятая, один разделитель ---
from logic import normalize_temperature_input, normalize_time_input
check("ввод «36.6» -> в поле «36,6»", normalize_temperature_input("36.6") == "36,6")
# слитная запись с цифровой клавиатуры чинится прямо в поле, не на сохранении
check("ввод «366» -> в поле сразу «36,6»", normalize_temperature_input("366") == "36,6")
check("после «36,6» дописали «5» -> «36,6» (4-ю цифру поле не принимает: сохранится ровно то, что видно)", normalize_temperature_input("3665") == "36,6")
check("ввод «38» -> «38» (две цифры не трогаем)", normalize_temperature_input("38") == "38")
check("«3,66» не набрать: запятая раньше второй цифры отбрасывается", normalize_temperature_input("3,66") == "36,6")
check("запятая после двух цифр остаётся", normalize_temperature_input("36,6") == "36,6")
check("лишняя точка в конце не мешает", normalize_temperature_input("36,6.") == "36,6")
check("второй разделитель отбрасываем, хвост обрезаем", normalize_temperature_input("36.6.6") == "36,6")
check("вставка «36,65» -> «36,6» (одно правило: один знак после запятой)", normalize_temperature_input("36,65") == "36,6")
check("недонабранное «36,» не теряет запятую", normalize_temperature_input("36,") == "36,")
check("пусто -> пусто", normalize_temperature_input("") == "")
check("мусор выкидываем", normalize_temperature_input("3a6!6") == "36,6")

# правило одно на поле и запись: законченное «xx,x» сохраняется ровно так, как показано
for typed in ("366", "3665", "36666", "385", "38,5", "445", "3,66", "36,65"):
    shown = normalize_temperature_input(typed)
    parsed = parse_temperature(shown)
    check(
        "поле «{}» и запись совпадают (набрано «{}»)".format(shown, typed),
        parsed is not None and format_temperature(parsed) == shown,
    )

# 4 цифры в parse_temperature по-прежнему не угадываем (это «3665», а не «36,65»)
check("«3665» не превращается в 36.65", parse_temperature("3665") is None)
check("«36,65» округляется до 36.6, а не копится хвостом", parse_temperature("36,65") == 36.6)
check("«36,64» -> 36.6", parse_temperature("36,64") == 36.6)

# --- format_temperature ---
check("38.5 -> «38,5»", format_temperature(38.5) == "38,5")
check("36 -> «36,0»", format_temperature(36.0) == "36,0")
check("округление 38.54 -> «38,5»", format_temperature(38.54) == "38,5")

# --- format_datetime ---
check("дата -> «21.09 14:30»", format_datetime("2026-09-21 14:30") == "21.09 14:30")

# --- sort_records ---
records = [
    {"dt": "2026-09-21 14:30", "t": 38.5, "note": ""},
    {"dt": "2026-09-21 09:00", "t": 37.2, "note": ""},
    {"dt": "2026-09-20 22:00", "t": 39.0, "note": "до жаропонижающего"},
]
ordered = sort_records(records)
check("свежие сверху", [r["t"] for r in ordered] == [38.5, 37.2, 39.0])

# --- compute_stats ---
stats = compute_stats(records)
check("количество", stats["count"] == 3)
check("максимум", stats["max_t"] == 39.0)
check("последнее", stats["last"]["t"] == 38.5)
check("пустой список -> None", compute_stats([]) is None)

# --- жаропонижающие ---
from datetime import datetime
from logic import detect_meds, find_last_med, format_elapsed_since, med_status_text

check("«дали нурофен» -> нурофен", detect_meds("дали нурофен") == "нурофен")
check("«Нурофен» с большой буквы тоже", detect_meds("Нурофен 5 мл") == "нурофен")
check("«парацетамол» -> парацетамол", detect_meds("сироп парацетамол") == "парацетамол")
check("«цефикон» = парацетамол", detect_meds("поставила цефикон") == "парацетамол")
check("обычная заметка -> None", detect_meds("потливость ночью") is None)
check("пустая заметка -> None", detect_meds("") is None)

meds_records = [
    {"dt": "2026-09-22 13:00", "t": 38.0, "note": ""},
    {"dt": "2026-09-22 09:30", "t": 39.1, "note": "дала нурофен"},
    {"dt": "2026-09-22 08:00", "t": 39.5, "note": "парацетамол утром"},
]
last = find_last_med(meds_records)
check("последнее жаропонижающее — нурофен из 09:30", last == {"med": "нурофен", "dt": "2026-09-22 09:30"})
check("нет лекарств -> None", find_last_med(records) is None)

check("5 ч 30 мин", format_elapsed_since("2026-09-22 08:00", datetime(2026, 9, 22, 13, 30)) == "5 ч 30 мин")
check("ровно 2 ч", format_elapsed_since("2026-09-22 11:00", datetime(2026, 9, 22, 13, 0)) == "2 ч")
check("40 мин", format_elapsed_since("2026-09-22 12:20", datetime(2026, 9, 22, 13, 0)) == "40 мин")

now = datetime(2026, 9, 22, 13, 0)
status = med_status_text(meds_records, now)
check("3,5 ч после нурофена — ещё нельзя", "3 ч 30 мин" in status and "нельзя раньше 15:30" in status)
check("парацетамол: нельзя раньше 13:30 (чередование 4 ч после нурофена)",
      "парацетамол" in status and "нельзя раньше 13:30" in status and "после нурофена" in status)

soon = datetime(2026, 9, 22, 10, 0)
check("через полчаса после приёма — нельзя", "нельзя" in med_status_text(meds_records, soon))

late = datetime(2026, 9, 22, 16, 0)
check("6,5 ч — уже можно", "Уже можно" in med_status_text(meds_records, late))

no_meds = [{"dt": "2026-09-22 10:00", "t": 37.0, "note": "просто измерили"}]
check("без лекарств строка пустая", med_status_text(no_meds, now) == "")

# --- статус по ОБОИМ препаратам (чередование) ---
from logic import med_status_lines

both_records = [
    {"dt": "2026-09-22 17:30", "t": 38.9, "note": "дали нурофен"},
    {"dt": "2026-09-22 14:00", "t": 39.2, "note": "парацетамол"},
    {"dt": "2026-09-22 10:00", "t": 39.5, "note": ""},
]
lines = med_status_lines(both_records, datetime(2026, 9, 22, 18, 0))
check("обе строки, свежий препарат сверху",
      len(lines) == 2 and lines[0].startswith("💊 нурофен") and lines[1].startswith("💊 парацетамол"))
check("нурофен: свой интервал 6 ч (нельзя раньше 23:30)", "нельзя раньше 23:30" in lines[0])
check("парацетамол: чередование 4 ч после нурофена (нельзя раньше 21:30)",
      "нельзя раньше 21:30" in lines[1] and "после нурофена" in lines[1])

lines = med_status_lines(both_records, datetime(2026, 9, 22, 20, 0))
check("в 20:00 парацетамол ещё нельзя (чередование 4 ч)", "нельзя" in lines[1])
check("в 20:00 нурофен ещё нельзя", "нельзя" in lines[0])

lines = med_status_lines(both_records, datetime(2026, 9, 22, 22, 0))
check("в 22:00 парацетамол уже можно", "Уже можно" in lines[1])
check("в 22:00 нурофен ещё нельзя (свой 6 ч)", "нельзя" in lines[0])

# второй препарат ещё не давали — подсказка, когда можно начать
only_nurofen = [{"dt": "2026-09-22 17:30", "t": 38.9, "note": "дали нурофен"}]
lines = med_status_lines(only_nurofen, datetime(2026, 9, 22, 18, 0))
check("оба препарата даже если второй не давали", len(lines) == 2)
check("подсказка: парацетамол можно с 21:30 (чередование 4 ч)",
      "парацетамол: ещё не давали" in lines[1] and "21:30" in lines[1])
lines = med_status_lines(only_nurofen, datetime(2026, 9, 22, 22, 0))
check("прошло 4 ч — парацетамол можно", "Уже можно" in lines[1])

# --- чипы препарата (вариант A): препарат хранится отдельным полем ---
from logic import (
    DAY_TODAY, DAY_YESTERDAY, auto_day_for_time, day_hint, fill_med_from_notes,
    history_rows, med_cards, med_label, other_med_hint, other_med_warning, record_med,
)

check("бренд «цефекон» -> парацетамол", record_med({"med": "другое", "med_name": "цефекон"}) == "парацетамол")
check("бренд «эффералган» -> парацетамол", record_med({"med": "другое", "med_name": "Эффералган"}) == "парацетамол")
check("бренд «панадол бэби» -> парацетамол", record_med({"med": "другое", "med_name": "панадол бэби"}) == "парацетамол")
check("незнакомое название -> None (интервал не выдумываем)",
      record_med({"med": "другое", "med_name": "нальдим"}) is None)

check("явный чип важнее заметки",
      record_med({"med": "парацетамол", "note": "дали нурофен"}) == "парацетамол")
check("чип «нет» перебивает заметку", record_med({"med": "нет", "note": "дали нурофен"}) is None)
check("«другое» + панадол узнан", record_med({"med": "другое", "med_name": "панадол", "note": ""}) == "парацетамол")
check("старая запись без чипа — по заметке", record_med({"note": "дали нурофен"}) == "нурофен")
check("старая запись без упоминания — None", record_med({"note": "просто измерили"}) is None)

warn_now = datetime(2026, 9, 22, 13, 0)
fresh_other = [{"dt": "2026-09-22 12:20", "t": 38.0, "med": "другое", "med_name": "нальдим", "note": ""}]
warn = other_med_warning(fresh_other, warn_now)
check("предупреждение про свежее нераспознанное «другое»",
      warn is not None and "12:20" in warn and "нальдим" in warn and "проверьте состав" in warn)
check("предупреждение без названия",
      "без названия" in other_med_warning(
          [{"dt": "2026-09-22 12:20", "t": 38.0, "med": "другое", "med_name": "  ", "note": ""}], warn_now))
check("распознанное «другое» (панадол) — без предупреждения",
      other_med_warning(
          [{"dt": "2026-09-22 12:20", "t": 38.0, "med": "другое", "med_name": "панадол", "note": ""}], warn_now) is None)
check("«другое» старше 4 ч — без предупреждения",
      other_med_warning(
          [{"dt": "2026-09-22 08:50", "t": 38.0, "med": "другое", "med_name": "нальдим", "note": ""}], warn_now) is None)
check("«другое» из будущего — без предупреждения",
      other_med_warning(
          [{"dt": "2026-09-22 14:00", "t": 38.0, "med": "другое", "med_name": "нальдим", "note": ""}], warn_now) is None)
check("подсказка в поле «Другое»: узнан",
      other_med_hint("нурофен") == "понял как нурофен — интервал посчитаю")
check("подсказка в поле «Другое»: не узнан", other_med_hint("нальдим") is None)

check("подпись истории: чип", med_label({"med": "парацетамол", "note": ""}) == "парацетамол")
check("подпись истории: «другое»", med_label({"med": "другое", "med_name": "нальдим"}) == "другое: нальдим")
check("подпись истории: «другое» без названия", med_label({"med": "другое", "med_name": ""}) == "другое")
check("подпись истории: «нет» -> None", med_label({"med": "нет", "note": "дали нурофен"}) is None)
check("подпись истории: старая запись по заметке", med_label({"note": "дали нурофен"}) == "нурофен")

legacy = [{"dt": "2026-09-21 10:00", "t": 38.0, "note": "дали нурофен, вялость"}]
filled = fill_med_from_notes(legacy)
check("старая заметка получила med", filled[0]["med"] == "нурофен")
check("заметка при этом не переписана", filled[0]["note"] == "дали нурофен, вялость")
explicit_none = [{"dt": "2026-09-21 11:00", "t": 37.9, "med": None, "note": "дали нурофен"}]
check("явный None (чип «нет») не перезаписывается", fill_med_from_notes(explicit_none)[0]["med"] is None)
explicit_chip = [{"dt": "2026-09-21 12:00", "t": 37.8, "med": "парацетамол", "note": "нурофен"}]
check("явный чип не перезаписывается", fill_med_from_notes(explicit_chip)[0]["med"] == "парацетамол")

# карточки: «Другое» и «нет» участвуют в интервалах так же, как чипы
other_cards = med_cards(
    [{"dt": "2026-09-22 12:30", "t": 38.0, "med": "другое", "med_name": "панадол", "note": ""}],
    datetime(2026, 9, 22, 13, 0))
by_name = {c["name"]: c for c in other_cards}
check("«другое» распознано как парацетамол — приём учтён",
      by_name["парацетамол"]["given_at"] == "12:30" and by_name["парацетамол"]["ok"] is False
      and by_name["парацетамол"]["status"] == "нельзя ещё 3 ч 30 мин")
check("нурофен после «другого» — перекрёстный интервал",
      by_name["нурофен"]["status"] == "можно с 16:30" and by_name["парацетамол"]["ok"] is False)
unknown_cards = med_cards(
    [{"dt": "2026-09-22 12:30", "t": 38.0, "med": "другое", "med_name": "нальдим", "note": ""}],
    datetime(2026, 9, 22, 13, 0))
check("нераспознанное «другое» интервалы не трогает",
      [(c["name"], c["status"]) for c in unknown_cards]
      == [("парацетамол", "можно сейчас"), ("нурофен", "можно сейчас")])
net_cards = med_cards(
    [{"dt": "2026-09-22 12:30", "t": 38.0, "med": "нет", "note": "дали нурофен"}],
    datetime(2026, 9, 22, 13, 0))
check("чип «нет» перебивает заметку и в карточках",
      [c["status"] for c in net_cards] == ["можно сейчас", "можно сейчас"])

hrow_other = history_rows(
    [{"dt": "2026-09-22 12:30", "t": 38.0, "med": "другое", "med_name": "нальдим", "note": ""}],
    now=datetime(2026, 9, 22, 13, 0))[0]
check("история: «другое» подписано названием",
      hrow_other["med"] is None and hrow_other["med_label"] == "другое: нальдим")

# --- чипы Сегодня/Вчера и авто-дата ---
dnow = datetime(2026, 12, 3, 9, 0)
check("авто: «23:40» -> Вчера", auto_day_for_time("23:40", dnow) == DAY_YESTERDAY)
check("авто: «08:00» -> Сегодня", auto_day_for_time("08:00", dnow) == DAY_TODAY)
check("авто: пустое время -> чип не подсвечен", auto_day_for_time("", dnow) is None)
check("подсказка «Вчера»", day_hint("23:40", DAY_YESTERDAY, dnow) == "запишется: вчера, 23:40")
check("подсказка «Сегодня» не нужна", day_hint("23:40", DAY_TODAY, dnow) is None)
check("подсказка «Вчера» без времени", day_hint("", DAY_YESTERDAY, dnow) == "запишется: вчера, 09:00")
check("подсказка «Вчера» с мусорным временем", day_hint("когда", DAY_YESTERDAY, dnow) is None)

# --- время записи: задним числом и правка ---
from logic import parse_time_hhmm, record_datetime, replace_time

check("«17:30» -> «17:30»", parse_time_hhmm("17:30") == "17:30")
check("«9:05» -> «09:05» (нули важны для сортировки)", parse_time_hhmm("9:05") == "09:05")
check("«25:00» -> None", parse_time_hhmm("25:00") is None)
check("«17-30» -> None", parse_time_hhmm("17-30") is None)
check("пусто -> None", parse_time_hhmm("") is None)

# точка и запятая вместо двоеточия — так вводит клавиатура телефона/браузера (баг с живой проверки 25.11)
check("«19.00» -> «19:00» (точка с клавиатуры)", parse_time_hhmm("19.00") == "19:00")
check("«19,00» -> «19:00» (запятая)", parse_time_hhmm("19,00") == "19:00")
check("«9.5» -> «09:05»", parse_time_hhmm("9.5") == "09:05")
check("« 19.00 » -> «19:00» (пробелы вокруг)", parse_time_hhmm(" 19.00 ") == "19:00")
# слитная запись без разделителя
check("«1900» -> «19:00» (слитно)", parse_time_hhmm("1900") == "19:00")
check("«930» -> «09:30» (слитно, три цифры)", parse_time_hhmm("930") == "09:30")
# минуты без ведущего нуля дополняются
check("«19:7» -> «19:07»", parse_time_hhmm("19:7") == "19:07")
check("«19.7» -> «19:07»", parse_time_hhmm("19.7") == "19:07")
# отказы: мусор и несуществующее время
check("«19.99» -> None (минут 99 не бывает)", parse_time_hhmm("19.99") is None)
check("«abc» -> None", parse_time_hhmm("abc") is None)
check("«19» -> None (две цифры — непонятно, 19:00 или 01:09)", parse_time_hhmm("19") is None)
check("«19.00.00» -> None (три части)", parse_time_hhmm("19.00.00") is None)
check("«19000» -> None (пять цифр)", parse_time_hhmm("19000") is None)
# --- слитная запись и живая нормализация поля времени (цифровая клавиатура) ---
check("«1445» -> «14:45» (слитно, четыре цифры)", parse_time_hhmm("1445") == "14:45")
check("«9:5» -> «09:05»", parse_time_hhmm("9:5") == "09:05")
check("«2400» -> None (часов 24 не бывает)", parse_time_hhmm("2400") is None)
check("«2570» -> None (минут 70 не бывает)", parse_time_hhmm("2570") is None)
check("ввод «1445» -> в поле «14:45»", normalize_time_input("1445") == "14:45")
check("ввод «930» -> в поле «09:30» (час двузначный)", normalize_time_input("930") == "09:30")
check("ввод «945» -> в поле «09:45»", normalize_time_input("945") == "09:45")
check("ввод «0930» -> в поле «09:30» (ведущий ноль не теряем)", normalize_time_input("0930") == "09:30")
check("ввод «9:30» -> в поле «09:30»", normalize_time_input("9:30") == "09:30")
check("ввод «9:5» -> в поле «09:5» (минуты человек ещё набирает)", normalize_time_input("9:5") == "09:5")
check("ввод «0:30» -> в поле «00:30»", normalize_time_input("0:30") == "00:30")
check("ввод «19.00» -> в поле «19:00»", normalize_time_input("19.00") == "19:00")
check("ввод «19,00» -> в поле «19:00»", normalize_time_input("19,00") == "19:00")
check("недонабранное «144» не превращаем в «1:44»", normalize_time_input("144") == "144")
check("пусто -> пусто", normalize_time_input("") == "")
# и сквозная проверка: время с точкой доходит до записи
check("«19.00» в записи -> 19:00", record_datetime("19.00", datetime(2026, 11, 22, 21, 0)) == "2026-11-22 19:00")
check("«19.00» в правке -> 19:00",
      replace_time("2026-11-21 20:00", "19.00", datetime(2026, 11, 22, 21, 0)) == "2026-11-21 19:00")

now = datetime(2026, 11, 22, 18, 0)
check("пустое время -> сейчас", record_datetime("", now) == "2026-11-22 18:00")
check("задним числом 15:40", record_datetime("15:40", now) == "2026-11-22 15:40")
check("время из будущего в авто-режиме -> вчера", record_datetime("23:50", now) == "2026-11-21 23:50")
check("явно «Сегодня» + будущее время -> сегодня", record_datetime("23:50", now, DAY_TODAY) == "2026-11-22 23:50")
check("явно «Вчера» -> вчера", record_datetime("15:40", now, DAY_YESTERDAY) == "2026-11-21 15:40")
check("«Вчера» без времени -> вчера в это же время", record_datetime("", now, DAY_YESTERDAY) == "2026-11-21 18:00")
check("мусорное время -> None", record_datetime("когда-то", now) is None)

check("правка времени: дата сохраняется", replace_time("2026-11-21 20:00", "21:30", now) == "2026-11-21 21:30")
check("правка: пустое время = без изменений", replace_time("2026-11-21 20:00", "", now) == "2026-11-21 20:00")
check("правка: время из будущего -> None", replace_time("2026-11-22 20:00", "23:50", now) is None)

# --- копия записей: CSV экспорт/импорт, слияние ---
from logic import merge_records, parse_csv, records_to_csv

backup_records = [
    {"dt": "2026-11-20 12:06", "t": 38.9, "note": "парацетамол 10мл"},
    {"dt": "2026-11-20 04:14", "t": 38.2, "note": ""},
    {"dt": "2026-11-19 23:42", "t": 39.1, "note": "нурофен"},
]
csv_text = records_to_csv(backup_records)
check("CSV: шапка на месте", csv_text.startswith("дата;время;температура;заметка"))
check("CSV: свежая запись сверху", "2026-11-20;12:06;38,9;парацетамол 10мл" in csv_text)
check("CSV: заметка пустая не ломает строку", "2026-11-20;04:14;38,2;" in csv_text)

parsed, skipped = parse_csv(csv_text)
check("CSV: обратно все 3 записи", len(parsed) == 3 and skipped == 0)
check("CSV: круговая поездка без потерь", sorted(map(str, parsed)) == sorted(map(str, backup_records)))

parsed_semi, _ = parse_csv("2026-11-20;12:06;38,9;нурофен")
check("CSV: строка без заметки тоже ок", len(parsed_semi) == 1 and parsed_semi[0]["note"] == "нурофен")

parsed_dot, _ = parse_csv("20.11.2026;06:36;39,2;нурофен")
check("CSV: дата точками понимается", parsed_dot[0]["dt"] == "2026-11-20 06:36")

parsed_comma, _ = parse_csv("2026-11-20,06:36,39.2,нурофен")
check("CSV: запятая-разделитель с точкой в числе",
      parsed_comma[0]["t"] == 39.2 and parsed_comma[0]["note"] == "нурофен")

_, skipped_bad = parse_csv("мусор\n2026-13-40;99:99;45,0\n")
check("CSV: битые строки пропускаются", skipped_bad == 2)

merged, added = merge_records(backup_records, parsed)
check("слияние: дубликаты не задваиваются", added == 0 and len(merged) == 3)

merged, added = merge_records([], parsed)
check("слияние в пустой список: все добавлены", added == 3 and len(merged) == 3)

merged, added = merge_records(
    [{"dt": "2026-11-20 12:06", "t": 38.9, "note": "другая заметка"}], parsed)
check("слияние: та же дата+температура = дубль, заметка не трогается",
      added == 2 and merged[0]["note"] == "другая заметка")

# --- дашборд v4: шапка, тренд, плиточки, карточки лекарств, история, график ---
from datetime import datetime

from logic import (
    BEHAVIOR, SYMPTOMS, TAGS, chart_bars, date_header, history_rows, latest_record,
    med_cards, note_join, note_split, symptoms_in_note, temp_trend, trend_text,
)

now = datetime(2026, 11, 25, 22, 0)
check("шапка: «Вторник, 24 ноября» (24.11 — вторник)",
      date_header(datetime(2026, 11, 24)) == "Вторник, 24 ноября")
check("шапка: 25.11.2026 — среда", date_header(now) == "Среда, 25 ноября")

dash = [
    {"dt": "2026-11-25 21:40", "t": 38.6, "note": "вялость, спит"},
    {"dt": "2026-11-25 19:40", "t": 39.0, "note": "нурофен 5 мл"},
    {"dt": "2026-11-25 17:30", "t": 39.0, "note": "парацетамол 250 мг"},
]
check("последнее измерение — 21:40", latest_record(dash)["dt"] == "2026-11-25 21:40")
check("нет записей -> последнего нет", latest_record([]) is None)

delta, minutes = temp_trend(dash)
check("тренд: −0,4 за 120 минут", abs(delta + 0.4) < 1e-9 and minutes == 120)
check("тренд текстом: «−0,4 за 2 ч»", trend_text((delta, minutes)) == "−0,4 за 2 ч")
check("тренд: рост со знаком +", trend_text((0.3, 120)) == "+0,3 за 2 ч")
check("тренд: без изменений", trend_text((0.0, 240)) == "без изменений за 4 ч")
check(
    "тренд: 8 минут — «с прошлого измерения», а не «за 1 ч»",
    trend_text((0.4, 8)) == "+0,4 с прошлого измерения",
)
check("тренд: одной записи мало -> None", temp_trend(dash[:1]) is None)
check("тренд: None -> None текстом", trend_text(None) is None)

# Хранилище держит свежие записи первыми (add вставляет в начало), сортировка стабильная:
# при одинаковом времени порядок списка сохраняется — позже добавленная остаётся выше.
same_minute = [
    {"dt": "2026-11-25 05:25", "t": 45.0, "note": ""},
    {"dt": "2026-11-25 05:25", "t": 38.5, "note": ""},
]
check(
    "одна минута: позже добавленная — сверху",
    sort_records(same_minute)[0]["t"] == 45.0,
)

check("плиточки из заметки", symptoms_in_note("нурофен 5 мл, вялость, спит") == ["вялость", "спит"])
check("разбор заметки: текст отдельно",
      note_split("нурофен 5 мл, вялость, спит") == ("нурофен 5 мл", ["вялость", "спит"]))
check("сборка заметки обратно", note_join("нурофен 5 мл", ["вялость", "спит"]) == "нурофен 5 мл, вялость, спит")
check("заметка без текста — только плиточки", note_join("", ["рвота"]) == "рвота")
check("плиточки по порядку макета", note_join("", ["спит", "вялость"]) == "вялость, спит")
check("плиточки не задваиваются в тексте", note_join("вялость утром", ["вялость"]) == "вялость утром")
check("симптомы: список из макета + «сыпь» (просьба владелицы 26.11)",
      SYMPTOMS == ["вялость", "насморк", "кашель", "рвота", "диарея", "сыпь"])
check("поведение: список из макета", BEHAVIOR == ["спит", "не ест", "беспокойный", "капризный"])
check("TAGS = симптомы + поведение", TAGS == SYMPTOMS + BEHAVIOR)
check("старая заметка «спит» читается как плиточка поведения", symptoms_in_note("спит") == ["спит"])
check("старая заметка «не ест» читается как плиточка поведения", symptoms_in_note("не ест, вялость") == ["вялость", "не ест"])
check("новая плиточка «диарея» разбирается", symptoms_in_note("диарея, капризный") == ["диарея", "капризный"])
check("сборка: сначала симптомы, потом поведение",
      note_join("нурофен 5 мл", ["капризный", "кашель"]) == "нурофен 5 мл, кашель, капризный")
check("разбор: слова обеих групп уходят из текста",
      note_split("нурофен, не ест, рвота") == ("нурофен", ["рвота", "не ест"]))

cards = med_cards(dash, now)
check("карточки: два препарата, свежий сверху", [c["name"] for c in cards] == ["нурофен", "парацетамол"])
check("нурофен: дали в 19:40, прошло 2 ч 20 мин",
      cards[0]["given_at"] == "19:40" and cards[0]["elapsed"] == "2 ч 20 мин")
check("нурофен: нельзя ещё 3 ч 40 мин (свой интервал 6 ч, до 01:40)",
      cards[0]["ok"] is False and cards[0]["status"] == "нельзя ещё 3 ч 40 мин"
      and cards[0]["allowed_at"] == "01:40")
check("парацетамол: нельзя ещё 1 ч 40 мин (чередование 4 ч с нурофеном, до 23:40)",
      cards[1]["ok"] is False
      and cards[1]["status"] == "нельзя ещё 1 ч 40 мин (перекрёстный интервал с нурофеном)"
      and cards[1]["allowed_at"] == "23:40")
one_med = med_cards([{"dt": "2026-11-25 21:40", "t": 38.0, "note": "нурофен 5 мл"}], now)
check("препарат, которого не давали — карточка-подсказка",
      one_med[0]["given_at"] == "21:40" and one_med[1]["given_at"] is None)
check("без лекарств — обе карточки всё равно видны",
      [(c["name"], c["status"], c["ok"]) for c in med_cards(
          [{"dt": "2026-11-25 21:40", "t": 38.0, "note": ""}], now)]
      == [("парацетамол", "можно сейчас", True), ("нурофен", "можно сейчас", True)])

# --- блокер 4: статусы карточек «уже можно» / «нельзя ещё» ---
old_dose = med_cards([{"dt": "2026-11-21 10:00", "t": 38.0, "note": "парацетамол"}], now)
check("давно не давали (4 дня) — уже можно", old_dose[0]["ok"] is True and old_dose[0]["status"] == "уже можно")

fresh = med_cards([{"dt": "2026-11-25 19:30", "t": 38.0, "note": "парацетамол"}], now)
check("свежая доза (2 ч 30 мин назад, интервал 4 ч) — нельзя ещё 1 ч 30 мин",
      fresh[0]["ok"] is False and fresh[0]["status"] == "нельзя ещё 1 ч 30 мин")

cross = med_cards([
    {"dt": "2026-11-25 21:00", "t": 38.9, "note": "дали нурофен"},
    {"dt": "2026-11-25 18:50", "t": 39.2, "note": "парацетамол"},
], now)
check("перекрёстный интервал подписан с названием препарата",
      cross[1]["ok"] is False
      and cross[1]["status"] == "нельзя ещё 3 ч (перекрёстный интервал с нурофеном)")
check("свой интервал — без пометки про перекрёстный",
      cross[0]["status"] == "нельзя ещё 5 ч" and "перекрёстный" not in cross[0]["status"])

rows = history_rows(dash)
check("история: свежая сверху", rows[0]["time"] == "21:40")
check("история: дельта к предыдущему", rows[0]["delta_text"] == "−0,4 с 19:40")
check("история: у самой старой дельты нет", rows[-1]["delta_text"] is None)
check("история: плиточки отделены от текста", rows[0]["note"] == "" and rows[0]["symptoms"] == ["вялость", "спит"])
check("история: текст заметки и препарат", rows[1]["note"] == "нурофен 5 мл" and rows[1]["med"] == "нурофен")
check("история: limit работает", len(history_rows(dash, limit=2)) == 2)

# --- блокер 2: дни в истории ---
hist_records = [
    {"dt": "2026-11-25 21:40", "t": 38.6, "note": ""},
    {"dt": "2026-11-25 17:30", "t": 39.2, "note": ""},
    {"dt": "2026-11-24 21:00", "t": 38.9, "note": ""},
    {"dt": "2026-11-24 13:00", "t": 39.5, "note": ""},
    {"dt": "2026-11-20 10:00", "t": 37.2, "note": ""},
]
hrows = history_rows(hist_records, now=datetime(2026, 11, 25, 22, 0))
check("история: сегодняшние — «Сегодня»",
      hrows[0]["day"] == "Сегодня" and hrows[1]["day"] == "Сегодня")
check("история: вчерашние — «Вчера» (весь день, обе записи)",
      hrows[2]["day"] == "Вчера" and hrows[3]["day"] == "Вчера")
check("история: «20 ноября» для дня не вчера", hrows[4]["day"] == "20 ноября")
check("история: у сегодняшней в when только время", hrows[0]["when"] == "21:40")
check("история: у вчерашней в when дата + время", hrows[2]["when"] == "24.11 21:00")
check("история: дельта внутри дня — время без даты",
      hrows[0]["delta_text"] == "−0,6 с 17:30" and hrows[2]["delta_text"] == "−0,6 с 13:00")
check("история: дельта из другого дня — с датой", hrows[3]["delta_text"] == "+2,3 с 20.11 10:00")
check("история: дельта вперёд из другого дня — с датой", hrows[1]["delta_text"] == "+0,3 с 24.11 21:00")
check("история: у самой старой дельты по-прежнему нет", hrows[4]["delta_text"] is None)
check("история: time остаётся чистым ЧЧ:ММ (для диалогов правки)", hrows[2]["time"] == "21:00")

bars, info = chart_bars(dash, now, hours=24)
check("график: столбики по времени", [b["time"] for b in bars] == ["17:30", "19:40", "21:40"])
check("график: прохладнее = ниже столбик", bars[2]["height"] < bars[1]["height"])
check("график: сводка за сутки", info["count"] == 3 and info["max_t"] == 39.0 and info["min_t"] == 38.6)
check("график: пусто без записей", chart_bars([], now) == ([], None))
check("график: старые записи не попадают",
      chart_bars([{"dt": "2026-11-24 10:00", "t": 38.0, "note": ""}], now)[1] is None)
check("график: высоты в диапазоне 0..1", all(0.0 <= b["height"] <= 1.0 for b in bars))

# --- страховка от возврата временного каталога и SQLite в вебе (0.3.4) ---
# Симптом, который ловим: на вебе база создавалась в tempfile.gettempdir(),
# записи «сохранялись» и исчезали при перезагрузке страницы.
_main_source = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py"), encoding="utf-8").read()
check("main.py не использует tempfile как путь базы", "import tempfile" not in _main_source and "gettempdir" not in _main_source)
check("main.py не берёт FLET_APP_STORAGE_DATA как путь базы", 'os.environ.get("FLET_APP_STORAGE_DATA")' not in _main_source)
check("get_storage в вебе сразу уходит на JSON (page.web)", "if page.web:" in _main_source)
check("режим хранилища виден в настройках", "хранилище: резервный режим" in _main_source)

print()
print("Все проверки пройдены.")
