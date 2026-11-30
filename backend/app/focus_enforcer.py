"""Reversible user-mode Windows process limiter used only by explicit focus schedules.

This module never terminates protected shell, system, recovery, security or task-manager
processes. Enforcement is inert off Windows and can be disabled with the emergency stop.
"""
import os
import threading
import time
from datetime import datetime
from pathlib import Path

PROTECTED = {
    'system', 'system idle process', 'registry', 'smss.exe', 'csrss.exe',
    'wininit.exe', 'winlogon.exe', 'services.exe', 'lsass.exe', 'svchost.exe',
    'fontdrvhost.exe', 'dwm.exe', 'explorer.exe', 'taskmgr.exe', 'sihost.exe',
    'ctfmon.exe', 'runtimebroker.exe', 'securityhealthservice.exe',
    'msmpeng.exe', 'nissrv.exe', 'searchhost.exe', 'startmenuexperiencehost.exe',
    'lockapp.exe', 'focusflow.exe'
}


def safe_process_name(value):
    return Path((value or '').strip().replace('\\', '/')).name.lower()


def is_protected(value):
    name = safe_process_name(value)
    return not name or name in PROTECTED or name in {'python.exe', 'pythonw.exe'}


def windows_processes():
    if os.name != 'nt':
        return []
    try:
        import psutil
        found = {}
        for p in psutil.process_iter(['name', 'exe']):
            try:
                name = p.info.get('name') or ''
                exe = p.info.get('exe') or ''
                if name and not is_protected(name):
                    found[(name.lower(), exe.lower())] = {'name': name, 'exe_path': exe}
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return sorted(found.values(), key=lambda x: x['name'].casefold())
    except ImportError:
        return []


def terminate_user_processes(app_entries):
    """Close only matching, explicitly selected user processes; report safe skips."""
    if os.name != 'nt':
        return {'supported': False, 'closed': 0, 'skipped': list(app_entries)}
    import psutil
    targets = {os.path.normcase(os.path.abspath(x['exe_path'])) for x in app_entries if x.get('exe_path') and not is_protected(x['process_name'])}
    closed = 0
    skipped = []
    for proc in psutil.process_iter(['name','exe']):
        try:
            name = safe_process_name(proc.info.get('name'))
            exe = os.path.normcase(os.path.abspath(proc.info.get('exe') or ''))
            if exe in targets and not is_protected(name):
                proc.terminate()
                try:
                    proc.wait(timeout=0.7)
                except psutil.TimeoutExpired:
                    proc.kill()
                closed += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return {'supported': True, 'closed': closed, 'skipped': skipped}


def app_catalog():
    return windows_processes()


class FocusEnforcer:
    def __init__(self, database_path, sound_callback=None):
        self.database_path = str(database_path)
        self.sound_callback = sound_callback
        self.enabled = False
        self.stop_event = threading.Event()
        self.thread = None
        self.last_enforced = 0.0

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._loop, name='FocusFlowSchedule', daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(timeout=2)
        self.thread = None
        self.enabled = False

    def _loop(self):
        while not self.stop_event.wait(2):
            try:
                self.tick()
            except Exception:
                # Scheduler failures must never crash the local API or block recovery UI.
                continue

    def tick(self, now=None):
        """Apply due tasks on the machine's local Windows clock; testable on other OSes."""
        import sqlite3
        now = now or datetime.now()
        db = sqlite3.connect(self.database_path, timeout=2)
        db.row_factory = sqlite3.Row
        try:
            key_date = now.strftime('%Y-%m-%d')
            key_time = now.strftime('%H:%M')
            tasks = db.execute("SELECT * FROM tasks WHERE due_date=? AND start_time IS NOT NULL AND end_time IS NOT NULL AND status='open'", (key_date,)).fetchall()
            active = [t for t in tasks if t['start_time'] <= key_time < t['end_time']]
            session = db.execute("SELECT t.* FROM focus_sessions f JOIN tasks t ON t.id=f.task_id WHERE f.status='running' AND t.status='open' ORDER BY f.id DESC LIMIT 1").fetchone()
            if session and session not in active: active.append(session)
            if self.enabled and active and time.monotonic() - self.last_enforced >= 2:
                rule_rows = db.execute("SELECT process_name,exe_path FROM restricted_apps WHERE enabled=1").fetchall()
                selected = [dict(r) for r in rule_rows if not is_protected(r['process_name'])]
                if selected and os.name == 'nt': terminate_user_processes(selected)
                self.last_enforced = time.monotonic()
            return {'enabled': self.enabled, 'active_task_ids': [t['id'] for t in active], 'local_time': now.isoformat(timespec='minutes')}
        finally:
            db.close()

