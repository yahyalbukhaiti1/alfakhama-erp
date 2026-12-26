"""Standalone Windows desktop launcher for الفخامة موبايل.

- Verifies PostgreSQL service is running.
- Starts the local Django server bound to 127.0.0.1:8000 without a console window.
- Prevents duplicate server instances via a port check.
- Opens the app in a dedicated frameless app window (Edge/Chrome --app mode)
  so it works 100% offline without requiring browser tabs or manual commands.
- Leaves all Django source code and PostgreSQL data untouched and maintainable.
"""
import ctypes
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time

BASE_DIR = Path(__file__).resolve().parent.parent
EMBED_PYTHONW = BASE_DIR / 'python_embed' / 'pythonw.exe'
EMBED_PYTHON = BASE_DIR / 'python_embed' / 'python.exe'
VENV_PYTHONW = BASE_DIR / '.venv' / 'Scripts' / 'pythonw.exe'
VENV_PYTHON = BASE_DIR / '.venv' / 'Scripts' / 'python.exe'
MANAGE_PY = BASE_DIR / 'manage.py'
HOST = '127.0.0.1'
PORT = 8000
URL = f'http://{HOST}:{PORT}/'


def _find_python():
    for candidate in (EMBED_PYTHONW, EMBED_PYTHON, VENV_PYTHONW, VENV_PYTHON):
        if candidate.exists():
            return str(candidate)
    return sys.executable


def _show_error(title, text):
    ctypes.windll.user32.MessageBoxW(0, text, title, 0x10)


def _is_port_open(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def _ensure_postgres():
    try:
        subprocess.run(
            ['powershell', '-NoProfile', '-WindowStyle', 'Hidden', '-Command',
             "if ((Get-Service 'postgresql-x64-18' -ErrorAction SilentlyContinue).Status -ne 'Running') { Start-Service 'postgresql-x64-18' -ErrorAction SilentlyContinue }"],
            creationflags=0x08000000,
            timeout=15,
            check=False,
        )
    except Exception:
        pass
    return _is_port_open('127.0.0.1', 5432)


def _find_app_browser():
    candidates = [
        r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
        r'C:\Program Files\Google\Chrome\Application\chrome.exe',
        r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    return shutil.which('msedge') or shutil.which('chrome')


def main():
    if not _ensure_postgres():
        _show_error(
            'الفخامة موبايل',
            'تعذر الاتصال بخدمة PostgreSQL المحلية (المنفذ 5432).\nيرجى التأكد من تشغيل خدمة postgresql-x64-18 ثم المحاولة مرة أخرى.',
        )
        sys.exit(1)

    server_proc = None
    if not _is_port_open(HOST, PORT):
        py_exec = _find_python()
        env = os.environ.copy()
        env.setdefault('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost')
        log_dir = Path(os.environ.get('LOCALAPPDATA', str(BASE_DIR))) / 'AlfakhamaMobile'
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = open(log_dir / 'launcher.log', 'a', encoding='utf-8')
        server_proc = subprocess.Popen(
            [py_exec, str(MANAGE_PY), 'runserver', f'{HOST}:{PORT}', '--noreload'],
            cwd=str(BASE_DIR),
            env=env,
            creationflags=0x08000000,
            stdout=log_file,
            stderr=log_file,
        )
        for _ in range(60):
            if _is_port_open(HOST, PORT):
                break
            if server_proc.poll() is not None:
                break
            time.sleep(0.25)

    if not _is_port_open(HOST, PORT):
        if server_proc:
            server_proc.terminate()
        _show_error('الفخامة موبايل', 'تعذر تشغيل خادم النظام المحلي. يرجى المحاولة مرة أخرى.')
        sys.exit(1)

    browser = _find_app_browser()
    if browser:
        app_proc = subprocess.Popen(
            [browser, f'--app={URL}', '--window-size=1280,800'],
            creationflags=0x08000000,
        )
        app_proc.wait()
        if server_proc:
            server_proc.terminate()
    else:
        import webbrowser
        webbrowser.open(URL)


if __name__ == '__main__':
    main()
