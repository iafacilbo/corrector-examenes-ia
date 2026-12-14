#!/usr/bin/env python3
"""Las tres reglas de validez de CLAUDE.md, convertidas en exit code.

Una calificación es válida sólo si cumple las tres, y hasta ahora las tres eran
prosa que el modelo tenía que acordarse de cumplir:

    1. CITA TEXTUAL      la cita literal de la respuesta que justifica el puntaje
    2. CRITERIO EXPLÍCITO el criterio y nivel exacto de la rúbrica aplicado
    3. SUMA RECALCULADA   total = Σ parciales, y total ≤ puntaje_maximo del examen

Si falta cualquiera de las tres, la calificación NO se registra: la pregunta va a
casos dudosos. Este script es lo que hace que ese "no se registra" sea mecánico —
`registrar-notas.py` lo llama y sólo escribe con exit 0.

    0 → la calificación se puede registrar (puede traer avisos)
    1 → al menos un error: NO se registra
    2 → algún archivo no se pudo leer o está fuera del formato

La cita se verifica como substring literal de la respuesta de ESA pregunta en el
`.transcripcion.md` del alumno, así que el verificador necesita los dos archivos.

LA ÚNICA EXCEPCIÓN A LA REGLA 1 es una respuesta 'en_blanco': se califica —los
descriptores de la rúbrica dicen qué nivel le toca a una hoja sin contestar— y va
SIN cita, porque de una hoja vacía no sale ninguna. La cita está para probar que
quien calificó no inventó la respuesta; ahí no hay nada que inventar, y la
evidencia es la hoja vacía que la transcripción ya verificó. Una 'no_detectada',
en cambio, sigue sin calificarse: que la pregunta no aparezca en la hoja no lo
decide ninguna rúbrica.

Uso:
    python3 .claude/scripts/verificar-calificacion.py rubricas/X.yaml \
        resultados/tanda/*.calificacion.md

    python3 .claude/scripts/verificar-calificacion.py ... --transcripciones DIR --json

SOBRE LAS PENALIZACIONES: la corrección va sin penalizaciones (decisión cerrada
del docente), así que el puntaje de una pregunta ES el puntaje del nivel, sin
aritmética intermedia. Toda penalización declarada en una calificación es error
automático.

LÍMITES CONOCIDOS:

- Verifica que la calificación esté JUSTIFICADA, no que sea JUSTA. Que el nivel
  elegido sea el que corresponde a esa respuesta lo decide quien califica; el
  script comprueba que el nivel exista, que el puntaje sea el suyo y que la cita
  sea real. Un nivel mal elegido con cita cierta pasa.
- La cita se compara como substring, ignorando espacios de más y mayúsculas pero
  NO los acentos. Detecta citas inventadas, no citas ciertas pero irrelevantes.
  (calibrar-rubrica.py compara con caso: allá los pilotos los escribe el docente
  copiando y pegando, acá la cita la reescribe quien califica.)
- No comprueba que quien calificó estuviera ciego. El token prueba de qué
  respuesta y de qué alumno es una calificación; la ceguera la garantiza quien
  llama a preparar-correccion.py.
- No cuenta alumnos ni informes: ese es el conteo entrada/salida del cierre de
  tanda, no de un archivo suelto.
"""

import argparse
import importlib.util
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
PREPARADOR = os.path.join(AQUI, "preparar-correccion.py")


def _cargar_preparador():
    """Importa preparar-correccion.py pese al guion del nombre de archivo.

    De ahí sale token_de(), que es lo que permite recomputar el token y confirmar
    que una calificación se escribió para esa respuesta de ese alumno. Arrastra
    verificar-transcripcion.py y validar-rubrica.py con él.
    """
    spec = importlib.util.spec_from_file_location("preparar_correccion", PREPARADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


p = _cargar_preparador()
t = p.t
v = p.v

ErrorDeParseo = t.ErrorDeParseo
_colapsar = t._colapsar


def _comparable(texto):
    """Cómo se compara una cita con la respuesta: sin espacios de más y sin caso.

    Los acentos SÍ cuentan: 'el niño' y 'el nino' son textos distintos y uno de
    los dos no está en la hoja. La mayúscula inicial no: citar una frase del
    medio de la oración bajándole la mayúscula es una convención de citado, no
    una invención, y tratarla como fraude manda al docente a buscar una cita
    falsa que en realidad está ahí.
    """
    return _colapsar(texto).lower()

# --- Esquema -----------------------------------------------------------------

CAMPOS_CABECERA = ("alumno", "examen", "total", "estado")

# 'penalizacion' y 'penalizaciones' se aceptan al parsear para poder rechazarlas
# con un error que explique por qué (exit 1) en vez de un "campo desconocido"
# (exit 2), que no le dice nada a quien calificó.
PENALIZACION = ("penalizacion", "penalizaciones")
CAMPOS_BLOQUE = (("estado", "token", "nivel", "puntaje", "cita", "explicacion", "motivo")
                 + PENALIZACION)

ESTADOS_BLOQUE = ("ok", "dudoso")
MOTIVOS = ("ilegible", "ambigua", "no_detectada", "criterio_faltante")

# 'ok' no está: lo pone el docente sobre el CSV cuando revisa, nunca la corrida.
ESTADOS_ALUMNO = ("pendiente_revision", "dudoso")

OBLIGATORIOS_EN_OK = ("nivel", "puntaje", "cita", "explicacion")
PROHIBIDOS_EN_DUDOSO = ("nivel", "puntaje", "cita")

ENCABEZADO_PREGUNTA = t.ENCABEZADO_PREGUNTA
CAMPO = t.CAMPO
MARCA_ILEGIBLE = t.MARCA_ILEGIBLE
EN_BLANCO = t.EN_BLANCO


class InformeCalificacion(v.Informe):
    """Mismo formato que el del validador; lo que se aprueba es la calificación."""

    SUJETO = "calificación"


def _sin_comillas(valor):
    if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in ("\"", "'"):
        return valor[1:-1]
    return valor


def _numero(valor):
    try:
        return float(str(valor).strip())
    except (TypeError, ValueError):
        return None


# --- Lectura de una calificación ---------------------------------------------

class BloqueDeCalificacion(object):
    """La calificación de una pregunta: qué nivel se le puso y con qué cita."""

    def __init__(self, identificador, linea):
        self.id = identificador
        self.linea = linea
        self.campos = {}

    @property
    def estado(self):
        return self.campos.get("estado")

    def campo(self, nombre):
        return self.campos.get(nombre)

    @property
    def donde(self):
        return self.id

    def como_dict(self):
        return dict(self.campos, id=self.id)


class Calificacion(object):
    """Lo que registrar-notas.py necesita sin volver a parsear nada.

    El total y el estado son los RECALCULADOS, no los que dice el archivo: la
    autoridad es siempre el recálculo.
    """

    def __init__(self, archivo, alumno, examen, bloques, puntajes, total, estado):
        self.archivo = archivo
        self.alumno = alumno
        self.examen = examen
        self.bloques = bloques
        self.puntajes = puntajes    # {id: número} sólo de las preguntas en 'ok'
        self.total = total
        self.estado = estado

    def bloque(self, identificador):
        for bloque in self.bloques:
            if bloque.id == identificador:
                return bloque
        return None


def parsear_calificacion(texto):
    """Lee una calificación y devuelve (cabecera, [BloqueDeCalificacion]).

    Acepta exactamente esta forma y nada más:

        alumno: juan-perez
        examen: parcial-1-biologia
        total: 100
        estado: pendiente_revision

        ## P1

        estado: ok
        token: P1-9f3c2a11
        nivel: logrado
        puntaje: 40
        cita: "ahí se produce el ATP"
        explicacion: "Ubica la fosforilación oxidativa y la liga al ATP."

    Antes del primer bloque va texto libre para el docente. Lo que ahí tenga
    forma de campo tiene que ser uno de los de cabecera: si no, corta con
    ErrorDeParseo y el número de línea. Dentro de un bloque no hay texto libre:
    una nota al margen entre los campos es una nota que nadie va a leer.
    """
    cabecera = {}
    bloques = []
    actual = None

    for numero, cruda in enumerate(texto.splitlines(), start=1):
        desnuda = cruda.strip()
        if not desnuda:
            continue

        if desnuda.startswith("## "):
            encabezado = ENCABEZADO_PREGUNTA.match(desnuda)
            if not encabezado:
                raise ErrorDeParseo("línea %d: encabezado de pregunta mal formado; se "
                                    "esperaba '## P1'" % numero)
            actual = BloqueDeCalificacion(encabezado.group(1), numero)
            bloques.append(actual)
            continue

        if desnuda.startswith("#"):
            if actual is None:
                continue  # el título del archivo, para que el docente lo lea
            raise ErrorDeParseo("línea %d: título dentro del bloque de una pregunta"
                                % numero)

        if actual is None and not CAMPO.match(desnuda):
            continue  # prosa del preámbulo: la explicación para el docente

        if ":" not in desnuda:
            raise ErrorDeParseo("línea %d: se esperaba 'campo: valor' y hay %r"
                                % (numero, desnuda))
        clave, _, valor = desnuda.partition(":")
        clave, valor = clave.strip(), _sin_comillas(valor.strip())

        if actual is None:
            if clave not in CAMPOS_CABECERA:
                raise ErrorDeParseo("línea %d: campo de cabecera desconocido %r; los "
                                    "campos son: %s"
                                    % (numero, clave, ", ".join(CAMPOS_CABECERA)))
            if clave in cabecera:
                raise ErrorDeParseo("línea %d: campo '%s' repetido" % (numero, clave))
            cabecera[clave] = valor
            continue

        if clave not in CAMPOS_BLOQUE:
            raise ErrorDeParseo("línea %d: campo desconocido %r dentro de una pregunta; "
                                "los campos son: %s"
                                % (numero, clave, ", ".join(CAMPOS_BLOQUE)))
        if clave in actual.campos:
            raise ErrorDeParseo("línea %d: campo '%s' repetido en la misma pregunta"
                                % (numero, clave))
        actual.campos[clave] = valor

    return cabecera, bloques


# --- Lectura de la rúbrica ---------------------------------------------------

def niveles_de(pregunta):
    """{nombre del nivel: puntos}, tal como los escribió el docente."""
    niveles = {}
    for nivel in pregunta.get("niveles") or []:
        if isinstance(nivel, dict) and isinstance(nivel.get("nombre"), str):
            niveles[nivel["nombre"]] = nivel.get("puntos")
    return niveles


def preguntas_de(rubrica):
    """{id: pregunta} de la rúbrica ya cargada."""
    encontradas = {}
    for pregunta in rubrica.get("preguntas") or []:
        if isinstance(pregunta, dict) and isinstance(pregunta.get("id"), str):
            encontradas.setdefault(pregunta["id"], pregunta)
    return encontradas


# --- Reglas ------------------------------------------------------------------

def validar_calificacion(rubrica, cabecera, bloques, transcripcion, informe):
    """Corre las tres reglas y las de coherencia. Devuelve (puntajes, total, estado)."""
    _validar_cabecera(rubrica, cabecera, transcripcion, informe)
    _validar_preguntas(rubrica, bloques, informe)

    preguntas = preguntas_de(rubrica)
    alumno = cabecera.get("alumno")
    puntajes = {}
    dudosos = 0
    sin_token = []

    for bloque in bloques:
        pregunta = preguntas.get(bloque.id)
        if pregunta is None:
            continue  # ya se reportó que no es una pregunta de la rúbrica
        estado = _validar_estado(bloque, informe)
        if estado is None:
            continue
        if estado == "dudoso":
            dudosos += 1
            _validar_dudoso(bloque, transcripcion.get(bloque.id), informe)
            continue
        puntaje, falta = _validar_ok(bloque, pregunta, transcripcion.get(bloque.id),
                                     alumno, informe)
        if puntaje is not None:
            puntajes[bloque.id] = puntaje
        if falta:
            sin_token.append(bloque.id)

    if sin_token:
        informe.aviso("tokens", "sin 'token': %s. No se puede confirmar que esos bloques "
                                "se hayan escrito para estas respuestas; el token lo emite "
                                "preparar-correccion.py" % ", ".join(sin_token))

    total = sum(puntajes.values())
    estado = "dudoso" if dudosos else "pendiente_revision"
    _validar_total(rubrica, cabecera, total, informe)
    _validar_estado_del_alumno(cabecera, estado, dudosos, informe)
    return puntajes, total, estado


def _validar_cabecera(rubrica, cabecera, transcripcion, informe):
    for campo in ("alumno", "examen"):
        if not cabecera.get(campo):
            informe.error("cabecera", "falta el campo '%s'" % campo)

    examen = cabecera.get("examen")
    if examen and examen != rubrica.get("examen"):
        informe.error("cabecera", "la calificación es del examen '%s' y la rúbrica es de "
                                  "'%s'" % (examen, rubrica.get("examen")))

    alumno = cabecera.get("alumno")
    del_archivo = transcripcion.get("__alumno__")
    if alumno and del_archivo and alumno != del_archivo:
        informe.error("cabecera", "la calificación dice '%s' y la transcripción contra la "
                                  "que se verifica es de '%s'" % (alumno, del_archivo))


def _validar_preguntas(rubrica, bloques, informe):
    esperados = t.ids_de(rubrica)
    vistos = []
    for bloque in bloques:
        if bloque.id in vistos:
            informe.error(bloque.donde, "el bloque está repetido")
        elif bloque.id not in esperados:
            informe.error(bloque.donde, "no es una pregunta de la rúbrica; las preguntas "
                                        "son: %s" % ", ".join(esperados))
        vistos.append(bloque.id)

    for identificador in [i for i in esperados if i not in vistos]:
        informe.error(identificador, "la rúbrica tiene esta pregunta y la calificación no "
                                     "trae su bloque; sin bloque no se sabe si se calificó "
                                     "o se pasó por alto")


def _validar_estado(bloque, informe):
    if bloque.estado is None:
        informe.error(bloque.donde, "falta 'estado'; tiene que ser uno de: %s"
                      % ", ".join(ESTADOS_BLOQUE))
        return None
    if bloque.estado not in ESTADOS_BLOQUE:
        informe.error(bloque.donde, "'estado: %s' no existe; tiene que ser uno de: %s"
                      % (bloque.estado, ", ".join(ESTADOS_BLOQUE)))
        return None
    return bloque.estado


def _validar_dudoso(bloque, respuesta, informe):
    """Un dudoso no lleva puntaje: es exactamente lo que quedó sin calificar."""
    motivo = bloque.campo("motivo")
    if not motivo:
        informe.error(bloque.donde, "está 'dudoso' y no dice 'motivo'; tiene que ser uno "
                                    "de: %s" % ", ".join(MOTIVOS))
    elif motivo not in MOTIVOS:
        informe.error(bloque.donde, "'motivo: %s' no existe; tiene que ser uno de: %s"
                      % (motivo, ", ".join(MOTIVOS)))

    for campo in PROHIBIDOS_EN_DUDOSO:
        if bloque.campo(campo) is not None:
            informe.error(bloque.donde, "está 'dudoso' y trae '%s': lo dudoso es lo que "
                                        "quedó SIN calificar, no lleva puntaje ni cita"
                          % campo)

    if not bloque.campo("explicacion"):
        informe.aviso(bloque.donde, "dudoso sin 'explicacion': es lo que el docente lee "
                                    "para resolverlo")

    _validar_motivo_contra_la_hoja(bloque, motivo, respuesta, informe)


def _validar_motivo_contra_la_hoja(bloque, motivo, respuesta, informe):
    """El motivo tiene que decir lo mismo que la transcripción sobre esa hoja."""
    if respuesta is None or motivo not in MOTIVOS:
        return
    estado = respuesta["estado"]

    if estado == "no_detectada" and motivo != "no_detectada":
        informe.error(bloque.donde, "la transcripción no encontró esta pregunta en la "
                                    "hoja: el motivo es 'no_detectada', no %r" % motivo)
    elif estado != "no_detectada" and motivo == "no_detectada":
        informe.error(bloque.donde, "'motivo: no_detectada' pero la transcripción sí "
                                    "detectó la pregunta (está '%s')" % estado)
    elif estado in ("transcripta", EN_BLANCO) and motivo == "ilegible":
        informe.error(bloque.donde, "'motivo: ilegible' pero la transcripción está '%s': no "
                                    "hay nada marcado %s" % (estado, MARCA_ILEGIBLE))


def _validar_ok(bloque, pregunta, respuesta, alumno, informe):
    """Las reglas 1 y 2. Devuelve (puntaje verificado o None, si faltaba el token)."""
    en_blanco = respuesta is not None and respuesta["estado"] == EN_BLANCO
    for campo in OBLIGATORIOS_EN_OK:
        # La cita existe para probar que quien calificó no inventó la respuesta.
        # En una hoja en blanco no hay nada que inventar ni nada que citar: la
        # evidencia es la hoja vacía, que la transcripción ya verificó.
        if campo == "cita" and en_blanco:
            continue
        if not bloque.campo(campo):
            informe.error(bloque.donde, "está 'ok' y falta '%s'; sin eso la calificación "
                                        "no se puede registrar" % campo)
    if bloque.campo("motivo"):
        informe.error(bloque.donde, "está 'ok' y trae 'motivo': el motivo es de lo que "
                                    "quedó dudoso")

    _validar_sin_penalizaciones(bloque, pregunta, informe)
    _validar_contra_la_hoja(bloque, respuesta, informe)
    _validar_cita(bloque, respuesta, informe)
    sin_token = _validar_token(bloque, respuesta, alumno, informe)
    puntaje = _validar_nivel_y_puntaje(bloque, pregunta, informe)
    _avisar_puntaje_en_blanco(bloque, en_blanco, puntaje, informe)
    return puntaje, sin_token


def _avisar_puntaje_en_blanco(bloque, en_blanco, puntaje, informe):
    """Aviso, no error: el que decide cuánto vale una hoja en blanco es la rúbrica.

    Si sus descriptores le dan puntos a una respuesta en blanco, el script no
    está para discutirlo. Pero es raro y el docente tiene que verlo, así que sale
    en el informe y en el CSV la fila queda igual en pendiente_revision.
    """
    if en_blanco and puntaje is not None and puntaje > 0:
        informe.aviso(bloque.donde, "la hoja está en blanco y el nivel '%s' le da %s "
                                    "puntos: revisá que sea el nivel que la rúbrica le "
                                    "asigna a una respuesta en blanco"
                      % (bloque.campo("nivel"), v._num(puntaje)))


def _validar_sin_penalizaciones(bloque, pregunta, informe):
    """La rúbrica manda: no se resta nada que la rúbrica no diga."""
    for campo in PENALIZACION:
        if bloque.campo(campo) is None:
            continue
        if not (pregunta.get("penalizaciones") or []):
            informe.error(bloque.donde, "declara '%s' y la rúbrica de %s no tiene ninguna: "
                                        "no se resta nada que la rúbrica no diga"
                          % (campo, bloque.id))
        else:
            informe.error(bloque.donde, "declara '%s': la corrección va sin penalizaciones "
                                        "y el puntaje es el del nivel, sin aritmética "
                                        "intermedia" % campo)


def _validar_contra_la_hoja(bloque, respuesta, informe):
    """Lo que no se leyó no se califica: la regla de 'rellenar lo ilegible'."""
    if respuesta is None:
        return
    if respuesta["estado"] == "no_detectada":
        informe.error(bloque.donde, "está 'ok' pero la transcripción no encontró esta "
                                    "pregunta en la hoja: no se califica lo que no está; "
                                    "va 'dudoso' con motivo 'no_detectada'")
    elif respuesta["estado"] == EN_BLANCO:
        return  # la pregunta está en la hoja sin contestar: la rúbrica decide
    elif respuesta["estado"] == "ilegible":
        informe.aviso(bloque.donde, "calificada pese a la letra ilegible; la cita es texto "
                                    "legible, pero el docente tiene que mirar la hoja")


def _validar_cita(bloque, respuesta, informe):
    """Regla 1 de CLAUDE.md: la cita tiene que estar en esa respuesta, literal."""
    cita = bloque.campo("cita")
    if respuesta is None:
        return

    if respuesta["estado"] == EN_BLANCO:
        if cita:
            informe.error(bloque.donde, "la respuesta está en blanco y trae cita %r: de una "
                                        "hoja vacía no sale ninguna cita" % cita)
        return

    if not cita:
        return

    if MARCA_ILEGIBLE in cita:
        informe.error(bloque.donde, "la cita incluye %s: no se justifica un nivel con lo "
                                    "que no se leyó" % MARCA_ILEGIBLE)
        return

    if _comparable(cita) in _comparable(respuesta["texto"]):
        return

    ajena = respuesta["otras"].ajena(cita)
    if ajena:
        informe.error(bloque.donde, "la cita %r no está en la respuesta de %s, pero sí en "
                                    "la de %s: es la cita de otra pregunta"
                      % (cita, bloque.id, ajena))
    else:
        informe.error(bloque.donde, "la cita %r no aparece literal en la respuesta de %s: "
                                    "está inventada" % (cita, bloque.id))


def _validar_token(bloque, respuesta, alumno, informe):
    """Opcional, pero si está tiene que ser el de esta respuesta de este alumno.

    Devuelve True si el bloque no lo trae: el aviso se junta y sale una sola vez
    por archivo, para que no tape a los errores.
    """
    token = bloque.campo("token")
    if respuesta is None or not alumno:
        return False
    if not token:
        return True
    esperado = p.token_de(alumno, bloque.id, respuesta["texto"])
    if token != esperado:
        informe.error(bloque.donde, "el token %r no es el de esta respuesta de '%s' (es "
                                    "%r): el bloque quedó pegado en el archivo o en la "
                                    "pregunta equivocada, o la transcripción cambió "
                                    "después de calificar. Corré preparar-correccion.py "
                                    "--mapa" % (token, alumno, esperado))
    return False


def _validar_nivel_y_puntaje(bloque, pregunta, informe):
    """Regla 2 de CLAUDE.md: el nivel es de la rúbrica y el puntaje es el suyo."""
    nivel = bloque.campo("nivel")
    escrito = bloque.campo("puntaje")
    niveles = niveles_de(pregunta)

    if not nivel:
        return None
    if nivel not in niveles:
        informe.error(bloque.donde, "'nivel: %s' no es un nivel de %s; los niveles son: %s"
                      % (nivel, bloque.id, ", ".join(niveles)))
        return None

    puntos = niveles[nivel]
    if escrito is None:
        return None
    puntaje = _numero(escrito)
    if puntaje is None:
        informe.error(bloque.donde, "'puntaje: %s' no es un número" % escrito)
        return None
    if not isinstance(puntos, (int, float)) or isinstance(puntos, bool):
        return None
    if abs(puntaje - puntos) > 1e-9:
        informe.error(bloque.donde, "'nivel: %s' vale %s pts en la rúbrica y la "
                                    "calificación pone %s: sin penalizaciones el puntaje "
                                    "es el del nivel, sin aritmética intermedia"
                      % (nivel, v._num(puntos), v._num(puntaje)))
        return None
    return puntaje


def _validar_total(rubrica, cabecera, total, informe):
    """Regla 3 de CLAUDE.md: la suma se recalcula, nunca se arrastra."""
    maximo = rubrica.get("puntaje_maximo")
    if isinstance(maximo, (int, float)) and not isinstance(maximo, bool):
        if total - maximo > 1e-9:
            informe.error("examen", "la suma de los puntajes da %s y el examen vale %s"
                          % (v._num(total), v._num(maximo)))

    escrito = cabecera.get("total")
    if not escrito:
        return
    declarado = _numero(escrito)
    if declarado is None:
        informe.error("cabecera", "'total: %s' no es un número" % escrito)
        return
    if abs(declarado - total) > 1e-9:
        informe.error("cabecera", "'total: %s' y Σ de los puntajes da %s: el total se "
                                  "recalcula, no se arrastra"
                      % (v._num(declarado), v._num(total)))
    if isinstance(maximo, (int, float)) and not isinstance(maximo, bool):
        if declarado - maximo > 1e-9:
            informe.error("cabecera", "'total: %s' se pasa del puntaje máximo del examen "
                                      "(%s)" % (v._num(declarado), v._num(maximo)))


def _validar_estado_del_alumno(cabecera, derivado, dudosos, informe):
    escrito = cabecera.get("estado")
    if not escrito:
        return
    if escrito == "ok":
        informe.error("cabecera", "'estado: ok' lo pone el docente sobre el CSV cuando "
                                  "revisa la nota, nunca la corrida; acá va '%s'" % derivado)
        return
    if escrito not in ESTADOS_ALUMNO:
        informe.error("cabecera", "'estado: %s' no existe; tiene que ser uno de: %s"
                      % (escrito, ", ".join(ESTADOS_ALUMNO)))
        return
    if escrito != derivado:
        informe.error("cabecera", "dice 'estado: %s' y tiene %s: le corresponde '%s'"
                      % (escrito, v._plural(dudosos, "pregunta dudosa", "preguntas dudosas"),
                         derivado))


# --- La transcripción contra la que se verifica ------------------------------

class OtrasRespuestas(object):
    """Para poder decir 'esa cita es de P2', no sólo 'no está en P1'."""

    def __init__(self, por_pregunta, propia):
        self.por_pregunta = por_pregunta
        self.propia = propia

    def ajena(self, cita):
        buscada = _comparable(cita)
        for identificador, texto in self.por_pregunta.items():
            if identificador != self.propia and buscada and buscada in _comparable(texto):
                return identificador
        return None


def leer_transcripcion(ruta):
    """{id: {'estado', 'texto', 'otras'}} más '__alumno__'. Lanza ErrorDeParseo."""
    cabecera, bloques = t.parsear_transcripcion(t.leer(ruta))
    textos = dict((b.id, b.respuesta or "") for b in bloques)
    respuestas = {"__alumno__": cabecera.get("alumno")}
    for bloque in bloques:
        respuestas[bloque.id] = {
            "estado": bloque.estado,
            "texto": bloque.respuesta or "",
            "otras": OtrasRespuestas(textos, bloque.id),
        }
    return respuestas


def ruta_de_la_transcripcion(ruta_calificacion, alumno, dir_transcripciones=None):
    directorio = dir_transcripciones or os.path.dirname(ruta_calificacion) or "."
    return os.path.join(directorio, "%s.transcripcion.md" % alumno)


# --- Orquestación ------------------------------------------------------------

def revisar_una(ruta, rubrica, dir_transcripciones=None):
    """Devuelve (informe, Calificacion|None, codigo). Es la puerta que usa la fase 5."""
    informe = InformeCalificacion(ruta)

    try:
        cabecera, bloques = parsear_calificacion(t.leer(ruta))
    except ErrorDeParseo as exc:
        informe.error("archivo", str(exc))
        return informe, None, 2

    alumno = cabecera.get("alumno")
    if not alumno:
        informe.error("cabecera", "falta el campo 'alumno': sin él no se sabe contra qué "
                                  "transcripción verificar las citas")
        return informe, None, 1

    ruta_transcripcion = ruta_de_la_transcripcion(ruta, alumno, dir_transcripciones)
    try:
        transcripcion = leer_transcripcion(ruta_transcripcion)
    except ErrorDeParseo as exc:
        informe.error("transcripción", "%s: %s; sin la transcripción la cita no se puede "
                                       "verificar contra nada" % (ruta_transcripcion, exc))
        return informe, None, 2

    puntajes, total, estado = validar_calificacion(rubrica, cabecera, bloques,
                                                   transcripcion, informe)
    if not informe.valida:
        return informe, None, 1

    return informe, Calificacion(ruta, alumno, cabecera.get("examen"), bloques,
                                 puntajes, total, estado), 0


def verificar(ruta_rubrica, rutas, dir_transcripciones=None):
    """Devuelve (informes, calificaciones, codigo)."""
    informe = InformeCalificacion(ruta_rubrica)
    try:
        rubrica = t.cargar_rubrica_validada(ruta_rubrica, informe)
    except ErrorDeParseo as exc:
        informe.error("rúbrica", "%s: %s" % (ruta_rubrica, exc))
        return [informe], [], 2
    if rubrica is None:
        return [informe], [], 1

    informes = []
    calificaciones = []
    codigo = 0
    for ruta in rutas:
        propio, calificacion, codigo_archivo = revisar_una(ruta, rubrica,
                                                           dir_transcripciones)
        informes.append(propio)
        if calificacion is not None:
            calificaciones.append(calificacion)
        codigo = max(codigo, codigo_archivo)
    return informes, calificaciones, codigo


# --- Entrada de línea de comandos --------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Verifica las tres reglas de validez de una calificación.")
    parser.add_argument("rubrica", help="rubricas/<examen>.yaml")
    parser.add_argument("calificaciones", nargs="+",
                        help="resultados/tanda/<alumno>.calificacion.md")
    parser.add_argument("--transcripciones", metavar="DIR",
                        help="dónde buscar <alumno>.transcripcion.md (default: el mismo "
                             "directorio que la calificación)")
    parser.add_argument("--json", action="store_true", dest="como_json",
                        help="salida JSON en vez de texto")
    args = parser.parse_args(argv)

    informes, _, codigo = verificar(args.rubrica, args.calificaciones,
                                    args.transcripciones)

    if args.como_json:
        print(json.dumps([i.como_dict() for i in informes], ensure_ascii=False, indent=2))
    else:
        print("\n\n".join(i.como_texto() for i in informes))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
