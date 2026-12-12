# Футбол — ввод матчей с телефона

Мини-приложение (Streamlit) для фиксации матчей Дениса—Димы сразу после игры:
команды сторон, счёт и фото протокола. Счёт пишется руками по явному выбору
«Команда Дениса» / «Команда Димы» — в базе команда Дениса всегда первая
(команда 1). Порядок команд на скрине протокола может быть любым: верить
форме, не скрину. Вся статистика (голы, пасы, сейвы, рейтинги, звёзды)
разбирается с фото позже, при внесении сезона в `build_football_db.py`.

Данные складываются в приватный GitHub-репо (`draft.json` + `photos/`) —
приложение работает онлайн, компьютер включать не нужно.

## Структура

- `input_app.py` — приложение: страницы «Ввод матча» и «Матчи сезона»
  (список, промежуточная таблица 3/1/0, добавление фото, удаление);
- `storage.py` — хранилище: GitHub contents API (`GH_TOKEN` + `DATA_REPO`)
  либо локальная папка `data/` (если секретов нет);
- `generate_seed.py` — обновляет `seed_teams.json` (команды) из `football.db`;
- `tests/` — смоук-тесты (`AppTest`), запуск: `../.venv/bin/python3 tests/test_app.py`.

## Локальный запуск

```bash
cd ~/.zcode/workspace/default/football-input
../.venv/bin/streamlit run input_app.py --server.port 8502
```

Без секретов пишет в `data/` (в git не попадает). Пароль —
`.streamlit/secrets.toml` (`APP_PASSWORD`).

## Деплой на Streamlit Community Cloud

1. **github.com → создать два приватных репозитория:**
   - `football-input` — этот код;
   - `football-input-data` — с галкой «Add a README» (нужен начальный коммит),
     здесь появятся `draft.json` и `photos/`.
2. **Запушить код** в `football-input` (из этой папки):
   ```bash
   git remote add origin git@github.com:<user>/football-input.git
   git push -u origin main
   ```
3. **share.streamlit.io** → Sign in with GitHub → Create app →
   Deploy a public app from GitHub → выбрать `football-input`,
   main file `input_app.py` → Deploy.
4. **App Settings → Secrets:**
   ```toml
   APP_PASSWORD = "придуманный пароль"
   GH_TOKEN = "github_pat_…"
   DATA_REPO = "<user>/football-input-data"
   ```
   Токен: GitHub → Settings → Developer settings → Fine-grained personal
   access token → только `football-input-data`, permission **Contents:
   Read and write**. Каждый ввод матча = коммит в data-репо (история
   сохраняется), приложение при этом не пересобирается.
5. **Проверка с телефона:** открыть ссылку, ввести пароль, сохранить матч
   с фото — в `football-input-data` появятся коммит и картинка.

## Вход и группы

- Пароль спрашивается раз: после входа в ссылке появляется токен `?k=…`,
  и обновление страницы / переподключение больше не сбрасывают вход.
  Ссылку с токеном удобно сохранить в закладки телефона (это «ключ» от
  формы — не пересылать посторонним).
- Для турниров типов «группа» и «ЛЧ» в поле «Группа или стадия плей-офф»
  выбирается группа («группа A», «группа B»…) или раунд (1/2, финал…).
  Значение пишется в `stage` как в базе; на странице «Матчи сезона»
  таблица строится отдельно по каждой группе, плей-офф — карточками.

## Обновление справочника команд

После появления новых команд в базе:
```bash
../.venv/bin/python3 generate_seed.py   # обновит seed_teams.json
git add seed_teams.json && git commit -m "seed: новые команды" && git push
```

## Воркфлоу сезона

1. Матчи заносятся с телефона в черновик (фото можно прикрепить позже).
2. Когда сезон доигран — сказать агенту «внеси сезон N»: он клонирует
   `football-input-data`, разбирает фото (голы/пасы/сейвы/рейтинги/звёзды),
   задаёт вопросы по неоднозначностям (новые игроки, позиции), вставляет
   `SEASON_N` в `build_football_db.py`, пересобирает базу и обновляет APK
   по правилам `~/.zcode/skills/football-stats/SKILL.md`.
