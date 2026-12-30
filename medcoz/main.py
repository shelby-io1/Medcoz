import sys

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from medcoz.core.database import DatabaseManager
from medcoz.services.auth_service import AuthService
from medcoz.ui.dialogs import LoginDialog, SetupDialog
from medcoz.ui.logo import create_medcoz_icon
from medcoz.ui.main_window import MainWindow
from medcoz.ui.theme import build_app_stylesheet


def _build_light_palette() -> QPalette:
    """Force a crisp Clinical Pine & Mineral Mist light palette across Windows Dark Mode."""
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor("#F3F6F5"))
    pal.setColor(QPalette.ColorRole.WindowText, QColor("#132220"))
    pal.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#EDF2F0"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#132220"))
    pal.setColor(QPalette.ColorRole.Text, QColor("#132220"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#6F8480"))
    pal.setColor(QPalette.ColorRole.Button, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor("#132220"))
    pal.setColor(QPalette.ColorRole.BrightText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor("#0F4C45"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.Link, QColor("#0F4C45"))
    return pal


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(_build_light_palette())
    app.setApplicationName("Medcoz")
    app.setWindowIcon(create_medcoz_icon(64))
    app.setStyleSheet(build_app_stylesheet())

    db = DatabaseManager()
    auth = AuthService(db)
    active_window: list[MainWindow] = []

    def _launch_session() -> None:
        if not auth.is_initialized():
            setup = SetupDialog(auth)
            if not setup.exec() or setup.result_pharmacy is None or setup.result_owner is None:
                app.quit()
                return
            pharmacy = setup.result_pharmacy
            user = setup.result_owner
        else:
            login = LoginDialog(auth)
            if not login.exec() or login.authenticated_user is None:
                app.quit()
                return
            loaded_pharmacy = auth.get_pharmacy()
            if loaded_pharmacy is None:
                app.quit()
                return
            pharmacy = loaded_pharmacy
            user = login.authenticated_user

        win = MainWindow(db=db, pharmacy=pharmacy, actor=user, on_switch_user=_launch_session)
        active_window.clear()
        active_window.append(win)
        win.show()

    _launch_session()
    exit_code = app.exec()
    db.close()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
