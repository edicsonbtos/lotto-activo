"""Captura de solo lectura y validación Top 15 de Lotto Activo y RD Internacional."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
from scipy.stats import binom, binomtest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import comun
import rdint_vivo as rd
import servidor as la


ARCHIVOS = ("historial.txt", "predicciones.json", "rdint_historial.txt", "rdint_predicciones.json")
HISTORICA = ("2026-10-24", "2026-11-21")
FUTURA = ("2026-11-22", "2026-12-21")


def capturar(destino):
    railway = shutil.which("railway.cmd") or shutil.which("railway")
    if railway is None:
        raise RuntimeError("La captura requiere Railway CLI con acceso de lectura al servicio.")
    inicio = datetime.now(comun.CARACAS)

    def leer(nombre):
        return subprocess.run([railway, "ssh", "cat", f"/data/{nombre}"], check=True,
                              capture_output=True, timeout=45).stdout

    with ThreadPoolExecutor() as pool:
        contenidos = dict(zip(ARCHIVOS, pool.map(leer, ARCHIVOS), strict=True))
    for nombre in ("predicciones.json", "rdint_predicciones.json"):
        if not isinstance(json.loads(contenidos[nombre]).get("registros"), list):
            raise ValueError(f"{nombre} no contiene una bitácora")
    destino.mkdir(parents=True, exist_ok=False)
    for nombre, datos in contenidos.items():
        (destino / nombre).write_bytes(datos)
    meta = {"inicio_caracas": inicio.isoformat(), "capturado_utc": datetime.now(timezone.utc).isoformat(),
            "archivos": {n: {"bytes": len(b), "sha256": sha256(b).hexdigest()} for n, b in contenidos.items()}}
    (destino / "metadatos.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def leer_captura(carpeta):
    meta = json.loads((carpeta / "metadatos.json").read_bytes())
    fecha = datetime.fromisoformat(meta["capturado_utc"])
    if fecha.tzinfo is None or fecha > datetime.now(comun.CARACAS):
        raise ValueError("La hora de captura debe incluir una zona válida y haber ocurrido.")
    contenidos = {}
    for nombre in ARCHIVOS:
        datos = (carpeta / nombre).read_bytes()
        huella = meta["archivos"][nombre]
        if len(datos) != huella["bytes"] or sha256(datos).hexdigest() != huella["sha256"]:
            raise ValueError(f"Huella de captura inválida en {nombre}")
        contenidos[nombre] = datos
    return contenidos, fecha.astimezone(comun.CARACAS).replace(tzinfo=None)


def historial(datos, codificar):
    ganadores = {}
    for linea in datos.decode("utf-8").splitlines():
        if not linea.strip():
            continue
        fecha, hora, codigo = linea.split()
        clave = (fecha, int(hora))
        if clave in ganadores or codigo not in comun.IDX or not 0 <= clave[1] <= 11:
            raise ValueError(f"Fila duplicada o inválida en el historial de {fecha} h{hora}")
        ganadores[clave] = codificar(codigo)
    return ganadores


def puntuacion(aciertos, *, ver_contraste):
    n = len(aciertos)
    k = sum(aciertos)
    if not n:
        return {"n": 0, "aciertos": 0}
    ic = binomtest(k, n).proportion_ci(method="wilson")
    resultado = {"n": n, "aciertos": k, "tasa": k / n, "ic95_wilson": [ic.low, ic.high],
                 "referencia_azar": 15 / 38, "equilibrio_30x": .5, "retorno_plano_30x": 2 * k / n - 1}
    if ver_contraste:
        resultado["p_supera_azar"] = float(binom.sf(k - 1, n, 15 / 38))
        resultado["p_supera_equilibrio"] = float(binom.sf(k - 1, n, .5))
    return resultado


def intervalo_por_dias(pares):
    por_dia = defaultdict(list)
    for fecha, valor in pares:
        por_dia[fecha].append(valor)
    if not por_dia:
        return None
    grupos = np.array([[sum(v), len(v)] for v in por_dia.values()])
    n_dias = len(grupos)
    azar = np.random.default_rng(20261122)
    comienzos = azar.integers(n_dias, size=(10_000, (n_dias + 2) // 3, 1))
    ids = ((comienzos + np.arange(3)) % n_dias).reshape(10_000, -1)[:, :n_dias]
    totales = grupos[ids].sum(axis=1)
    return np.percentile(totales[:, 0] / totales[:, 1], [2.5, 97.5]).tolist()


def programados(periodo, hasta, minuto):
    primer_dia, ultimo = map(date.fromisoformat, periodo)
    return {(fecha.isoformat(), hora) for i in range((ultimo - primer_dia).days + 1)
            if (fecha := primer_dia + timedelta(days=i)) <= hasta.date()
            for hora in range(12) if datetime.combine(fecha, datetime.min.time()).replace(hour=8 + hora, minute=minuto) < hasta}


def medir(registros, horario, ganadores, puesto, alternativa, *, historica, cerrada):
    filas = {(r["fecha"], r["hora"]): r for r in registros}
    assert len(filas) == len(registros), "Predicciones duplicadas"
    ventanas = {"general": horario, "primera_hora": {k for k in horario if k[1] == 0}}
    cobertura = len(ventanas["primera_hora"] & filas.keys())
    out = {}
    for nombre, claves in ventanas.items():
        usados = [r for clave, r in sorted(filas.items()) if clave in claves]
        aciertos = [(r["fecha"], puesto(r) <= 15) for r in usados]
        puntaje = puntuacion([x for _, x in aciertos], ver_contraste=historica or (cerrada and cobertura >= 27))
        if not historica and cerrada and nombre == "primera_hora":
            puntaje["cobertura_suficiente"] = cobertura >= 27
            if cobertura >= 27:
                puntaje["supera_azar"] = puntaje["p_supera_azar"] <= .025
                puntaje["supera_equilibrio"] = puntaje["supera_azar"] and puntaje["p_supera_equilibrio"] <= .025
        puntaje.update(programados=len(claves), resultados=len(claves & ganadores.keys()),
                       por_version=dict(Counter(f'{r.get("modelo")}@{r.get("revision") or "sin revisión"}' for r in usados)))
        if historica or cerrada:
            puntaje["ic95_bloques_dias"] = intervalo_por_dias(aciertos)
        if historica and nombre == "primera_hora" and aciertos:
            # Proyección para 30 mañanas si la tasa permaneciera constante.
            p = puntaje["tasa"]
            puntaje["proyeccion_30"] = {"valor_esperado": 30 * p,
                                        "intervalo_binomial_95_tasa_fija": list(map(int, binom.interval(.95, 30, p)))}
        out[nombre] = puntaje
    manana = [r for clave, r in sorted(filas.items()) if clave in ventanas["primera_hora"]]
    pares = [(r["fecha"], puesto(r) <= 15, x) for r in manana if (x := alternativa(r)) is not None]
    recuperados = sum(alt and not base for _, base, alt in pares)
    expulsados = sum(base and not alt for _, base, alt in pares)
    out["alternativa_primera_hora"] = {"n": len(pares), "principal": sum(b for _, b, _ in pares),
                                      "alternativa": sum(a for _, _, a in pares),
                                      "recuperados": recuperados, "expulsados": expulsados}
    if historica or cerrada:
        out["alternativa_primera_hora"]["ic95_diferencia_bloques"] = intervalo_por_dias(
            [(f, int(a) - int(b)) for f, b, a in pares])
    return out


def evaluar(carpeta, fase):
    copia, hasta = leer_captura(carpeta)
    historica = fase == "historica"
    periodo = HISTORICA if historica else FUTURA
    cerrada = hasta > datetime.fromisoformat(periodo[1]).replace(hour=19, minute=30)
    la_g = historial(copia["historial.txt"], comun.IDX.__getitem__)
    rd_g = historial(copia["rdint_historial.txt"], str)
    if not historica:
        cerrada = cerrada and (periodo[1], 11) in la_g and (periodo[1], 11) in rd_g
    la_log = json.loads(copia["predicciones.json"])
    rd_log = json.loads(copia["rdint_predicciones.json"])
    la_regs = la.registros_jugados(la_log, la_g)
    rd_regs = rd.registros_evaluables(rd_log, [(f, h, g) for (f, h), g in rd_g.items()])
    if not historica:
        la_regs = [dict(r, revision=r["publicado"]["revision"]) for r in la_regs
                   if (r.get("publicado") or {}).get("revision")]
        rd_regs = [r for r in rd_regs if r.get("revision")]
    rd_mananas = [(f, g) for (f, h), g in sorted(rd_g.items()) if h == 0]

    def sin_fecha(r):
        ag12 = (r.get("sombra") or {}).get("ag12")
        if r.get("modelo") != "ag12+RD+capas" or not ag12:
            return None
        return r["salio"] in sorted(range(38), key=lambda i: (-ag12[i], i))[:15]

    def frecuencia_rd(r):
        previos = [g for f, g in rd_mananas if f < r["fecha"]][-90:]
        if len(previos) != 90:
            return None
        counts = Counter(previos)
        return r["salio"] in sorted(comun.POS, key=lambda c: (-counts[c], comun.IDX[c]))[:15]

    return {"fase": fase, "periodo": periodo, "captura_caracas": hasta.isoformat(), "periodo_terminado": cerrada,
            "Lotto Activo": medir(la_regs, programados(periodo, hasta, 0), la_g, la.puesto_ganador, sin_fecha,
                                  historica=historica, cerrada=cerrada),
            "RD Internacional": medir(rd_regs, programados(periodo, hasta, 30), rd_g, lambda r: r["puesto"],
                                      frecuencia_rd, historica=historica, cerrada=cerrada)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("accion", choices=["capturar", "historica", "prospectiva"])
    parser.add_argument("carpeta", type=Path)
    args = parser.parse_args()
    if args.accion == "capturar":
        capturar(args.carpeta)
    else:
        print(json.dumps(evaluar(args.carpeta, args.accion), ensure_ascii=False, indent=2))
