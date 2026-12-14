#!/usr/bin/env python3
"""Revisa sola cada archivo de rubricas/ apenas se escribe.

Sin esto, verificar el borrador, validar la rúbrica y calibrarla son instrucciones
en prosa que hay que acordarse de cumplir. Con esto, dejar un borrador a medias,
una rúbrica rota o una calibración incompleta es imposible sin enterarse en el
acto: el informe vuelve como contexto en la misma respuesta.

    rubricas/<examen>.borrador.md    → preparar-rubrica.py (¿está bien formado?)
    rubricas/<examen>.yaml           → validar-rubrica.py  (¿está bien formada?)
    rubricas/<examen>.calibracion.md → calibrar-rubrica.py (¿discrimina?)

El espejo rubricas/<examen>.md no dispara nada: es un archivo generado para que
el docente lea.

No bloquea la escritura a propósito: un borrador intermedio puede estar
incompleto. Lo que garantiza es que nadie siga adelante creyendo que quedó bien.

LÍMITE CONOCIDO: sólo mira el archivo que se acaba de escribir. Que rubricas/
entera esté sana se verifica corriendo los dos scripts a mano.
"""

import json
import os
import subprocess
import sys

HERRAMIENTAS = ("Write", "Edit", "MultiEdit", "NotebookEdit")

SUFIJO_CALIBRACION = ".calibracion.md"
SUFIJO_BORRADOR = ".borrador.md"

# El hook vive en <proyecto>/.claude/hooks/, así que el proyecto está dos
# niveles más arriba. Se prefiere CLAUDE_PROJECT_DIR si el harness lo define.
AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(AQUI))
SCRIPTS = os.path.join(PROYECTO, ".claude", "scripts")
VALIDADOR = os.path.join(SCRIPTS, "validar-rubrica.py")
CALIBRADOR = os.path.join(SCRIPTS, "calibrar-rubrica.py")
PREPARADOR = os.path.join(SCRIPTS, "preparar-rubrica.py")

ENCABEZADO = (
    "El hook validar-rubrica-al-escribir corrió .claude/scripts/validar-rubrica.py "
    "sobre la rúbrica recién escrita y NO pasó. Una rúbrica con errores no se puede "
    "usar para corregir: mostrale este informe al docente y arreglá con él lo que "
    "falta antes de seguir. No inventes el criterio faltante.\n\n"
)

ENCABEZADO_AVISOS = (
    "El hook validar-rubrica-al-escribir validó la rúbrica recién escrita: no tiene "
    "errores, pero sí observaciones. Mostráselas al docente por si quiere ajustarlas.\n\n"
)

ENCABEZADO_CALIBRACION = (
    "El hook validar-rubrica-al-escribir corrió .claude/scripts/calibrar-rubrica.py "
    "sobre la calibración recién escrita y NO pasó. Cada desacuerdo es un descriptor "
    "que no separa lo que el docente separa: mostrale la tabla y reescribilo CON él, "
    "pidiéndole aprobación explícita del descriptor nuevo. No escribas el espejo .md "
    "ni le digas que puede corregir.\n\n"
)

ENCABEZADO_PENDIENTE = (
    "El hook validar-rubrica-al-escribir revisó la calibración recién escrita: los "
    "pilotos están bien cargados, pero todavía no pasaron por el calificador ciego. "
    "Falta correr 'calibrar-rubrica.py preparar', lanzar un subagente por pregunta "
    "abierta y volcar 'asignado' y 'cita' de cada piloto.\n\n"
)

ENCABEZADO_BORRADOR = (
    "El hook validar-rubrica-al-escribir corrió .claude/scripts/preparar-rubrica.py "
    "sobre el borrador recién escrito y NO pasó. Un borrador con errores no se puede "
    "volcar al .yaml: arreglá lo que falta —con el docente si es criterio suyo— antes "
    "de seguir. Un hueco de plantilla sin rellenar no se completa a ojo.\n\n"
)

ENCABEZADO_AVISOS_BORRADOR = (
    "El hook validar-rubrica-al-escribir revisó el borrador recién escrito: está bien "
    "formado, pero hay observaciones. Las preguntas 'sin aprobar' son el estado normal "
    "hasta que el docente las lea UNA POR UNA; recordá que 'volcar' se niega mientras "
    "quede alguna.\n\n"
)

ENCABEZADO_AVISOS_CALIBRACION = (
    "El hook validar-rubrica-al-escribir calibró la rúbrica: los descriptores "
    "discriminan, pero hay observaciones. Mostráselas al docente antes de cerrar.\n\n"
)


def contexto(texto):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": texto,
        }
    }, ensure_ascii=False))
    sys.exit(0)


def es_rubrica(ruta):
    normalizada = _normalizar(ruta)
    return normalizada.endswith((".yaml", ".yml")) and not es_calibracion(ruta)


def es_borrador(ruta):
    return _normalizar(ruta).endswith(SUFIJO_BORRADOR)


def es_calibracion(ruta):
    return _normalizar(ruta).endswith(SUFIJO_CALIBRACION)


def _normalizar(ruta):
    if not ruta:
        return ""
    normalizada = ruta.replace(os.sep, "/")
    return normalizada if "rubricas/" in normalizada else ""


def rutas_escritas(entrada, filtro):
    rutas = [entrada.get("file_path", "")]
    rutas += [e.get("file_path", "") for e in entrada.get("edits", []) if isinstance(e, dict)]
    return sorted(set(r for r in rutas if filtro(r)))


def correr(argumentos, que_quedo_sin_revisar):
    """Devuelve la salida del script, o corta avisando si no se pudo correr."""
    if not os.path.exists(argumentos[0]):
        contexto("No se encontró %s, así que %s quedó SIN revisar. Avisale al docente."
                 % (argumentos[0], que_quedo_sin_revisar))
    try:
        proceso = subprocess.Popen(
            [sys.executable] + argumentos,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=PROYECTO)
        salida = proceso.communicate()[0].decode("utf-8", "replace")
    except OSError as exc:
        contexto("No se pudo correr el script (%s); %s quedó SIN revisar. Avisale al "
                 "docente." % (exc, que_quedo_sin_revisar))
    return proceso.returncode, salida


def revisar_rubricas(rutas):
    codigo, salida = correr([VALIDADOR] + rutas, "la rúbrica recién escrita")
    if codigo != 0:
        contexto(ENCABEZADO + salida)
    if "AVISO" in salida:
        contexto(ENCABEZADO_AVISOS + salida)


def revisar_borradores(rutas):
    for ruta in rutas:
        codigo, salida = correr([PREPARADOR, "verificar", ruta],
                                "el borrador recién escrito")
        if codigo != 0:
            contexto(ENCABEZADO_BORRADOR + salida)
        if "AVISO" in salida:
            contexto(ENCABEZADO_AVISOS_BORRADOR + salida)


def revisar_calibraciones(rutas):
    for ruta in rutas:
        rubrica = ruta[:-len(SUFIJO_CALIBRACION)] + ".yaml"
        if not os.path.exists(os.path.join(PROYECTO, rubrica)):
            contexto("Se escribió %s pero no existe %s, así que la calibración quedó SIN "
                     "revisar: no hay rúbrica contra la cual calificar." % (ruta, rubrica))

        codigo, salida = correr([CALIBRADOR, "comparar", "--json", rubrica, ruta],
                                "la calibración recién escrita")
        try:
            informe = json.loads(salida)
        except ValueError:
            contexto("El calibrador no devolvió un informe legible sobre %s:\n\n%s"
                     % (ruta, salida))

        if not informe.get("errores") and not informe.get("advertencias"):
            continue  # calibración limpia: no hay nada que decirle a nadie
        contexto(_encabezado_de(informe) + _como_texto(informe))


def _encabezado_de(informe):
    errores = informe.get("errores") or []
    if not errores:
        return ENCABEZADO_AVISOS_CALIBRACION if informe.get("advertencias") else ""
    # Que falte 'asignado' en todos los pilotos no es una calibración fallida: es
    # una calibración a medio correr, y lo que hace falta es el paso siguiente.
    if all("la calificación ciega no se corrió" in e.get("mensaje", "") for e in errores):
        return ENCABEZADO_PENDIENTE
    return ENCABEZADO_CALIBRACION


def _como_texto(informe):
    lineas = [informe.get("archivo", ""), ""]
    for error in informe.get("errores") or []:
        lineas.append("  ERROR   %s · %s" % (error["donde"], error["mensaje"]))
    for aviso in informe.get("advertencias") or []:
        lineas.append("  AVISO   %s · %s" % (aviso["donde"], aviso["mensaje"]))
    return "\n".join(lineas)


def main():
    try:
        datos = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    if datos.get("tool_name", "") not in HERRAMIENTAS:
        sys.exit(0)

    entrada = datos.get("tool_input") or {}
    borradores = rutas_escritas(entrada, es_borrador)
    calibraciones = rutas_escritas(entrada, es_calibracion)
    rubricas = rutas_escritas(entrada, es_rubrica)

    if borradores:
        revisar_borradores(borradores)
    if rubricas:
        revisar_rubricas(rubricas)
    if calibraciones:
        revisar_calibraciones(calibraciones)

    sys.exit(0)


if __name__ == "__main__":
    main()
