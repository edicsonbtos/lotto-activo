"""Días sin sorteos (25-dic, 1-ene, feriados): saltarlos sin inventar resultados."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import servidor as s
from scraping import auto_resultado as ar


_REAL_DATETIME = ar.datetime


class _RelojCaracas:
    """datetime con now() fija para probar el calendario y la pasada."""
    min = _REAL_DATETIME.min

    @staticmethod
    def now(tz=None):
        return _REAL_DATETIME(2026, 12, 27, 9, 0, tzinfo=ar.CARACAS)

    @staticmethod
    def combine(d, t, tzinfo=None):
        return _REAL_DATETIME.combine(d, t, tzinfo=tzinfo)

    @staticmethod
    def fromisoformat(txt):
        return ar.date.fromisoformat(txt)


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    hist, log = tmp_path / "historial.txt", tmp_path / "predicciones.json"
    filas = []
    for f in ("2026-12-23", "2026-12-24"):
        for h in range(12):
            filas.append(f"{f} {h} {(h * 5 + int(f[-2:])) % 36 + 1}")
    hist.write_text("\n".join(filas) + "\n", encoding="utf-8")
    log.write_text(json.dumps({"registros": [], "tripletas": [], "sorteos_conocidos": []}),
                   encoding="utf-8")
    monkeypatch.setattr(s, "HIST", str(hist))
    monkeypatch.setattr(s, "LOG", str(log))
    monkeypatch.setattr(ar, "datetime", _RelojCaracas)
    monkeypatch.setattr(ar, "bajar", lambda url, intentos=3: None)
    return hist, log


def _oficial(dias):
    """dias: mapa fecha -> dict {(fecha, h): (codigo, nombre)} o None."""
    def resultados(fecha, intentos=2):
        return dias.get(fecha, {})
    return resultados


def test_siguiente_salta_dias_sin_sorteos(entorno):
    _, log = entorno
    d = s.log_cargar()
    d["dias_sin_sorteos"] = ["2026-12-25", "2027-01-01"]
    s.log_guardar(d)
    assert s.siguiente("2026-12-24", 11) == ("2026-12-26", 0)
    assert s.siguiente("2026-12-26", 2) == ("2026-12-26", 3)
    assert s.siguiente("2026-12-31", 11) == ("2027-01-02", 0)
    assert s.siguiente("2026-12-25", 0) == ("2026-12-26", 0)


def test_siguiente_salta_varios_dias_seguidos(entorno):
    _, log = entorno
    d = s.log_cargar()
    d["dias_sin_sorteos"] = ["2026-12-25", "2026-12-26"]
    s.log_guardar(d)
    assert s.siguiente("2026-12-24", 11) == ("2026-12-27", 0)


def test_estado_y_pendientes_arrancan_en_el_26(entorno):
    _, log = entorno
    d = s.log_cargar()
    d["dias_sin_sorteos"] = ["2026-12-25"]
    s.log_guardar(d)
    e = s.estado(s.cargar())
    assert (e["pf"], e["ph"]) == ("2026-12-26", 0)
    pend = ar.slots_pendientes(s)
    assert pend[0] == ("2026-12-26", 0)
    assert all(f != "2026-12-25" for f, _ in pend)


def test_una_pasada_salta_el_25_y_recupera_el_26(entorno, monkeypatch):
    hist, log = entorno
    d = s.log_cargar()
    d["registros"].append({"fecha": "2026-12-25", "hora": 0, "salio": None,
                           "top3": [1, 2, 3], "creado": "2026-12-24 20:00:00"})
    s.log_guardar(d)
    dia26 = {("2026-12-26", h): (str(h + 1), "Animal") for h in range(12)}
    monkeypatch.setattr(ar.fuente_oficial, "resultados",
                        _oficial({"2026-12-25": {}, "2026-12-26": dia26,
                                  "2026-12-27": {("2026-12-27", 0): ("5", "Leon")}}))

    n = ar.una_pasada()
    lineas = hist.read_text(encoding="utf-8").splitlines()
    assert n == 13                     # 12 del 26 + el de las 8:00 AM del 27
    assert all(not ln.startswith("2026-12-25") for ln in lineas)
    assert sum(ln.startswith("2026-12-26") for ln in lineas) == 12
    assert lineas[-1].startswith("2026-12-27 0 ")
    d = json.loads(log.read_text(encoding="utf-8"))
    assert "2026-12-25" in d["dias_sin_sorteos"]
    assert d["registros"][0].get("anulado", {}).get("motivo") == "día sin sorteos"
    assert (s.estado(s.cargar())["pf"], s.estado(s.cargar())["ph"]) == ("2026-12-27", 1)


def test_no_salta_si_la_oficial_falla(entorno, monkeypatch):
    hist, log = entorno
    dia26 = {("2026-12-26", h): (str(h + 1), "Animal") for h in range(12)}
    monkeypatch.setattr(ar.fuente_oficial, "resultados",
                        _oficial({"2026-12-25": None, "2026-12-26": dia26}))
    assert ar.una_pasada() == 0
    d = json.loads(log.read_text(encoding="utf-8"))
    assert not d.get("dias_sin_sorteos")
    assert not hist.read_text(encoding="utf-8").splitlines()[-1].startswith("2026-12-25")


def test_no_salta_sin_resultados_posteriores(entorno, monkeypatch):
    """{} en el 25 y {} en el 26, sin días posteriores con datos: no concluir."""
    _, log = entorno
    monkeypatch.setattr(ar.fuente_oficial, "resultados", _oficial({}))
    assert ar.una_pasada() == 0
    assert not json.loads(log.read_text(encoding="utf-8")).get("dias_sin_sorteos")


def test_preparar_congela_el_26_con_los_resultados_del_24(entorno, monkeypatch):
    """Tras marcar el 25, el pronóstico se congela para el 26 8:00 AM, no para el 25."""
    _, log = entorno
    d = s.log_cargar()
    d["dias_sin_sorteos"] = ["2026-12-25"]
    d["registros"].append({"fecha": "2026-12-25", "hora": 0, "salio": None,
                           "top3": [1, 2, 3], "creado": "2026-12-24 20:00:00"})
    s.log_guardar(d)

    llamadas = []

    class PredFalsa:
        error = None

        def obtener(self, hist, fecha, hora):
            llamadas.append((fecha, hora))
            return [1.0 / s.K] * s.K, {"frontera_pesos": 100, "pesos_vigentes": True}

    monkeypatch.setattr(s, "PRED", PredFalsa())
    monkeypatch.setattr(s, "_ahora_dt", lambda: _REAL_DATETIME(2026, 12, 26, 7, 0))
    monkeypatch.setattr(s, "resolver_tripletas", lambda d, filas: (False, []))
    monkeypatch.setattr(s, "conciliar_pendientes", lambda d, filas: False)
    monkeypatch.setattr(s, "congelar_publicado", lambda r: False)
    monkeypatch.setattr(s.experimentos, "congelar_rd", lambda *a: False)
    monkeypatch.setattr(s.experimentos, "congelar_capas", lambda *a: False)
    monkeypatch.setattr(s.experimentos, "completar_pron", lambda *a: False)
    monkeypatch.setattr(s.orden_sombra, "sellar", lambda *a: False)
    monkeypatch.setattr(s, "sombra_de", lambda *a: None)

    s.preparar()
    assert llamadas == [("2026-12-26", 0)]
    d = json.loads(log.read_text(encoding="utf-8"))
    assert d["registros"][0].get("anulado", {}).get("motivo") == "día sin sorteos"
    nuevos = [r for r in d["registros"] if not r.get("anulado")]
    assert len(nuevos) == 1 and (nuevos[0]["fecha"], nuevos[0]["hora"]) == ("2026-12-26", 0)


def _reloj(dia, hora):
    class R(_RelojCaracas):
        @staticmethod
        def now(tz=None):
            return _REAL_DATETIME(2026, 12, dia, hora, 0, tzinfo=ar.CARACAS)
    return R


@pytest.mark.parametrize("dia,hora,marca", [(25, 19, False), (25, 20, True), (26, 7, True)])
def test_feriado_se_cierra_sin_esperar_resultados_posteriores(entorno, monkeypatch, dia, hora, marca):
    """A tiempo para congelar las 8:00 AM del día siguiente."""
    hist, _ = entorno
    antes = hist.read_text(encoding="utf-8")
    dia24 = {("2026-12-24", h): (str(h + 1), "Animal") for h in range(12)}
    monkeypatch.setattr(ar, "datetime", _reloj(dia, hora))
    monkeypatch.setattr(ar.fuente_oficial, "resultados", _oficial({"2026-12-24": dia24}))

    assert ar.una_pasada() == 0
    assert ("2026-12-25" in s.dias_sin_sorteos()) is marca
    assert hist.read_text(encoding="utf-8") == antes
    e = s.estado(s.cargar())
    assert (e["pf"], e["ph"]) == (("2026-12-26" if marca else "2026-12-25"), 0)


def test_quita_la_marca_si_la_oficial_publica_despues(entorno, monkeypatch):
    hist, log = entorno
    d = s.log_cargar()
    d["dias_sin_sorteos"] = ["2026-12-25"]
    s.log_guardar(d)
    dia25 = {("2026-12-25", h): (str(h + 1), "Animal") for h in range(12)}
    monkeypatch.setattr(ar.fuente_oficial, "resultados", _oficial({"2026-12-25": dia25}))

    assert ar.una_pasada() == 12
    assert "2026-12-25" not in s.dias_sin_sorteos()
