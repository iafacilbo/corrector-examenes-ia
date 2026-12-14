#!/usr/bin/env python3
"""Revisa sola cada transcripción y cada calificación apenas se escribe.

Gemelo de validar-rubrica-al-escribir.py, del otro lado del pipeline. Sin esto,
"no se registra nada antes de verificar" es una instrucción en prosa que hay que
acordarse de cumplir; con esto, dejar una calificación rota es imposible sin
enterarse en el acto: el informe vuelve como contexto en la misma respuesta.

    resultados/tanda/manifiesto.md            → verificar-transcripcion.py
    resultados/tanda/<alumno>.transcripcion.md → verificar-transcripcion.py
    resultados/tanda/<alumno>.calificacion.md  → verificar-calificacion.py

La rúbrica sale del campo 'examen:' del archivo recién escrito: los tres formatos
lo tienen. Si esa rúbrica no existe, el hook NO adivina cuál era: avisa que el
archivo quedó sin revisar y por qué.

No bloquea la escritura a propósito: un borrador intermedio puede estar a medias
—media transcripción, una calificación con dos preguntas cargadas—. Lo que
garantiza es que nadie siga adelante creyendo que quedó bien.

LÍMITES CONOCIDOS:

- Sólo mira los archivos que se acaban de escribir. Que la tanda entera cierre se
  verifica con cerrar-tanda.py, que es otra pregunta.
- Llama a los verificadores sin --examenes, o sea contra examenes/, que es donde
  vive un escaneo real. En un ensayo sobre el fixture de ejemplos/tanda/ va a
  marcar que el 'origen' no está en examenes/: eso es el chequeo funcionando, no
  un falso positivo, y es la única diferencia entre el ensayo y la corrida real.
"""

import json
import os
import re
import subprocess
import sys

HERRAMIENTAS = ("Write", "Edit", "MultiEdit", "NotebookEdit")

DIRECTORIO = "resultados/tanda/"
MANIFIESTO = "manifiesto.md"
SUFIJO_TRANSCRIPCION = ".transcripcion.md"
SUFIJO_CALIFICACION = ".calificacion.md"

# El hook vive en <proyecto>/.claude/hooks/, así que el proyecto está dos
# niveles más arriba. Se prefiere CLAUDE_PROJECT_DIR si el harness lo define.
AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(AQUI))
SCRIPTS = os.path.join(PROYECTO, ".claude", "scripts")
TRANSCRIPTOR = os.path.join(SCRIPTS, "verificar-transcripcion.py")
CORRECTOR = os.path.join(SCRIPTS, "verificar-calificacion.py")

CAMPO_EXAMEN = re.compile(r"^examen:\s*(\S+)\s*$", re.MULTILINE)

ENCABEZADO_TRANSCRIPCION = (
    "El hook verificar-correccion-al-escribir corrió "
    ".claude/scripts/verificar-transcripcion.py sobre lo que se acaba de escribir y NO "
    "pasó. Calificar contra una transcripción que no verifica es calificar contra un "
    "texto que nadie garantiza: arreglá esto antes de seguir con el pipeline. Lo que no "
    "se lee va como [ILEGIBLE] y la pregunta queda dudosa; no se completa por "
    "inferencia.\n\n"
)

ENCABEZADO_CALIFICACION = (
    "El hook verificar-correccion-al-escribir corrió "
    ".claude/scripts/verificar-calificacion.py sobre la calificación recién escrita y NO "
    "pasó. Una calificación que no verifica NO SE REGISTRA: arreglá el bloque contra la "
    "rúbrica, o mandá la pregunta a dudoso con su motivo. No ajustes el puntaje para que "
    "cierre la suma ni busques una cita que encaje: el nivel de la rúbrica manda.\n\n"
)

ENCABEZADO_AVISOS = (
    "El hook verificar-correccion-al-escribir revisó lo recién escrito: no tiene errores, "
    "pero sí observaciones. Miralas antes de pasar al paso siguiente.\n\n"
)


def contexto(texto):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": texto,
        }
    }, ensure_ascii=False))
    sys.exit(0)


def _normalizar(ruta):
    if not ruta:
        return ""
    normalizada = ruta.replace(os.sep, "/")
    return normalizada if DIRECTORIO in normalizada else ""


def es_de_la_tanda(ruta):
    normalizada = _normalizar(ruta)
    return normalizada.endswith((SUFIJO_TRANSCRIPCION, SUFIJO_CALIFICACION)) or \
        normalizada.endswith("/" + MANIFIESTO)


def rutas_escritas(entrada):
    rutas = [entrada.get("file_path", "")]
    rutas += [e.get("file_path", "") for e in entrada.get("edits", []) if isinstance(e, dict)]
    return sorted(set(r for r in rutas if es_de_la_tanda(r)))


def _absoluta(ruta):
    return ruta if os.path.isabs(ruta) else os.path.join(PROYECTO, ruta)


def examen_de(ruta):
    """El 'examen:' declarado en la cabecera del archivo, o None."""
    try:
        with open(_absoluta(ruta), "r", encoding="utf-8") as f:
            texto = f.read()
    except (IOError, OSError, UnicodeDecodeError):
        return None
    encontrado = CAMPO_EXAMEN.search(texto)
    return encontrado.group(1) if encontrado else None


def rubrica_de(ruta):
    """(ruta_relativa, queja). Una de las dos siempre viene en None."""
    examen = examen_de(ruta)
    if not examen:
        return None, ("no declara 'examen:' en la cabecera (o todavía no se puede leer), "
                      "así que no se sabe contra qué rúbrica verificarlo")
    rubrica = "rubricas/%s.yaml" % examen
    if not os.path.isfile(os.path.join(PROYECTO, rubrica)):
        return None, ("dice 'examen: %s' pero no existe %s: sin rúbrica no hay contra qué "
                      "verificar, y el hook no adivina cuál era" % (examen, rubrica))
    return rubrica, None


def correr(argumentos):
    """(codigo, salida) o (None, queja) si el script no se pudo correr."""
    if not os.path.exists(argumentos[0]):
        return None, "no se encontró %s" % argumentos[0]
    try:
        proceso = subprocess.Popen(
            [sys.executable] + argumentos,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=PROYECTO)
        salida = proceso.communicate()[0].decode("utf-8", "replace")
    except OSError as exc:
        return None, "no se pudo correr el verificador (%s)" % exc
    return proceso.returncode, salida


def sin_revisar(ruta, queja):
    return "%s quedó SIN revisar: %s. Avisale al docente." % (ruta, queja)


def revisar(ruta):
    """Devuelve la lista de mensajes que este archivo genera (0, 1 o 2)."""
    rubrica, queja = rubrica_de(ruta)
    if rubrica is None:
        return [sin_revisar(ruta, queja)]

    normalizada = _normalizar(ruta)
    if normalizada.endswith(SUFIJO_CALIFICACION):
        return _revisar(ruta, [CORRECTOR, rubrica, ruta], ENCABEZADO_CALIFICACION)

    manifiesto = os.path.join(os.path.dirname(ruta), MANIFIESTO)
    if normalizada.endswith("/" + MANIFIESTO):
        return _revisar(ruta, [TRANSCRIPTOR, rubrica, ruta], ENCABEZADO_TRANSCRIPCION)

    if not os.path.isfile(_absoluta(manifiesto)):
        return [sin_revisar(ruta, "no existe %s, y sin manifiesto no se sabe si este "
                                  "alumno es parte de la tanda" % manifiesto)]
    return _revisar(ruta, [TRANSCRIPTOR, rubrica, manifiesto, ruta],
                    ENCABEZADO_TRANSCRIPCION)


def _revisar(ruta, argumentos, encabezado):
    codigo, salida = correr(argumentos)
    if codigo is None:
        return [sin_revisar(ruta, salida)]
    if codigo != 0:
        return [encabezado + salida]
    if "AVISO" in salida:
        return [ENCABEZADO_AVISOS + salida]
    return []


def main():
    try:
        datos = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    if datos.get("tool_name", "") not in HERRAMIENTAS:
        sys.exit(0)

    mensajes = []
    for ruta in rutas_escritas(datos.get("tool_input") or {}):
        mensajes.extend(revisar(ruta))

    if mensajes:
        contexto("\n\n".join(mensajes))
    sys.exit(0)


if __name__ == "__main__":
    main()
