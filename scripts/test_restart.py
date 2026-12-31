"""Open MiniVox through run.py, restart it as the settings window does, then quit.

    python scripts/test_restart.py
"""

import os
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESTART, QUIT = 'restart', 'quit'


def open_then(action):
    """In the child process: the application itself, which acts once it is open."""
    sys.path.insert(0, os.path.join(REPO_ROOT, 'src'))
    from PyQt5.QtCore import QTimer
    from main import MiniVoxApp

    app = MiniVoxApp()
    QTimer.singleShot(1000, app.restart_app if action == RESTART else app.exit_app)
    app.run()


def check():
    sys.path.insert(0, REPO_ROOT)
    import run

    if sys.platform.startswith('linux'):  # GitHub's Linux lacks Qt's screen libraries
        os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    actions, statuses = [RESTART, QUIT], []
    start = subprocess.run

    def start_and_act(_command, **options):
        done = start([sys.executable, '-u', __file__, actions.pop(0)], timeout=60, **options)
        statuses.append(done.returncode)
        return done

    run.subprocess.run = start_and_act
    run.run()
    assert statuses == [run.RESTART_STATUS, 0], statuses
    print('Restarting works.')


if __name__ == '__main__':
    if sys.argv[1:]:
        open_then(sys.argv[1])
    else:
        check()
