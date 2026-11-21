import sys, os
from datetime import date, datetime, timedelta, timezone

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
import servidor as s
import pytest
import rdint_vivo as rd


def _registro(fecha, hora, ganador):
    return {"fecha": fecha, "hora": hora, "creado": f"{fecha}T07:50:00", "salio": ganador,
            "orden_completo": list(range(38)), "top3": [0, 1, 2]}


def test_calendario_marca_solo_el_top5_de_lotto_a_las_ocho():
    d = {"registros": [_registro("2026-10-23", 0, 0),
                        _registro("2026-10-24", 0, 10),
                        _registro("2026-10-25", 1, 0),
                        _registro("2026-10-26", 0, 15)]}
    html = s.html_calendario_8am(d, "2026-10")
    assert 'class="cal-dia cal-acierto"' in html
    assert 'class="cal-dia cal-fallo"' in html
    assert 'class="cal-dia cal-top15"' in html
    assert html.count("cal-acierto") == 1
    assert html.count("cal-fallo") == 1
    assert "8:00 AM" in html and "RD Internacional" not in html


def test_historial_muestra_treinta_dias_naturales(monkeypatch):
    hoy = date(2026, 11, 21)
    monkeypatch.setattr(s.comun, "hoy_caracas", lambda: hoy, raising=False)
    registros = [_registro((hoy - timedelta(days=i)).isoformat(), 0, 0) for i in range(31)]
    html = s.html_resultados({"registros": registros})
    assert html.count('scope="rowgroup"') == 30
    assert "Top-15 en 30 de los últimos 30" in s.resumen_resultados({"registros": registros})


@pytest.mark.parametrize("ganador,clase", [(4, "cal-acierto"), (5, "cal-top15"),
                                           (14, "cal-top15"), (15, "cal-fallo")])
def test_colores_en_los_limites_del_top(ganador, clase):
    html = s.html_calendario_8am({"registros": [_registro("2026-10-23", 0, ganador)]}, "2026-10")
    assert f'class="cal-dia {clase}"' in html


def test_calendario_esta_antes_del_registro():
    html = s.render()
    assert html.index('id="calendario"') < html.index('id="registrar"')


def test_calendario_usa_orden_guardado_de_cada_sorteo(monkeypatch):
    monkeypatch.setattr(s, "MOTOR_PRINCIPAL", "ensamble")
    viejo = _registro("2026-10-06", 0, 2)
    nuevo = _registro("2026-11-20", 0, 0)
    nuevo["publicado"] = {"modelo": "ag12+RD+capas", "orden": [*range(1, 17), 0, *range(17, 38)],
                          "creado": "2026-11-19T19:00:00-04:00"}
    regs = s.registros_jugados({"registros": [viejo, nuevo]}, {(viejo["fecha"], 0): 2, (nuevo["fecha"], 0): 0})
    assert s.puesto_ganador(regs[0]) == 3
    assert s.puesto_ganador(regs[1]) == 17
    assert '2026-11-20 · 17º puesto' in s.html_calendario_8am({"registros": regs}, "2026-11")


def test_ranking_publicado_no_se_reescribe_al_cierre(monkeypatch):
    monkeypatch.setattr(s, "MOTOR_PRINCIPAL", "ag12_rd")
    r = _registro("2026-11-20", 0, None)
    r["sombra"] = {"ag12": [1 / 38] * 38, "rd": {"1": None}}
    previo = datetime(2026, 11, 20, 11, 58, tzinfo=timezone.utc)
    assert s.congelar_publicado(r, previo)
    publicado = r["publicado"].copy()
    r["sombra"]["ag12"][12] = 0.5
    assert not s.congelar_publicado(r, previo + timedelta(minutes=2))
    assert r["publicado"] == publicado


def test_historial_la_no_fuerza_puesto_del_3_noviembre(monkeypatch):
    monkeypatch.setattr(s.comun, "hoy_caracas", lambda: date(2026, 11, 21), raising=False)
    registro = _registro("2026-11-03", 0, s.IDX["6"])
    assert '8º<span' in s.html_resultados({"registros": [registro]})


def test_rd_calendario_y_mes_rechazan_una_actualizacion_tardia(monkeypatch):
    hoy = date(2026, 11, 21)
    monkeypatch.setattr(s.comun, "hoy_caracas", lambda: hoy, raising=False)
    registros, filas = [], []
    for i in range(31):
        f = (hoy - timedelta(days=i)).isoformat()
        registros.append({"fecha": f, "hora": 0, "salio": "00", "orden": rd.POS,
                          "modelo": "rdint_b1", "puesto": 30, "creado": f"{f}T08:00:00",
                          "actualizado": f"{f}T08:{'30' if i == 0 else '25'}:00"})
        filas.append((f, 0, "00"))
    monkeypatch.setattr(rd, "preparar", lambda: dict(sig=(hoy.isoformat(), 1), pend=None,
                                                     d={"registros": registros}, filas=filas))
    html = rd.html(mes="2026-11")
    assert html.index('id="rd-calendario"') < html.index('id="rd-jugada"')
    assert 'href="/?tab=rd&amp;mes=2026-10#rd-calendario"' in html
    assert '2026-11-21 · Sin datos · RD Internacional 8:30 AM' in html
    assert '2026-11-20 · 2º puesto · RD Internacional 8:30 AM' in html
    assert html.count('scope="rowgroup"') == 29
