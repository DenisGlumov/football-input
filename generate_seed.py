#!/usr/bin/env python3
"""Выгрузка справочника команд из football.db для автокомплита формы ввода.

Запуск из папки football-input:
  ../.venv/bin/python3 generate_seed.py
Обновлять после появления в базе новых команд (build_football_db.py → rebuild).
"""
import argparse
import json
import os
import sqlite3


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=os.path.join(here, "..", "football.db"))
    args = parser.parse_args()

    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    try:
        teams = [r[0] for r in con.execute(
            "SELECT название FROM команды ORDER BY название")]
    finally:
        con.close()

    out = os.path.join(here, "seed_teams.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(teams, f, ensure_ascii=False, indent=1)
    print(f"{len(teams)} команд -> {out}")


if __name__ == "__main__":
    main()
