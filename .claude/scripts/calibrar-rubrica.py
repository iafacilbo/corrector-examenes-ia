#!/usr/bin/env python3
"""Calibra una rúbrica en vacío: prueba que sus descriptores discriminen de verdad.

`validar-rubrica.py` verifica que la rúbrica esté BIEN FORMADA. Este script ataca
lo otro: que un descriptor observable igual puede no separar dos respuestas
reales, y eso hoy se descubre corrigiendo el examen 15 de 40.

El docente aporta UNA respuesta piloto POR NIVEL de cada pregunta abierta —cinco
en la escala de 5 niveles, una por cada descriptor— en un `.calibracion.md`. Un
calificador CIEGO las evalúa contra la rúbrica candidata sin saber qué esperaba
el docente. Si el nivel asignado no coincide, el descriptor es ambiguo y se
reescribe antes de congelar la rúbrica.

    preparar → arma el brief del calificador ciego: baraja las respuestas y
               OCULTA el nivel esperado.
    comparar → revela las etiquetas del docente y las contrasta con lo asignado.

    0 → calibración aprobada (puede traer avisos; se imprimen igual)
    1 → al menos un desacuerdo, o la calibración está incompleta
    2 → no se pudo leer o parsear alguno de los dos archivos

Uso:
    python3 .claude/scripts/calibrar-rubrica.py preparar rubricas/X.yaml rubricas/X.calibracion.md
    python3 .claude/scripts/calibrar-rubrica.py preparar  ... --json
    python3 .claude/scripts/calibrar-rubrica.py comparar rubricas/X.yaml rubricas/X.calibracion.md

LÍMITES CONOCIDOS:

- El ciego lo garantiza QUIEN LLAMA, no este script. `preparar` no emite el nivel
  esperado, pero si el brief del calificador se arma de memoria en vez de copiar
  esta salida, la etiqueta se filtra igual y la calibración deja de valer.
- Que los pilotos coincidan no prueba que la rúbrica sea buena: prueba que separa
  esas respuestas. Pilotos parecidos entre sí pasan sin decir nada.
- La cita se verifica como substring literal de la respuesta piloto. Detecta citas
  inventadas, no citas ciertas pero irrelevantes.
"""

import argparse
import hashlib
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

# Sólo las abiertas se calibran: en una cerrada el descriptor es "Marca la opción
# b." y no hay nada que discriminar.
CATEGORIAS_ABIERTAS = v.CATEGORIAS_ABIERTAS

# Valor que devuelve el calificador ciego cuando la respuesta es genuinamente
# ambigua entre dos niveles. Es un resultado legítimo —corregir-tanda lo exige en
# vez de elegir a dedo— y a la vez una calibración fallida: si el descriptor
# discriminara, no habría ambigüedad.
DUDOSO = "dudoso"

ENCABEZADO_PILOTO = re.compile(r"^##\s+(P\d+)\s+·\s+piloto\s+(\d+)\s*$")
CAMPOS_PILOTO = ("esperado", "asignado", "cita")


# --- Lectura del .calibracion.md ---------------------------------------------

class Piloto(object):
    """Una respuesta piloto: qué nivel esperaba el docente y qué asignó el ciego."""

    def __init__(self, pregunta, numero, linea):
        self.pregunta = pregunta
        self.numero = numero
        self.linea = linea          # dónde arranca el bloque, para reportar
        self.esperado = None
        self.asignado = None
        self.cita = None
        self.respuesta = None

    @property
    def donde(self):
        return "%s · piloto %d" % (self.pregunta, self.numero)

    def como_dict(self):
        return {
            "pregunta": self.pregunta,
            "piloto": self.numero,
            "esperado": self.esperado,
            "asignado": self.asignado,
            "cita": self.cita,
            "respuesta": self.respuesta,
        }


def leer_calibracion(ruta):
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            texto = f.read()
    except IOError as exc:
        raise ErrorDeParseo("no se pudo leer el archivo: %s" % exc.strerror)
    except UnicodeDecodeError:
        raise ErrorDeParseo("el archivo no está en UTF-8")
    return parsear_calibracion(texto)


def parsear_calibracion(texto):
    """Lee el .calibracion.md y devuelve la lista de Piloto, en orden de aparición.

    Acepta exactamente esta forma y nada más:

        ## P1 · piloto 1

        esperado: logrado
        asignado: logrado
        cita: "ahí se produce el ATP"

        respuesta:
        > La mitocondria es donde ocurre la fosforilación oxidativa
        > y ahí se produce el ATP.

    Todo lo demás dentro de un bloque corta con ErrorDeParseo y el número de
    línea. Antes del primer bloque se ignora el texto libre: ahí van el título y
    la explicación para el docente.
    """
    pilotos = []
    actual = None
    leyendo_respuesta = False
    renglones = []

    def cerrar_respuesta():
        if actual is not None and renglones:
            actual.respuesta = "\n".join(renglones)
        del renglones[:]

    for numero, cruda in enumerate(texto.splitlines(), start=1):
        linea = cruda.rstrip()
        desnuda = linea.strip()

        if linea.startswith("## "):
            cerrar_respuesta()
            leyendo_respuesta = False
            encabezado = ENCABEZADO_PILOTO.match(linea)
            if not encabezado:
                raise ErrorDeParseo(
                    "línea %d: encabezado de piloto mal formado; se esperaba "
                    "'## P1 · piloto 1'" % numero)
            actual = Piloto(encabezado.group(1), int(encabezado.group(2)), numero)
            pilotos.append(actual)
            continue

        if actual is None:
            continue  # título y explicación previos al primer bloque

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

        if desnuda == "respuesta:":
            if actual.respuesta is not None:
                raise ErrorDeParseo("línea %d: 'respuesta' repetida en el mismo piloto" % numero)
            leyendo_respuesta = True
            continue

        clave, _, valor = desnuda.partition(":")
        clave = clave.strip()
        if clave not in CAMPOS_PILOTO:
            raise ErrorDeParseo(
                "línea %d: se esperaba 'esperado:', 'asignado:', 'cita:' o "
                "'respuesta:', y hay %r" % (numero, desnuda))
        if getattr(actual, clave) is not None:
            raise ErrorDeParseo("línea %d: campo '%s' repetido en el mismo piloto"
                                % (numero, clave))
        setattr(actual, clave, _sin_comillas(valor.strip()))

    cerrar_respuesta()
    return pilotos


def _sin_comillas(valor):
    if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in ("\"", "'"):
        return valor[1:-1]
    return valor


# --- Informe -----------------------------------------------------------------

class InformeCalibracion(v.Informe):
    """Mismo formato que el del validador; lo que se aprueba es la calibración."""

    SUJETO = "calibración"


def _espacios(texto):
    """Colapsa los saltos de línea y espacios repetidos, para comparar citas."""
    return " ".join((texto or "").split())


# --- Lectura de la rúbrica ---------------------------------------------------

def preguntas_de(rubrica):
    """Devuelve {id: pregunta} de la rúbrica ya cargada, en orden."""
    encontradas = []
    for pregunta in rubrica.get("preguntas") or []:
        if isinstance(pregunta, dict) and isinstance(pregunta.get("id"), str):
            encontradas.append((pregunta["id"], pregunta))
    return encontradas


def niveles_de(pregunta):
    """Nombres de nivel declarados en esa pregunta, tal como los escribió el docente."""
    nombres = []
    for nivel in pregunta.get("niveles") or []:
        if isinstance(nivel, dict) and isinstance(nivel.get("nombre"), str):
            nombres.append(nivel["nombre"])
    return nombres


# Cuántos pilotos exige una pregunta NO es una constante: es la cantidad de
# niveles que declara esa pregunta en la rúbrica. Antes eran dos 3 independientes
# —uno acá y otro en validar-rubrica.py— que coincidían por convención; con la
# escala de 5 niveles en las abiertas y 3 en las cerradas, la única definición
# correcta es la de la rúbrica misma.
def pilotos_que_exige(pregunta):
    """Uno por nivel: sin eso, la calibración deja descriptores sin probar."""
    return len(niveles_de(pregunta))


def es_abierta(pregunta):
    return pregunta.get("categoria") in CATEGORIAS_ABIERTAS


def cargar_rubrica_validada(ruta, informe):
    """Carga la rúbrica y frena si no pasa el validador. Devuelve el dict o None.

    Calibrar una rúbrica mal formada no tiene sentido: si le faltan niveles, no
    hay contra qué comparar. El orden del pipeline es validar y después calibrar.
    """
    datos = v.cargar(ruta)
    previo = v.Informe(ruta)
    v.validar(datos, previo)
    if previo.errores:
        informe.error("rúbrica", "%s no pasa validar-rubrica.py (%s); corré el validador "
                                 "y arreglá la rúbrica antes de calibrar"
                      % (ruta, v._plural(len(previo.errores), "error", "errores")))
        return None
    return datos


# --- Reglas ------------------------------------------------------------------

def agrupar(pilotos):
    """{id de pregunta: [pilotos]}, conservando el orden del archivo."""
    grupos = {}
    for piloto in pilotos:
        grupos.setdefault(piloto.pregunta, []).append(piloto)
    return grupos


def validar_estructura(rubrica, pilotos, informe):
    """Reglas que ya se pueden verificar antes de calificar nada."""
    preguntas = dict(preguntas_de(rubrica))
    grupos = agrupar(pilotos)

    for identificador in grupos:
        if identificador not in preguntas:
            informe.error(identificador, "hay pilotos para una pregunta que no está en la rúbrica")

    for identificador, pregunta in preguntas_de(rubrica):
        grupo = grupos.get(identificador, [])
        if not es_abierta(pregunta):
            if grupo:
                informe.aviso(identificador, "es una pregunta de %s: los pilotos no aportan, "
                                             "el descriptor no tiene qué discriminar"
                              % pregunta.get("categoria"))
            continue
        if not grupo:
            # Decisión del docente: no frena, pero queda dicho.
            informe.aviso(identificador, "sin calibrar: no tiene respuestas piloto")
            continue
        exigidos = pilotos_que_exige(pregunta)
        if len(grupo) != exigidos:
            informe.error(identificador, "tiene %d piloto(s); la calibración exige %d, uno por "
                                         "nivel. Media calibración da falsa confianza"
                          % (len(grupo), exigidos))

    for identificador, grupo in sorted(grupos.items()):
        pregunta = preguntas.get(identificador)
        if pregunta is None:
            continue
        _validar_grupo(pregunta, identificador, grupo, informe)


def _validar_grupo(pregunta, identificador, grupo, informe):
    nombres = niveles_de(pregunta)
    esperados = []
    textos = []

    for piloto in grupo:
        if piloto.respuesta is None or not piloto.respuesta.strip():
            informe.error(piloto.donde, "no tiene el bloque 'respuesta:' con la respuesta del alumno")
        else:
            normalizada = _espacios(piloto.respuesta)
            if normalizada in textos:
                informe.error(piloto.donde, "repite palabra por palabra la respuesta de otro "
                                            "piloto de la misma pregunta")
            textos.append(normalizada)

        if piloto.esperado is None:
            informe.error(piloto.donde, "falta 'esperado': sin el nivel que espera el docente "
                                        "no hay nada contra qué comparar")
            continue
        if piloto.esperado not in nombres:
            informe.error(piloto.donde, "'esperado: %s' no es un nivel de %s; los niveles son: %s"
                          % (piloto.esperado, identificador, ", ".join(nombres) or "ninguno"))
            continue
        if piloto.esperado in esperados:
            informe.error(piloto.donde, "hay dos pilotos esperando el nivel '%s'; falta cubrir "
                                        "otro nivel" % piloto.esperado)
        esperados.append(piloto.esperado)


def validar_asignaciones(rubrica, pilotos, informe):
    """Reglas que sólo se pueden verificar con el calificador ciego ya corrido."""
    preguntas = dict(preguntas_de(rubrica))

    for piloto in pilotos:
        pregunta = preguntas.get(piloto.pregunta)
        if pregunta is None or not es_abierta(pregunta):
            continue
        nombres = niveles_de(pregunta)

        if piloto.asignado is None:
            informe.error(piloto.donde, "falta 'asignado': la calificación ciega no se corrió "
                                        "sobre este piloto")
            continue
        if piloto.asignado != DUDOSO and piloto.asignado not in nombres:
            informe.error(piloto.donde, "'asignado: %s' no es un nivel de %s ni '%s'"
                          % (piloto.asignado, piloto.pregunta, DUDOSO))
            continue

        _validar_cita(piloto, informe)

        if piloto.esperado not in nombres:
            continue  # ya se reportó que ese nivel no existe; comparar sería ruido

        if piloto.asignado == DUDOSO:
            informe.error(piloto.donde, "el calificador ciego no pudo elegir entre dos niveles: "
                                        "el descriptor no discrimina esta respuesta")
        elif piloto.asignado != piloto.esperado:
            informe.error(piloto.donde, "el docente esperaba '%s' y el calificador ciego asignó "
                                        "'%s': el descriptor no separa lo que el docente separa"
                          % (piloto.esperado, piloto.asignado))


def _validar_cita(piloto, informe):
    if piloto.cita is None or not piloto.cita.strip():
        informe.error(piloto.donde, "falta 'cita': una calificación sin cita textual no se "
                                    "registra, tampoco en la calibración")
        return
    if piloto.respuesta is None:
        return  # ya se reportó que falta la respuesta
    if _espacios(piloto.cita) not in _espacios(piloto.respuesta):
        informe.error(piloto.donde, "la cita %r no aparece literal en la respuesta piloto: "
                                    "está inventada" % piloto.cita)


# --- preparar ----------------------------------------------------------------

def _orden_ciego(piloto):
    """Ordena por el hash del texto: determinista y sin relación con el nivel.

    No se usa random: el barajado tiene que dar lo mismo en cada corrida para que
    las pruebas y una segunda pasada de calibración sean reproducibles. Y no se
    usa el orden del archivo porque ahí los pilotos vienen de mayor a menor nivel.
    """
    texto = _espacios(piloto.respuesta or "")
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()


def armar_brief(rubrica, pilotos):
    """El material del calificador ciego: la rúbrica y las respuestas sin etiqueta."""
    grupos = agrupar(pilotos)
    preguntas = []

    for identificador, pregunta in preguntas_de(rubrica):
        grupo = grupos.get(identificador, [])
        if not es_abierta(pregunta) or not grupo:
            continue
        barajadas = sorted(grupo, key=_orden_ciego)
        preguntas.append({
            "id": identificador,
            "enunciado": pregunta.get("enunciado"),
            "puntaje_maximo": pregunta.get("puntaje_maximo"),
            "niveles": [
                {"nombre": n.get("nombre"), "puntos": n.get("puntos"),
                 "descriptor": n.get("descriptor")}
                for n in pregunta.get("niveles") or [] if isinstance(n, dict)
            ],
            "penalizaciones": list(pregunta.get("penalizaciones") or []),
            "respuesta_modelo": pregunta.get("respuesta_modelo"),
            # Sin 'esperado' ni el número de piloto: de ahí se filtraría el nivel.
            "respuestas": [
                {"id": "%s-%s" % (identificador, chr(ord("a") + i)),
                 "texto": _espacios(p.respuesta or "")}
                for i, p in enumerate(barajadas)
            ],
        })

    return {"examen": rubrica.get("examen"), "preguntas": preguntas}


def brief_como_texto(brief):
    lineas = ["Calibración a ciegas — examen '%s'" % brief.get("examen"), ""]
    if not brief["preguntas"]:
        lineas.append("  No hay ninguna pregunta abierta con respuestas piloto cargadas.")
        return "\n".join(lineas)

    for pregunta in brief["preguntas"]:
        lineas.append("=" * 76)
        lineas.append("%s (%s pts) — %s" % (
            pregunta["id"], v._num(pregunta["puntaje_maximo"]), pregunta["enunciado"]))
        lineas.append("")
        lineas.append("  Niveles:")
        for nivel in pregunta["niveles"]:
            lineas.append("    - %s (%s pts): %s" % (
                nivel["nombre"], v._num(nivel["puntos"]), nivel["descriptor"]))
        lineas.append("")
        lineas.append("  Penalizaciones:")
        for penalizacion in pregunta["penalizaciones"] or ["(ninguna)"]:
            lineas.append("    - %s" % penalizacion)
        lineas.append("")
        lineas.append("  Respuesta modelo: %s" % pregunta["respuesta_modelo"])
        lineas.append("")
        lineas.append("  Respuestas a calificar (sin etiqueta, en orden barajado):")
        for respuesta in pregunta["respuestas"]:
            lineas.append("")
            lineas.append("    [%s] %s" % (respuesta["id"], respuesta["texto"]))
        lineas.append("")
    return "\n".join(lineas)


# --- comparar ----------------------------------------------------------------

def tabla_comparacion(rubrica, pilotos):
    """Las tres columnas que el docente mira: esperado, asignado, veredicto."""
    preguntas = dict(preguntas_de(rubrica))
    filas = []
    for piloto in pilotos:
        pregunta = preguntas.get(piloto.pregunta)
        if pregunta is None or not es_abierta(pregunta):
            continue
        if piloto.esperado and piloto.asignado and piloto.asignado == piloto.esperado:
            veredicto = "coincide"
        elif piloto.asignado == DUDOSO:
            veredicto = "DUDOSO"
        elif piloto.asignado is None or piloto.esperado is None:
            veredicto = "incompleto"
        else:
            veredicto = "NO COINCIDE"
        filas.append((piloto.donde, piloto.esperado or "—", piloto.asignado or "—", veredicto))
    if not filas:
        return ""

    columnas = ("piloto", "esperado", "asignado", "veredicto")
    anchos = [max(len(str(f[i])) for f in [columnas] + filas) for i in range(4)]

    def renglon(campos):
        return "  " + "  ".join("%-*s" % (anchos[i], campos[i]) for i in range(4)).rstrip()

    return "\n".join([renglon(columnas)] + [renglon(f) for f in filas])


# --- Entrada de línea de comandos --------------------------------------------

def preparar(ruta_rubrica, ruta_calibracion):
    """Devuelve (informe, brief, codigo). El brief es None si algo falló."""
    informe = InformeCalibracion(ruta_calibracion)
    try:
        pilotos = leer_calibracion(ruta_calibracion)
        rubrica = cargar_rubrica_validada(ruta_rubrica, informe)
    except ErrorDeParseo as exc:
        informe.error("archivo", str(exc))
        return informe, None, 2
    if rubrica is None:
        return informe, None, 1

    validar_estructura(rubrica, pilotos, informe)
    if informe.errores:
        return informe, None, 1
    return informe, armar_brief(rubrica, pilotos), 0


def comparar(ruta_rubrica, ruta_calibracion):
    """Devuelve (informe, tabla, codigo)."""
    informe = InformeCalibracion(ruta_calibracion)
    try:
        pilotos = leer_calibracion(ruta_calibracion)
        rubrica = cargar_rubrica_validada(ruta_rubrica, informe)
    except ErrorDeParseo as exc:
        informe.error("archivo", str(exc))
        return informe, "", 2
    if rubrica is None:
        return informe, "", 1

    validar_estructura(rubrica, pilotos, informe)
    validar_asignaciones(rubrica, pilotos, informe)
    return informe, tabla_comparacion(rubrica, pilotos), (0 if informe.valida else 1)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Calibra una rúbrica contra respuestas piloto del docente.")
    sub = parser.add_subparsers(dest="comando")

    for nombre, ayuda in (
            ("preparar", "arma el brief del calificador ciego (oculta el nivel esperado)"),
            ("comparar", "contrasta lo que asignó el ciego con lo que esperaba el docente")):
        hijo = sub.add_parser(nombre, help=ayuda)
        hijo.add_argument("rubrica", help="rubricas/<examen>.yaml")
        hijo.add_argument("calibracion", help="rubricas/<examen>.calibracion.md")
        hijo.add_argument("--json", action="store_true", dest="como_json",
                          help="salida JSON en vez de texto")

    args = parser.parse_args(argv)
    if not args.comando:
        parser.print_help()
        return 2

    if args.comando == "preparar":
        informe, brief, codigo = preparar(args.rubrica, args.calibracion)
        if args.como_json:
            print(json.dumps({"informe": informe.como_dict(), "brief": brief},
                             ensure_ascii=False, indent=2))
        else:
            if codigo != 0:
                print(informe.como_texto())
            else:
                print(brief_como_texto(brief))
                if informe.advertencias:
                    print("")
                    print(informe.como_texto())
        return codigo

    informe, tabla, codigo = comparar(args.rubrica, args.calibracion)
    if args.como_json:
        print(json.dumps(informe.como_dict(), ensure_ascii=False, indent=2))
    else:
        partes = [informe.archivo, ""]
        if tabla:
            partes.append(tabla)
            partes.append("")
        partes.append(informe.como_texto().split("\n", 2)[2])
        print("\n".join(partes))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
