"""
Python RPA ツール - エントリポイント
"""

import flet as ft
from gui_app import RPAFletApp


def main(page: ft.Page):
    RPAFletApp(page)


if __name__ == "__main__":
    ft.run(main)