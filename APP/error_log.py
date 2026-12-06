"""Short error codes and one readable error file for support requests.

Every recorded problem gets a code such as ``ALM-S-131502`` (area + time).
The same code appears in the window and in ``Protokolle/fehler.log`` with
the full technical details, so a user only has to send the code.
"""
from __future__ import annotations
import datetime as dt
import sys
import threading
import traceback

AREAS = {
    'UI': 'Anzeige / Fenster',
    'TK': 'Fenster-Ereignis',
    'THREAD': 'Hintergrundaufgabe',
    'SCAN': 'Scan-Ablauf',
    'INDEX': 'Datenbankaufbau',
    'setup': 'Set vorbereiten / Download',
    'A': 'Lokaler Abgleich (offline)',
    'B': 'Lokaler Abgleich · Tempo-Varianten',
    'M': 'Shazam',
    'S': 'ShazamIO',
    'G': 'Google',
    'KI': 'KI-Nachprüfung',
    'E': 'Tracklist speichern',
}
_lock = threading.Lock()
_last = {}


def _logs():
    import audio_core as C
    return C.LOGS


def record(area: str, message: str, exc: BaseException | None = None, details: str = '') -> str:
    """Write one entry and return its code. Never raises."""
    now = dt.datetime.now()
    code = f'ALM-{area}-{now:%H%M%S}'
    try:
        stack = ''
        if exc is not None:
            stack = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        text = (f'[{now:%Y-%m-%d %H:%M:%S}] {code} · {AREAS.get(area, area)}\n'
                f'  {message}\n' + (f'  {details}\n' if details else '') +
                (''.join('  ' + line + '\n' for line in stack.rstrip().splitlines()) if stack else '') + '\n')
        with _lock:
            # The same failure reported repeatedly in one second is written once.
            key = (area, message)
            if _last.get(key) == code:
                return code
            _last[key] = code
            folder = _logs()
            folder.mkdir(parents=True, exist_ok=True)
            with (folder / 'fehler.log').open('a', encoding='utf-8') as stream:
                stream.write(text)
        try:
            sys.stderr.write(text)
            sys.stderr.flush()
        except Exception:
            pass
    except Exception:
        pass
    return code


def install(root=None):
    """Record otherwise silent errors from threads and Tk callbacks."""
    previous_thread_hook = threading.excepthook

    def thread_hook(args):
        if args.exc_type is not SystemExit:
            name = getattr(args.thread, 'name', '?')
            record('THREAD', f'Unbehandelter Fehler im Hintergrund-Thread {name}', args.exc_value)
        previous_thread_hook(args)
    threading.excepthook = thread_hook

    previous_hook = sys.excepthook

    def main_hook(exc_type, exc, tb):
        record('UI', 'Unbehandelter Programmfehler', exc)
        previous_hook(exc_type, exc, tb)
    sys.excepthook = main_hook

    if root is not None:
        def callback_error(exc_type, exc, tb):
            record('TK', 'Fehler in einer Fenster-Aktion', exc)
        root.report_callback_exception = callback_error
