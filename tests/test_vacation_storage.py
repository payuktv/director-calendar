from contextlib import closing
import json
import sqlite3

import pytest

from director_control.backups import create_backup, restore_backup, validate_database
from director_control.database_guard import SCHEMA_VERSION
from director_control.storage import Store
from tests.helpers import seed_event


def test_vacation_range_is_inclusive_and_audited_only_when_it_changes(tmp_path):
    store = Store(tmp_path / 'calendar.db')
    assert store.set_vacation('2028-02-28', '2028-03-01') == 3
    assert store.set_vacation('2028-02-29', '2028-03-01') == 0
    assert store.vacation_days_between('2028-02-27', '2028-03-01') == {'2028-02-28', '2028-02-29'}
    assert store.is_vacation('2028-03-01')
    assert store.set_vacation('2028-02-29', '2028-02-29', active=False) == 1
    assert store.set_vacation('2028-02-29', '2028-02-29', active=False) == 0

    store = Store(store.path)
    assert store.vacation_days_between('2028-02-01', '2028-03-02') == {'2028-02-28', '2028-03-01'}
    removed, added = store.audit_log()
    assert removed['action'] == 'Отметка об отпуске снята'
    assert added['action'] == 'Отпуск отмечен'
    assert json.loads(removed['details'])['vacation_days'] == 1
    assert json.loads(added['details']) == {
        'vacation_start': '2028-02-28', 'vacation_end': '2028-03-01', 'vacation_days': 3,
    }


@pytest.mark.parametrize('start,end', [
    ('2028-03-02', '2028-02-29'), ('2028-02-30', '2028-03-02'), ('2028-01-01', '2100-01-01'),
])
def test_invalid_vacation_range_leaves_dates_and_audit_unchanged(tmp_path, start, end):
    store = Store(tmp_path / 'calendar.db')
    with pytest.raises(ValueError):
        store.set_vacation(start, end)
    assert not store.vacation_days_between('0001-01-01', '9999-12-31')
    assert not store.audit_log()


def test_vacation_temporarily_excludes_plan_and_retains_events_and_fact(tmp_path):
    day, next_day = '2028-02-29', '2028-03-01'
    store = Store(tmp_path / 'calendar.db')
    event_id = seed_event(store, 'Обсуждение', 'Работа', day + 'T10:00:00', day + 'T11:00:00')
    store.freeze_day(day)
    store.update_event(event_id, status='done', actual_start=day + 'T10:00:00', actual_end=day + 'T10:40:00')
    saved_event = store.get_event(event_id)
    assert store.set_vacation(day, next_day) == 2
    summary = store.day_summary(day)
    assert summary['vacation'] and summary['total'] == 1
    assert summary['planned'] == summary['done'] == summary['unplanned'] == 0 and summary['percent'] is None
    assert store.category_totals(day) == [('Работа', 0, 40)]
    assert store.is_frozen(day) and store.get_event(event_id) == saved_event
    with pytest.raises(ValueError, match='отпуск'):
        store.freeze_day(next_day)
    assert not store.is_frozen(next_day)
    store.set_vacation(day, next_day, active=False)
    assert store.day_summary(day)['percent'] == 100
    assert store.category_totals(day) == [('Работа', 60, 40)]
    store.freeze_day(next_day)


def test_schema4_copy_is_migrated_with_a_verified_preupgrade_backup(tmp_path):
    day = '2028-02-29'
    store = Store(tmp_path / 'calendar.db')
    event_id = seed_event(store, 'Обсуждение', 'Работа', day + 'T10:00:00', day + 'T11:00:00')
    store.freeze_day(day)
    with store._connect() as con:
        con.execute('DROP TABLE day_vacations')
        con.execute('PRAGMA user_version=4')
    assert validate_database(store.path) == 4

    migrated = Store(store.path)
    assert validate_database(migrated.path) == SCHEMA_VERSION
    assert migrated.is_frozen(day) and not migrated.is_vacation(day)
    assert migrated.get_event(event_id).baseline_start == day + 'T10:00:00'
    saved = next((tmp_path / 'backups').glob('backup-*.db'))
    assert validate_database(saved) == 4
    migrated.set_vacation(day, day)
    restore_backup(migrated, saved)
    assert validate_database(migrated.path) == SCHEMA_VERSION
    assert migrated.is_frozen(day) and not migrated.is_vacation(day)


def test_vacation_days_survive_restore_and_invalid_dates_are_rejected_before_replacement(tmp_path):
    day = '2028-02-29'
    store = Store(tmp_path / 'calendar.db')
    store.set_vacation(day, day)
    saved = create_backup(store)
    store.set_vacation(day, day, active=False)
    restore_backup(store, saved)
    assert store.is_vacation(day)
    with closing(sqlite3.connect(saved)) as con, con:
        con.execute("UPDATE day_vacations SET day='2028-02-30'")
    with pytest.raises(ValueError, match='некорректные записи'):
        restore_backup(store, saved)
    assert store.is_vacation(day)
