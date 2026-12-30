from PyQt5.QtWidgets import QApplication


def open_in_front(window):
    """Show a window above the others, ready to be typed in.

    A tray menu gives no proof that the user asked for the window, so GNOME
    would open it behind. Saying that the user acted just now settles it.
    """
    if QApplication.platformName() == 'xcb':
        from PyQt5.QtX11Extras import QX11Info
        now = QX11Info.getTimestamp()
        QX11Info.setAppTime(now)
        QX11Info.setAppUserTime(now)
    window.showNormal()
    window.raise_()
    window.activateWindow()
