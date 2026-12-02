"""Обёртка для AppTest: страница «Ввод матча» без пароля."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import input_app

input_app.check_password = lambda: None
input_app.page_input()
