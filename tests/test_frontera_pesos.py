import json
import threading
import time
from types import SimpleNamespace

import numpy as np
import prediccion as P


def preparar(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "PESOS", str(tmp_path / "pesos.json"))
    monkeypatch.setattr(P, "RUTA", str(tmp_path))
    monkeypatch.setattr(P.LE, "W", 2)
    predictor = P.Predictor()
    predictor.ens = SimpleNamespace(base=["a"], R=2)
    hist = tmp_path / "hist.txt"
    hist.write_text("2026-01-02 10 1\n2026-01-02 11 2\n", encoding="utf-8")
    return predictor, str(hist)


def test_frontera_exacta_usa_pesos_nuevos_en_el_primer_calculo(tmp_path, monkeypatch):
    predictor, hist = preparar(tmp_path, monkeypatch)
    original = P.LE.cargar(hist)

    class Modelo:
        base = ["a"]

        def predecir(self, datos, desde):
            assert desde == 2 and len(datos) == 3
            np.testing.assert_array_equal(datos.seq[:desde], original.seq)
            assert datos.fecha[-1] == "2026-01-03" and datos.hora[-1] == 0
            self.historial_pesos = [(desde, np.array([0.7]))]

    monkeypatch.setattr(P.LE, "cargar_modelo", lambda _: Modelo())
    predictor._cache["viejo"] = object()
    pesos, frontera, vigente = predictor._pesos(2, hist)
    assert pesos.tolist() == [0.7] and frontera == 2 and vigente
    assert not predictor._cache
    assert predictor.error is None


def test_error_conserva_fallback_anterior_y_rechaza_pesos_futuros(tmp_path, monkeypatch):
    predictor, hist = preparar(tmp_path, monkeypatch)
    def fallo(_):
        raise RuntimeError("fallo sintetico")
    monkeypatch.setattr(P.LE, "cargar_modelo", fallo)
    for frontera, esperado in [(0, ([0.4], 0)), (4, ([1.0], None))]:
        (tmp_path / "pesos.json").write_text(json.dumps(
            {"base": ["a"], "frontera": frontera, "pesos": [0.4]}))
        pesos, usada, vigente = predictor._pesos(2, hist)
        assert (pesos.tolist(), usada) == esperado and not vigente
        assert "fallo sintetico" in predictor.error


def test_cache_detecta_cambio_de_pesos_sin_bloquear_obtener(tmp_path, monkeypatch):
    predictor, hist = preparar(tmp_path, monkeypatch)
    iniciado, liberar = threading.Event(), threading.Event()
    llamadas = []

    def calcular(*_):
        llamadas.append(1)
        iniciado.set()
        assert liberar.wait(2)
        return np.ones(38) / 38, {"version": len(llamadas)}

    monkeypatch.setattr(predictor, "calcular", calcular)
    assert predictor.obtener(hist, "2026-01-03", 0) is None
    assert iniciado.wait(2)
    assert predictor.obtener(hist, "2026-01-03", 0) is None
    liberar.set()

    def terminado():
        limite = time.monotonic() + 2
        while predictor._calculando is not None and time.monotonic() < limite:
            time.sleep(0.001)
        assert predictor._calculando is None
        return predictor.obtener(hist, "2026-01-03", 0)

    sellada = terminado()
    assert sellada[1]["version"] == 1
    (tmp_path / "pesos.json").write_text('{"pesos": [0.8]}')
    assert predictor.obtener(hist, "2026-01-03", 0) is None
    assert terminado()[1]["version"] == 2
    assert sellada[1]["version"] == 1
