from datetime import datetime
import json

import orden_sombra
import servidor as s
from herramientas import prueba_top15 as prueba


def registro():
    f = "2026-12-13"
    return dict(fecha=f, hora=0, creado=f+"T07:01:00", salio=None, top3=[11, 2, 3],
                pron={"u": [0, 0]}, publicado=dict(modelo="ag12+RD+capas", revision="r",
                orden=list(range(38)), scores=[1/38]*38, creado=f+"T07:05:00"))


def test_sello_respeta_corte_y_top15():
    r = registro()
    previo = datetime(2026,12,13,7,55)
    assert orden_sombra.sellar(r, previo)
    assert r["orden15"]["orden"] == list(range(1,15)) + [0]
    assert r["publicado"]["orden"] == list(range(38))
    assert not orden_sombra.sellar(r, previo)
    r["publicado"]["creado"] = "2026-12-13T07:58:00"
    assert not orden_sombra.sellar(r, datetime(2026,12,13,8))


def test_aviso_y_recuperacion(tmp_path, monkeypatch):
    hist, log = tmp_path / "hist", tmp_path / "log"
    monkeypatch.setattr(s,"HIST",str(hist))
    monkeypatch.setattr(s,"LOG",str(log))
    for fallo in (False, True):
        hist.write_text("2026-12-12 11 2\n")
        log.write_text(json.dumps({"registros":[registro()]}))
        if fallo:
            monkeypatch.setattr(s, "log_guardar", lambda d: (_ for _ in ()).throw(OSError()))
        texto, _ = s.registrar("00")
        if not fallo:
            assert "Top-3" in texto and "puesto 2" in texto
        else:
            assert "No lo repitas" in texto
            d = s.log_cargar()
            assert s.conciliar_pendientes(d, s.cargar())
            assert d["registros"][0]["salio"] == 1
            assert not s.conciliar_pendientes(d, s.cargar())


def test_cierre_no_decide_con_pocas_mananas():
    regs = [dict(fecha="2026-12-13",hora=0)]
    m = prueba.medir(regs, {("2026-12-13",0)}, {}, lambda r: 1, lambda r: None,
                     historica=False,cerrada=True)
    assert m["primera_hora"]["cobertura_suficiente"] is False
    assert "p_supera_azar" not in m["primera_hora"]


def test_panel_separa_turnos():
    html = s.comun.panel_horas([({"hora":0}, 15), ({"hora":1}, 16)], 30)
    assert "08:30 · Top 15 · 1/1" in html and "resto del día · 0/1" in html
    assert "19:30" in html and "08:00" not in html
