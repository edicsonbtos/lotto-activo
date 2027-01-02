# -*- coding: utf-8 -*-
"""Piezas que comparten la pestaña Lotto Activo (servidor.py) y RD Internacional (rdint_vivo.py).

Solo vive aquí lo que ambos escribían igual, byte a byte (lo fija tests/test_comun.py).
Lo que difiere a propósito (fecha_corta/«ayer», log_cargar, anti Top-15) sigue en cada módulo.
"""
import html as _html
import calendar
import io
import json
import os
from datetime import datetime, timedelta, timezone


PAGO = 30                                   # cada ficha acertada paga 30
POS = ["0", "00"] + [str(i) for i in range(1, 37)]
IDX = {p: i for i, p in enumerate(POS)}
K = len(POS)
CARACAS = timezone(timedelta(hours=-4))
MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def hoy_caracas():
    return datetime.now(CARACAS).date()


def marca_caracas(valor):
    try:
        marca = datetime.fromisoformat(valor)
    except (TypeError, ValueError):
        return None
    return marca.astimezone(CARACAS).replace(tzinfo=None) if marca.tzinfo is not None else marca


def antes_del_sorteo(corte, *marcas):
    return all((instante := marca_caracas(valor)) is not None and instante < corte for valor in marcas)


def orden_valido(orden, tablero):
    return (isinstance(orden, list) and len(orden) == K
            and all(type(c) is type(tablero[0]) for c in orden) and set(orden) == set(tablero))


def ultimos_30_dias(registros):
    hoy = hoy_caracas()
    desde = (hoy - timedelta(days=29)).isoformat()
    hasta = hoy.isoformat()
    return sorted((r for r in registros if desde <= r["fecha"] <= hasta), key=lambda r: (r["fecha"], r["hora"]))


def panel_horas(pares, minuto):
    """Una observación por ranking evaluable de los últimos treinta días."""
    grupos = [[] for _ in range(12)]
    for r, puesto in pares:
        if puesto is not None:
            grupos[r["hora"]].append(puesto)
    def tasa(valores, k):
        if not valores:
            return "—"
        n = sum(p <= k for p in valores)
        return f"{n}/{len(valores)} · {100*n/len(valores):.1f} %".replace(".", ",")
    filas = "".join(f'<tr><th scope="row">{8+h:02}:{minuto:02}</th>'
                    f'<td>{tasa(v, 5)}</td><td>{tasa(v, 15)}</td></tr>' for h, v in enumerate(grupos))
    resto = [p for v in grupos[1:] for p in v]
    return sec(f"horas-{minuto}", "Aciertos por hora · últimos 30 días",
               f"08:{minuto:02} · Top 15 · {tasa(grupos[0], 15)}",
               f'<p class="note">Top 15 del resto del día · {tasa(resto, 15)}. Solo sorteos con pronóstico evaluable. '
               'Las diferencias entre horas pueden cambiar con la muestra.</p>'
               '<div class="desliza"><table class="tabla"><thead><tr><th>Caracas</th><th>Top 5</th>'
               f'<th>Top 15</th></tr></thead><tbody>{filas}</tbody></table></div>')


def calendario_aciertos(resultados, mes, *, juego, hora, tab, id_, sin_sorteo=()):
    """resultados indexa por fecha el puesto del ganador y su procedencia."""
    hoy = hoy_caracas()
    try:
        primer_dia = datetime.strptime(mes or hoy.strftime("%Y-%m"), "%Y-%m").date()
        if not 2000 <= primer_dia.year <= 2100:
            raise ValueError
    except (TypeError, ValueError):
        primer_dia = hoy.replace(day=1)
    anterior = (primer_dia - timedelta(days=1)).strftime("%Y-%m")
    siguiente = (primer_dia.replace(day=28) + timedelta(days=4)).strftime("%Y-%m")
    nombre_mes = f'{MESES[primer_dia.month - 1].capitalize()} {primer_dia.year}'
    semanas = []
    for semana in calendar.Calendar().monthdayscalendar(primer_dia.year, primer_dia.month):
        celdas = []
        for dia in semana:
            if not dia:
                celdas.append('<span class="cal-vacio" aria-hidden="true"></span>')
                continue
            fecha = primer_dia.replace(day=dia).isoformat()
            puesto, origen = resultados.get(fecha, (None, ""))
            clase, detalle = "cal-dia", "Sin sorteo" if fecha in sin_sorteo else "Sin datos"
            if puesto is not None:
                clase += " cal-acierto" if puesto <= 5 else " cal-top15" if puesto <= 15 else " cal-fallo"
                detalle = f"{puesto}º puesto"
            titulo = f'{fecha} · {detalle} · {juego} {hora}' + (f' · {origen}' if origen else '')
            actual = ' aria-current="date"' if fecha == hoy.isoformat() else ''
            celdas.append(f'<span class="{clase}" title="{esc(titulo)}" aria-label="{esc(titulo)}"{actual}>'
                          f'<b>{dia}</b><small>{detalle}</small></span>')
        semanas.append(f'<div class="cal-semana">{"".join(celdas)}</div>')
    etiquetas = ''.join(f'<span>{d}</span>' for d in ("L", "M", "X", "J", "V", "S", "D"))
    return (f'<section class="card calendario" id="{id_}" aria-labelledby="{id_}-titulo">'
            f'<div class="jh"><div><h2 id="{id_}-titulo">Calendario de aciertos</h2>'
            f'<p class="cal-sub">{juego} · {hora} · Top-15</p></div></div>'
            f'<nav class="cal-nav" aria-label="Cambiar mes"><a href="/?tab={tab}&amp;mes={anterior}#{id_}" '
            f'aria-label="Mes anterior">‹</a><b>{nombre_mes}</b><a href="/?tab={tab}&amp;mes={siguiente}#{id_}" '
            f'aria-label="Mes siguiente">›</a></nav>'
            f'<div class="cal-grid" aria-label="{nombre_mes}"><div class="cal-semana cal-cab">{etiquetas}</div>'
            f'{"".join(semanas)}</div><p class="cal-leyenda"><span><i class="cal-ref intenso"></i>Top-5</span>'
            '<span><i class="cal-ref"></i>puestos 6–15</span><span><i class="cal-ref gris"></i>fuera del Top-15</span></p>'
            f'<p class="note">Solo se evalúan pronósticos guardados antes de las {hora}.</p></section>')


def esc(s):
    return _html.escape(str(s))


def guardar_json(ruta, d, indent=None):
    """Escritura atómica: un corte a mitad no deja el archivo a medias."""
    tmp = ruta + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=indent)
    os.replace(tmp, ruta)


def fx(n, clase):
    """Casilla de fichas: número relleno si se juega, raya tenue si no."""
    if not n:
        return '<span class="fx z" aria-label="sin fichas">–</span>'
    return f'<span class="fx {clase}" aria-label="{n} ficha{"s" if n != 1 else ""}">{n}</span>'


COLS = ('<li class="cols" aria-hidden="true"><span></span><span></span><span>Animal</span>'
        '<span>Top-5</span><span>Ponde&shy;rado</span></li>')


def fila(r, num_, nombre, sub, f5, fp):
    return (f'<li><span class="rk">{r}</span><span class="n">{esc(num_)}</span>'
            f'<span class="nm">{esc(nombre)}<small>{sub}</small></span>'
            f'{fx(f5, "a")}{fx(fp, "b")}</li>')


def nav(tab, atras, total):
    """Flechas para ver el Top congelado de sorteos anteriores (atras=0: el próximo)."""
    def enlace(n, txt):
        return f'<a href="/?tab={tab}' + (f'&amp;atras={n}' if n else '') + f'">{txt}</a>'
    ant = enlace(atras + 1, "‹ Anterior") if atras < total else '<span class="off">‹ Anterior</span>'
    sig = enlace(atras - 1, "Siguiente ›") if atras > 0 else '<span class="off">Siguiente ›</span>'
    pos = "próximo sorteo" if atras == 0 else f"hace {atras} sorteo{'s' if atras > 1 else ''}"
    return f'<nav class="histnav" aria-label="Sorteos anteriores">{ant}<span class="pos">{pos}</span>{sig}</nav>'


def sec(id_, titulo, meta, cuerpo, abierto=False):
    """Desplegable de la página (se recuerda abierto/cerrado en el navegador)."""
    return (f'<details class="sec" id="{id_}" data-rec{" open" if abierto else ""}>'
            f'<summary><span class="st"><h2>{titulo}</h2><span class="meta">{meta}</span></span>'
            f'<span class="chev" aria-hidden="true"></span></summary>'
            f'<div class="cuerpo">{cuerpo}</div></details>')


def compartir(juego, animales, anti=(), cuando=None):
    """Bloque «Compartir» (el JS vive en static/app.js). `cuando` es opcional: RD no lo lleva."""
    op_anti = ('<option value="anti">Anti Top 15</option><option value="ambos">Top 15 + Anti 15</option>'
               if anti else "")
    f = f' data-f="{esc(cuando)}"' if cuando is not None else ""
    return (f'<div class="compartir" data-t="{esc(juego)}"{f} data-a="{esc("|".join(animales[:15]))}"'
            f' data-x="{esc("|".join(anti))}">'
            '<select aria-label="Qué compartir"><option value="5">Top 5</option><option value="15">Top 15</option>'
            f'{op_anti}</select>'
            '<input type="text" inputmode="decimal" placeholder="$ por animal" aria-label="Monto por animal">'
            '<button type="button" class="sec">Compartir</button></div>')


def respaldo_zip(carpeta, archivos, extra=None):
    """Zip en memoria con los archivos de datos vivos que existan en `carpeta` (el marcador y los historiales);
    `extra` = {nombre: texto} se agrega tal cual (p. ej. un LEEME)."""
    import io as _io, zipfile
    buf = _io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre in archivos:
            ruta = os.path.join(carpeta, nombre)
            if os.path.isfile(ruta):
                z.write(ruta, nombre.replace(os.sep, "/"))
        for nombre, texto in (extra or {}).items():
            z.writestr(nombre, texto)
    return buf.getvalue()
