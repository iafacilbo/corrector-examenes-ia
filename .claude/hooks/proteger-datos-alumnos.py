#!/usr/bin/env python3
"""Deniega salidas a servicios externos que referencien datos de alumnos.

Los exámenes y las notas son datos personales: no se suben, publican ni envían
fuera del proyecto. Bloquea WebFetch/WebSearch/Artifact y los comandos de red
(curl, scp, rsync, git push...) cuya entrada mencione examenes/ o resultados/.

LÍMITE CONOCIDO: detecta REFERENCIAS a esas rutas, no el contenido ya leído y
pegado en el cuerpo de una petición. Es una barrera contra el descuido, no
contra un intento deliberado de filtración.
"""

import json
import re
import sys

RUTAS = re.compile(r"(^|/|\b)(examenes|resultados)/")

RED = re.compile(
    r"(^|[;&|(]|\s)"
    r"(curl|wget|scp|sftp|rsync|ssh|nc|ncat|mail|mailx|sendmail|"
    r"gh|aws|gcloud|az|s3cmd|rclone|dropbox|osascript)"
    r"(\s|$)"
)
GIT_SALIENTE = re.compile(r"(^|[;&|(]|\s)git\s+(push|send-email|request-pull)(\s|$)")

MOTIVO = (
    "Bloqueado por el hook proteger-datos-alumnos: los exámenes y las notas son "
    "datos personales de los alumnos y no salen del proyecto. No se suben, "
    "publican ni envían a ningún servicio externo. Si necesitás compartir "
    "resultados, entregáselos al docente por fuera de esta sesión."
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
    texto = json.dumps(entrada, ensure_ascii=False)

    if herramienta == "Bash":
        comando = entrada.get("command", "") or ""
        if (RED.search(comando) or GIT_SALIENTE.search(comando)) and RUTAS.search(comando):
            denegar()
    elif RUTAS.search(texto):
        denegar()

    sys.exit(0)


if __name__ == "__main__":
    main()
