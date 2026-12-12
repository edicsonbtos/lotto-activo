import json
from datetime import date

import rdint_vivo as rd


def test_rellena_hueco_anterior_sin_reescribir_ni_tocar_pronosticos(tmp_path, monkeypatch):
    hist = tmp_path / "rdint_historial.txt"
    log = tmp_path / "rdint_predicciones.json"
    hist.write_text("2026-12-09 0 00\n2026-12-09 2 4\n2026-12-10 0 5\n", encoding="utf-8")
    cerrado = {"registros": [{"fecha": "2026-12-09", "hora": 2, "salio": "4", "orden": ["4"]}]}
    log.write_text(json.dumps(cerrado), encoding="utf-8")
    monkeypatch.setattr(rd, "RD_HIST", str(hist))
    monkeypatch.setattr(rd, "RD_LOG", str(log))
    class Reloj(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 10)
    monkeypatch.setattr(rd, "date", Reloj)
    fuentes = {"2026-12-09": {0: "9", 1: "0", 2: "4"}, "2026-12-10": {0: "5", 1: "6"}}
    monkeypatch.setattr(rd, "resultados_oficiales", lambda fecha: fuentes[fecha])
    monkeypatch.setattr(rd, "_B0", {"clave": "obsoleta", "p": [1]})

    n, filas = rd.sincronizar()
    assert n == 2
    assert filas == [("2026-12-09", 0, "00"), ("2026-12-09", 1, "0"),
                     ("2026-12-09", 2, "4"), ("2026-12-10", 0, "5"), ("2026-12-10", 1, "6")]
    assert rd.cargar_rd() == filas
    assert json.loads(log.read_text(encoding="utf-8")) == cerrado
    assert rd._B0 == {"clave": None, "p": None}
    rd._B0.update(clave="vigente", p=[2])
    assert rd.sincronizar() == (0, filas)
    assert rd._B0 == {"clave": "vigente", "p": [2]}
