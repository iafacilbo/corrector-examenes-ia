#!/usr/bin/env python3
"""Arma el material del corrector ciego: la rúbrica y las respuestas sin alumno.

`CLAUDE.md` prohíbe por nombre "dejarse influir por el alumno": el nombre, el
rendimiento previo y el puntaje de otras preguntas no entran en la calificación
de esta respuesta. Eso era una promesa; este script lo convierte en mecanismo,
igual que `calibrar-rubrica.py preparar` hizo con el nivel esperado del docente.

El brief SÍ dice de qué pregunta se trata —sin eso no hay contra qué descriptor
calificar— y NO dice de quién es la hoja, ni qué contestó ese mismo alumno en las
otras preguntas, ni ningún puntaje ya asignado. Cada respuesta viaja con un token
opaco:

    P1-9f3c2a11  =  P1 + sha1("<alumno>|P1|<texto colapsado>")[:8]

El token es determinista, así que el mapa token → alumno NO se guarda en ningún
lado: se vuelve a derivar con `--mapa` cuando hay que pegar las calificaciones en
el archivo de cada alumno. Que el brief y el mapa sean dos corridas distintas es
justamente el mecanismo.

    0 → brief armado (puede traer avisos, que salen por stderr)
    1 → la transcripción o la rúbrica no verifican, o --pregunta no existe
    2 → algún archivo no se pudo leer o está fuera del formato

Uso:
    # un bloque por pregunta, para copiar y pegar como prompt del subagente
    python3 .claude/scripts/preparar-correccion.py rubricas/X.yaml \
        resultados/tanda/manifiesto.md resultados/tanda/*.transcripcion.md --pregunta P1

    # ya calificado: de vuelta del token al alumno
    python3 .claude/scripts/preparar-correccion.py ... --mapa

En modo texto el brief sale por stdout y el informe por stderr, a propósito: el
informe nombra alumnos, y así `preparar-correccion.py ... > brief.txt` da un
archivo limpio por construcción. `calibrar-rubrica.py` los imprime juntos porque
ahí no hay ningún nombre que se pueda filtrar.

LÍMITES CONOCIDOS:

- El ciego lo garantiza QUIEN LLAMA, no este script. Si el prompt del subagente se
  arma de memoria en vez de copiar esta salida, el nombre se filtra igual. Es el
  mismo límite que LEEME.md ya documenta para el calibrador.
- El agente principal NO es ciego: armó el brief y tiene todo en contexto. La
  ceguera es del subagente que califica.
- El token prueba de qué respuesta es una calificación; no prueba que quien la
  escribió estuviera ciego.
- Se corrige de a una pregunta por subagente, no de a un alumno: así ningún
  subagente ve dos respuestas de la misma persona.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import textwrap

AQUI = os.path.dirname(os.path.abspath(__file__))
VERIFICADOR = os.path.join(AQUI, "verificar-transcripcion.py")


def _cargar_verificador():
    """Importa verificar-transcripcion.py pese al guion del nombre de archivo."""
    spec = importlib.util.spec_from_file_location("verificar_transcripcion", VERIFICADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


t = _cargar_verificador()
v = t.v

ErrorDeParseo = t.ErrorDeParseo

# Colapsar es lo que hace comparables el texto del brief y el de la transcripción:
# el brief va justificado a 76 columnas, así que una cita copiada de ahí trae
# saltos de línea que la respuesta original no tenía.
_colapsar = t._colapsar

ANCHO = 76


class InformePreparacion(v.Informe):
    """Mismo formato que el del validador; lo que se aprueba es la preparación."""

    SUJETO = "preparación"


# --- El token ----------------------------------------------------------------

def token_de(alumno, identificador, texto):
    """El nombre opaco de una respuesta: 'P1-9f3c2a11'.

    Lleva el id de la pregunta al frente porque el brief no lo oculta, y porque
    así una calificación pegada en el bloque equivocado se ve a simple vista.

    Va salado con el alumno por dos razones. Una: dos alumnos pueden escribir la
    misma frase palabra por palabra —pasa en la tanda de ejemplo—, y con el hash
    del texto pelado colisionarían. Dos: permite que verificar-calificacion.py
    RECOMPUTE el token desde la transcripción y confirme que la calificación se
    escribió para esa respuesta de ese alumno.

    No se usa un correlativo 'P1-a', 'P1-b' como en el calibrador: allá los
    pilotos son tres y viven en un archivo cerrado, acá basta que llegue un
    alumno más para que todas las letras se corran y una calificación anotada
    contra 'P1-c' termine pegada en el examen de otro.
    """
    crudo = "%s|%s|%s" % (alumno, identificador, _colapsar(texto))
    return "%s-%s" % (identificador, hashlib.sha1(crudo.encode("utf-8")).hexdigest()[:8])


def _orden_ciego(respuesta):
    """Ordena por el hash del TEXTO, no por el del token.

    Separación deliberada: el token identifica (y por eso lleva el alumno
    adentro), el orden sólo tiene que ser opaco y reproducible. Ordenar por el
    token dejaría el orden atado al alumno; ordenar por el texto agrupa además
    las respuestas idénticas, que es lo que necesita el aviso de duplicados.

    No se usa random: dos corridas tienen que dar el mismo brief para que las
    pruebas y una segunda pasada sean reproducibles. Y no se usa el orden de los
    argumentos porque ese es, casi siempre, el orden alfabético de los alumnos.
    """
    return hashlib.sha1(_colapsar(respuesta.texto).encode("utf-8")).hexdigest()


# --- Lectura de las transcripciones ------------------------------------------

class Respuesta(object):
    """Una respuesta de un alumno a una pregunta, ya con su token."""

    def __init__(self, alumno, identificador, estado, texto):
        self.alumno = alumno
        self.id = identificador
        self.estado = estado
        self.texto = _colapsar(texto)
        self.token = token_de(alumno, identificador, texto)

    @property
    def donde(self):
        return "%s · %s" % (self.alumno, self.id)


def leer_respuestas(rutas):
    """Devuelve la lista de Respuesta de todas las transcripciones, en orden."""
    respuestas = []
    for ruta in rutas:
        cabecera, bloques = t.parsear_transcripcion(t.leer(ruta))
        alumno = cabecera.get("alumno")
        for bloque in bloques:
            respuestas.append(Respuesta(alumno, bloque.id, bloque.estado,
                                        bloque.respuesta or ""))
    return respuestas


# --- El brief ----------------------------------------------------------------

def armar_brief(rubrica, respuestas, informe):
    """La rúbrica y las respuestas sin etiqueta. No lleva ningún alumno adentro.

    Se emiten TODAS las preguntas, también las cerradas. El calibrador las filtra
    porque en una cerrada no hay descriptor que discriminar; acá una
    seleccion_multiple se califica igual contra sus niveles.
    """
    grupos = {}
    for respuesta in respuestas:
        grupos.setdefault(respuesta.id, []).append(respuesta)

    preguntas = []
    for identificador, pregunta in preguntas_de(rubrica):
        grupo = []
        for respuesta in grupos.get(identificador, []):
            if respuesta.estado == "no_detectada":
                informe.aviso(respuesta.donde, "no detectada en la hoja: va directo a "
                                               "dudoso, no se manda a calificar")
                continue
            grupo.append(respuesta)

        if not grupo:
            informe.aviso(identificador, "ninguna respuesta para calificar: no entra en "
                                         "el brief")
            continue

        _avisar_repetidas(identificador, grupo, informe)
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
            # Sin 'alumno' y sin ningún puntaje: de ahí se filtraría de quién es
            # la hoja o cuánto sacó en las otras preguntas.
            "respuestas": [
                {"token": r.token, "texto": r.texto,
                 "ilegible": r.estado == "ilegible",
                 "en_blanco": r.estado == t.EN_BLANCO}
                for r in barajadas
            ],
        })

    if not preguntas:
        informe.aviso("brief", "no hay ninguna respuesta para calificar; toda la tanda "
                               "va a dudoso")

    return {"examen": rubrica.get("examen"), "preguntas": preguntas}


def preguntas_de(rubrica):
    """{id: pregunta} de la rúbrica ya cargada, en orden."""
    encontradas = []
    for pregunta in rubrica.get("preguntas") or []:
        if isinstance(pregunta, dict) and isinstance(pregunta.get("id"), str):
            encontradas.append((pregunta["id"], pregunta))
    return encontradas


def _avisar_repetidas(identificador, grupo, informe):
    """Dos hojas con la misma respuesta palabra por palabra merecen una mirada."""
    vistos = {}
    for respuesta in grupo:
        if respuesta.estado == t.EN_BLANCO:
            continue  # dos hojas en blanco no son la misma respuesta: no hay respuesta
        otro = vistos.get(respuesta.texto)
        if otro is not None:
            informe.aviso(identificador, "'%s' y '%s' traen la respuesta idéntica palabra "
                                         "por palabra" % (otro, respuesta.alumno))
        else:
            vistos[respuesta.texto] = respuesta.alumno


def brief_como_texto(brief):
    lineas = ["Corrección a ciegas — examen '%s'" % brief.get("examen"), ""]
    if not brief["preguntas"]:
        lineas.append("  No hay ninguna respuesta para calificar: todas las preguntas "
                      "quedaron sin detectar.")
        return "\n".join(lineas)

    for pregunta in brief["preguntas"]:
        lineas.append("=" * ANCHO)
        lineas.append("%s (%s pts) — %s" % (
            pregunta["id"], v._num(pregunta["puntaje_maximo"]), pregunta["enunciado"]))
        lineas.append("")
        lineas.append("  Niveles:")
        for nivel in pregunta["niveles"]:
            lineas.extend(_envuelto("    - %s (%s pts): %s" % (
                nivel["nombre"], v._num(nivel["puntos"]), nivel["descriptor"]), "      "))
        lineas.append("")
        lineas.append("  Penalizaciones:")
        for penalizacion in pregunta["penalizaciones"] or ["(ninguna)"]:
            lineas.extend(_envuelto("    - %s" % penalizacion, "      "))
        lineas.append("")
        lineas.extend(_envuelto("  Respuesta modelo: %s" % pregunta["respuesta_modelo"],
                                "    "))
        lineas.append("")
        lineas.append("  Respuestas a calificar (sin identificar, en orden barajado):")
        for respuesta in pregunta["respuestas"]:
            lineas.append("")
            marca = "(ilegible) " if respuesta["ilegible"] else ""
            if respuesta["en_blanco"]:
                marca = "(en blanco — la hoja no trae nada escrito)"
            lineas.extend(_envuelto("    [%s] %s%s" % (respuesta["token"], marca,
                                                       respuesta["texto"]), "      "))
        lineas.append("")
        lineas.extend(_instrucciones(pregunta))
        lineas.append("")
    return "\n".join(lineas)


def _envuelto(texto, sangria):
    """Justifica a 76 columnas. Las citas se comparan colapsadas, así que partir
    un renglón no rompe nada aguas abajo."""
    return textwrap.wrap(texto, width=ANCHO, subsequent_indent=sangria,
                         break_long_words=False, break_on_hyphens=False) or [texto]


def _instrucciones(pregunta):
    """El pie va DENTRO del bloque de la pregunta, no al principio del archivo.

    Así el bloque copiado es el prompt completo del subagente: no hay que
    recortar ni acordarse de agregarle nada, que es por donde se pierde la
    ceguera.
    """
    nombres = " | ".join(n["nombre"] for n in pregunta["niveles"])
    return [
        "  Cómo responder — un bloque por token, sin agregar nada más:",
        "    token: <el token entre corchetes, tal cual>",
        "    nivel: <%s>" % nombres,
        "    puntaje: <los puntos exactos de ese nivel, sin restar ni sumar nada>",
        "    cita: \"<fragmento literal de esa misma respuesta>\"",
        "    explicacion: \"<por qué ese nivel y no el de arriba>\"",
        "",
        "  Una respuesta '(en blanco)' se califica igual, con el nivel que la",
        "  rúbrica le dé a una hoja sin contestar, y va SIN cita: de una hoja",
        "  vacía no sale ninguna. Si ningún descriptor la contempla, es",
        "  'criterio_faltante'.",
        "",
        "  La rúbrica es la única autoridad: lo que no está en un descriptor no",
        "  suma ni resta. Si la parte que decide el nivel no se lee, o la",
        "  respuesta es genuinamente ambigua entre dos niveles, no elijas:",
        "    token: <token>",
        "    nivel: dudoso",
        "    motivo: <ilegible | ambigua | criterio_faltante>",
    ]


# --- El mapa -----------------------------------------------------------------

def armar_mapa(brief, respuestas):
    """token → alumno → pregunta, para los tokens que están en el brief.

    Se deriva, no se guarda: el mapa y el brief nunca se imprimen en la misma
    corrida, y esa es toda la ceguera.
    """
    emitidos = set()
    for pregunta in brief["preguntas"]:
        for respuesta in pregunta["respuestas"]:
            emitidos.add(respuesta["token"])

    filas = [(r.token, r.alumno, r.id) for r in respuestas if r.token in emitidos]
    return sorted(filas, key=lambda f: (f[2], f[1]))


def mapa_como_texto(mapa):
    if not mapa:
        return "  (ningún token: no se mandó nada a calificar)"

    columnas = ("token", "alumno", "pregunta")
    anchos = [max(len(f[i]) for f in [columnas] + mapa) for i in range(3)]

    def renglon(campos):
        return "  " + "  ".join("%-*s" % (anchos[i], campos[i]) for i in range(3)).rstrip()

    return "\n".join([renglon(columnas)] + [renglon(f) for f in mapa])


# --- Orquestación ------------------------------------------------------------

def preparar(ruta_rubrica, ruta_manifiesto, rutas, pregunta=None, dir_examenes="examenes"):
    """Devuelve (informe, brief, mapa, codigo). brief y mapa son None si algo falló."""
    informe = InformePreparacion(ruta_manifiesto)

    try:
        rubrica = t.cargar_rubrica_validada(ruta_rubrica, informe)
    except ErrorDeParseo as exc:
        informe.error("rúbrica", "%s: %s" % (ruta_rubrica, exc))
        return informe, None, None, 2
    if rubrica is None:
        return informe, None, None, 1

    if pregunta is not None:
        identificadores = t.ids_de(rubrica)
        if pregunta not in identificadores:
            informe.error("--pregunta", "%r no es una pregunta de la rúbrica; las "
                                        "preguntas son: %s"
                          % (pregunta, ", ".join(identificadores)))
            return informe, None, None, 1
        rubrica = dict(rubrica, preguntas=[p for p in rubrica.get("preguntas") or []
                                           if isinstance(p, dict)
                                           and p.get("id") == pregunta])

    # Ningún paso confía en que el anterior se corrió: la fase 2 se vuelve a
    # correr entera acá. Calificar sobre una transcripción que no verifica es
    # exactamente lo que el pipeline prohíbe.
    codigo = _exigir_transcripciones(ruta_rubrica, ruta_manifiesto, rutas, informe,
                                     dir_examenes)
    if codigo != 0:
        return informe, None, None, codigo

    try:
        respuestas = leer_respuestas(rutas)
    except ErrorDeParseo as exc:
        informe.error("archivo", str(exc))
        return informe, None, None, 2

    if pregunta is not None:
        respuestas = [r for r in respuestas if r.id == pregunta]

    brief = armar_brief(rubrica, respuestas, informe)
    return informe, brief, armar_mapa(brief, respuestas), 0


def _exigir_transcripciones(ruta_rubrica, ruta_manifiesto, rutas, informe, dir_examenes):
    """Corre verificar-transcripcion.py y no deja pasar nada que no dé exit 0."""
    informes, codigo = t.verificar(ruta_rubrica, ruta_manifiesto, rutas,
                                   dir_examenes=dir_examenes)
    if codigo == 0:
        return 0

    rotos = [i.archivo for i in informes if not i.valida]
    informe.error("transcripción", "%s no %s verificar-transcripcion.py; corré el "
                                   "verificador y arreglá lo que marque antes de calificar"
                  % (t._lista(rotos), "pasa" if len(rotos) == 1 else "pasan"))
    return codigo


# --- Entrada de línea de comandos --------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Arma el brief del corrector ciego a partir de las transcripciones.")
    parser.add_argument("rubrica", help="rubricas/<examen>.yaml")
    parser.add_argument("manifiesto", help="resultados/tanda/manifiesto.md")
    parser.add_argument("transcripciones", nargs="+",
                        help="resultados/tanda/<alumno>.transcripcion.md")
    parser.add_argument("--pregunta", metavar="ID",
                        help="emitir solo esa pregunta, para copiar el bloque entero "
                             "como prompt del subagente")
    parser.add_argument("--mapa", action="store_true",
                        help="imprimir token → alumno en vez del brief; NUNCA los dos "
                             "en la misma corrida")
    parser.add_argument("--json", action="store_true", dest="como_json",
                        help="salida JSON en vez de texto")
    parser.add_argument("--examenes", default="examenes", metavar="DIR",
                        help="directorio donde vive el escaneo (default: examenes). Se "
                             "cambia solo para las pruebas, que corren contra el fixture "
                             "de ejemplos/tanda/")
    args = parser.parse_args(argv)

    informe, brief, mapa, codigo = preparar(args.rubrica, args.manifiesto,
                                            args.transcripciones, pregunta=args.pregunta,
                                            dir_examenes=args.examenes)

    if args.como_json:
        if args.mapa:
            salida = {"informe": informe.como_dict(),
                      "mapa": [{"token": f[0], "alumno": f[1], "pregunta": f[2]}
                               for f in mapa or []]}
        else:
            salida = {"informe": informe.como_dict(), "brief": brief}
        print(json.dumps(salida, ensure_ascii=False, indent=2))
        return codigo

    if codigo != 0:
        print(informe.como_texto(), file=sys.stderr)
        return codigo

    # El informe nombra alumnos; el brief no puede. Por eso van a canales
    # distintos y no uno abajo del otro como en calibrar-rubrica.py.
    print(mapa_como_texto(mapa) if args.mapa else brief_como_texto(brief))
    if informe.errores or informe.advertencias:
        print(informe.como_texto(), file=sys.stderr)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
