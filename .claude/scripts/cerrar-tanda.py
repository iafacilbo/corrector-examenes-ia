#!/usr/bin/env python3
"""Cierra la tanda: las tres evidencias de CLAUDE.md, calculadas y no narradas.

Último paso del programa, después de registrar. CLAUDE.md exige tres cosas en
pantalla antes de decir que una tanda está corregida —conteo entrada/salida,
tabla resumen y lista de casos dudosos—, y hasta acá eran prosa en la skill que
había que acordarse de mostrar. Ahora son un exit code.

    0 → la tanda está cerrada: las tres evidencias dan y todo verifica
    1 → el conteo no coincide, o alguna calificación no verifica. NO está
        terminada, por más informes que haya escritos
    2 → algún archivo no se pudo leer o está fuera de formato

Uso:
    python3 .claude/scripts/cerrar-tanda.py rubricas/X.yaml \
        resultados/tanda/manifiesto.md

    python3 .claude/scripts/cerrar-tanda.py ... --csv OTRO.csv --informes OTRO/
    python3 .claude/scripts/cerrar-tanda.py ... --json

Sin calificaciones en la línea de comandos toma las del directorio del
manifiesto, que es donde el pipeline las deja.

RE-VERIFICA ANTES DE CONTAR. Llama a verificar-calificacion.py igual que hace
registrar-notas.py: cerrar una tanda significa "las tres evidencias dan Y todo
verifica", no "alguien verificó en algún momento". Una calificación editada a
mano después de registrar frena el cierre.

EL CONTEO SE COMPARA POR NOMBRE, NO POR NÚMERO. Un informe de más y una fila de
menos dan 5 = 5 y serían un cierre falso.

LÍMITES CONOCIDOS:

- Cuenta contra el manifiesto, y el manifiesto lo confirmó un humano: un alumno
  cuya hoja nunca entró al manifiesto es invisible para este conteo. Por eso el
  manifiesto se confirma con el docente antes de transcribir.
- Una tanda con dudosos cierra igual (exit 0): un dudoso es una evidencia, no un
  error. Lo que no puede pasar es que quede escondido.
- No vuelve a juzgar si el nivel elegido era el que correspondía; eso no lo
  decide ningún script.
"""

import argparse
import glob
import importlib.util
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
REGISTRADOR = os.path.join(AQUI, "registrar-notas.py")

SUFIJO_CALIFICACION = ".calificacion.md"


def _cargar_registrador():
    """Importa registrar-notas.py pese al guion del nombre de archivo.

    De ahí cuelgan ya cargados el verificador de calificaciones, el de
    transcripciones y el validador: el cierre no parsea nada por su cuenta, para
    que no exista una segunda lectura del CSV ni del manifiesto que pueda
    divergir de la que usa el pipeline.
    """
    spec = importlib.util.spec_from_file_location("registrar_notas", REGISTRADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


r = _cargar_registrador()
c = r.c
t = r.t
v = r.v

ErrorDeParseo = r.ErrorDeParseo

DUDOSO = r.DUDOSO
PENDIENTE = r.PENDIENTE
VALIDADA = r.VALIDADA


class InformeCierre(v.Informe):
    """Mismo formato que los demás; lo que se cierra o no se cierra es la tanda."""

    SUJETO = "tanda"
    APROBADA = "CERRADA"
    RECHAZADA = "NO CERRADA"


# --- De dónde sale cada número -----------------------------------------------

def calificaciones_del_directorio(directorio):
    """Las calificaciones que dejó el pipeline, en orden alfabético."""
    return sorted(glob.glob(os.path.join(directorio, "*" + SUFIJO_CALIFICACION)))


def alumnos_del_manifiesto(ruta):
    """[slug] en el orden del manifiesto, sin repetidos. Lanza ErrorDeParseo."""
    cabecera, alumnos = t.parsear_manifiesto(t.leer(ruta))
    vistos = []
    for alumno in alumnos:
        if alumno.slug not in vistos:
            vistos.append(alumno.slug)
    return cabecera, vistos


def informes_escritos(directorio):
    """Los <alumno>.md que hay en resultados/informes/."""
    if not os.path.isdir(directorio):
        return []
    return sorted(nombre[:-3] for nombre in os.listdir(directorio)
                  if nombre.endswith(".md") and not nombre.startswith("."))


# --- Evidencia 1: el conteo entrada/salida -----------------------------------

def evidencia_conteo(alumnos, filas, informes_alumno, ruta_csv, dir_informes, informe):
    """Compara las tres listas por nombre y devuelve el dict de la evidencia.

    Cada diferencia se nombra. 'Los números no coinciden' obliga al docente a
    buscar cuál falta; decir 'falta el informe de carla-mendez' no.
    """
    del_csv = sorted(filas)
    conteo = {
        "manifiesto": list(alumnos),
        "csv": del_csv,
        "informes": list(informes_alumno),
        "coincide": (sorted(alumnos) == del_csv == sorted(informes_alumno)),
    }

    en_manifiesto = set(alumnos)
    _reportar_faltantes(informe, en_manifiesto - set(del_csv),
                        "no tiene fila en %s" % ruta_csv)
    _reportar_faltantes(informe, en_manifiesto - set(informes_alumno),
                        "no tiene informe en %s/" % dir_informes.rstrip("/"))
    _reportar_sobrantes(informe, set(del_csv) - en_manifiesto, "una fila", ruta_csv)
    _reportar_sobrantes(informe, set(informes_alumno) - en_manifiesto,
                        "un informe", dir_informes.rstrip("/") + "/")
    return conteo


def _reportar_faltantes(informe, faltantes, queja):
    for alumno in sorted(faltantes):
        informe.error(alumno, "está en el manifiesto y %s: la tanda no está terminada"
                      % queja)


def _reportar_sobrantes(informe, sobrantes, que, donde):
    for alumno in sorted(sobrantes):
        informe.error("conteo", "hay %s de %s en %s que no está en el manifiesto: el "
                                "manifiesto es la única fuente de cuántos alumnos hay"
                      % (que, alumno, donde))


# --- Evidencia 2: la tabla resumen -------------------------------------------

def evidencia_resumen(columnas, filas):
    """[{alumno, puntajes, total, estado}] en orden alfabético, leído del CSV."""
    resumen = []
    for alumno in sorted(filas):
        fila = filas[alumno]
        resumen.append({
            "alumno": alumno,
            "puntajes": dict((identificador, fila.get(identificador))
                             for identificador in columnas[1:-2]),
            "total": fila.get("total"),
            "estado": fila.get("estado"),
        })
    return resumen


def tabla_como_texto(columnas, resumen):
    """La tabla en columnas alineadas, para leerla en la terminal."""
    encabezado = ["alumno"] + list(columnas[1:-2]) + ["total", "estado"]
    filas = [[r_["alumno"]] + [_celda(r_["puntajes"].get(i)) for i in columnas[1:-2]]
             + [_celda(r_["total"]), _celda(r_["estado"])] for r_ in resumen]

    anchos = [max(len(fila[i]) for fila in [encabezado] + filas)
              for i in range(len(encabezado))]
    lineas = [_renglon(encabezado, anchos)]
    lineas.extend(_renglon(fila, anchos) for fila in filas)
    return lineas


def _celda(valor):
    return "—" if valor is None or valor == "" else str(valor)


def _renglon(campos, anchos):
    return "  " + "  ".join(campo.ljust(ancho)
                            for campo, ancho in zip(campos, anchos)).rstrip()


# --- Evidencia 3: los casos dudosos ------------------------------------------

def evidencia_dudosos(calificaciones, rubrica):
    """Una entrada por pregunta sin calificar, con alumno, motivo y explicación."""
    dudosos = []
    for calificacion in sorted(calificaciones, key=lambda k: k.alumno):
        for identificador in t.ids_de(rubrica):
            bloque = calificacion.bloque(identificador)
            if bloque is None or bloque.estado != DUDOSO:
                continue
            dudosos.append({
                "alumno": calificacion.alumno,
                "pregunta": identificador,
                "motivo": bloque.campo("motivo"),
                "explicacion": bloque.campo("explicacion") or "",
            })
    return dudosos


def dudosos_como_texto(dudosos):
    if not dudosos:
        return ["  Ninguno: todas las preguntas de todos los alumnos quedaron calificadas."]
    lineas = []
    for caso in dudosos:
        renglon = "  %s · %s · %s" % (caso["alumno"], caso["pregunta"], caso["motivo"])
        if caso["explicacion"]:
            renglon += " · %s" % caso["explicacion"]
        lineas.append(renglon)
    return lineas


# --- Orquestación ------------------------------------------------------------

def cerrar(ruta_rubrica, ruta_manifiesto, rutas=None,
           ruta_csv=os.path.join("resultados", "notas.csv"),
           dir_informes=os.path.join("resultados", "informes"),
           dir_transcripciones=None):
    """Devuelve (informes, evidencias, codigo). No escribe nada: sólo cuenta."""
    informe = InformeCierre(ruta_manifiesto)
    evidencias = {"conteo": None, "resumen": [], "dudosos": [], "columnas": []}

    if rutas is None:
        rutas = calificaciones_del_directorio(os.path.dirname(ruta_manifiesto) or ".")
    if not rutas:
        informe.error("cierre", "no hay ningún %s: la tanda no se corrigió todavía"
                      % SUFIJO_CALIFICACION)
        return [informe], evidencias, 1

    # Primero re-verificar. Contar informes de calificaciones que no verifican
    # sería contar papeles, no notas.
    informes, calificaciones, codigo = c.verificar(ruta_rubrica, rutas,
                                                   dir_transcripciones)
    informes = list(informes) + [informe]
    if codigo != 0:
        informe.error("cierre", "sin verificar: %d de %s. La tanda no está cerrada, por "
                                "más informes que haya escritos"
                      % (len(rutas) - len(calificaciones),
                         v._plural(len(rutas), "calificación", "calificaciones")))
        return informes, evidencias, codigo

    try:
        rubrica = v.cargar(ruta_rubrica)
        columnas = r.columnas_de(rubrica)
        cabecera, alumnos = alumnos_del_manifiesto(ruta_manifiesto)
        filas = r.leer_csv(ruta_csv, columnas)
    except ErrorDeParseo as exc:
        informe.error("archivo", str(exc))
        return informes, evidencias, 2

    evidencias["columnas"] = columnas
    _validar_examen(rubrica, cabecera, informe)

    if not os.path.isfile(ruta_csv):
        informe.error("cierre", "no existe %s: hay calificaciones pero no se registraron; "
                                "corré registrar-notas.py antes de cerrar" % ruta_csv)
        return informes, evidencias, 1

    evidencias["conteo"] = evidencia_conteo(alumnos, filas, informes_escritos(dir_informes),
                                            ruta_csv, dir_informes, informe)
    evidencias["resumen"] = evidencia_resumen(columnas, filas)
    evidencias["dudosos"] = evidencia_dudosos(calificaciones, rubrica)

    _avisar_del_cierre(informe, alumnos, filas, evidencias["dudosos"], ruta_csv)
    return informes, evidencias, (0 if informe.valida else 1)


def _validar_examen(rubrica, cabecera, informe):
    """El manifiesto y la rúbrica tienen que hablar del mismo examen."""
    del_manifiesto = cabecera.get("examen")
    de_la_rubrica = rubrica.get("examen")
    if del_manifiesto and de_la_rubrica and del_manifiesto != de_la_rubrica:
        informe.error("manifiesto", "el manifiesto es del examen '%s' y la rúbrica es de "
                                    "'%s': no se cierra una tanda contra otra rúbrica"
                      % (del_manifiesto, de_la_rubrica))


def _avisar_del_cierre(informe, alumnos, filas, dudosos, ruta_csv):
    """Lo que el docente tiene que oír aunque el cierre dé bien."""
    if dudosos:
        informe.aviso("dudosos", "%s quedan sin calificar y las resuelve el docente: no "
                                 "suman ni restan en el total"
                      % v._plural(len(dudosos), "pregunta", "preguntas"))

    pendientes = [a for a, fila in filas.items() if fila.get("estado") != VALIDADA]
    if pendientes:
        informe.aviso("cierre", "todavía sin validar por el docente: %d de %s. Ninguna "
                                "nota es definitiva hasta que él la pase a '%s'"
                      % (len(pendientes), v._plural(len(filas), "nota", "notas"),
                         VALIDADA))


# --- Salida ------------------------------------------------------------------

def como_texto(informes, evidencias, ruta_csv):
    """Las tres evidencias y después el veredicto."""
    bloques = []
    conteo = evidencias["conteo"]

    if conteo is not None:
        bloques.append("\n".join(
            ["CONTEO ENTRADA/SALIDA", ""] + _conteo_como_texto(conteo, ruta_csv)))
    if evidencias["resumen"]:
        bloques.append("\n".join(
            ["TABLA RESUMEN", ""]
            + tabla_como_texto(evidencias["columnas"], evidencias["resumen"])))
    if conteo is not None:
        bloques.append("\n".join(
            ["CASOS DUDOSOS", ""] + dudosos_como_texto(evidencias["dudosos"])))

    # De las calificaciones sólo se imprimen las que tienen algo que decir: con 30
    # alumnos, 30 "Sin observaciones" tapan las tres evidencias, que son lo que el
    # docente vino a leer. El informe del cierre va siempre, tenga o no.
    bloques.extend(i.como_texto() for i in informes[:-1]
                   if i.errores or i.advertencias)
    bloques.append(informes[-1].como_texto())
    return "\n\n".join(bloques)


def _conteo_como_texto(conteo, ruta_csv):
    signo = "=" if conteo["coincide"] else "≠"
    return ["  %d en el manifiesto  %s  %d filas en %s  %s  %d informes"
            % (len(conteo["manifiesto"]), signo, len(conteo["csv"]), ruta_csv,
               signo, len(conteo["informes"]))]


# --- Entrada de línea de comandos --------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Cierra la tanda con las tres evidencias obligatorias.")
    parser.add_argument("rubrica", help="rubricas/<examen>.yaml")
    parser.add_argument("manifiesto", help="resultados/tanda/manifiesto.md")
    parser.add_argument("calificaciones", nargs="*",
                        help="resultados/tanda/<alumno>.calificacion.md; sin ninguna, se "
                             "toman las del directorio del manifiesto")
    parser.add_argument("--csv", default=os.path.join("resultados", "notas.csv"),
                        help="el CSV maestro (default: resultados/notas.csv)")
    parser.add_argument("--informes", default=os.path.join("resultados", "informes"),
                        metavar="DIR",
                        help="dónde están los <alumno>.md (default: resultados/informes)")
    parser.add_argument("--transcripciones", metavar="DIR",
                        help="dónde buscar <alumno>.transcripcion.md (default: el mismo "
                             "directorio que la calificación)")
    parser.add_argument("--json", action="store_true", dest="como_json",
                        help="salida JSON en vez de texto")
    args = parser.parse_args(argv)

    informes, evidencias, codigo = cerrar(
        args.rubrica, args.manifiesto, args.calificaciones or None,
        ruta_csv=args.csv, dir_informes=args.informes,
        dir_transcripciones=args.transcripciones)

    if args.como_json:
        print(json.dumps({"conteo": evidencias["conteo"],
                          "resumen": evidencias["resumen"],
                          "dudosos": evidencias["dudosos"],
                          "informes": [i.como_dict() for i in informes]},
                         ensure_ascii=False, indent=2))
    else:
        print(como_texto(informes, evidencias, args.csv))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
