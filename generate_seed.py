#!/usr/bin/env python3
"""Выгрузка справочников из football.db для формы ввода: команды и игроки.

Запуск из папки football-input:
  ../.venv/bin/python3 generate_seed.py
Обновлять после пересборки базы (новые команды/игроки сезона).
"""
import argparse
import json
import os
import sqlite3

PLAYERS_SQL = """
    SELECT p.имя, k.название, p.позиция
    FROM игроки p
    JOIN команды k ON p.команда_id = k.id
    ORDER BY k.название,
             CASE p.позиция WHEN 'ВРТ' THEN 0 WHEN 'ЗАЩ' THEN 1
                            WHEN 'ПЗ' THEN 2 ELSE 3 END,
             p.имя
"""


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=os.path.join(here, "..", "football.db"))
    args = parser.parse_args()

    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    try:
        teams = [r[0] for r in con.execute(
            "SELECT название FROM команды ORDER BY название")]
        players = {}
        for name, team, pos in con.execute(PLAYERS_SQL):
            players.setdefault(team, []).append([name, pos])
    finally:
        con.close()

    for fname, data in (("seed_teams.json", teams),
                        ("seed_players.json", players)):
        out = os.path.join(here, fname)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        print(f"{fname}: {len(data)} записей")


if __name__ == "__main__":
    main()
