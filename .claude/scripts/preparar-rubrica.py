#!/usr/bin/env python3
"""Convierte un borrador de rúbrica en el .yaml, sólo con aprobación del docente.

'generar-rubrica' arrancaba en blanco: 14 preguntas de entrevista por cada
pregunta del examen, tipeando cada enunciado literal a mano. Leer el examen y
proponer un borrador saca casi toda esa fricción, pero abre el riesgo opuesto:
que la rúbrica deje de ser del docente y se llene de defaults que nadie miró.

Este script es el mecanismo que lo impide. El borrador vive fuera del .yaml, con
un 'aprobado:' por pregunta que arranca en 'no', y NADA llega al .yaml mientras
alguno siga en 'no'. La regla "nada entra sin aprobación explícita pregunta por
pregunta" deja de ser una promesa del modelo y pasa a ser un exit code.

    verificar → ¿el borrador está bien formado? Corre las mismas reglas que
                validar-rubrica.py, más las propias del borrador.
    volcar    → escribe el .yaml. Se niega si falta una sola aprobación.
    plantillas→ imprime el banco de descriptores de esa materia y categoría.

    0 → todo en orden
    1 → al menos un error: el borrador no se puede volcar
    2 → no se pudo leer o parsear alguno de los archivos

Uso:
    python3 .claude/scripts/preparar-rubrica.py verificar rubricas/X.borrador.md
    python3 .claude/scripts/preparar-rubrica.py volcar rubricas/X.borrador.md rubricas/X.yaml
    python3 .claude/scripts/preparar-rubrica.py plantillas filosofia desarrollo

LÍMITES CONOCIDOS:

- Verifica que el borrador esté BIEN FORMADO y APROBADO, no que sea BUENO. Que
  el docente haya escrito 'aprobado: si' es lo único que este script sabe sobre
  si lo leyó; que los descriptores discriminen lo sigue probando
  calibrar-rubrica.py, después.
- Las plantillas del banco son un punto de partida, no un criterio. Un borrador
  con los {huecos} sin rellenar es un error: la plantilla cruda no es una
  rúbrica, y volcarla sería exactamente el default silencioso que este archivo
  existe para evitar.
- No lee el PDF. El examen lo lee el modelo, como en corregir-tanda con el
  manifiesto, y este script verifica lo que escribió.
"""

import argparse
import importlib.util
import io
import json
import os
import re
import sys

# --- El validador, reusado entero ---------------------------------------------

AQUI = os.path.dirname(os.path.abspath(__file__))
VALIDADOR = os.path.join(AQUI, "validar-rubrica.py")
BANCO = os.path.join(os.path.dirname(AQUI), "descriptores", "banco.md")


def _cargar_validador():
    """Importa validar-rubrica.py pese al guion del nombre de archivo."""
    spec = importlib.util.spec_from_file_location("validar_rubrica", VALIDADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


v = _cargar_validador()

ErrorDeParseo = v.ErrorDeParseo

# Un hueco de plantilla sin rellenar: "{el concepto central}". Es el default
# silencioso hecho texto, así que se rechaza donde aparezca.
HUECO = re.compile(r"\{[^{}]*\}")

APROBACIONES = {"si": True, "sí": True, "no": False}

ENCABEZADO_PREGUNTA = re.compile(r"^##\s+(P\d+)\s*$")
ENCABEZADO_BANCO = re.compile(r"^##\s+([a-z_]+)\s+·\s+([a-z_]+)\s*$")
LINEA_NIVEL = re.compile(r"^nivel:\s*(.+)$")

CAMPOS_CABECERA = ("examen", "origen", "puntaje_maximo")
CAMPOS_SUELTOS = ("aprobado", "pagina", "categoria", "puntaje_maximo")
CAMPOS_BLOQUE = ("enunciado", "respuesta_modelo")


class InformeBorrador(v.Informe):
    SUJETO = "borrador"
    APROBADA = "LISTO"
    RECHAZADA = "NO LISTO"


# --- Lectura del banco de descriptores ----------------------------------------

def parsear_banco(texto):
    """{(materia, categoria): {"eje": str, "niveles": [(nombre, plantilla)]}}."""
    banco = {}
    clave = None
    for numero, linea in enumerate(texto.split("\n"), start=1):
        cruda = linea.rstrip()
        encabezado = ENCABEZADO_BANCO.match(cruda)
        if encabezado:
            clave = (encabezado.group(1), encabezado.group(2))
            if clave in banco:
                raise ErrorDeParseo("línea %d: el bloque '%s · %s' está repetido"
                                    % (numero, clave[0], clave[1]))
            banco[clave] = {"eje": "", "niveles": []}
            continue
        if clave is None or not cruda.strip():
            continue  # la explicación de arriba de todo no es un bloque
        if cruda.startswith("eje: "):
            banco[clave]["eje"] = cruda[len("eje: "):].strip()
            continue
        nivel = LINEA_NIVEL.match(cruda)
        if nivel:
            partes = nivel.group(1).split(" · ", 1)
            if len(partes) != 2:
                raise ErrorDeParseo("línea %d: se esperaba 'nivel: <nombre> · <plantilla>'"
                                    % numero)
            banco[clave]["niveles"].append((partes[0].strip(), partes[1].strip()))
    return banco


def cargar_banco(ruta=BANCO):
    return parsear_banco(_leer(ruta))


def plantillas_de(banco, materia, categoria):
    """Las de esa materia; si no tiene para esa categoría, las de 'general'."""
    return banco.get((materia, categoria)) or banco.get(("general", categoria))


# --- Lectura del borrador -----------------------------------------------------

class PreguntaBorrador(object):
    def __init__(self, identificador, linea):
        self.id = identificador
        self.linea = linea
        self.campos = {}
        self.bloques = {}
        self.niveles = []          # [(nombre, puntos_crudos, descriptor)]
        self.penalizaciones = []
        self.sin_penalizaciones = False

    @property
    def donde(self):
        return self.id


def _leer(ruta):
    try:
        with io.open(ruta, "r", encoding="utf-8") as f:
            return f.read()
    except IOError as exc:
        raise ErrorDeParseo("no se pudo leer el archivo: %s" % exc.strerror)
    except UnicodeDecodeError:
        raise ErrorDeParseo("el archivo no está en UTF-8")


def parsear_borrador(texto):
    """Devuelve (cabecera, [PreguntaBorrador]). No es YAML: líneas sueltas.

    Todo lo anterior al primer '## P1' es la explicación para el docente y se
    ignora, salvo las tres claves de cabecera. Cualquier línea que no encaje
    corta con ErrorDeParseo y el número de línea: un borrador a medio escribir
    tiene que decir dónde, no interpretarse.
    """
    cabecera = {}
    preguntas = []
    actual = None
    bloque = None          # campo cuyo texto '>' se está juntando

    for numero, linea in enumerate(texto.split("\n"), start=1):
        cruda = linea.rstrip()

        encabezado = ENCABEZADO_PREGUNTA.match(cruda)
        if encabezado:
            actual = PreguntaBorrador(encabezado.group(1), numero)
            if any(p.id == actual.id for p in preguntas):
                raise ErrorDeParseo("línea %d: la pregunta '%s' está repetida"
                                    % (numero, actual.id))
            preguntas.append(actual)
            bloque = None
            continue

        if cruda.startswith(">"):
            if bloque is None:
                raise ErrorDeParseo("línea %d: hay una línea '>' que no sigue a "
                                    "'enunciado:' ni a 'respuesta_modelo:'" % numero)
            actual.bloques[bloque].append(cruda[1:].strip())
            continue

        if not cruda.strip():
            bloque = None
            continue

        if actual is None:
            clave, _, valor = cruda.partition(":")
            if clave.strip() in CAMPOS_CABECERA and _:
                if clave.strip() in cabecera:
                    raise ErrorDeParseo("línea %d: la clave '%s' está repetida en la cabecera"
                                        % (numero, clave.strip()))
                cabecera[clave.strip()] = valor.strip()
            continue  # el resto del preámbulo es prosa para el docente

        clave, separador, valor = cruda.partition(":")
        clave = clave.strip()
        valor = valor.strip()
        if not separador:
            raise ErrorDeParseo("línea %d: se esperaba '<campo>: <valor>' y hay %r"
                                % (numero, cruda))

        if clave in CAMPOS_SUELTOS:
            if clave in actual.campos:
                raise ErrorDeParseo("línea %d: el campo '%s' está repetido en %s"
                                    % (numero, clave, actual.id))
            actual.campos[clave] = valor
            bloque = None
        elif clave in CAMPOS_BLOQUE:
            if clave in actual.bloques:
                raise ErrorDeParseo("línea %d: el campo '%s' está repetido en %s"
                                    % (numero, clave, actual.id))
            actual.bloques[clave] = []
            if valor:
                actual.bloques[clave].append(valor)
            bloque = clave
        elif clave == "nivel":
            partes = valor.split(" · ", 2)
            if len(partes) != 3:
                raise ErrorDeParseo("línea %d: se esperaba "
                                    "'nivel: <nombre> · <puntos> · <descriptor>' y hay %r"
                                    % (numero, cruda))
            actual.niveles.append(tuple(p.strip() for p in partes))
            bloque = None
        elif clave == "penalizacion":
            actual.penalizaciones.append(valor)
            bloque = None
        elif clave == "penalizaciones":
            if valor != "ninguna":
                raise ErrorDeParseo("línea %d: 'penalizaciones:' sólo acepta 'ninguna'; "
                                    "cada penalización va en su propia línea "
                                    "'penalizacion: <texto>: -N'" % numero)
            actual.sin_penalizaciones = True
            bloque = None
        else:
            raise ErrorDeParseo("línea %d: '%s' no es un campo del borrador; los campos son "
                                "%s, nivel, penalizacion, penalizaciones"
                                % (numero, clave, ", ".join(CAMPOS_SUELTOS + CAMPOS_BLOQUE)))

    return cabecera, preguntas


# --- Del borrador al esquema de la rúbrica ------------------------------------

def _numero(crudo):
    """El puntaje tal como lo escribió el docente, o el string si no es número."""
    try:
        return int(crudo)
    except ValueError:
        pass
    try:
        return float(crudo.replace(",", "."))
    except ValueError:
        return crudo


def como_rubrica(cabecera, preguntas):
    """El mismo dict que produce cargar() sobre un .yaml, para reusar validar()."""
    rubrica = {
        "examen": cabecera.get("examen"),
        "puntaje_maximo": _numero(cabecera.get("puntaje_maximo", "")),
        "preguntas": [],
    }
    for pregunta in preguntas:
        rubrica["preguntas"].append({
            "id": pregunta.id,
            "categoria": pregunta.campos.get("categoria"),
            "enunciado": _unir(pregunta.bloques.get("enunciado")),
            "puntaje_maximo": _numero(pregunta.campos.get("puntaje_maximo", "")),
            "niveles": [
                {"nombre": nombre, "puntos": _numero(puntos), "descriptor": descriptor}
                for nombre, puntos, descriptor in pregunta.niveles
            ],
            "penalizaciones": list(pregunta.penalizaciones),
            "respuesta_modelo": _unir(pregunta.bloques.get("respuesta_modelo")),
        })
    return rubrica


def _unir(lineas):
    """Un bloque '>' de varios renglones es UNA línea en el .yaml.

    El mini-parser no soporta bloques '|', así que el enunciado tiene que caber
    en un escalar de una línea. Acá es donde se decide eso, no al escribir.
    """
    if lineas is None:
        return None
    return " ".join(l for l in lineas if l).strip()


# --- Reglas propias del borrador ----------------------------------------------

def validar_borrador(cabecera, preguntas, informe):
    """Lo que validar-rubrica.py no puede saber: aprobación y huecos sin llenar."""
    for clave in ("examen", "puntaje_maximo"):
        if not cabecera.get(clave):
            informe.error("borrador", "falta '%s:' en la cabecera" % clave)

    if not preguntas:
        informe.error("borrador", "no tiene ninguna pregunta")

    for pregunta in preguntas:
        crudo = pregunta.campos.get("aprobado")
        if crudo is None:
            informe.error(pregunta.donde, "falta 'aprobado:'. Toda pregunta arranca en "
                                          "'no' y sólo el docente la cambia")
        elif crudo.lower() not in APROBACIONES:
            informe.error(pregunta.donde, "'aprobado: %s' no es 'si' ni 'no'" % crudo)
        elif not APROBACIONES[crudo.lower()]:
            informe.aviso(pregunta.donde, "sin aprobar: el docente todavía no la revisó")

        if "penalizaciones" not in pregunta.campos and not pregunta.penalizaciones \
                and not pregunta.sin_penalizaciones:
            informe.error(pregunta.donde, "no dice nada sobre penalizaciones; si no hay, "
                                          "va 'penalizaciones: ninguna' explícito")

        _revisar_huecos(pregunta, informe)


def _revisar_huecos(pregunta, informe):
    textos = [("enunciado", _unir(pregunta.bloques.get("enunciado")) or ""),
              ("respuesta_modelo", _unir(pregunta.bloques.get("respuesta_modelo")) or "")]
    textos += [("nivel '%s'" % nombre, descriptor)
               for nombre, _, descriptor in pregunta.niveles]
    textos += [("penalización", p) for p in pregunta.penalizaciones]

    for donde, texto in textos:
        huecos = HUECO.findall(texto or "")
        if huecos:
            informe.error("%s · %s" % (pregunta.donde, donde),
                          "quedó un hueco de plantilla sin rellenar: %s. La plantilla "
                          "cruda no es un criterio" % ", ".join(huecos))


def aprobadas(preguntas):
    return [p for p in preguntas
            if APROBACIONES.get((p.campos.get("aprobado") or "").lower()) is True]


# --- Escritura del .yaml ------------------------------------------------------

def _escalar(texto):
    """Un escalar de una línea, entrecomillado, dentro del subconjunto del mini-parser."""
    plano = " ".join(str(texto).split())
    return '"%s"' % plano.replace("\\", "\\\\").replace('"', '\\"')


def emitir_yaml(rubrica):
    """El .yaml, en la forma exacta que el mini-parser acepta.

    Sin bloques '|', sin flow style salvo la lista vacía, sin anclas y sin
    tabuladores: un borrador generado no puede terminar rompiendo el parseo.
    """
    lineas = [
        "# Rúbrica generada desde el borrador aprobado por el docente.",
        "# La fuente de verdad es este archivo; el borrador queda como registro.",
        "examen: %s" % _escalar(rubrica["examen"]),
        "puntaje_maximo: %s" % v._num(rubrica["puntaje_maximo"]),
        "preguntas:",
    ]
    for i, pregunta in enumerate(rubrica["preguntas"]):
        if i:
            lineas.append("")
        lineas += [
            "  - id: %s" % pregunta["id"],
            "    categoria: %s" % pregunta["categoria"],
            "    enunciado: %s" % _escalar(pregunta["enunciado"]),
            "    puntaje_maximo: %s" % v._num(pregunta["puntaje_maximo"]),
            "    niveles:",
        ]
        for nivel in pregunta["niveles"]:
            lineas += [
                "      - nombre: %s" % nivel["nombre"],
                "        puntos: %s" % v._num(nivel["puntos"]),
                "        descriptor: %s" % _escalar(nivel["descriptor"]),
            ]
        if pregunta["penalizaciones"]:
            lineas.append("    penalizaciones:")
            lineas += ["      - %s" % _escalar(p) for p in pregunta["penalizaciones"]]
        else:
            lineas.append("    penalizaciones: []")
        lineas.append("    respuesta_modelo: %s" % _escalar(pregunta["respuesta_modelo"]))
    return "\n".join(lineas) + "\n"


# --- Subcomandos --------------------------------------------------------------

def revisar(ruta):
    """Carga y verifica el borrador. Devuelve (informe, codigo, cabecera, preguntas)."""
    informe = InformeBorrador(ruta)
    try:
        cabecera, preguntas = parsear_borrador(_leer(ruta))
    except ErrorDeParseo as exc:
        informe.error("archivo", str(exc))
        return informe, 2, None, None

    validar_borrador(cabecera, preguntas, informe)
    # Las reglas de la rúbrica son las mismas: mismo validador, mismos mensajes.
    v.validar(como_rubrica(cabecera, preguntas), informe)
    return informe, (0 if informe.valida else 1), cabecera, preguntas


def volcar(ruta_borrador, ruta_destino):
    """Escribe el .yaml sólo si el borrador verifica Y está aprobado entero."""
    informe, codigo, cabecera, preguntas = revisar(ruta_borrador)
    if codigo != 0:
        return informe, codigo

    faltan = [p.id for p in preguntas if p not in aprobadas(preguntas)]
    if faltan:
        informe.error("borrador", "no se vuelca: %s sin aprobar. La rúbrica es del "
                                  "docente y entra al .yaml pregunta por pregunta"
                      % ", ".join(faltan))
        return informe, 1

    rubrica = como_rubrica(cabecera, preguntas)
    texto = emitir_yaml(rubrica)

    # El .yaml emitido tiene que volver a parsear a lo mismo que se quiso escribir.
    # Si el emisor y el mini-parser se desincronizan, se descubre acá y no
    # corrigiendo 40 exámenes con una rúbrica que dice otra cosa.
    try:
        releido = v.parsear_rubrica(texto)
    except ErrorDeParseo as exc:
        informe.error("volcado", "el .yaml emitido no vuelve a parsear: %s" % exc)
        return informe, 1
    if releido != rubrica:
        informe.error("volcado", "el .yaml emitido no dice lo mismo que el borrador")
        return informe, 1

    try:
        with io.open(ruta_destino, "w", encoding="utf-8") as f:
            f.write(texto)
    except IOError as exc:
        informe.error("volcado", "no se pudo escribir %s: %s" % (ruta_destino, exc.strerror))
        return informe, 2

    return informe, 0


def imprimir_plantillas(materia, categoria, como_json=False):
    banco = cargar_banco()
    bloque = plantillas_de(banco, materia, categoria)
    if bloque is None:
        disponibles = sorted({c for _, c in banco})
        print("No hay plantillas para la categoría '%s'. Las categorías con banco son: %s"
              % (categoria, ", ".join(disponibles)), file=sys.stderr)
        return 2

    propia = (materia, categoria) in banco
    if como_json:
        print(json.dumps({"materia": materia if propia else "general",
                          "categoria": categoria,
                          "eje": bloque["eje"],
                          "niveles": [{"nombre": n, "plantilla": p}
                                      for n, p in bloque["niveles"]]},
                         ensure_ascii=False, indent=2))
        return 0

    print("%s · %s%s" % (materia if propia else "general", categoria,
                         "" if propia else "  (no hay banco propio de '%s')" % materia))
    print("eje: %s" % bloque["eje"])
    print("")
    for nombre, plantilla in bloque["niveles"]:
        print("  %-14s %s" % (nombre, plantilla))
    print("")
    print("Los {huecos} los completa el docente. Una plantilla cruda no es un criterio.")
    return 0


# --- Entrada de línea de comandos ---------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Verifica un borrador de rúbrica y lo vuelca al .yaml aprobado.")
    subcomandos = parser.add_subparsers(dest="subcomando")

    p_verificar = subcomandos.add_parser("verificar", help="revisa el borrador")
    p_verificar.add_argument("borrador")
    p_verificar.add_argument("--json", action="store_true", dest="como_json")

    p_volcar = subcomandos.add_parser("volcar", help="escribe el .yaml si está aprobado")
    p_volcar.add_argument("borrador")
    p_volcar.add_argument("destino")
    p_volcar.add_argument("--json", action="store_true", dest="como_json")

    p_plantillas = subcomandos.add_parser("plantillas", help="banco de descriptores")
    p_plantillas.add_argument("materia")
    p_plantillas.add_argument("categoria")
    p_plantillas.add_argument("--json", action="store_true", dest="como_json")

    args = parser.parse_args(argv)

    if args.subcomando == "plantillas":
        try:
            return imprimir_plantillas(args.materia, args.categoria, args.como_json)
        except ErrorDeParseo as exc:
            print("No se pudo leer el banco de descriptores: %s" % exc, file=sys.stderr)
            return 2

    if args.subcomando == "verificar":
        informe, codigo, _, _ = revisar(args.borrador)
    elif args.subcomando == "volcar":
        informe, codigo = volcar(args.borrador, args.destino)
    else:
        parser.print_help()
        return 2

    if args.como_json:
        print(json.dumps(informe.como_dict(), ensure_ascii=False, indent=2))
    else:
        print(informe.como_texto())
    return codigo


if __name__ == "__main__":
    sys.exit(main())
