# -*- coding: utf-8 -*-
"""Auto-resultado: busca el resultado de cada sorteo en la fuente publica y lo
anota solo, con el MISMO codigo del boton manual (servidor.registrar), unos
10 minutos despues de la hora del sorteo. No hay que teclear nada.

Honestidad: el pronostico del slot ya quedo guardado como pendiente ANTES de
que este script mirara el resultado (igual que el registro manual), asi que el
marcador sigue midiendo pronosticos hechos a ciegas.

Fuentes, en este orden:
  1. OFICIAL: lottoactivo.com, la casa que hace el sorteo (scraping/
     fuente_oficial.py). Es la primera porque publica antes que nadie y
     responde por fecha, asi que sirve igual para hoy que para dias atrasados.
  2. Tuazar, tabla SEMANAL (`.../resultados/anteriores/?d=AAAA-MM-DD`): espejo
     con lun-dom y la fecha en cada columna. Respaldo si la oficial no
     contesta.
  3. Tuazar, portada (`.../resultados/`): solo la jornada de hoy, sin fecha en
     la casilla. Ultimo recurso para el sorteo recien salido.

Por que la oficial va primera: el 2026-09-20 el sorteo de las 3:00 PM aun no
estaba en tuazar a las 15:12 y hubo que anotarlo a mano. El espejo siempre
copia con retraso; el original no.

Orden estricto: los sorteos se anotan del mas viejo al mas nuevo y solo si el
servidor espera exactamente ese slot; servidor.registrar() siempre llena el
primer hueco, asi que saltarse uno pondria el animal en la hora equivocada.
La unica excepcion son dias completos SIN sorteos (25-dic, 1-ene, feriados):
solo si la oficial responde bien con 0 sorteos y hay resultados en una fecha
posterior, se marca el dia en servidor LOG y se salta entero, sin inventar
resultados ni correr el historial.

Uso:
  python scraping/auto_resultado.py            # una pasada (la usa el planificador)
  python scraping/auto_resultado.py --demo     # dice que haria, sin anotar nada

El planificador vive en servidor.py (hilo daemon `auto_bucle`) y llama a
una_pasada() cada 5 minutos en horario de sorteo; la web tiene ademas el boton
"Buscar resultado ahora". Todo se loguea a stderr (visible en Railway).
"""
import os
import re
import sys
import time

# Todo el calendario de sorteos es hora de Caracas (UTC-4, sin DST), igual que
# servidor.py. En vez de depender de la zona del sistema, se calcula con UTC
# real menos 4 h: deterministico en Windows, Railway y cualquier contenedor.
from datetime import date, datetime, timedelta, timezone
CARACAS = timezone(timedelta(hours=-4))

RUTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RUTA)

from scraping import fuente_oficial

HORAS = ["8:00 AM", "9:00 AM", "10:00 AM", "11:00 AM", "12:00 PM", "1:00 PM",
         "2:00 PM", "3:00 PM", "4:00 PM", "5:00 PM", "6:00 PM", "7:00 PM"]
# La fuente publica el resultado ~10 min despues de la hora del sorteo; se
# consulta a partir de ahi y se reintenta en cada pasada hasta que aparezca.
ESPERA_TRAS_SORTEO = 10 * 60
MAX_POR_PASADA = 60            # tope de sorteos a recuperar de una sola vez
# Desde esta hora de Caracas, un día sin NINGÚN sorteo publicado (el último es
# a las 7 PM) se da por feriado y se pasa al día siguiente.
HORA_CIERRE_DIA = 20
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36")

POS = ["0", "00"] + [str(i) for i in range(1, 37)]
IDX = {p: i for i, p in enumerate(POS)}
# La oficial respondió bien (no None) con 0 sorteos en ese día: feriado, no retraso.
SIN_SORTEOS = object()

# animales tal como los escribe tuazar (mayusculas, sin acentos) -> codigo POS.
# El nombre manda sobre el numero: es lo unico que distingue "0" DELFIN de
# "00" BALLENA cuando la fuente escribe el numero sin el cero de adelante.
A_TZ = {
    "DELFIN": "0", "BALLENA": "00", "CARNERO": "1", "TORO": "2", "CIEMPIES": "3",
    "ALACRAN": "4", "LEON": "5", "RANA": "6", "PERICO": "7", "RATON": "8",
    "AGUILA": "9", "TIGRE": "10", "GATO": "11", "CABALLO": "12", "MONO": "13",
    "PALOMA": "14", "ZORRO": "15", "OSO": "16", "PAVO": "17", "BURRO": "18",
    "CHIVO": "19", "COCHINO": "20", "GALLO": "21", "CAMELLO": "22", "CEBRA": "23",
    "IGUANA": "24", "GALLINA": "25", "VACA": "26", "PERRO": "27", "ZAMURO": "28",
    "ELEFANTE": "29", "CAIMAN": "30", "LAPA": "31", "ARDILLA": "32", "PESCADO": "33",
    "VENADO": "34", "JIRAFA": "35", "CULEBRA": "36",
}


def log(msg):
    ahora = datetime.now(CARACAS).isoformat(timespec="seconds")
    sys.stderr.write("[auto] %s %s\n" % (ahora, msg))
    sys.stderr.flush()


def servidor_vivo():
    """El modulo servidor YA cargado, no una segunda copia.

    Cuando el servidor corre como script vive en sys.modules['__main__']; un
    `import servidor` a secas volveria a ejecutar el archivo, con su propio
    cache del modelo y su propio estado.
    """
    for clave in ("servidor", "__main__"):
        m = sys.modules.get(clave)
        if m is not None and hasattr(m, "registrar") and hasattr(m, "estado"):
            return m
    import servidor  # ejecucion suelta desde la linea de comandos
    return servidor


# ---------------------------------------------------------------- descarga
def bajar(url, intentos=3):
    """Descarga una pagina de tuazar. Devuelve el HTML o None.

    urllib con User-Agent de navegador basta (probado 2026-09-20). Si el sitio
    empieza a filtrar, scrapling (ya usado en scraping/core.py) toma el relevo
    cuando esta instalado.
    """
    for i in range(intentos):
        try:
            try:
                from scrapling import Fetcher
                page = Fetcher.get(url, stealthy_headers=True, timeout=45)
                html = page.body.decode("utf-8", "replace")
                if page.status == 200 and len(html) > 20000:
                    return html
                log("tuazar HTTP %s (%d bytes), reintento %d" % (page.status, len(html), i + 1))
            except ImportError:
                import urllib.request
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=45) as r:
                    html = r.read().decode("utf-8", "replace")
                if len(html) > 20000:
                    return html
                log("tuazar respuesta corta (%d bytes), reintento %d" % (len(html), i + 1))
        except Exception as e:  # noqa: BLE001
            log("fallo al bajar %s (intento %d): %r" % (url, i + 1, e))
        time.sleep(5 * (i + 1))
    return None


# ---------------------------------------------------------------- parseo
def _codigo(num_txt, animal_txt):
    """(codigo POS, nombre bonito) o (None, None) si no se reconoce."""
    animal_n = re.sub(r"[^A-Z]", "", animal_txt.upper())
    codigo = A_TZ.get(animal_n)
    if codigo is None:
        num = num_txt.strip()
        codigo = num if num in IDX else None
    if codigo is None:
        return None, None
    return codigo, animal_txt.strip().title()


RE_DIA = re.compile(r'lw-day-num">(\d{2})/(\d{2})/(\d{4})')
RE_FILA = re.compile(r"<tr>(.*?)</tr>", re.S)
RE_HORA = re.compile(r'lw-time"[^>]*>([^<]+)<')
RE_CELDA = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S)
RE_ANIMAL = re.compile(r'lw-animal-num">\s*([^<]*?)\s*</span>\s*'
                       r'<span class="lw-animal">\s*([^<]+?)\s*</span>', re.S)


def _seccion_lotto(html):
    """Trozo de HTML de la tarjeta 'Lotto Activo' (hay varias loterias)."""
    i = html.find('<h3 class="lw-title">Lotto Activo</h3>')
    if i < 0:
        return ""
    j = html.find('<div class="lw-card"', i)
    return html[i:j if j > i else len(html)]


def parse_semana(html):
    """Tabla semanal -> {(fecha ISO, h): (codigo, animal)}."""
    sec = _seccion_lotto(html)
    if not sec:
        return {}
    dias = ["%s-%s-%s" % (a, m, d) for d, m, a in RE_DIA.findall(sec)]
    if not dias:
        return {}
    out = {}
    for fila in RE_FILA.findall(sec):
        mh = RE_HORA.search(fila)
        if not mh or mh.group(1).strip() not in HORAS:
            continue
        h = HORAS.index(mh.group(1).strip())
        for i, celda in enumerate(RE_CELDA.findall(fila)):
            if i >= len(dias):
                break
            ma = RE_ANIMAL.search(celda)
            if not ma:
                continue                      # casilla vacia: sorteo sin publicar
            codigo, animal = _codigo(ma.group(1), ma.group(2))
            if codigo:
                out[(dias[i], h)] = (codigo, animal)
    return out


RE_PORTADA = re.compile(
    r'lc-tile-time">([^<]+)</div><div class="lc-tile-label">'
    r'<span class="lc-tile-num">([^<]*)</span>'
    r'<span class="lc-tile-animal">([^<]+)</span>')


def parse_portada(html, fecha):
    """Portada (solo la jornada de hoy) -> {(fecha, h): (codigo, animal)}."""
    i = html.find('<h3 class="lc-title">LOTTO ACTIVO</h3>')
    if i < 0:
        return {}
    j = html.find("lc-head", i + 100)
    sec = html[i:j if j > i else i + 12000]
    out = {}
    for hora_txt, num, animal in RE_PORTADA.findall(sec):
        hora_txt = hora_txt.strip()
        if hora_txt not in HORAS:
            continue
        codigo, nombre = _codigo(num, animal)
        if codigo:
            out[(fecha, HORAS.index(hora_txt))] = (codigo, nombre)
    return out


# ------------------------------------------------------- calendario y pasada
def lunes(d):
    return d - timedelta(days=d.weekday())


def _dia_sin_sorteos(f, hoy, cache_oficial):
    """Confirma que un día no tuvo sorteos, no que la fuente falló.

    Quien llama ya vio que la oficial respondió bien con 0 sorteos para `f`.
    Además exige que la jornada haya terminado (día pasado, u hoy desde las
    HORA_CIERRE_DIA) y que la fuente esté viva: publica algún día posterior o,
    si todavía no hay ninguno, alguno de los 7 anteriores. Esperar al día
    siguiente dejaba sin pronóstico el sorteo de las 8:00 AM.
    """
    if f > hoy or (f == hoy and datetime.now(CARACAS).hour < HORA_CIERRE_DIA):
        return False                       # hoy todavía puede publicar
    dia = (date.fromisoformat(f) + timedelta(days=1)).isoformat()
    while dia <= hoy:
        if dia not in cache_oficial:
            cache_oficial[dia] = fuente_oficial.resultados(dia)
        ofi = cache_oficial[dia]
        if ofi:                            # la fuente está viva y publica días posteriores
            return True
        if ofi is None:                    # la fuente falló: no concluir nada
            return False
        dia = (date.fromisoformat(dia) + timedelta(days=1)).isoformat()
    for atras in range(1, 8):
        dia = (date.fromisoformat(f) - timedelta(days=atras)).isoformat()
        if dia not in cache_oficial:
            cache_oficial[dia] = fuente_oficial.resultados(dia)
        ofi = cache_oficial[dia]
        if ofi is None:
            return False
        if ofi:
            return True
    return False


def revisar_marcados(servidor):
    """Quita la marca de «sin sorteos» si la oficial terminó publicando ese día.

    Solo mientras no haya resultados anotados después: así el orden no se rompe.
    """
    ultimo = servidor.cargar()[-1][0]
    for f in sorted(servidor.dias_sin_sorteos()):
        if f > ultimo and fuente_oficial.resultados(f):
            servidor.desmarcar_dia_sin_sorteos(f)
            log("DÍA %s: la oficial sí publicó sorteos, se quita la marca" % f)


def slots_pendientes(servidor, ahora=None):
    """Slots (fecha ISO, h) que faltan por anotar, del mas viejo al mas nuevo.

    Arranca donde el servidor espera llenar (su primer hueco) y avanza por el
    calendario hasta el ultimo sorteo cuya hora + ESPERA_TRAS_SORTEO ya paso.
    """
    ahora = ahora or datetime.now(CARACAS)
    e = servidor.estado(servidor.cargar())
    f, h = e["pf"], e["ph"]
    pend = []
    while len(pend) < MAX_POR_PASADA:
        cuando = datetime.combine(date.fromisoformat(f), datetime.min.time(),
                                  tzinfo=CARACAS) + timedelta(hours=8 + h)
        if ahora < cuando + timedelta(seconds=ESPERA_TRAS_SORTEO):
            break
        pend.append((f, h))
        f, h = servidor.siguiente(f, h)
    return pend


def una_pasada(demo=False):
    """Busca los resultados que faltan y los anota en orden. Devuelve cuantos."""
    servidor = servidor_vivo()
    if not demo:
        revisar_marcados(servidor)
    pend = slots_pendientes(servidor)
    if not pend:
        log("al dia: no falta ningun resultado")
        return 0
    log("faltan %d: %s%s" % (len(pend),
                             ", ".join("%s %s" % (f, HORAS[h]) for f, h in pend[:4]),
                             " …" if len(pend) > 4 else ""))

    hoy = datetime.now(CARACAS).date().isoformat()
    cache_semana, cache_oficial, portada = {}, {}, None

    def buscar(f, h):
        """Resultado del slot: primero la fuente oficial, luego el espejo.

        lottoactivo.com es quien publica el sorteo; tuazar lo copia minutos
        despues, asi que preguntando primero al original se anota a la primera
        y solo se cae al espejo si el original no contesta.
        """
        nonlocal portada
        if f not in cache_oficial:
            cache_oficial[f] = fuente_oficial.resultados(f)
        ofi = cache_oficial[f]
        if ofi == {} and _dia_sin_sorteos(f, hoy, cache_oficial):
            return SIN_SORTEOS
        if ofi:
            r = ofi.get((f, h))
            if r is not None:
                return r
        if ofi is None:
            # la oficial no respondio: se volvera a intentar en la proxima
            # pasada, pero para este slot se prueba el espejo ya mismo.
            cache_oficial.pop(f, None)
        sem = lunes(date.fromisoformat(f)).isoformat()
        if sem not in cache_semana:
            html = bajar("https://tuazar.com/loteria/animalitos/resultados/"
                         "anteriores/?d=" + f)
            cache_semana[sem] = parse_semana(html) if html else {}
            if html and not cache_semana[sem]:
                log("semana %s: parseo vacio, ¿cambio el HTML de tuazar?" % sem)
        r = cache_semana[sem].get((f, h))
        if r is None and f == hoy:
            if portada is None:
                html = bajar("https://tuazar.com/loteria/animalitos/resultados/")
                portada = parse_portada(html, hoy) if html else {}
            r = portada.get((f, h))
        return r

    anotados = 0
    saltado = None
    for f, h in pend:
        if saltado and f == saltado:
            continue                       # ya se saltó ese día entero
        r = buscar(f, h)
        if r is SIN_SORTEOS:
            if not demo:
                servidor.marcar_dia_sin_sorteos(f)
            log("DÍA SIN SORTEOS %s: confirmado por la oficial, se salta sin escribir resultados" % f)
            saltado = f
            continue                       # no romper: seguir recuperando los días posteriores
        if r is None:
            log("%s %s todavia no esta publicado; se reintenta luego" % (f, HORAS[h]))
            break          # nunca saltarse un slot: se anotaria en la hora equivocada
        codigo, animal = r
        # Cinturon de seguridad: el hueco que el servidor va a llenar tiene que
        # ser exactamente este (reloj corrido, jornada corta, edicion a mano).
        # En demo no se escribe, asi que el hueco no avanza: solo se comprueba
        # el primero.
        e = servidor.estado(servidor.cargar())
        if (e["pf"], e["ph"]) != (f, h) and not (demo and anotados):
            log("DESFASE: el servidor espera %s h%d y tocaba %s h%d; no se anota "
                "nada (revisalo a mano)" % (e["pf"], e["ph"], f, h))
            break
        if demo:
            log("[demo] anotaria %s %s -> %s %s" % (f, HORAS[h], codigo, animal))
            anotados += 1
            continue
        texto, _clase = servidor.registrar(codigo)
        log("ANOTADO %s %s -> %s %s | %s" % (f, HORAS[h], codigo, animal,
                                             re.sub(r"<[^>]+>", "", texto)))
        anotados += 1
    return anotados


if __name__ == "__main__":
    n = una_pasada(demo="--demo" in sys.argv)
    print("anotados: %d" % n)
