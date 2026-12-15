"""Punkt wejścia przeglądarki mapy topograficznej BDOT10k."""
import sys

from PyQt6.QtWidgets import QApplication

from bdot.ui import Aplikacja


def main():
    app = QApplication(sys.argv)
    start_path = sys.argv[1] if len(sys.argv) > 1 else None
    okno = Aplikacja(sciezka_startowa=start_path)
    okno.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
