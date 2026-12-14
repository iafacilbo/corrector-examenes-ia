#!/usr/bin/env python3
"""Deniega cualquier modificación de examenes/.

Los escaneos originales son la prueba de la evaluación: se leen tal como los
entregó el docente y no se renombran, recortan, rotan, sobrescriben ni borran.
Leerlos (Read, cat, grep) sigue permitido; solo se bloquea la mutación.
"""

import json
import re
import sys

# \b cubre tanto la ruta absoluta (.../examenes/) como el argumento suelto de un
# comando (rm examenes/x.pdf), sin matchear palabras que la contengan (misexamenes/).
RUTA = re.compile(r"\bexamenes/")

# Verbos que modifican, mueven o destruyen archivos.
MUTANTES = re.compile(
    r"(^|[;&|(]|\s)"
    r"(rm|mv|cp|sed|truncate|chmod|chown|dd|shred|ln|touch|tee|convert|mogrify|"
    r"rename|gzip|zip|tar|split|qpdf|pdftk|magick)"
    r"(\s|$)"
)
# Redirección de salida hacia un archivo dentro de examenes/.
REDIRECCION = re.compile(r">>?\s*\S*examenes/")

MOTIVO = (
    "Bloqueado por el hook proteger-examenes: examenes/ es de solo lectura. "
    "Los escaneos originales son la prueba de la evaluación y no se modifican, "
    "renombran, recortan ni borran. Trabajá sobre una transcripción y escribí "
    "los resultados en resultados/."
)


def denegar():
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": MOTIVO,
        }
    }))
    sys.exit(0)


def main():
    try:
        datos = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    herramienta = datos.get("tool_name", "")
    entrada = datos.get("tool_input") or {}

    if herramienta in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        rutas = [entrada.get("file_path", "")]
        rutas += [e.get("file_path", "") for e in entrada.get("edits", []) if isinstance(e, dict)]
        if any(RUTA.search(r or "") for r in rutas):
            denegar()

    elif herramienta == "Bash":
        comando = entrada.get("command", "") or ""
        if REDIRECCION.search(comando):
            denegar()
        if RUTA.search(comando) and MUTANTES.search(comando):
            denegar()

    sys.exit(0)


if __name__ == "__main__":
    main()
