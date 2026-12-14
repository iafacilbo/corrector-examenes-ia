#!/usr/bin/env python3
"""Verifica que una transcripción se pueda calificar, antes de calificar nada.

El pipeline es transcribir → segmentar → calificar → verificar → registrar, y los
dos primeros pasos eran prosa: `corregir-tanda/SKILL.md` dice "lo que no se lee se
transcribe como [ILEGIBLE]" y "si una pregunta no aparece, marcala dudosa", pero
nada lo comprobaba. Este script convierte eso en un exit code, igual que
validar-rubrica.py hizo con las reglas de la rúbrica:

    0 → la transcripción se puede segmentar y calificar (puede traer avisos)
    1 → al menos un error: NO se pasa a calificar
    2 → algún archivo no se pudo leer o está fuera del formato

Dos artefactos:

    manifiesto.md              alumno → páginas del PDF. Con un escaneo único de
                               toda la tanda, contar archivos en examenes/ da 1,
                               no 30: el manifiesto es la única fuente honesta
                               del "cuántos alumnos hay". Lo propone el modelo
                               leyendo el PDF y lo CONFIRMA EL DOCENTE.
    <alumno>.transcripcion.md  un bloque por pregunta, con su estado.

LOS CUATRO ESTADOS, y por qué 'en_blanco' no es 'no_detectada':

    transcripta   el alumno contestó y se lee
    ilegible      contestó y hay algo que no se lee (marcado [ILEGIBLE])
    en_blanco     LA PREGUNTA ESTÁ EN LA HOJA y el alumno no contestó
    no_detectada  la pregunta NO APARECE en la hoja

Los dos últimos se ven parecidos —los dos van sin texto— y significan cosas
opuestas para la corrección. Una respuesta en blanco la contesta la rúbrica: los
descriptores dicen qué nivel le corresponde ("o deja la respuesta en blanco"), así
que se califica. Que una pregunta no aparezca en la hoja no lo contesta nadie:
puede ser un examen mal escaneado o mal partido, y eso va a dudoso para que lo
mire el docente. Meter las dos en el mismo estado mandaba a dudoso algo que la
rúbrica ya había decidido.

Uso:
    # solo el manifiesto, para que el docente lo confirme antes de transcribir
    python3 .claude/scripts/verificar-transcripcion.py rubricas/X.yaml resultados/tanda/manifiesto.md

    # el manifiesto y las transcripciones ya escritas
    python3 .claude/scripts/verificar-transcripcion.py rubricas/X.yaml \
        resultados/tanda/manifiesto.md resultados/tanda/*.transcripcion.md

    python3 .claude/scripts/verificar-transcripcion.py ... --json

LÍMITES CONOCIDOS:

- Verifica que la transcripción sea COHERENTE, no que sea FIEL. Que el bloque de
  P2 diga lo que el alumno escribió en la hoja no lo puede saber ningún script:
  eso lo confirma el docente mirando el escaneo.
- Lo mismo con el manifiesto: comprueba que los rangos de páginas sean coherentes
  entre sí, no que la página 4 sea de verdad la hoja de bruno-diaz.
- Un `estado: transcripta` con texto inventado de punta a punta pasa. Lo que el
  script sí impide es lo contrario: rellenar con texto una pregunta declarada
  ilegible o no detectada, que es el error que CLAUDE.md prohíbe por nombre.
"""

import argparse
import importlib.util
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
VALIDADOR = os.path.join(AQUI, "validar-rubrica.py")


def _cargar_validador():
    """Importa validar-rubrica.py pese al guion del nombre de archivo."""
    spec = importlib.util.spec_from_file_location("validar_rubrica", VALIDADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


v = _cargar_validador()

ErrorDeParseo = v.ErrorDeParseo

# --- Esquema -----------------------------------------------------------------

# transcripta   → se leyó entera y se puede calificar
# ilegible      → hay letra que no se lee; la marca [ILEGIBLE] dice dónde
# no_detectada  → la pregunta no aparece contestada en la hoja
# Los dos últimos van a dudoso en la calificación: nunca se infiere "lo que
# seguramente quiso decir".
EN_BLANCO = "en_blanco"
ESTADOS = ("transcripta", "ilegible", EN_BLANCO, "no_detectada")
MARCA_ILEGIBLE = "[ILEGIBLE]"

CAMPOS_MANIFIESTO = ("examen", "origen", "paginas_totales")
CAMPO_ALUMNO = "paginas"
CAMPOS_TRANSCRIPCION = ("alumno", "examen", "origen")

SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
RANGO = re.compile(r"^(\d+)\s*-\s*(\d+)$")
# Una línea "clave: valor" con la clave en una sola palabra minúscula. Sirve
# para distinguir un campo de una línea de prosa del preámbulo: así "orijen:
# x.pdf" no se traga como texto libre, pero "Sin errores ni avisos: los dos
# alumnos tienen su transcripción" sí.
CAMPO = re.compile(r"^([a-z][a-z0-9_]*):(\s|$)")
ENCABEZADO_ALUMNO = re.compile(r"^##\s+(\S+)\s*$")
ENCABEZADO_PREGUNTA = re.compile(r"^##\s+(\S+)\s*$")
# "examenes/tanda-3roA.pdf · paginas 5-6" — el separador es '·', como en el
# resto de los artefactos del proyecto.
ORIGEN = re.compile(r"^(.+?)\s+·\s+paginas\s+(\d+)\s*-\s*(\d+)$")


class InformeTranscripcion(v.Informe):
    """Mismo formato que el del validador; lo que se aprueba es la transcripción."""

    SUJETO = "transcripción"


def _colapsar(texto):
    """Colapsa saltos de línea y espacios repetidos."""
    return " ".join((texto or "").split())


def _bajo(ruta, directorio):
    """True si `ruta` cuelga de `directorio` (comparando con barras, no con os.sep)."""
    esperado = directorio.replace(os.sep, "/").rstrip("/")
    return ruta.replace(os.sep, "/").startswith(esperado + "/")


# --- Lectura del manifiesto --------------------------------------------------

class AlumnoDelManifiesto(object):
    """Un alumno y el rango de páginas del PDF que le corresponde."""

    def __init__(self, slug, linea):
        self.slug = slug
        self.linea = linea
        self.paginas = None     # el texto crudo, tal cual se escribió
        self.desde = None
        self.hasta = None

    @property
    def donde(self):
        return self.slug

    def como_dict(self):
        return {"alumno": self.slug, "paginas": self.paginas,
                "desde": self.desde, "hasta": self.hasta}


def leer(ruta):
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            return f.read()
    except IOError as exc:
        raise ErrorDeParseo("no se pudo leer el archivo: %s" % exc.strerror)
    except UnicodeDecodeError:
        raise ErrorDeParseo("el archivo no está en UTF-8")


def parsear_manifiesto(texto):
    """Lee el manifiesto y devuelve (cabecera, [AlumnoDelManifiesto]).

    Acepta exactamente esta forma y nada más:

        # Manifiesto — tanda de 3ro A

        examen: primer-parcial-ciencias-naturales
        origen: examenes/tanda-3roA.pdf
        paginas_totales: 11

        ## ana-quiroga

        paginas: 2-3

    Antes del primer bloque va la explicación para el docente, en texto libre. Lo
    que ahí tenga forma de campo ('clave: valor', clave en una palabra) tiene que
    ser uno de los tres campos de cabecera: si no, corta con ErrorDeParseo y el
    número de línea. Un 'orijen:' mal escrito no se traga como prosa, y un
    manifiesto adivinado es un alumno mal partido.

    Dentro de un bloque no se acepta texto libre: eso ya lo escribe el modelo.
    """
    cabecera = {}
    alumnos = []
    actual = None

    for numero, cruda in enumerate(texto.splitlines(), start=1):
        desnuda = cruda.strip()
        if not desnuda:
            continue

        if desnuda.startswith("## "):
            encabezado = ENCABEZADO_ALUMNO.match(desnuda)
            if not encabezado:
                raise ErrorDeParseo("línea %d: encabezado de alumno mal formado; se "
                                    "esperaba '## juan-perez'" % numero)
            actual = AlumnoDelManifiesto(encabezado.group(1), numero)
            alumnos.append(actual)
            continue

        if desnuda.startswith("#"):
            if actual is None:
                continue  # el título del archivo, para que el docente lo lea
            raise ErrorDeParseo("línea %d: título dentro del bloque de un alumno" % numero)

        if actual is None and not CAMPO.match(desnuda):
            continue  # prosa del preámbulo: la explicación para el docente

        if ":" not in desnuda:
            raise ErrorDeParseo("línea %d: se esperaba 'campo: valor' y hay %r"
                                % (numero, desnuda))
        clave, _, valor = desnuda.partition(":")
        clave, valor = clave.strip(), valor.strip()

        if actual is None:
            if clave not in CAMPOS_MANIFIESTO:
                raise ErrorDeParseo("línea %d: campo de cabecera desconocido %r; los "
                                    "campos son: %s"
                                    % (numero, clave, ", ".join(CAMPOS_MANIFIESTO)))
            if clave in cabecera:
                raise ErrorDeParseo("línea %d: campo '%s' repetido" % (numero, clave))
            cabecera[clave] = valor
            continue

        if clave != CAMPO_ALUMNO:
            raise ErrorDeParseo("línea %d: dentro de un alumno solo va '%s:' y hay %r"
                                % (numero, CAMPO_ALUMNO, clave))
        if actual.paginas is not None:
            raise ErrorDeParseo("línea %d: campo 'paginas' repetido en el mismo alumno"
                                % numero)
        actual.paginas = valor

    return cabecera, alumnos


# --- Lectura de una transcripción --------------------------------------------

class BloqueDePregunta(object):
    """Una pregunta transcripta: su estado y el texto que se leyó en la hoja."""

    def __init__(self, identificador, linea):
        self.id = identificador
        self.linea = linea
        self.estado = None
        self.respuesta = None   # None = no hay bloque 'respuesta:'; "" = vacío

    @property
    def donde(self):
        return self.id

    def como_dict(self):
        return {"id": self.id, "estado": self.estado, "respuesta": self.respuesta}


def parsear_transcripcion(texto):
    """Lee una transcripción y devuelve (cabecera, [BloqueDePregunta]).

    Acepta exactamente esta forma y nada más:

        alumno: ana-quiroga
        examen: primer-parcial-ciencias-naturales
        origen: examenes/tanda-3roA.pdf · paginas 2-3

        ## P1

        estado: transcripta
        respuesta:
        > Sirven para absorber el agua y los minerales de la tierra.
    """
    cabecera = {}
    bloques = []
    actual = None
    leyendo_respuesta = False
    renglones = []

    def cerrar_respuesta():
        if actual is not None and actual.respuesta is not None:
            actual.respuesta = "\n".join(renglones)
        del renglones[:]

    for numero, cruda in enumerate(texto.splitlines(), start=1):
        desnuda = cruda.strip()

        if desnuda.startswith("## "):
            cerrar_respuesta()
            leyendo_respuesta = False
            encabezado = ENCABEZADO_PREGUNTA.match(desnuda)
            if not encabezado:
                raise ErrorDeParseo("línea %d: encabezado de pregunta mal formado; se "
                                    "esperaba '## P1'" % numero)
            actual = BloqueDePregunta(encabezado.group(1), numero)
            bloques.append(actual)
            continue

        if leyendo_respuesta:
            if desnuda.startswith(">"):
                renglones.append(desnuda[1:].strip())
                continue
            if not desnuda:
                continue
            cerrar_respuesta()
            leyendo_respuesta = False

        if not desnuda:
            continue

        if desnuda.startswith("#"):
            if actual is None:
                continue  # título del archivo
            raise ErrorDeParseo("línea %d: título dentro del bloque de una pregunta"
                                % numero)

        if desnuda == "respuesta:":
            if actual is None:
                raise ErrorDeParseo("línea %d: 'respuesta:' antes del primer '## P1'"
                                    % numero)
            if actual.respuesta is not None:
                raise ErrorDeParseo("línea %d: 'respuesta' repetida en la misma pregunta"
                                    % numero)
            actual.respuesta = ""
            leyendo_respuesta = True
            continue

        if actual is None and not CAMPO.match(desnuda):
            continue  # prosa del preámbulo: la explicación para el docente

        if ":" not in desnuda:
            raise ErrorDeParseo("línea %d: se esperaba 'campo: valor' y hay %r"
                                % (numero, desnuda))
        clave, _, valor = desnuda.partition(":")
        clave, valor = clave.strip(), valor.strip()

        if actual is None:
            if clave not in CAMPOS_TRANSCRIPCION:
                raise ErrorDeParseo("línea %d: campo de cabecera desconocido %r; los "
                                    "campos son: %s"
                                    % (numero, clave, ", ".join(CAMPOS_TRANSCRIPCION)))
            if clave in cabecera:
                raise ErrorDeParseo("línea %d: campo '%s' repetido" % (numero, clave))
            cabecera[clave] = valor
            continue

        if clave != "estado":
            raise ErrorDeParseo("línea %d: dentro de una pregunta solo van 'estado:' y "
                                "'respuesta:', y hay %r" % (numero, clave))
        if actual.estado is not None:
            raise ErrorDeParseo("línea %d: campo 'estado' repetido en la misma pregunta"
                                % numero)
        actual.estado = valor

    cerrar_respuesta()
    return cabecera, bloques


# --- Lectura de la rúbrica ---------------------------------------------------

def ids_de(rubrica):
    """Los id de pregunta de la rúbrica, en orden."""
    encontrados = []
    for pregunta in rubrica.get("preguntas") or []:
        if isinstance(pregunta, dict) and isinstance(pregunta.get("id"), str):
            encontrados.append(pregunta["id"])
    return encontrados


def cargar_rubrica_validada(ruta, informe):
    """Carga la rúbrica y frena si no pasa el validador. Devuelve el dict o None.

    Verificar una transcripción contra una rúbrica rota no significa nada: si le
    faltan preguntas, "hay bloque para todos los id" no prueba nada. El orden del
    pipeline es validar la rúbrica y recién después transcribir.
    """
    datos = v.cargar(ruta)
    previo = v.Informe(ruta)
    v.validar(datos, previo)
    if previo.errores:
        informe.error("rúbrica", "%s no pasa validar-rubrica.py (%s); corré el validador "
                                 "y arreglá la rúbrica antes de transcribir"
                      % (ruta, v._plural(len(previo.errores), "error", "errores")))
        return None
    return datos


# --- Reglas del manifiesto ---------------------------------------------------

def validar_manifiesto(rubrica, cabecera, alumnos, informe, dir_examenes):
    for campo in CAMPOS_MANIFIESTO:
        if campo not in cabecera or not cabecera[campo]:
            informe.error("manifiesto", "falta el campo de cabecera '%s'" % campo)

    examen = cabecera.get("examen")
    if examen and examen != rubrica.get("examen"):
        informe.error("manifiesto", "el manifiesto es del examen '%s' y la rúbrica es de "
                                    "'%s'" % (examen, rubrica.get("examen")))

    origen = cabecera.get("origen")
    if origen:
        if not _bajo(origen, dir_examenes):
            informe.error("manifiesto", "el 'origen' %r no está en %s/: el escaneo original "
                                        "se lee de ahí y de ningún otro lado"
                          % (origen, dir_examenes.rstrip("/")))
        elif not os.path.isfile(origen):
            informe.error("manifiesto", "el 'origen' %r no existe" % origen)

    totales = _entero(cabecera.get("paginas_totales"))
    if cabecera.get("paginas_totales") and totales is None:
        informe.error("manifiesto", "'paginas_totales' no es un número entero: %r"
                      % cabecera["paginas_totales"])
    elif totales is not None and totales <= 0:
        informe.error("manifiesto", "'paginas_totales' tiene que ser mayor que 0")
        totales = None

    if not alumnos:
        informe.error("manifiesto", "no hay ningún alumno; con un PDF único, el manifiesto "
                                    "es la única fuente del 'cuántos alumnos hay'")
        return

    vistos = set()
    for alumno in alumnos:
        if not SLUG.match(alumno.slug):
            informe.error(alumno.donde, "el nombre no es kebab-case; de ahí salen "
                                        "<alumno>.transcripcion.md e informes/<alumno>.md")
        if alumno.slug in vistos:
            informe.error(alumno.donde, "el alumno está repetido en el manifiesto")
        vistos.add(alumno.slug)
        _validar_rango(alumno, totales, informe)

    _validar_solapamientos(alumnos, informe)
    _avisar_paginas_sueltas(alumnos, totales, informe)


def _entero(valor):
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return None


def _validar_rango(alumno, totales, informe):
    if alumno.paginas is None:
        informe.error(alumno.donde, "falta 'paginas': sin el rango no se sabe qué hojas "
                                    "son suyas")
        return
    rango = RANGO.match(alumno.paginas)
    if not rango:
        informe.error(alumno.donde, "'paginas: %s' no tiene la forma 'N-M'" % alumno.paginas)
        return
    alumno.desde, alumno.hasta = int(rango.group(1)), int(rango.group(2))
    if alumno.desde < 1:
        informe.error(alumno.donde, "las páginas se cuentan desde 1")
    if alumno.desde > alumno.hasta:
        informe.error(alumno.donde, "el rango '%s' empieza después de terminar"
                      % alumno.paginas)
    if totales is not None and alumno.hasta > totales:
        informe.error(alumno.donde, "el rango '%s' se pasa de las %d páginas del PDF"
                      % (alumno.paginas, totales))


def _validar_solapamientos(alumnos, informe):
    """Una página no puede ser de dos alumnos: ahí se mezclan dos exámenes."""
    ocupadas = {}
    for alumno in alumnos:
        if alumno.desde is None or alumno.desde > alumno.hasta:
            continue
        for pagina in range(alumno.desde, alumno.hasta + 1):
            duenio = ocupadas.get(pagina)
            if duenio is not None and duenio != alumno.slug:
                informe.error(alumno.donde, "la página %d ya es de '%s': una hoja no puede "
                                            "ser de dos alumnos" % (pagina, duenio))
                break
            ocupadas[pagina] = alumno.slug


def _avisar_paginas_sueltas(alumnos, totales, informe):
    if totales is None:
        return
    asignadas = set()
    for alumno in alumnos:
        if alumno.desde is not None and alumno.desde <= alumno.hasta:
            asignadas.update(range(alumno.desde, alumno.hasta + 1))
    sueltas = [p for p in range(1, totales + 1) if p not in asignadas]
    if sueltas:
        informe.aviso("manifiesto", "sin alumno asignado: %s. Puede ser la carátula, pero "
                                    "también una hoja que se pasó por alto"
                      % _lista(["página %d" % p for p in sueltas]))


def _lista(elementos, tope=8):
    if len(elementos) > tope:
        return "%s y %d más" % (", ".join(elementos[:tope]), len(elementos) - tope)
    return ", ".join(elementos)


# --- Reglas de una transcripción ---------------------------------------------

def validar_transcripcion(rubrica, manifiesto, alumnos, cabecera, bloques, informe,
                          dir_examenes):
    esperado = _validar_cabecera(rubrica, manifiesto, alumnos, cabecera, informe,
                                 dir_examenes)
    _validar_preguntas(rubrica, bloques, informe)
    for bloque in bloques:
        _validar_bloque(bloque, informe)
    return esperado


def _validar_cabecera(rubrica, manifiesto, alumnos, cabecera, informe, dir_examenes):
    for campo in CAMPOS_TRANSCRIPCION:
        if campo not in cabecera or not cabecera[campo]:
            informe.error("cabecera", "falta el campo '%s'" % campo)

    examen = cabecera.get("examen")
    if examen and examen != rubrica.get("examen"):
        informe.error("cabecera", "la transcripción es del examen '%s' y la rúbrica es de "
                                  "'%s'" % (examen, rubrica.get("examen")))

    alumno = cabecera.get("alumno")
    del_manifiesto = alumnos.get(alumno) if alumno else None
    if alumno and del_manifiesto is None:
        informe.error("cabecera", "el alumno '%s' no figura en el manifiesto; el manifiesto "
                                  "es el que dice cuántos alumnos hay" % alumno)

    origen = cabecera.get("origen")
    if not origen:
        return del_manifiesto

    partes = ORIGEN.match(origen)
    if not partes:
        informe.error("cabecera", "el 'origen' %r no tiene la forma "
                                  "'<archivo> · paginas N-M'" % origen)
        return del_manifiesto

    archivo, desde, hasta = partes.group(1), int(partes.group(2)), int(partes.group(3))
    if not _bajo(archivo, dir_examenes):
        informe.error("cabecera", "el 'origen' %r no está en %s/" % (archivo,
                      dir_examenes.rstrip("/")))
    elif not os.path.isfile(archivo):
        informe.error("cabecera", "el 'origen' %r no existe" % archivo)

    if manifiesto.get("origen") and archivo != manifiesto["origen"]:
        informe.error("cabecera", "el 'origen' apunta a %r y el manifiesto declara %r"
                      % (archivo, manifiesto["origen"]))

    if del_manifiesto is not None and del_manifiesto.desde is not None:
        if (desde, hasta) != (del_manifiesto.desde, del_manifiesto.hasta):
            informe.error("cabecera", "dice páginas %d-%d y el manifiesto le asigna a '%s' "
                                      "las %d-%d"
                          % (desde, hasta, del_manifiesto.slug,
                             del_manifiesto.desde, del_manifiesto.hasta))
    return del_manifiesto


def _validar_preguntas(rubrica, bloques, informe):
    esperados = ids_de(rubrica)
    vistos = []
    for bloque in bloques:
        if bloque.id in vistos:
            informe.error(bloque.donde, "el bloque está repetido")
        elif bloque.id not in esperados:
            informe.error(bloque.donde, "no es una pregunta de la rúbrica; las preguntas "
                                        "son: %s" % ", ".join(esperados))
        vistos.append(bloque.id)

    faltantes = [i for i in esperados if i not in vistos]
    for identificador in faltantes:
        informe.error(identificador, "la rúbrica tiene esta pregunta y la transcripción no "
                                     "trae su bloque")


def _validar_bloque(bloque, informe):
    if bloque.estado is None:
        informe.error(bloque.donde, "falta 'estado'; tiene que ser uno de: %s"
                      % ", ".join(ESTADOS))
        return
    if bloque.estado not in ESTADOS:
        informe.error(bloque.donde, "'estado: %s' no existe; tiene que ser uno de: %s"
                      % (bloque.estado, ", ".join(ESTADOS)))
        return
    if bloque.respuesta is None:
        informe.error(bloque.donde, "falta el bloque 'respuesta:'")
        return

    texto = _colapsar(bloque.respuesta)

    if bloque.estado == "transcripta":
        if not texto:
            informe.error(bloque.donde, "está 'transcripta' pero la respuesta está vacía")
        elif MARCA_ILEGIBLE in texto:
            informe.error(bloque.donde, "está 'transcripta' pero la respuesta tiene %s: si "
                                        "hay algo que no se lee, el estado es 'ilegible'"
                          % MARCA_ILEGIBLE)
        return

    if bloque.estado == "ilegible":
        if not texto:
            informe.error(bloque.donde, "está 'ilegible' pero no hay nada transcripto; si no "
                                        "se encontró la pregunta, el estado es 'no_detectada'")
        elif MARCA_ILEGIBLE not in texto:
            informe.error(bloque.donde, "está 'ilegible' pero la respuesta no marca con %s "
                                        "qué parte no se lee" % MARCA_ILEGIBLE)
        else:
            informe.aviso(bloque.donde, "ilegible: queda como dudoso, no se califica")
        return

    if bloque.estado == EN_BLANCO:
        if texto:
            informe.error(bloque.donde, "está 'en_blanco' pero trae texto: si el alumno "
                                        "escribió algo, el estado es 'transcripta' o "
                                        "'ilegible'")
        else:
            informe.aviso(bloque.donde, "en blanco: la pregunta está en la hoja y el alumno "
                                        "no contestó. SÍ se califica, con el nivel que la "
                                        "rúbrica le dé a una respuesta en blanco")
        return

    # no_detectada
    if texto:
        informe.error(bloque.donde, "está 'no_detectada' pero trae texto: si la pregunta no "
                                    "aparece en la hoja no se rellena con nada")
    else:
        informe.aviso(bloque.donde, "no detectada en la hoja: queda como dudoso, no se "
                                    "califica")


# --- Orquestación ------------------------------------------------------------

def verificar(ruta_rubrica, ruta_manifiesto, rutas_transcripciones, dir_examenes="examenes"):
    """Devuelve (informes, codigo). El primer informe es siempre el del manifiesto."""
    informe = InformeTranscripcion(ruta_manifiesto)
    informes = [informe]

    try:
        rubrica = cargar_rubrica_validada(ruta_rubrica, informe)
    except ErrorDeParseo as exc:
        informe.error("rúbrica", "%s: %s" % (ruta_rubrica, exc))
        return informes, 2
    if rubrica is None:
        return informes, 1

    try:
        cabecera, alumnos = parsear_manifiesto(leer(ruta_manifiesto))
    except ErrorDeParseo as exc:
        informe.error("archivo", str(exc))
        return informes, 2

    validar_manifiesto(rubrica, cabecera, alumnos, informe, dir_examenes)
    por_slug = {}
    for alumno in alumnos:
        por_slug.setdefault(alumno.slug, alumno)

    codigo = 0
    transcriptos = set()
    for ruta in rutas_transcripciones:
        propio = InformeTranscripcion(ruta)
        informes.append(propio)
        try:
            cabecera_t, bloques = parsear_transcripcion(leer(ruta))
        except ErrorDeParseo as exc:
            propio.error("archivo", str(exc))
            codigo = 2
            continue
        validar_transcripcion(rubrica, cabecera, por_slug, cabecera_t, bloques, propio,
                              dir_examenes)
        if cabecera_t.get("alumno"):
            transcriptos.add(cabecera_t["alumno"])

    _avisar_conteo(informe, alumnos, rutas_transcripciones, transcriptos, ruta_manifiesto)

    if codigo == 2:
        return informes, 2
    return informes, (0 if all(i.valida for i in informes) else 1)


def _avisar_conteo(informe, alumnos, rutas, transcriptos, ruta_manifiesto):
    """El conteo entrada/salida de CLAUDE.md, en miniatura y ya en esta etapa."""
    if not alumnos:
        return

    if not rutas:
        directorio = os.path.dirname(ruta_manifiesto) or "."
        sin_archivo = [a.slug for a in alumnos
                       if not os.path.isfile(os.path.join(directorio,
                                                          "%s.transcripcion.md" % a.slug))]
        if sin_archivo:
            informe.aviso("manifiesto", "solo se verificó el manifiesto; todavía no tienen "
                                        "transcripción: %s" % _lista(sin_archivo))
        return

    faltan = [a.slug for a in alumnos if a.slug not in transcriptos]
    if faltan:
        informe.aviso("manifiesto", "el manifiesto tiene %d alumno(s) y se verificaron %d "
                                    "transcripción(es); falta: %s"
                      % (len(alumnos), len(rutas), _lista(faltan)))


# --- Entrada de línea de comandos --------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Verifica el manifiesto y las transcripciones de una tanda.")
    parser.add_argument("rubrica", help="rubricas/<examen>.yaml")
    parser.add_argument("manifiesto", help="resultados/tanda/manifiesto.md")
    parser.add_argument("transcripciones", nargs="*",
                        help="resultados/tanda/<alumno>.transcripcion.md; sin ninguna, se "
                             "verifica solo el manifiesto")
    parser.add_argument("--json", action="store_true", dest="como_json",
                        help="salida JSON en vez de texto")
    parser.add_argument("--examenes", default="examenes", metavar="DIR",
                        help="directorio donde vive el escaneo (default: examenes). Se "
                             "cambia solo para las pruebas, que corren contra el fixture "
                             "de ejemplos/tanda/")
    args = parser.parse_args(argv)

    informes, codigo = verificar(args.rubrica, args.manifiesto, args.transcripciones,
                                 dir_examenes=args.examenes)

    if args.como_json:
        print(json.dumps([i.como_dict() for i in informes], ensure_ascii=False, indent=2))
    else:
        print("\n\n".join(i.como_texto() for i in informes))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
