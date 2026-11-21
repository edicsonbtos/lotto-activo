from datetime import datetime
import json

from herramientas import prueba_top15 as prueba
import comun


def test_prospectiva_exige_ranking_versionado_y_rechaza_rd_tardio(monkeypatch):
    fecha = prueba.FUTURA[0]
    orden_la = list(range(38))
    la = {"fecha": fecha, "hora": 0, "salio": 0, "creado": f"{fecha}T07:50:00", "orden_completo": orden_la}
    rd = {"fecha": fecha, "hora": 0, "salio": "00", "creado": f"{fecha}T07:50:00", "orden": comun.POS,
          "actualizado": f"{fecha}T08:30:00", "revision": "abc"}
    datos = {"historial.txt": f"{fecha} 0 0\n".encode(), "rdint_historial.txt": f"{fecha} 0 00\n".encode()}
    monkeypatch.setattr(prueba, "leer_captura", lambda _: (datos, datetime.fromisoformat(f"{fecha}T08:45:00")))

    def evaluar():
        datos["predicciones.json"] = json.dumps({"registros": [la]}).encode()
        datos["rdint_predicciones.json"] = json.dumps({"registros": [rd]}).encode()
        return prueba.evaluar(None, "prospectiva")

    vacio = evaluar()
    assert vacio["Lotto Activo"]["primera_hora"]["n"] == 0
    assert vacio["RD Internacional"]["primera_hora"]["n"] == 0
    assert vacio["RD Internacional"]["primera_hora"]["resultados"] == 1

    la["publicado"] = {"modelo": "ag12+RD+capas", "orden": orden_la,
                       "creado": f"{fecha}T07:59:00", "revision": "abc"}
    rd["actualizado"] = f"{fecha}T08:29:00"
    medido = evaluar()
    for juego in ("Lotto Activo", "RD Internacional"):
        ventana = medido[juego]["primera_hora"]
        assert (ventana["n"], ventana["aciertos"], ventana["programados"]) == (1, 1, 1)
        assert "p_supera_azar" not in ventana
