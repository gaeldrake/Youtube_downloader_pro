#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Ce fichier est identique à main.py, mais avec l'extension .pyw pour éviter la console sous Windows.
import sys
from PySide6.QtWidgets import QApplication
from src.float_window import MainWindow

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("YouTube Downloader Pro")
    app.setOrganizationName("YTDLPro")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
