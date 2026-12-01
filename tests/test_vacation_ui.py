"""Exercise vacation from the calendar, alongside saved events and fixed plans."""
from datetime import date

import pytest
from PySide6.QtCore import QDate, QEvent
from PySide6.QtWidgets import QApplication

from director_control.storage import Store
from director_control.theme import apply_theme, color
from director_control.ui import MainWindow
from director_control.vacation_ui import VacationDialog
from tests.helpers import seed_event


@pytest.fixture
def window(tmp_path):
    app = QApplication.instance() or QApplication([])
    store = Store(tmp_path / 'vacation-ui.db')
    store.set_setting('ui_language', 'ru')
    window = MainWindow(store)
    window.resize(1000, 650)
    window.set_date(date(2026, 10, 22))
    window.show()
    app.processEvents()
    try:
        yield app, window
    finally:
        window.close()
        window.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        apply_theme('light')


def test_vacation_action_marks_range_and_removing_a_day_reactivates_its_plan(window, monkeypatch):
    _, calendar = window
    store = calendar.store
    day = '2026-10-22'
    event_id = seed_event(store, 'Событие', 'Работа', day + 'T09:00:00', day + 'T10:00:00')
    store.freeze_day(day)
    event = store.get_event(event_id)
    calendar.set_view('agenda')
    assert calendar.freeze_info.isVisible()

    def mark(dialog):
        assert dialog.start.date() == dialog.end.date() == QDate(2026, 10, 22)
        dialog.end.setDate(QDate(2026, 10, 24))
        dialog.mark_button.click()
        return dialog.result()

    monkeypatch.setattr(VacationDialog, 'exec', mark)
    calendar.vacation_button.click()
    assert {day, '2026-10-23', '2026-10-24'} == store.vacation_days_between(day, '2026-10-26')
    assert calendar.vacation_info.isVisible() and not calendar.freeze_info.isVisible()
    assert not calendar.freeze_button.isEnabled()
    assert calendar.row_ids == [event_id]
    assert calendar.cards['rate'].value.text() == '—'

    calendar.mail_panel.busy_changed.emit(False)
    assert not calendar.freeze_button.isEnabled()

    def remove_single_day(dialog):
        assert dialog.start.date() == dialog.end.date() == QDate(2026, 10, 22)
        dialog.remove_button.click()
        return dialog.result()

    monkeypatch.setattr(VacationDialog, 'exec', remove_single_day)
    calendar.vacation_button.click()
    assert not store.is_vacation(day) and store.is_vacation('2026-10-23')
    assert store.is_frozen(day) and store.get_event(event_id) == event
    assert calendar.freeze_info.isVisible() and calendar.freeze_button.isEnabled()


@pytest.mark.parametrize('theme', ['light', 'dark'])
@pytest.mark.parametrize('mode', ['day', 'week', 'month'])
def test_vacation_background_takes_priority_over_fixed_plan(window, theme, mode):
    app, calendar = window
    day = date(2026, 10, 22)
    calendar.store.freeze_day(day.isoformat())
    calendar.store.set_vacation(day.isoformat(), day.isoformat())
    apply_theme(theme)
    calendar.set_view(mode)
    app.processEvents()
    board = calendar.calendar
    assert day in board.frozen_days and day in board.vacation_days
    if mode == 'month':
        index = board.days.index(day)
        width, height = board.month.width() / 7, (board.month.height() - 28) / 6
        x, y = int((index % 7 + .9) * width), int(28 + (index // 7 + .85) * height)
        painted = board.month.grab().toImage().pixelColor(x, y)
    else:
        _, left, width = next(column for column in board.time_columns() if column[0] == day)
        painted = board.grid.grab().toImage().pixelColor(int(left + width / 2), 20)
    assert painted == color('vacation_day') != color('frozen_day')
