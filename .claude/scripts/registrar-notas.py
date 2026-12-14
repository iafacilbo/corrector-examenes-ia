#!/usr/bin/env python3
"""Escribe el CSV maestro y el informe por alumno, y sólo con exit 0 del verificador.

Último paso del pipeline transcribir → segmentar → calificar → verificar →
registrar. Llama él mismo a verificar-calificacion.py: no confía en que alguien
lo haya corrido antes, porque "no se registra nada antes de verificar" tiene que
ser mecánico y no una costumbre.

    0 → escribió (o no había nada que cambiar)
    1 → alguna calificación no verifica, o hay conflicto con una fila ya validada
        por el docente. NO ESCRIBE NADA, ni el CSV ni los informes
    2 → algún archivo no se pudo leer, o el CSV existente tiene otras columnas

Dos salidas:

    resultados/notas.csv          alumno,P1,...,total,estado — el maestro
    resultados/informes/<alumno>.md  el detalle que el docente lee para revisar

Uso:
    python3 .claude/scripts/registrar-notas.py rubricas/X.yaml \
        resultados/tanda/*.calificacion.md

    python3 .claude/scripts/registrar-notas.py ... --csv OTRO.csv --informes OTRO/

TODA FILA NUEVA ENTRA COMO 'pendiente_revision'. El estado 'ok' lo escribe el
docente sobre el CSV cuando valida la nota, y una fila en 'ok' no se pisa sin su
confirmación explícita: si los puntajes cambiaron, esto frena con exit 1 y sólo
--forzar la sobreescribe (y la devuelve a 'pendiente_revision', porque la
validación anterior era de otros números).

LÍMITES CONOCIDOS:

- Registra lo que la calificación dice, ya verificado; no vuelve a juzgar si el
  nivel elegido era el que correspondía.
- El 'total' de una fila con dudosos es la suma SÓLO de las preguntas calificadas:
  es un parcial, no la nota. Por eso esa fila queda en 'dudoso'.
- No cuenta alumnos contra el manifiesto: el conteo entrada/salida es del cierre
  de tanda.
"""

import argparse
import csv
import importlib.util
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
CORRECTOR = os.path.join(AQUI, "verificar-calificacion.py")

DUDOSO = "dudoso"
VALIDADA = "ok"
PENDIENTE = "pendiente_revision"


def _cargar_corrector():
    """Importa verificar-calificacion.py pese al guion del nombre de archivo.

    Por importlib y no por subprocess: el informe por alumno necesita los datos
    ya parseados (enunciado, cita, nivel, explicación), y volver a parsear el
    .calificacion.md acá sería una quinta copia del parser, con el riesgo de que
    divergiera justo del que verifica. Es además el idioma que ya usan
    calibrar-rubrica.py y verificar-transcripcion.py.
    """
    spec = importlib.util.spec_from_file_location("verificar_calificacion", CORRECTOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


c = _cargar_corrector()
t = c.t
v = c.v

ErrorDeParseo = c.ErrorDeParseo


class InformeRegistro(v.Informe):
    """Mismo formato que el del validador; lo que se aprueba es el registro."""

    SUJETO = "registro"


# --- El CSV ------------------------------------------------------------------

def columnas_de(rubrica):
    """La cabecera sale de la rúbrica, no de una lista fija.

    La rúbrica es la única autoridad: un examen de 6 preguntas tiene 6 columnas
    sin tocar este archivo.
    """
    return ["alumno"] + t.ids_de(rubrica) + ["total", "estado"]


def fila_de(calificacion, columnas):
    """La fila del CSV de un alumno, con 'dudoso' donde no hubo puntaje.

    La celda dice la palabra y no queda vacía ni en 0: vacío se lee como "no lo
    corrigió" y 0 como "sacó cero", y uno de los dos es una injusticia.
    """
    fila = {"alumno": calificacion.alumno,
            "total": v._num(calificacion.total),
            "estado": calificacion.estado}
    for identificador in columnas[1:-2]:
        puntaje = calificacion.puntajes.get(identificador)
        fila[identificador] = DUDOSO if puntaje is None else v._num(puntaje)
    return fila


def leer_csv(ruta, columnas):
    """Devuelve {alumno: fila} de lo que ya había. Lanza ErrorDeParseo."""
    if not os.path.isfile(ruta):
        return {}
    try:
        with open(ruta, "r", encoding="utf-8", newline="") as f:
            lector = csv.DictReader(f)
            if lector.fieldnames != columnas:
                raise ErrorDeParseo(
                    "el CSV tiene las columnas %s y este examen tiene %s: no se mezclan "
                    "dos exámenes en la misma planilla"
                    % (", ".join(lector.fieldnames or []), ", ".join(columnas)))
            return dict((f["alumno"], f) for f in lector if f.get("alumno"))
    except IOError as exc:
        raise ErrorDeParseo("no se pudo leer %s: %s" % (ruta, exc.strerror))
    except UnicodeDecodeError:
        raise ErrorDeParseo("%s no está en UTF-8" % ruta)


def escribir_csv(ruta, columnas, filas):
    """Escritura atómica: es el archivo maestro y no puede quedar a medias.

    lineterminator='\\n' explícito para que dos corridas den el mismo archivo byte
    a byte; el default de csv es '\\r\\n'.
    """
    directorio = os.path.dirname(ruta)
    if directorio and not os.path.isdir(directorio):
        os.makedirs(directorio)
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=columnas, lineterminator="\n")
        escritor.writeheader()
        for alumno in sorted(filas):
            escritor.writerow(filas[alumno])
    os.replace(temporal, ruta)


def _difieren(vieja, nueva, columnas):
    """Qué columnas de puntaje cambiaron entre la fila vieja y la nueva."""
    cambios = []
    for columna in columnas[1:-1]:   # las preguntas y el total, no el estado
        if (vieja.get(columna) or "") != (nueva.get(columna) or ""):
            cambios.append("%s pasaría de %s a %s"
                           % (columna, vieja.get(columna) or "(vacío)", nueva[columna]))
    return cambios


def fundir(existentes, calificaciones, columnas, forzar, informe):
    """Junta lo que había con lo nuevo. Devuelve (filas, hubo_conflicto).

    Una fila que el docente ya validó no se pisa por una corrida más: eso es una
    decisión cerrada del proyecto, no una precaución de este script.
    """
    filas = dict(existentes)
    conflicto = False

    for calificacion in calificaciones:
        nueva = fila_de(calificacion, columnas)
        vieja = existentes.get(calificacion.alumno)

        if vieja is None or vieja.get("estado") != VALIDADA:
            filas[calificacion.alumno] = nueva
            continue

        cambios = _difieren(vieja, nueva, columnas)
        if not cambios:
            # Idéntica: se conserva el 'ok' del docente. Sin esto, re-correr la
            # tanda entera degradaría a pendiente_revision todo lo ya aprobado.
            informe.aviso(calificacion.alumno, "la fila ya está validada por el docente "
                                               "('%s') y da lo mismo: se deja como está"
                          % VALIDADA)
            continue

        if not forzar:
            informe.error(calificacion.alumno, "la fila está en '%s' y %s; --forzar la "
                                               "pisa, y sólo se usa con confirmación "
                                               "explícita del docente"
                          % (VALIDADA, "; ".join(cambios)))
            conflicto = True
            continue

        informe.aviso(calificacion.alumno, "se pisó una fila validada por el docente (%s) "
                                           "y vuelve a '%s': la validación anterior era de "
                                           "otros números"
                      % ("; ".join(cambios), nueva["estado"]))
        filas[calificacion.alumno] = nueva

    return filas, conflicto


# --- El informe por alumno ---------------------------------------------------

def informe_como_texto(calificacion, rubrica, transcripcion):
    """El detalle que el docente lee para revisar la nota.

    Es lo opuesto al brief de preparar-correccion.py: acá van el nombre, todas
    las respuestas y todos los puntajes juntos. La ceguera ya cumplió su función
    en la calificación; ocultar acá sólo le complicaría la revisión al docente.
    """
    preguntas = c.preguntas_de(rubrica)
    maximo = rubrica.get("puntaje_maximo")

    lineas = ["# %s — %s" % (calificacion.alumno, calificacion.examen), ""]
    lineas.append("Estado: %s · total %s de %s"
                  % (calificacion.estado, v._num(calificacion.total), v._num(maximo)))
    lineas.append("")
    lineas.append("Nota provisoria: la valida el docente. La generó registrar-notas.py "
                  "desde")
    lineas.append("`%s`, ya verificada contra la rúbrica." % calificacion.archivo)
    lineas.append("")

    for identificador in t.ids_de(rubrica):
        bloque = calificacion.bloque(identificador)
        pregunta = preguntas.get(identificador, {})
        respuesta = transcripcion.get(identificador) or {}
        lineas.extend(_bloque_del_informe(identificador, bloque, pregunta, respuesta))

    lineas.extend(_desglose(calificacion, rubrica, preguntas))
    return "\n".join(lineas) + "\n"


def _bloque_del_informe(identificador, bloque, pregunta, respuesta):
    if bloque is None:
        return ["## %s" % identificador, "", "Sin bloque en la calificación.", ""]

    if bloque.estado == DUDOSO:
        titulo = "## %s · dudoso (%s)" % (identificador, bloque.campo("motivo"))
    else:
        titulo = "## %s · nivel %s = %s pts" % (identificador, bloque.campo("nivel"),
                                                bloque.campo("puntaje"))

    lineas = [titulo, "", "Enunciado: %s" % pregunta.get("enunciado"), "",
              "Respuesta del alumno:"]
    lineas.extend(_citada(respuesta))
    lineas.append("")

    if bloque.estado == DUDOSO:
        lineas.append("Sin calificar: %s. No se le asigna puntaje; lo resuelve el docente."
                      % bloque.campo("motivo"))
        if bloque.campo("explicacion"):
            lineas.append("Nota de quien corrigió: %s" % bloque.campo("explicacion"))
    elif bloque.campo("cita"):
        lineas.append("Cita: \"%s\"" % bloque.campo("cita"))
        lineas.append("Criterio: %s · nivel %s = %s pts"
                      % (identificador, bloque.campo("nivel"), bloque.campo("puntaje")))
        lineas.append("Explicación: %s" % bloque.campo("explicacion"))
    else:
        # Sin cita sólo puede ser una hoja en blanco: el verificador no deja pasar
        # ninguna otra calificación 'ok' sin ella.
        lineas.append("Sin cita: la hoja está en blanco y no hay nada que citar. El "
                      "puntaje sale del descriptor que la rúbrica le da a una respuesta "
                      "sin contestar.")
        lineas.append("Criterio: %s · nivel %s = %s pts"
                      % (identificador, bloque.campo("nivel"), bloque.campo("puntaje")))
        lineas.append("Explicación: %s" % bloque.campo("explicacion"))
    lineas.append("")
    return lineas


def _citada(respuesta):
    texto = (respuesta.get("texto") or "").strip()
    if texto:
        return ["> %s" % renglon for renglon in texto.splitlines()]
    if respuesta.get("estado") == t.EN_BLANCO:
        return ["> (la pregunta está en la hoja y la dejó sin contestar)"]
    return ["> (la pregunta no aparece contestada en la hoja)"]


def _desglose(calificacion, rubrica, preguntas):
    lineas = ["## Desglose", "", "| Pregunta | Nivel | Puntaje | Máximo |",
              "|---|---|---|---|"]
    for identificador in t.ids_de(rubrica):
        bloque = calificacion.bloque(identificador)
        maximo = v._num((preguntas.get(identificador) or {}).get("puntaje_maximo"))
        if bloque is None or bloque.estado == DUDOSO:
            lineas.append("| %s | %s | — | %s |" % (identificador, DUDOSO, maximo))
        else:
            lineas.append("| %s | %s | %s | %s |"
                          % (identificador, bloque.campo("nivel"),
                             bloque.campo("puntaje"), maximo))
    lineas.append("| **Total** |  | **%s** | **%s** |"
                  % (v._num(calificacion.total), v._num(rubrica.get("puntaje_maximo"))))
    lineas.append("")
    lineas.append("Total recalculado desde la calificación, no arrastrado. Las preguntas")
    lineas.append("dudosas no suman ni restan: quedan sin puntaje hasta que el docente las")
    lineas.append("resuelva.")
    return lineas


def escribir_informes(directorio, calificaciones, rubrica, dir_transcripciones):
    if not os.path.isdir(directorio):
        os.makedirs(directorio)
    for calificacion in calificaciones:
        ruta = c.ruta_de_la_transcripcion(calificacion.archivo, calificacion.alumno,
                                          dir_transcripciones)
        transcripcion = c.leer_transcripcion(ruta)
        destino = os.path.join(directorio, "%s.md" % calificacion.alumno)
        with open(destino, "w", encoding="utf-8") as f:
            f.write(informe_como_texto(calificacion, rubrica, transcripcion))


# --- Orquestación ------------------------------------------------------------

def registrar(ruta_rubrica, rutas, ruta_csv="resultados/notas.csv",
              dir_informes="resultados/informes", dir_transcripciones=None,
              forzar=False):
    """Devuelve (informes, codigo). No escribe nada si algo no verifica."""
    informe = InformeRegistro(ruta_csv)

    # Fase A: verificar todo y detectar conflictos. Nada se escribe todavía —
    # con 29 calificaciones buenas y 1 rota, no se registran las 29.
    informes, calificaciones, codigo = c.verificar(ruta_rubrica, rutas,
                                                   dir_transcripciones)
    informes = list(informes) + [informe]
    if codigo != 0:
        informe.error("registro", "%s de %s no %s el verificador: no se registra nada"
                      % (v._plural(len(rutas) - len(calificaciones), "calificación",
                                   "calificaciones"),
                         v._plural(len(rutas), "calificación", "calificaciones"),
                         "pasa" if len(rutas) - len(calificaciones) == 1 else "pasan"))
        return informes, codigo

    try:
        rubrica = v.cargar(ruta_rubrica)
        columnas = columnas_de(rubrica)
        existentes = leer_csv(ruta_csv, columnas)
    except ErrorDeParseo as exc:
        informe.error("archivo", str(exc))
        return informes, 2

    filas, conflicto = fundir(existentes, calificaciones, columnas, forzar, informe)
    if conflicto:
        return informes, 1

    # Fase B: recién acá se escribe.
    try:
        escribir_informes(dir_informes, calificaciones, rubrica, dir_transcripciones)
        escribir_csv(ruta_csv, columnas, filas)
    except (IOError, OSError) as exc:
        informe.error("archivo", "no se pudo escribir: %s" % exc)
        return informes, 2

    informe.aviso("registro", "%s registrada(s) en %s; toda fila nueva queda en '%s' "
                              "hasta que el docente la valide"
                  % (v._plural(len(calificaciones), "calificación", "calificaciones"),
                     ruta_csv, PENDIENTE))
    return informes, 0


# --- Entrada de línea de comandos --------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Registra las calificaciones verificadas en el CSV maestro.")
    parser.add_argument("rubrica", help="rubricas/<examen>.yaml")
    parser.add_argument("calificaciones", nargs="+",
                        help="resultados/tanda/<alumno>.calificacion.md")
    parser.add_argument("--csv", default=os.path.join("resultados", "notas.csv"),
                        help="el CSV maestro (default: resultados/notas.csv)")
    parser.add_argument("--informes", default=os.path.join("resultados", "informes"),
                        metavar="DIR",
                        help="dónde escribir <alumno>.md (default: resultados/informes)")
    parser.add_argument("--transcripciones", metavar="DIR",
                        help="dónde buscar <alumno>.transcripcion.md (default: el mismo "
                             "directorio que la calificación)")
    parser.add_argument("--forzar", action="store_true",
                        help="pisar una fila que el docente ya validó ('ok'). Sólo con "
                             "su confirmación explícita")
    parser.add_argument("--json", action="store_true", dest="como_json",
                        help="salida JSON en vez de texto")
    args = parser.parse_args(argv)

    informes, codigo = registrar(args.rubrica, args.calificaciones, ruta_csv=args.csv,
                                 dir_informes=args.informes,
                                 dir_transcripciones=args.transcripciones,
                                 forzar=args.forzar)

    if args.como_json:
        print(json.dumps([i.como_dict() for i in informes], ensure_ascii=False, indent=2))
    else:
        print("\n\n".join(i.como_texto() for i in informes))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
