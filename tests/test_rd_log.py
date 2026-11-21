import json
from datetime import datetime
import pytest
import rdint_vivo


def test_log_cargar_ausente_es_vacio(tmp_path, monkeypatch):
    monkeypatch.setattr(rdint_vivo, "RD_LOG", str(tmp_path / "no_existe.json"))
    assert rdint_vivo.log_cargar() == {"registros": []}


def test_log_cargar_corrupto_falla_en_voz_alta(tmp_path, monkeypatch):
    p = tmp_path / "rd.json"
    p.write_text("{corrupto", encoding="utf-8")
    monkeypatch.setattr(rdint_vivo, "RD_LOG", str(p))
    with pytest.raises(json.JSONDecodeError):
        rdint_vivo.log_cargar()


def test_rd_no_guarda_un_calculo_que_cruza_el_cierre(monkeypatch):
    clase = rdint_vivo
    f = "2026-11-21"
    marcas = iter([datetime.fromisoformat(f + "T08:29:59"), datetime.fromisoformat(f + "T08:30:01")])

    class Reloj(datetime):
        @classmethod
        def now(cls):
            return next(marcas)

    monkeypatch.setattr(clase, "datetime", Reloj)
    monkeypatch.setattr(clase, "siguiente", lambda filas: (f, 0))
    monkeypatch.setattr(clase, "cargar_rd", lambda: [("2026-11-20", 11, "00")])
    monkeypatch.setattr(clase, "log_cargar", lambda: {"registros": []})
    monkeypatch.setattr(clase, "la_del_dia", lambda fecha: {0: "2"})
    monkeypatch.setattr(clase, "_b0", lambda *args: [1 / 38] * 38)
    monkeypatch.setattr(clase, "log_guardar", lambda datos: pytest.fail("Guardó una predicción tardía"))
    assert clase.preparar(calcular=True)["pend"] is None
