"""
main.py
Entry point for the Image Cropper & Downloader application.
"""
import sys
from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtCore    import Qt

from startup_dialog import StartupDialog
from main_window    import MainWindow


def main():
    # Enable crisp rendering on high-DPI screens
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps,    True)

    app = QApplication(sys.argv)
    app.setStyle('Fusion')

    # ── Startup: collect CSV + save-folder ────────────────────────────────────
    dialog = StartupDialog()
    if dialog.exec_() != 1:   # 1 = QDialog.Accepted
        sys.exit(0)

    if not dialog.csv_path or not dialog.save_folder:
        sys.exit(0)

    # ── Validate CSV ──────────────────────────────────────────────────────────
    from csv_manager import CSVManager
    mgr = CSVManager(dialog.csv_path)
    if not mgr.urls:
        QMessageBox.warning(
            None,
            'Empty CSV',
            'No image URLs were found in the selected CSV file.\n'
            'Please check the file and try again.',
        )
        sys.exit(0)

    # ── Launch main window ────────────────────────────────────────────────────
    window = MainWindow(dialog.csv_path, dialog.save_folder)
    window.showMaximized()

    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
