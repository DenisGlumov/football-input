"""Смоук-тесты формы ввода (локально, backend=local).

Запуск из папки football-input:
  ../.venv/bin/python3 tests/test_app.py

Загрузку фото через file_uploader AppTest не эмулирует — путь «фото»
проверяется напрямую через compress_photo/storage, а в UI — вручную
с телефона после деплоя.
"""
import io
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

DATA = os.path.join(ROOT, "data")
DRAFT = os.path.join(DATA, "draft.json")
WRAPPER_INPUT = os.path.join(ROOT, "tests", "wrapper_input.py")
WRAPPER_MATCHES = os.path.join(ROOT, "tests", "wrapper_matches.py")


def fresh():
    """Чистая data/ и сброс кэшей Streamlit между сценариями."""
    shutil.rmtree(DATA, ignore_errors=True)
    import input_app
    input_app._draft_cached.clear()
    input_app.photo_bytes.clear()
    return input_app


def make_jpeg(size=(3200, 2400)):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(buf, format="JPEG")
    buf.seek(0)
    return buf


def app(wrapper):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(wrapper, default_timeout=60)
    at.run()
    return at


def seed_draft(ia, matches):
    ia.storage().save_draft({"matches": matches})


def test_storage_and_compress():
    ia = fresh()
    from PIL import Image
    out = ia.compress_photo(make_jpeg())
    img = Image.open(io.BytesIO(out))
    assert max(img.size) <= ia.MAX_SIDE, f"фото не сжато: {img.size}"
    st_ = ia.storage()
    st_.put_photo("photos/x_1.jpg", out)
    assert st_.get_photo("photos/x_1.jpg") == out
    assert st_.load_draft() == {"matches": []}
    st_.save_draft({"matches": [{"id": "x"}]})
    assert st_.load_draft()["matches"][0]["id"] == "x"
    st_.delete_photo("photos/x_1.jpg")
    assert not os.path.exists(os.path.join(DATA, "photos", "x_1.jpg"))
    print("1. storage + сжатие фото: OK")


def test_password_gate():
    fresh()
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(os.path.join(ROOT, "input_app.py"),
                           default_timeout=60)
    at.secrets["APP_PASSWORD"] = "secret"
    at.run()
    assert not at.exception, at.exception
    assert len(at.text_input) == 1, "до входа должен быть только пароль"
    at.text_input(key="pwd_input").set_value("wrong").run()
    at.button(key="btn_login").click().run()
    assert len(at.error) > 0, "нет сообщения о неверном пароле"
    at.text_input(key="pwd_input").set_value("secret").run()
    at.button(key="btn_login").click().run()
    assert any("Сезон" in x.label for x in at.selectbox), \
        "после входа не открылась страница ввода"
    print("2. пароль-гейт: OK")


def test_input_flow():
    ia = fresh()
    at = app(WRAPPER_INPUT)
    assert not at.exception, at.exception
    at.selectbox(key="in_season").select("＋ новый сезон").run()
    at.text_input(key="in_season_new").set_value("24 сезон")
    at.text_input(key="in_tour_new").set_value("Лига чемпионов")
    at.selectbox(key="in_kind").select("ЛЧ").run()
    at.selectbox(key="in_t1").select("Дания")
    at.selectbox(key="in_t2").select("Норвегия")
    at.number_input(key="in_g1").set_value(3)
    at.number_input(key="in_g2").set_value(2)
    # группа выбирается явно; по умолчанию — «группа A»
    at.selectbox(key="in_stage").select("группа B").run()
    at.button(key="btn_save").click().run()
    assert not at.exception, at.exception
    draft = json.load(open(DRAFT, encoding="utf-8"))
    assert len(draft["matches"]) == 1
    m = draft["matches"][0]
    assert m["season"] == "24 сезон" and m["tournament"] == "Лига чемпионов"
    assert m["kind"] == "ЛЧ", "тип турнира читается из виджета"
    assert m["t1"] == "Дания" and m["t2"] == "Норвегия"
    assert m["g1"] == 3 and m["g2"] == 2
    assert m["итог"] is None and m["pens1"] is None
    assert m["stage"] == "группа B", "выбранная группа сохраняется"
    assert m["photos"] == []
    assert len(at.success) == 1, at.success
    print("3. ввод матча (новый сезон/турнир, группа): OK")


def test_pens_new_team_validation():
    ia = fresh()
    seed_draft(ia, [{
        "id": "s0", "created_at": "2026-12-02T10:00:00",
        "season": "24 сезон", "tournament": "Группа A 1", "kind": "группа",
        "stage": None, "t1": "Дания", "t2": "Норвегия", "g1": 1, "g2": 1,
        "итог": None, "pens1": None, "pens2": None, "note": None,
        "photos": [],
    }])
    at = app(WRAPPER_INPUT)
    at.selectbox(key="in_season").select("24 сезон").run()
    at.selectbox(key="in_tour").select("Группа A 1").run()
    # обе команды новые (новая страна в сезоне)
    at.selectbox(key="in_t1").select("＋ новая команда").run()
    at.text_input(key="in_t1_new").set_value("Шотландия")
    at.selectbox(key="in_t2").select("＋ новая команда").run()
    at.text_input(key="in_t2_new").set_value("Уэльс")
    at.number_input(key="in_g1").set_value(1)
    at.number_input(key="in_g2").set_value(1)
    # негативный кейс: одинаковые команды
    at.text_input(key="in_t2_new").set_value("Шотландия").run()
    at.button(key="btn_save").click().run()
    assert len(at.error) > 0, "одинаковые команды должны блокировать сохранение"
    # пенальти: победитель в серии без счёта
    at.text_input(key="in_t2_new").set_value("Уэльс").run()
    at.radio(key="in_pens").set_value("победитель в серии — счёт не пишется").run()
    at.radio(key="in_pens_win").set_value("Дима")
    at.button(key="btn_save").click().run()
    assert not at.exception, at.exception
    draft = json.load(open(DRAFT, encoding="utf-8"))
    assert len(draft["matches"]) == 2
    m = draft["matches"][-1]
    assert m["t1"] == "Шотландия" and m["t2"] == "Уэльс"
    assert m["итог"] == "2" and m["pens1"] is None and m["pens2"] is None
    assert m["kind"] == "группа", "тип существующего турнира подхватывается"
    print("4. пенальти, новые команды, валидация: OK")


def test_matches_page_delete():
    ia = fresh()
    photo = "photos/del_test.jpg"
    ia.storage().put_photo(photo, make_jpeg((800, 600)).read())
    seed_draft(ia, [
        {"id": "s1", "created_at": "2026-12-02T10:00:00",
         "season": "24 сезон", "tournament": "Группа A 1", "kind": "группа",
         "stage": None, "t1": "Дания", "t2": "Норвегия", "g1": 2, "g2": 1,
         "итог": None, "pens1": None, "pens2": None, "note": None,
         "photos": []},
        {"id": "s2", "created_at": "2026-12-02T11:00:00",
         "season": "24 сезон", "tournament": "Группа A 1", "kind": "группа",
         "stage": None, "t1": "Дания", "t2": "Шотландия", "g1": 0, "g2": 0,
         "итог": None, "pens1": None, "pens2": None, "note": "товарищеский",
         "photos": [photo]},
    ])
    at = app(WRAPPER_MATCHES)
    assert not at.exception, at.exception
    assert len(at.dataframe) == 1, "промежуточная таблица не отрисована"
    assert any("Дания 2:1 Норвегия" in e.label for e in at.expander), \
        [e.label for e in at.expander]
    # ручной расчёт: Дания 4 очка, Норвегия 0, Шотландия 1
    df = at.dataframe[0].value
    pts = dict(zip(df["Команда"], df["Очки"]))
    assert pts == {"Дания": 4, "Шотландия": 1, "Норвегия": 0}, pts
    # удаление матча с фото
    at.checkbox(key="del_s2").check().run()
    at.button(key="delbtn_s2").click().run()
    draft = json.load(open(DRAFT, encoding="utf-8"))
    assert [m["id"] for m in draft["matches"]] == ["s1"]
    assert not os.path.exists(os.path.join(DATA, photo)), \
        "фото удалённого матча не удалено"
    print("5. страница «Матчи сезона», таблица, удаление: OK")


def test_standings_by_group():
    ia = fresh()

    def m(mid, stage, t1, t2, g1, g2, created):
        return {"id": mid, "created_at": created, "season": "24 сезон",
                "tournament": "Лига чемпионов", "kind": "ЛЧ", "stage": stage,
                "t1": t1, "t2": t2, "g1": g1, "g2": g2, "итог": None,
                "pens1": None, "pens2": None, "note": None, "photos": []}

    seed_draft(ia, [
        m("g1", "группа A", "Дания", "Норвегия", 2, 1, "2026-12-02T10:00:00"),
        m("g2", "группа A", "Дания", "Шотландия", 1, 1, "2026-12-02T10:10:00"),
        m("g3", "группа B", "Норвегия", "Шотландия", 3, 0, "2026-12-02T10:20:00"),
        m("p1", "1/2", "Дания", "Норвегия", 2, 2, "2026-12-02T11:00:00"),
    ])
    at = app(WRAPPER_MATCHES)
    assert not at.exception, at.exception
    # две таблицы — по группам; полуфинал в таблицы не попал
    assert len(at.dataframe) == 2, len(at.dataframe)
    assert [s.value for s in at.subheader] == ["группа A", "группа B"]
    df_a = at.dataframe[0].value
    pts = dict(zip(df_a["Команда"], df_a["Очки"]))
    assert pts == {"Дания": 4, "Шотландия": 1, "Норвегия": 0}, pts
    df_b = at.dataframe[1].value
    pts_b = dict(zip(df_b["Команда"], df_b["Очки"]))
    assert pts_b == {"Норвегия": 3, "Шотландия": 0}, pts_b
    # карточки — все 4 матча, включая полуфинал
    assert len(at.expander) == 4, [e.label for e in at.expander]
    assert any("1/2" in e.label or "Дания 2:2" in e.label
               for e in at.expander)
    print("6. таблицы по группам, плей-офф отдельно: OK")


if __name__ == "__main__":
    test_storage_and_compress()
    test_password_gate()
    test_input_flow()
    test_pens_new_team_validation()
    test_matches_page_delete()
    test_standings_by_group()
    print("\nВсе тесты прошли.")
