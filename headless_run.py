"""Headless-прогон kid-temp: ft.run + app.main(page) без окна и без браузера.

Поднимаем настоящий Flet-сервер (FLET_FORCE_WEB_SERVER=1 — режим веб-сервера,
браузер сам не открывается). Когда headless-браузер проверяющего открывает
страницу, Flet создаёт сессию и вызывает main(page) из main.py. Если экран
построился без исключений, в лог печатается FINAL_OK.

Запуск (лог — headless_final.log):
    python -u headless_run.py > headless_final.log 2>&1
"""

import asyncio
import os

import flet as ft

import main as app

# Порт занятия не должен пересекаться с dev-сервером (8580) и n8n.
PORT = int(os.environ.get("KIDTEMP_HEADLESS_PORT", "8599"))


def _walk(root):
    """Обход дерева контролов Flet: возвращает сам root и всех потомков."""
    stack = [root]
    seen = set()
    while stack:
        c = stack.pop()
        if c is None or id(c) in seen:
            continue
        seen.add(id(c))
        yield c
        for attr in ("controls", "content", "actions", "title", "leading", "trailing", "views"):
            try:
                v = getattr(c, attr, None)
            except Exception:
                continue
            if isinstance(v, (list, tuple)):
                stack.extend(x for x in v if x is not None)
            elif v is not None and not isinstance(v, str):
                stack.append(v)


def _label(c):
    for attr in ("content", "text", "value", "label"):
        try:
            v = getattr(c, attr, None)
        except Exception:
            v = None
        if isinstance(v, str):
            return v
    return ""


def _deep_text(c):
    """Все подписи внутри контрола (для капсулы-навигации: Container -> Row -> [Icon, Text])."""
    parts = []
    for x in _walk(c):
        v = getattr(x, "value", None)
        if isinstance(v, str) and v.strip():
            parts.append(v.strip())
    return " ".join(parts)


def _find_clickable_text(page, needle):
    """Кликабельный контрол, в подписи которого (на любой глубине) есть needle."""
    for c in _walk(page):
        if getattr(c, "on_click", None) and needle in _deep_text(c):
            return c
    return None


def _find_dialog_button(page, text):
    for dlg in reversed(page._dialogs.controls):
        for c in _walk(dlg):
            if _label(c) == text and getattr(c, "on_click", None):
                return c
    return None


def _is_settings_icon(c):
    """Иконка шестерёнки: в flet 1.x поле называется .icon, не .name."""
    if type(c).__name__ != "Icon":
        return False
    raw = getattr(c, "icon", None)
    try:
        raw = getattr(raw, "name", raw)
    except Exception:
        pass
    return "SETTINGS" in str(raw).upper()


async def _until(pred, timeout=20.0, step=0.2):
    """Ждём, пока pred() вернёт непустое: экран строится в refresh() уже после старта."""
    deadline = asyncio.get_event_loop().time() + timeout
    while True:
        got = pred()
        if got:
            return got
        if asyncio.get_event_loop().time() >= deadline:
            return None
        await asyncio.sleep(step)


def _find_gear(page):
    for c in _walk(page):
        if not getattr(c, "on_click", None):
            continue
        if _is_settings_icon(getattr(c, "content", None)):
            return c
    for c in _walk(page):  # запасной путь: иконка вложена глубже — берём родителя
        if not _is_settings_icon(c):
            continue
        parent = getattr(c, "_parent", None)
        parent = parent() if callable(parent) else parent
        if parent is not None and getattr(parent, "on_click", None):
            return parent
    return None


async def smoke(page):
    """Проверка диалогов настроек: открыть их серверно, как будто нажали кнопку."""
    try:
        gear = await _until(lambda: _find_gear(page))
        if gear is None:
            cs = list(_walk(page))
            icons = [(getattr(getattr(x, "icon", None), "name", None)) for x in cs
                     if type(x).__name__ == "Icon"]
            clicks = [(type(x).__name__, type(getattr(x, "content", None)).__name__,
                       getattr(getattr(getattr(x, "content", None), "icon", None), "name", None))
                      for x in cs if getattr(x, "on_click", None)]
            print("SMOKE_TREE n=%d icons=%r clicks=%r" % (len(cs), icons, clicks), flush=True)
        assert gear is not None, "шестерёнка не найдена"

        gear.on_click(None)
        print("SMOKE_SETTINGS_OPEN", flush=True)

        flags_btn = await _until(lambda: _find_dialog_button(page, "Срочно к врачу"), 5)
        assert flags_btn is not None, "кнопка «Срочно к врачу» не найдена"
        flags_btn.on_click(None)
        print("SMOKE_FLAGS_DIALOG_OPEN", flush=True)
        txt = " ".join(_label(c) for c in _walk(page._dialogs.controls[-1]))
        for probe in ("Срочно к врачу", "меньше 3 месяцев", "судороги", "не бледнеет",
                      "кряхтящее", "мраморная", "4–5 дней"):
            assert probe in txt, "нет текста: " + probe
        print("SMOKE_FLAGS_TEXT_OK", flush=True)

        page.pop_dialog()
        gear.on_click(None)
        health_btn = await _until(lambda: _find_dialog_button(page, "Важно: о здоровье"), 5)
        assert health_btn is not None, "кнопка «Важно: о здоровье» не найдена"
        health_btn.on_click(None)
        print("SMOKE_HEALTH_DIALOG_OPEN", flush=True)
        txt = " ".join(_label(c) for c in _walk(page._dialogs.controls[-1]))
        for probe in ("не является медицинским изделием", "не назначает лечение",
                      "не считает дозы", "клинических рекомендациях", "только на этом устройстве",
                      "показать врачу", "сделано родителем"):
            assert probe in txt, "нет текста: " + probe
        print("SMOKE_HEALTH_TEXT_OK", flush=True)

        # контент диалога: ограничен по высоте и прокручивается, кнопки — в actions
        box = getattr(page._dialogs.controls[-1], "content", None)
        assert getattr(box, "height", None), "у контента диалога нет ограниченной высоты"
        assert box.height <= 520, "контент диалога выше 520: %s" % box.height
        inner = getattr(box, "content", None)
        assert type(inner).__name__ == "Column", "контент не в Column: %s" % type(inner).__name__
        # scroll — либо ScrollMode.AUTO, либо Scrollbar(...) с видимой полосой (0.3.3+)
        scroll = getattr(inner, "scroll", None)
        thumb = getattr(scroll, "thumb_visibility", None)
        assert scroll is not None, "контент диалога не прокручивается"
        assert "AUTO" in str(scroll).upper() or thumb, "у контента нет полосы прокрутки: %r" % scroll
        print("SMOKE_DIALOG_SCROLL_OK height=%s scroll=%r" % (box.height, scroll), flush=True)
        page.pop_dialog()

        # --- 0.3.5: карточки лекарств видны сразу, ещё до первого измерения ---
        home_texts = " ".join(_label(c) for c in _walk(page)).upper()
        for probe in ("ЛЕКАРСТВА", "ПАРАЦЕТАМОЛ", "НУРОФЕН"):
            assert probe in home_texts, "на главной нет карточки: " + probe
        print("SMOKE_MED_CARDS_ALWAYS_OK", flush=True)

        # --- ввод с запятой: живая нормализация в самом поле (наряд t_f8508942) ---
        # Поля формы живут на вкладке «Дневник» (diary_blocks), на «Главной» их нет.
        diary = await _until(lambda: _find_clickable_text(page, "Дневник"), 5)
        assert diary is not None, "вкладка «Дневник» не найдена"
        diary.on_click(None)
        print("SMOKE_DIARY_TAB_OPEN", flush=True)
        fields = await _until(
            lambda: [x for x in _walk(page) if type(x).__name__ == "TextField"] or None, 10
        ) or []
        if not fields:
            from collections import Counter
            hist = Counter(type(x).__name__ for x in _walk(page))
            print("SMOKE_TREE_HIST %r" % hist.most_common(25), flush=True)
            print("SMOKE_PAGE nviews=%s ncontrols=%s tab=%r" % (
                len(getattr(page, "views", []) or []),
                len(getattr(page, "controls", []) or []),
                None,
            ), flush=True)
        temp_field = next((x for x in fields if getattr(x, "label", "") == "Температура, °C"), None)
        assert temp_field is not None, "поле температуры не найдено: %r" % [getattr(x, "label", None) for x in fields]
        temp_field.value = "36.6"
        temp_field.on_change(None)
        assert temp_field.value == "36,6", "поле не превратило «36.6» в «36,6»: %r" % temp_field.value
        print("SMOKE_TEMP_NORMALIZE_OK", flush=True)
        # слитная запись с цифровой клавиатуры: запятая появляется в поле сразу
        temp_field.value = "366"
        temp_field.on_change(None)
        assert temp_field.value == "36,6", "поле не превратило «366» в «36,6»: %r" % temp_field.value
        temp_field.value = "3665"
        temp_field.on_change(None)
        assert temp_field.value == "36,6", (
            "4-я цифра температуры не должна попадать в поле (правило 0.3.4): %r"
            % temp_field.value
        )
        print("SMOKE_TEMP_DIGITS_OK", flush=True)
        time_field = next((x for x in fields if getattr(x, "label", "") == "Время"), None)
        assert time_field is not None, "поле времени не найдено"
        time_field.value = "1445"
        time_field.on_change(None)
        assert time_field.value == "14:45", "поле не собрало «14:45» из «1445»: %r" % time_field.value
        time_field.value = "930"
        time_field.on_change(None)
        assert time_field.value == "09:30", "час не стал двузначным: %r" % time_field.value
        print("SMOKE_TIME_NORMALIZE_OK", flush=True)

        # --- 0.3.5: чипы препарата и «Сегодня/Вчера» ---
        diary = await _until(lambda: _find_clickable_text(page, "Дневник"), 5)
        assert diary is not None, "вкладка «Дневник» не найдена"
        diary.on_click(None)
        await asyncio.sleep(0.5)

        other_chip = await _until(lambda: _find_clickable_text(page, "Другое"), 5)
        assert other_chip is not None, "чип «Другое» не найден"
        other_chip.on_click(None)
        name_field = await _until(
            lambda: next((x for x in _walk(page)
                          if type(x).__name__ == "TextField"
                          and getattr(x, "label", "") == "Название лекарства"
                          and getattr(x, "visible", False)), None), 5)
        assert name_field is not None, "поле «Название лекарства» не появилось"
        name_field.value = "панадол"
        name_field.on_change(None)
        await asyncio.sleep(0.3)
        hint_texts = [getattr(x, "value", "") for x in _walk(page)
                      if type(x).__name__ == "Text" and getattr(x, "visible", False)]
        assert any("понял как парацетамол" in (v or "") for v in hint_texts), \
            "нет подсказки распознавания: %r" % [v for v in hint_texts if v]
        print("SMOKE_MED_OTHER_HINT_OK", flush=True)

        yesterday = await _until(lambda: _find_clickable_text(page, "Вчера"), 5)
        assert yesterday is not None, "чип «Вчера» не найден"
        yesterday.on_click(None)
        await asyncio.sleep(0.3)
        visible_texts = [getattr(x, "value", "") for x in _walk(page)
                         if type(x).__name__ == "Text" and getattr(x, "visible", False)]
        assert any("запишется: вчера" in (v or "") for v in visible_texts), \
            "нет подсказки «запишется: вчера»"
        print("SMOKE_DAY_CHIP_OK", flush=True)
    except Exception as ex:  # smoke не должен ломать приёмку
        print("SMOKE_FAIL %s: %s" % (type(ex).__name__, ex), flush=True)


def target(page: ft.Page):
    """Обёртка вокруг app.main: печатает маркер только после успешного старта."""
    app.main(page)
    print("FINAL_OK", flush=True)
    if os.environ.get("KIDTEMP_HEADLESS_SMOKE") == "1":
        page.run_task(smoke, page)


if __name__ == "__main__":
    # Сервер без открытия системного браузера: страницу откроет отдельный
    # headless-клиент. no_cdn=True — не тянем CanvasKit/шрифты из интернета.
    os.environ["FLET_FORCE_WEB_SERVER"] = "1"
    os.environ["FLET_SERVER_PORT"] = str(PORT)
    print("HEADLESS_BOOT flet=%s port=%d" % (getattr(ft, "__version__", "?"), PORT), flush=True)
    ft.run(target, view=ft.AppView.WEB_BROWSER, port=PORT, no_cdn=True)
