"""Prueba Top 5 pareada. La lista que se presenta al usuario nunca cambia."""
from datetime import datetime

import comun
import experimentos as ex

VERSION = "orden15-v1"


def sellar(r, instante=None):
    pub = r.get("publicado") or {}
    if (pub.get("modelo") != "ag12+RD+capas" or not pub.get("revision") or r.get("anulado")
            or r.get("suspendido") or r.get("correcciones") or r.get("salio") is not None):
        return False
    pron = r.get("pron") or {}
    if "u" not in pron and "falta" not in pron:
        return False  # aún puede llegar la segunda página
    corte = ex.hora_sorteo(r["fecha"], r["hora"])
    base = pub["orden"]
    if not comun.orden_valido(base, range(38)):
        return False
    previo = r.get("orden15") or {}
    if previo.get("publicacion") == pub["creado"] and previo.get("base") == base[:15]:
        return False
    sugeridos = set(pron.get("u", []))
    if not sugeridos.issubset(range(38)):
        return False
    scores = ex._modulo_ag13().aplicar_pron(pub["scores"], sugeridos)
    orden = sorted(base[:15], key=lambda i: -scores[i])
    marca = (instante or datetime.now(comun.CARACAS)).isoformat(timespec="seconds")
    if not comun.antes_del_sorteo(corte, marca, pub["creado"], r.get("creado")):
        return False
    r["orden15"] = dict(version=VERSION, creado=marca, publicacion=pub["creado"],
                         revision=pub["revision"], base=base[:15], orden=orden,
                         sin_fuentes=not sugeridos)
    return True


def panel(jugados):
    n = gana = pierde = base = sin_fuentes = 0
    for r in jugados:
        t = r.get("orden15") or {}
        pub = r.get("publicado") or {}
        if (t.get("version") != VERSION or t.get("revision") != pub.get("revision")
                or t.get("publicacion") != pub.get("creado") or t.get("base") != r["orden_completo"][:15]
                or sorted(t.get("orden", [])) != sorted(t["base"])
                or not comun.antes_del_sorteo(ex.hora_sorteo(r["fecha"], r["hora"]), t.get("creado"))):
            continue
        a, b = r["salio"] in t["base"][:5], r["salio"] in t["orden"][:5]
        n += 1
        base += a
        gana += b and not a
        pierde += a and not b
        sin_fuentes += t["sin_fuentes"]
    return comun.sec("orden15", "Prueba en paralelo · Top 5", f"{n} sorteos con ambas listas",
                     f'<p class="note">Principal {base}/{n} · Alternativa {base+gana-pierde}/{n}. '
                     f'Recuperados {gana} · Perdidos {pierde} · Sin fuentes {sin_fuentes}.</p>'
                     '<p class="note">Solo se reordenan los mismos quince. La prueba reduce el peso de los '
                     'animales sugeridos por dos páginas matinales. La lista principal continúa sin cambios.</p>')
