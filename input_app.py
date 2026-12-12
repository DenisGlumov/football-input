"""Форма ввода футбольных матчей с телефона.

Минимум ручного ввода: команды сторон, счёт, фото протокола. Счёт пишется
руками — порядок команд в матче не обязан совпадать с порядком в игре,
поэтому стороны явно подписаны: слева команда Дениса, справа Димы (как в базе).
Вся остальная статистика (голы, пасы, сейвы, рейтинги, звёзды) разбирается
с фото позже, при внесении сезона в build_football_db.py.

Матчи складываются в облачный черновик (см. storage.py): приватный GitHub-репо
(draft.json + photos/) или локальную папку data/ — локально, без секретов.

Локальный запуск:
  ../.venv/bin/streamlit run input_app.py --server.port 8502
"""
import hashlib
import io
import json
import os
import uuid
from datetime import datetime

import pandas as pd
import streamlit as st
from PIL import Image, ImageOps

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

from storage import make_storage

st.set_page_config(page_title="Футбол — ввод матчей", page_icon="⚽",
                   layout="centered")

KINDS = ("группа", "кубок", "ЛЧ", "переходной")
STAGES = ("", "1/8", "1/4", "1/2", "финал", "матч за 3-е место",
          "раунд 1", "раунд 2", "раунд 3",
          "группа 1", "группа 2", "группа 3", "группа 4")
# Для «группа»/«ЛЧ»: буквы групп (как в базе: stage="группа A") + плей-офф.
GROUP_LETTERS = ("A", "B", "C", "D", "E", "F", "G", "H")
GROUP_STAGES = tuple(f"группа {g}" for g in GROUP_LETTERS)
PLAYOFF_STAGES = ("1/8", "1/4", "1/2", "финал", "матч за 3-е место")
STAGE_OTHER = "другая…"
PHOTO_TYPES = ["jpg", "jpeg", "png", "webp", "heic", "heif"]
MAX_SIDE = 1600  # длинная сторона сжатого фото, px
JPEG_QUALITY = 80

NEW_SEASON = "＋ новый сезон"
NEW_TOUR = "＋ новый турнир"
NEW_TEAM = "＋ новая команда"


# ---------- данные ----------

@st.cache_resource
def storage():
    return make_storage()


@st.cache_resource
def teams_list():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "seed_teams.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@st.cache_data(ttl=30)
def _draft_cached():
    return storage().load_draft()


@st.cache_data(ttl=120)
def photo_bytes(path):
    return storage().get_photo(path)


def load_draft():
    return _draft_cached()


def save_and_invalidate(draft):
    """Сохранить черновик и сбросить кэши, чтобы страницы увидели свежие данные."""
    storage().save_draft(draft)
    _draft_cached.clear()
    photo_bytes.clear()


# ---------- доступ ----------

def app_password():
    try:
        pwd = st.secrets.get("APP_PASSWORD")
    except Exception:
        pwd = None
    return pwd or os.environ.get("APP_PASSWORD")


def auth_token():
    """Токен входа из пароля — живёт в ссылке и переживает обновление."""
    pwd = app_password() or ""
    return hashlib.sha256(("football-input:" + pwd).encode()).hexdigest()[:16]


def check_password():
    if st.session_state.get("auth_ok"):
        return
    pwd = app_password()
    if not pwd:
        st.error("Не задан APP_PASSWORD — добавьте его в secrets "
                 "(локально — .streamlit/secrets.toml).")
        st.stop()
    # Вход по токену в ссылке (?k=…): после первого входа ссылка остаётся
    # с токеном, и обновление страницы/переподключение больше не просят пароль.
    if st.query_params.get("k") == auth_token():
        st.session_state.auth_ok = True
        return
    st.markdown("Введите пароль для доступа к черновику матчей.")
    entered = st.text_input("Пароль", type="password", key="pwd_input")
    if st.button("Войти", type="primary", key="btn_login"):
        if entered == pwd:
            st.session_state.auth_ok = True
            st.query_params["k"] = auth_token()
            st.rerun()
        else:
            st.error("Неверный пароль")
    st.stop()


# ---------- фото ----------

def compress_photo(upload) -> bytes:
    """Ориентация по EXIF, длинная сторона ≤ MAX_SIDE, JPEG."""
    img = Image.open(upload)
    img = ImageOps.exif_transpose(img)
    if img.mode != "RGB":
        img = img.convert("RGB")
    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=JPEG_QUALITY)
    return buf.getvalue()


# ---------- виджеты ввода ----------

def team_select(label, key):
    sel = st.selectbox(label, teams_list() + [NEW_TEAM], key=key)
    if sel == NEW_TEAM:
        return st.text_input("Название новой команды", key=key + "_new").strip()
    return sel


def stage_input(kind):
    """Стадия/группа. Для «группа» и «ЛЧ» — выбор группы (A–H, как в базе)
    или раунда плей-офф; для «кубок» и «переходной» — прежний список."""
    if kind in ("группа", "ЛЧ"):
        sel = st.selectbox(
            "Группа или стадия плей-офф",
            list(GROUP_STAGES) + list(PLAYOFF_STAGES) + [STAGE_OTHER],
            key="in_stage", help="Групповой матч — выберите его группу "
            "(«группа A», «группа B»…); плей-офф — раунд (1/2, финал…).")
        if sel == STAGE_OTHER:
            return st.text_input("Стадия (свой вариант)",
                                 key="in_stage_new").strip() or None
        return sel
    sel = st.selectbox("Стадия (кубки и плей-офф)", list(STAGES) + [STAGE_OTHER],
                       key="in_stage",
                       format_func=lambda s: s or "— (группа)")
    if sel == STAGE_OTHER:
        return st.text_input("Стадия (свой вариант)", key="in_stage_new").strip()
    return sel or None


def pens_input(g1, g2):
    """(итог, pens1, pens2) для равного счёта; (None, None, None) иначе."""
    if g1 != g2:
        return None, None, None
    mode = st.radio("Пенальти (счёт равный)",
                    ("не было", "победитель в серии — счёт не пишется",
                     "серия со счётом"), key="in_pens")
    if mode == "победитель в серии — счёт не пишется":
        win = st.radio("Победитель серии", ("Денис", "Дима"), horizontal=True,
                       key="in_pens_win")
        return ("1" if win == "Денис" else "2"), None, None
    if mode == "серия со счётом":
        p1, p2 = st.columns(2)
        pens1 = int(p1.number_input("Серия: голы Дениса", 0, 50, key="in_pens1"))
        pens2 = int(p2.number_input("Серия: голы Димы", 0, 50, key="in_pens2"))
        return None, pens1, pens2
    return None, None, None


# ---------- страница «Ввод матча» ----------

def page_input():
    flash = st.session_state.pop("flash", None)
    if flash:
        st.success(flash)
    st.header("Ввод матча")
    st.caption("Статистика (голы/пасы/рейтинги) разбирается с фото позже. "
               "На скрине протокола команды могут стоять в любом порядке — "
               "верьте выбору в форме, не скрину: в базе команда Дениса "
               "всегда первая.")

    draft = load_draft()
    seasons = sorted({m["season"] for m in draft["matches"]})
    season_sel = st.selectbox("Сезон", seasons + [NEW_SEASON], key="in_season")
    if season_sel == NEW_SEASON:
        season = st.text_input("Название сезона", key="in_season_new",
                               placeholder="24 сезон").strip()
    else:
        season = season_sel

    tour_existing = None
    if season_sel != NEW_SEASON:
        tours = sorted({m["tournament"] for m in draft["matches"]
                        if m["season"] == season})
        tour_sel = st.selectbox("Турнир", tours + [NEW_TOUR], key="in_tour")
        if tour_sel != NEW_TOUR:
            tour_existing = tour_sel
            tournament = tour_sel
        else:
            tournament = st.text_input("Название турнира", key="in_tour_new",
                                       placeholder="Группа A 1").strip()
    else:
        tournament = st.text_input("Название турнира", key="in_tour_new",
                                   placeholder="Группа A 1").strip()

    kind = KINDS[0]
    if tour_existing:  # тип существующего турнира — фиксированный
        kind = next((m["kind"] for m in draft["matches"]
                     if m["tournament"] == tour_existing), KINDS[0])
    kind_sel = st.selectbox("Тип турнира", KINDS, key="in_kind",
                            disabled=bool(tour_existing),
                            index=KINDS.index(kind))
    if not tour_existing:
        kind = kind_sel  # для нового турнира тип выбирает пользователь

    t1 = team_select("Команда Дениса", "in_t1")
    t2 = team_select("Команда Димы", "in_t2")

    c1, c2 = st.columns(2)
    g1 = int(c1.number_input("Голы Дениса", 0, 50, key="in_g1"))
    g2 = int(c2.number_input("Голы Димы", 0, 50, key="in_g2"))

    итог, pens1, pens2 = pens_input(g1, g2)
    stage = stage_input(kind)
    note = st.text_area(
        "Примечание (можно бросить текстом: «голы: Холанд, Сульшер — автогол»)",
        key="in_note").strip() or None
    uploads = st.file_uploader("Фото протокола (можно несколько, можно позже)",
                               accept_multiple_files=True, type=PHOTO_TYPES,
                               key="in_photos")

    if st.button("Сохранить матч", type="primary", width="stretch",
                 key="btn_save"):
        errors = []
        if season_sel == NEW_SEASON and not season:
            errors.append("Введите название сезона")
        if not tour_existing and not tournament:
            errors.append("Введите название турнира")
        if not t1:
            errors.append("Выберите команду Дениса")
        if not t2:
            errors.append("Выберите команду Димы")
        if t1 and t2 and t1 == t2:
            errors.append("Команды должны быть разными")
        if (итог is not None or pens1 is not None) and g1 != g2:
            errors.append("Пенальти возможны только при равном счёте")
        if pens1 is not None and pens1 == pens2:
            errors.append("Счёт серии не может быть равным")
        if errors:
            st.error("\n".join("· " + e for e in errors))
            return
        mid = uuid.uuid4().hex[:8]
        photos = []
        try:
            with st.spinner("Сохраняю…"):
                for i, up in enumerate(uploads or [], 1):
                    try:
                        data = compress_photo(up)
                    except Exception as e:
                        st.error(f"Не удалось обработать фото {up.name}: {e}")
                        return
                    path = f"photos/{mid}_{i}.jpg"
                    storage().put_photo(path, data)
                    photos.append(path)
                draft["matches"].append({
                    "id": mid,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                    "season": season, "tournament": tournament, "kind": kind,
                    "stage": stage, "t1": t1, "t2": t2, "g1": g1, "g2": g2,
                    "итог": итог, "pens1": pens1, "pens2": pens2,
                    "note": note, "photos": photos,
                })
                save_and_invalidate(draft)
        except Exception as e:
            st.error(f"Не удалось сохранить (проверьте интернет и "
                     f"повторите): {e}")
            return
        st.toast(f"Сохранено: {t1} {g1}:{g2} {t2}", icon="✅")
        st.session_state["flash"] = (
            f"Сохранено: {t1} {g1}:{g2} {t2}"
            + (f" · {stage}" if stage else "")
            + (f" · фото: {len(photos)}" if photos else " · без фото"))
        for k in [k for k in st.session_state if k.startswith("in_")]:
            del st.session_state[k]
        st.rerun()


# ---------- страница «Матчи сезона» ----------

def standings_table(matches):
    """Промежуточная таблица: очки 3/1/0, сортировка Очки→Разница→Забито."""
    rows = {}

    def row(t):
        return rows.setdefault(t, {"Команда": t, "И": 0, "В": 0, "Н": 0, "П": 0,
                                   "Забито": 0, "Пропущено": 0, "Очки": 0})

    for m in matches:
        a, b = row(m["t1"]), row(m["t2"])
        a["И"] += 1
        b["И"] += 1
        a["Забито"] += m["g1"]
        a["Пропущено"] += m["g2"]
        b["Забито"] += m["g2"]
        b["Пропущено"] += m["g1"]
        if m["g1"] > m["g2"]:
            a["В"] += 1
            b["П"] += 1
            a["Очки"] += 3
        elif m["g1"] < m["g2"]:
            b["В"] += 1
            a["П"] += 1
            b["Очки"] += 3
        else:
            a["Н"] += 1
            b["Н"] += 1
            a["Очки"] += 1
            b["Очки"] += 1
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(list(rows.values()))
    df["Разница"] = df["Забито"] - df["Пропущено"]
    cols = ["Команда", "И", "В", "Н", "П", "Забито", "Пропущено", "Разница",
            "Очки"]
    return (df[cols].sort_values(["Очки", "Разница", "Забито"],
                                 ascending=False).reset_index(drop=True))


def match_card(m, draft):
    title = f"{m['t1']} {m['g1']}:{m['g2']} {m['t2']}"
    if m.get("итог"):
        title += f" · пенальти → {'Денис' if m['итог'] == '1' else 'Дима'}"
    elif m.get("pens1") is not None:
        title += f" · серия {m['pens1']}:{m['pens2']}"
    with st.expander(title):
        meta = [x for x in (m["season"], m["tournament"], m.get("stage"),
                            m["created_at"]) if x]
        st.caption(" · ".join(str(x) for x in meta))
        if m.get("note"):
            st.markdown(f"📝 {m['note']}")
        if m["photos"]:
            cols = st.columns(min(3, len(m["photos"])))
            for i, p in enumerate(m["photos"]):
                try:
                    cols[i % 3].image(photo_bytes(p), width="stretch")
                except Exception as e:
                    cols[i % 3].caption(f"фото недоступно: {e}")
        new_up = st.file_uploader("Добавить фото", accept_multiple_files=True,
                                  type=PHOTO_TYPES, key=f"up_{m['id']}")
        c1, c2 = st.columns(2)
        if c1.button("Прикрепить фото", key=f"upbtn_{m['id']}"):
            if not new_up:
                st.warning("Сначала выберите фото")
            else:
                try:
                    with st.spinner("Сохраняю фото…"):
                        for i, up in enumerate(new_up, len(m["photos"]) + 1):
                            path = f"photos/{m['id']}_{i}.jpg"
                            storage().put_photo(path, compress_photo(up))
                            m["photos"].append(path)
                        save_and_invalidate(draft)
                except Exception as e:
                    st.error(f"Не удалось сохранить фото: {e}")
                    return
                st.toast(f"Фото добавлено: {len(new_up)} шт.", icon="✅")
                st.session_state["flash"] = (f"Фото добавлено к матчу "
                                             f"{m['t1']} {m['g1']}:{m['g2']} "
                                             f"{m['t2']}: {len(new_up)} шт.")
                st.rerun()
        st.divider()
        st.markdown("**Удалить матч**")
        confirm = st.checkbox("Подтверждаю удаление", key=f"del_{m['id']}")
        if st.button("Удалить", key=f"delbtn_{m['id']}", disabled=not confirm):
            for p in m["photos"]:
                storage().delete_photo(p)
            draft["matches"] = [x for x in draft["matches"]
                                if x["id"] != m["id"]]
            save_and_invalidate(draft)
            st.session_state["flash"] = (f"Матч удалён: {m['t1']} "
                                         f"{m['g1']}:{m['g2']} {m['t2']}")
            st.rerun()


def show_standings(sel, kind):
    """Таблица(ы): для «группа»/«ЛЧ» — по каждой группе отдельно;
    матчи плей-офф в таблицы не попадают (видны карточками ниже)."""
    if kind not in ("группа", "ЛЧ"):
        return
    playoff = [m for m in sel if m.get("stage") in PLAYOFF_STAGES]
    group_ms = [m for m in sel if m not in playoff]
    by_group = {}
    for m in group_ms:
        by_group.setdefault(m.get("stage"), []).append(m)
    if len(by_group) <= 1 and None in by_group:  # группы ещё не размечены
        if group_ms:
            st.dataframe(standings_table(group_ms), hide_index=True,
                         width="stretch")
        return
    for stage in sorted(by_group, key=lambda s: (s is None, s or "")):
        st.subheader(stage or "Без группы")
        st.dataframe(standings_table(by_group[stage]), hide_index=True,
                     width="stretch")


def page_matches():
    st.header("Матчи сезона")
    flash = st.session_state.pop("flash", None)
    if flash:
        st.success(flash)
    draft = load_draft()
    matches = draft["matches"]
    if not matches:
        st.info("Черновик пуст — сначала введите матч на странице «Ввод матча».")
        return
    seasons = sorted({m["season"] for m in matches})
    season = st.selectbox("Сезон", seasons, key="ms_season")
    tour_matches = [m for m in matches if m["season"] == season]
    tournaments = sorted({m["tournament"] for m in tour_matches})
    tournament = st.selectbox("Турнир", tournaments, key="ms_tour")
    sel = [m for m in tour_matches if m["tournament"] == tournament]
    kind = sel[0]["kind"]
    st.caption(f"Тип: {kind} · матчей: {len(sel)}")
    show_standings(sel, kind)
    st.divider()
    for m in reversed(sel):  # свежие сверху
        match_card(m, draft)


def main():
    check_password()
    pg = st.navigation([
        st.Page(page_input, title="Ввод матча", icon="📝",
                url_path="input", default=True),
        st.Page(page_matches, title="Матчи сезона", icon="📋",
                url_path="matches"),
    ])
    pg.run()


if __name__ == "__main__":
    main()
