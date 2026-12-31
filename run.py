"""Start MiniVox, and start it again when it asks for it, after a change of settings."""

import os
import subprocess
import sys

APP_DIR = os.path.dirname(os.path.abspath(__file__))
RESTART_STATUS = 75  # as in src/main.py
ALREADY_EXISTS = 183


def only_one():
    """False when MiniVox already runs. On Linux, minivox.sh checks it."""
    if sys.platform != 'win32':
        return True
    import ctypes
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateMutexW(None, False, 'MiniVox')  # held until this process ends
    if ctypes.get_last_error() != ALREADY_EXISTS:
        return True
    ctypes.windll.user32.MessageBoxW(None, 'MiniVox: already running / déjà ouvert', 'MiniVox', 0)
    return False


def run():
    os.chdir(APP_DIR)
    from dotenv import load_dotenv
    load_dotenv()
    command = [sys.executable, '-X', 'utf8', os.path.join('src', 'main.py')]
    if sys.stdout:
        print('Starting MiniVox...', flush=True)
        while subprocess.run(command).returncode == RESTART_STATUS:
            pass
        return
    # Without a console, what MiniVox says goes to a file, kept until the next start.
    with open('minivox.log', 'w', encoding='utf-8') as log:
        command.insert(1, '-u')
        while subprocess.run(command, stdout=log, stderr=log).returncode == RESTART_STATUS:
            pass


if __name__ == '__main__' and only_one():
    run()
