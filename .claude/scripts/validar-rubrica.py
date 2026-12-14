#!/usr/bin/env python3
"""Valida que una rúbrica .yaml cumpla .claude/rules/rubricas.md, mecánicamente.

Las reglas duras de la rúbrica (7 campos obligatorios, la cantidad de niveles que
exige cada categoría, Σ puntaje_maximo = máximo del examen, descriptores
observables) eran prosa que había que acordarse de cumplir. Este script las
convierte en un exit code:

    0 → rúbrica válida (puede traer advertencias; se imprimen igual)
    1 → al menos un error: la rúbrica NO se puede usar para corregir
    2 → no se pudo leer o parsear el archivo

Uso:
    python3 .claude/scripts/validar-rubrica.py rubricas/parcial-1-biologia.yaml
    python3 .claude/scripts/validar-rubrica.py rubricas/*.yaml
    python3 .claude/scripts/validar-rubrica.py --json rubricas/parcial-1.yaml

LÍMITES CONOCIDOS:

- Verifica que la rúbrica esté BIEN FORMADA, no que sea BUENA. Que un descriptor
  sea observable no garantiza que discrimine entre dos respuestas reales; eso lo
  ataca calibrar-rubrica.py, calificando a ciegas las respuestas piloto del
  docente contra esta misma rúbrica.
- La detección de vaguedad es una lista cerrada de frases más un conteo de
  palabras de contenido. Un descriptor vago con vocabulario original pasa.
- Si PyYAML no está instalado se usa un mini-parser propio que cubre sólo la
  forma exacta del esquema de rúbricas. Ante cualquier construcción YAML fuera de
  ese subconjunto corta con error de parseo y número de línea: nunca adivina.
"""

import argparse
import json
import re
import sys
import unicodedata

# --- Esquema -----------------------------------------------------------------

CAMPOS_PREGUNTA = (
    "id",
    "categoria",
    "enunciado",
    "puntaje_maximo",
    "niveles",
    "penalizaciones",
    "respuesta_modelo",
)

CATEGORIAS = (
    "seleccion_multiple",
    "verdadero_falso",
    "desarrollo",
    "razonamiento_critico",
    "razonamiento_matematico",
)

# Las abiertas exigen descriptores largos; en las cerradas "Marca la opción B."
# es un descriptor legítimo y corto.
CATEGORIAS_ABIERTAS = ("desarrollo", "razonamiento_critico", "razonamiento_matematico")

CAMPOS_NIVEL = ("nombre", "puntos", "descriptor")

# Cuántos niveles exige cada categoría. Las cerradas no admiten un cuarto estado:
# se marcó bien, se marcó mal, o no se marcó. Las abiertas van a 5 porque entre
# "lo logró" y "lo logró a medias" hay respuestas reales que en una escala de 3
# caen todas en el mismo cajón.
NIVELES_POR_CATEGORIA = {
    "seleccion_multiple": 3,
    "verdadero_falso": 3,
    "desarrollo": 5,
    "razonamiento_critico": 5,
    "razonamiento_matematico": 5,
}

ID_PREGUNTA = re.compile(r"^P\d+$")
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

# La penalización guarda su puntaje dentro del texto: "...: -5". Sin ese número
# explícito, cuánto resta queda a criterio de quien corrige, que es justo lo que
# CLAUDE.md prohíbe.
PENALIZACION_CON_PUNTAJE = re.compile(r":\s*-\d+([.,]\d+)?\s*$")
PUNTAJE_PENALIZACION = re.compile(r":\s*-(\d+(?:[.,]\d+)?)\s*$")

# --- Vaguedad ----------------------------------------------------------------

# Frases que describen calidad subjetiva en vez de conducta observable. Se
# comparan sobre el descriptor normalizado (minúsculas, sin tildes).
FRASES_VETADAS = (
    "responde bien",
    "responde mal",
    "demuestra comprension",
    "buena respuesta",
    "entiende el tema",
    "muestra dominio",
    "satisfactorio",
    "adecuado",
    "adecuada",
    "suficiente",
    "correctamente",
)

# Palabras funcionales: no aportan contenido observable, así que no cuentan para
# decidir si sobrevive algo concreto después de sacar la frase vetada.
PALABRAS_FUNCIONALES = frozenset("""
a al algo alguna algunas alguno algunos ante antes aunque cada como con contra cual
cuales cuando cuanta cuantas cuanto cuantos de del desde donde dos e el ella ellas
ello ellos en entre era eran es esa esas ese eso esos esta estan estas este esto
estos ha hasta hay la las le les lo los mas me mi mientras muy ni no nos o os otra
otras otro otros para pero poco por porque que quien quienes se segun ser si sin
sobre solo son su sus tal tambien tan tanto te tiene tienen todo todos tras un una
unas uno unos y ya
""".split())

MINIMO_PALABRAS_CONTENIDO = 4
MINIMO_PALABRAS_ABIERTA = 6


def normalizar(texto):
    """Minúsculas y sin tildes, para comparar frases sin depender de la escritura."""
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")


def palabras(texto):
    return re.findall(r"[a-z0-9]+", normalizar(texto))


# --- Resultado ---------------------------------------------------------------

class Informe(object):
    """Junta errores y advertencias de un archivo, en orden de aparición."""

    # Qué se aprueba o se rechaza en la línea de cierre. calibrar-rubrica.py
    # hereda de acá y lo cambia por "calibración"; cerrar-tanda.py cambia también
    # el veredicto, porque una tanda no se aprueba: se cierra o no se cierra.
    SUJETO = "rúbrica"
    APROBADA = "APROBADA"
    RECHAZADA = "RECHAZADA"

    def __init__(self, archivo):
        self.archivo = archivo
        self.errores = []
        self.advertencias = []

    def error(self, donde, mensaje):
        self.errores.append({"donde": donde, "mensaje": mensaje})

    def aviso(self, donde, mensaje):
        self.advertencias.append({"donde": donde, "mensaje": mensaje})

    @property
    def valida(self):
        return not self.errores

    def como_dict(self):
        return {
            "archivo": self.archivo,
            "valida": self.valida,
            "errores": self.errores,
            "advertencias": self.advertencias,
        }

    def como_texto(self):
        lineas = [self.archivo, ""]
        for e in self.errores:
            lineas.append("  ERROR   %s · %s" % (e["donde"], e["mensaje"]))
        for a in self.advertencias:
            lineas.append("  AVISO   %s · %s" % (a["donde"], a["mensaje"]))
        if not self.errores and not self.advertencias:
            lineas.append("  Sin observaciones.")
        lineas.append("")
        lineas.append("  %s, %s → %s %s" % (
            _plural(len(self.errores), "error", "errores"),
            _plural(len(self.advertencias), "advertencia", "advertencias"),
            self.SUJETO,
            self.APROBADA if self.valida else self.RECHAZADA,
        ))
        return "\n".join(lineas)


def _plural(n, singular, plural):
    return "%d %s" % (n, singular if n == 1 else plural)


class ErrorDeParseo(Exception):
    """El archivo no se pudo leer o el YAML no se pudo interpretar."""


# --- Lectura del YAML --------------------------------------------------------

def cargar(ruta, forzar_mini_parser=False):
    """Devuelve el YAML como dict. Usa PyYAML si está; si no, el mini-parser."""
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            texto = f.read()
    except IOError as exc:
        raise ErrorDeParseo("no se pudo leer el archivo: %s" % exc.strerror)
    except UnicodeDecodeError:
        raise ErrorDeParseo("el archivo no está en UTF-8")

    if not forzar_mini_parser:
        try:
            import yaml
        except ImportError:
            pass
        else:
            try:
                datos = yaml.safe_load(texto)
            except yaml.YAMLError as exc:
                raise ErrorDeParseo(_traducir_error_pyyaml(exc))
            if datos is None:
                raise ErrorDeParseo("el archivo está vacío")
            if not isinstance(datos, dict):
                raise ErrorDeParseo("la raíz del YAML debe ser un mapa de campos")
            return datos

    return parsear_rubrica(texto)


def _traducir_error_pyyaml(exc):
    """Da el error de PyYAML con el mismo formato que el del mini-parser.

    El docente tiene que ver "línea N: …" venga de donde venga el parseo; PyYAML
    lo dice en inglés y con el volcado del fragmento, que acá sobra.
    """
    marca = getattr(exc, "problem_mark", None)
    problema = getattr(exc, "problem", None)
    if marca is not None:
        detalle = " ".join(problema.split()) if problema else "YAML mal formado"
        if "\t" in detalle or "'\\t'" in detalle:
            detalle = "hay un tabulador; YAML exige espacios"
        return "línea %d: %s" % (marca.line + 1, detalle)
    return "YAML mal formado: %s" % " ".join(str(exc).split())


def parsear_rubrica(texto):
    """Mini-parser del subconjunto YAML que usa el esquema de rúbricas.

    Acepta exactamente esta forma y nada más:

        clave: escalar
        preguntas:
          - id: P1
            niveles:
              - nombre: logrado
            penalizaciones:
              - "texto: -5"

    Todo lo que se salga de ahí (flow style, anclas, bloques | y >, tabs) corta
    con ErrorDeParseo y el número de línea. Un parser incompleto que adivina es
    peor que ninguno: este validador existe para atrapar archivos rotos.
    """
    raiz = {}
    # pila de contextos abiertos: (indentacion, tipo, contenedor)
    # tipo ∈ "mapa" | "lista"
    pila = [(-1, "mapa", raiz)]

    for numero, linea_cruda in enumerate(texto.splitlines(), start=1):
        if "\t" in linea_cruda.split("#")[0]:
            raise ErrorDeParseo("línea %d: hay un tabulador; YAML exige espacios" % numero)

        linea = _sin_comentario(linea_cruda)
        if not linea.strip():
            continue

        indent = len(linea) - len(linea.lstrip(" "))
        contenido = linea.strip()

        if contenido in ("---", "..."):
            continue

        es_item = contenido.startswith("- ")
        if contenido == "-":
            raise ErrorDeParseo("línea %d: ítem de lista vacío" % numero)

        # Cerrar contextos más indentados que esta línea.
        while pila and indent < pila[-1][0]:
            pila.pop()
        if not pila:
            raise ErrorDeParseo("línea %d: indentación inconsistente" % numero)

        if es_item:
            cuerpo = contenido[2:].strip()
            contenedor = _lista_para(pila, indent, numero)
            if ":" in cuerpo and not _es_escalar_con_dos_puntos(cuerpo):
                # Ítem que abre un mapa: "- id: P1"
                nuevo = {}
                contenedor.append(nuevo)
                # El mapa del ítem vive a la altura de su primera clave.
                pila.append((indent + 2, "mapa", nuevo))
                clave, valor = _partir(cuerpo, numero)
                _asignar(pila, nuevo, clave, valor, indent + 2, numero)
            else:
                contenedor.append(_escalar(cuerpo, numero))
            continue

        # Línea "clave: valor" o "clave:"
        while pila and pila[-1][1] != "mapa":
            pila.pop()
        if not pila:
            raise ErrorDeParseo("línea %d: se esperaba un campo dentro de un mapa" % numero)
        if indent > pila[-1][0] and pila[-1][0] != -1:
            raise ErrorDeParseo("línea %d: indentación inesperada" % numero)

        mapa = pila[-1][2]
        clave, valor = _partir(contenido, numero)
        if clave in mapa:
            raise ErrorDeParseo("línea %d: campo '%s' repetido" % (numero, clave))
        _asignar(pila, mapa, clave, valor, indent, numero)

    return raiz


def _sin_comentario(linea):
    """Quita el comentario final, respetando el # que esté dentro de comillas."""
    fuera = True
    comilla = ""
    for i, c in enumerate(linea):
        if fuera and c in "\"'":
            fuera, comilla = False, c
        elif not fuera and c == comilla:
            fuera = True
        elif fuera and c == "#" and (i == 0 or linea[i - 1] == " "):
            return linea[:i]
    return linea


def _es_escalar_con_dos_puntos(cuerpo):
    """True para '"algo: -5"' (string entero) y False para 'id: P1' (clave y valor)."""
    return cuerpo[:1] in ("\"", "'")


def _partir(contenido, numero):
    if ":" not in contenido:
        raise ErrorDeParseo("línea %d: se esperaba 'campo: valor'" % numero)
    clave, _, valor = contenido.partition(":")
    clave = clave.strip()
    if not clave or " " in clave:
        raise ErrorDeParseo("línea %d: nombre de campo inválido: %r" % (numero, clave))
    return clave, valor.strip()


def _asignar(pila, mapa, clave, valor, indent, numero):
    if valor == "":
        # Abre una lista o un mapa anidado; el contenedor se decide al ver la
        # primera línea hija, así que se deja pendiente.
        pendiente = _Pendiente()
        mapa[clave] = pendiente
        pila.append((indent + 1, "pendiente", (mapa, clave)))
    else:
        mapa[clave] = _escalar(valor, numero)


class _Pendiente(object):
    """Marca un campo sin valor todavía: se resuelve a lista al ver su primer ítem."""


def _lista_para(pila, indent, numero):
    """Devuelve la lista a la que pertenece un '- item' en esta indentación."""
    while pila and pila[-1][1] == "mapa" and indent < pila[-1][0]:
        pila.pop()
    for i in range(len(pila) - 1, -1, -1):
        alt, tipo, ref = pila[i]
        if tipo == "lista" and alt == indent:
            return ref
        if tipo == "pendiente":
            mapa, clave = ref
            lista = []
            mapa[clave] = lista
            del pila[i:]
            pila.append((indent, "lista", lista))
            return lista
        if tipo == "mapa" and alt <= indent:
            break
    raise ErrorDeParseo("línea %d: ítem de lista sin campo que lo contenga" % numero)


def _escalar(bruto, numero):
    """Convierte el valor a str/int/float/bool/None, como haría yaml.safe_load."""
    # 'penalizaciones: []' es la forma que pide la regla para "lista vacía si no
    # hay"; el resto del flow style sí se rechaza.
    if bruto == "[]":
        return []
    if bruto[:1] in ("{", "["):
        raise ErrorDeParseo(
            "línea %d: YAML en línea ({...} o [...]) no soportado; escribilo en bloque" % numero)
    if bruto in ("|", ">", "|-", ">-"):
        raise ErrorDeParseo("línea %d: bloques multilínea no soportados" % numero)
    if bruto[:1] in ("&", "*"):
        raise ErrorDeParseo("línea %d: anclas y referencias no soportadas" % numero)

    if len(bruto) >= 2 and bruto[0] == bruto[-1] and bruto[0] in ("\"", "'"):
        interior = bruto[1:-1]
        if bruto[0] == "\"":
            return interior.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")
        return interior.replace("''", "'")

    if bruto in ("null", "~", "Null", "NULL"):
        return None
    if bruto in ("true", "True", "TRUE"):
        return True
    if bruto in ("false", "False", "FALSE"):
        return False
    try:
        return int(bruto)
    except ValueError:
        pass
    try:
        return float(bruto)
    except ValueError:
        pass
    return bruto


# --- Validación --------------------------------------------------------------

def validar(datos, informe):
    """Aplica todas las reglas de .claude/rules/rubricas.md sobre el dict cargado."""
    _validar_raiz(datos, informe)

    preguntas = datos.get("preguntas")
    if not isinstance(preguntas, list) or not preguntas:
        return informe

    vistos = set()
    suma = 0
    for posicion, pregunta in enumerate(preguntas, start=1):
        if not isinstance(pregunta, dict):
            informe.error("pregunta %d" % posicion, "no es un bloque de campos")
            continue
        etiqueta = _etiqueta(pregunta, posicion)
        _validar_id(pregunta, etiqueta, vistos, informe)
        _validar_campos(pregunta, etiqueta, informe)
        maximo = _validar_puntaje(pregunta, etiqueta, informe)
        if maximo is not None:
            suma += maximo
        _validar_niveles(pregunta, etiqueta, maximo, informe)
        _validar_penalizaciones(pregunta, etiqueta, maximo, informe)

    _validar_suma(datos, suma, informe)
    return informe


def _etiqueta(pregunta, posicion):
    identificador = pregunta.get("id")
    return identificador if isinstance(identificador, str) and identificador else "pregunta %d" % posicion


def _validar_raiz(datos, informe):
    nombre = datos.get("examen")
    if not isinstance(nombre, str) or not nombre.strip():
        informe.error("examen", "falta el campo 'examen' o está vacío")
    elif not KEBAB.match(nombre):
        informe.aviso("examen", "'%s' no es kebab-case; de ahí sale el nombre del archivo" % nombre)

    maximo = datos.get("puntaje_maximo")
    if not _es_numero(maximo):
        informe.error("examen", "falta 'puntaje_maximo' del examen o no es un número")
    elif maximo <= 0:
        informe.error("examen", "el 'puntaje_maximo' del examen debe ser mayor que 0")

    preguntas = datos.get("preguntas")
    if not isinstance(preguntas, list):
        informe.error("examen", "falta la lista 'preguntas'")
    elif not preguntas:
        informe.error("examen", "la lista 'preguntas' está vacía")


def _validar_id(pregunta, etiqueta, vistos, informe):
    identificador = pregunta.get("id")
    if not isinstance(identificador, str) or not identificador:
        return  # ya lo reporta _validar_campos
    if not ID_PREGUNTA.match(identificador):
        informe.error(etiqueta, "el 'id' debe tener la forma P1, P2, …")
    if identificador in vistos:
        informe.error(etiqueta, "el 'id' está repetido en el examen")
    vistos.add(identificador)


def _validar_campos(pregunta, etiqueta, informe):
    for campo in CAMPOS_PREGUNTA:
        if campo not in pregunta or pregunta[campo] is None:
            informe.error(etiqueta, "falta el campo obligatorio '%s'" % campo)

    categoria = pregunta.get("categoria")
    if categoria is not None and categoria not in CATEGORIAS:
        informe.error(etiqueta, "categoría '%s' fuera del enum: %s" % (
            categoria, ", ".join(CATEGORIAS)))

    for campo in ("enunciado", "respuesta_modelo"):
        valor = pregunta.get(campo)
        if valor is not None and (not isinstance(valor, str) or not valor.strip()):
            informe.error(etiqueta, "el campo '%s' está vacío" % campo)
        elif isinstance(valor, str) and valor.strip() in ("…", "...", "TODO"):
            informe.error(etiqueta, "el campo '%s' quedó sin completar: %r" % (campo, valor.strip()))


def _validar_puntaje(pregunta, etiqueta, informe):
    maximo = pregunta.get("puntaje_maximo")
    if maximo is None:
        return None
    if not _es_numero(maximo):
        informe.error(etiqueta, "'puntaje_maximo' no es un número")
        return None
    if maximo < 0:
        informe.error(etiqueta, "'puntaje_maximo' no puede ser negativo")
        return None
    return maximo


def _validar_niveles(pregunta, etiqueta, maximo, informe):
    niveles = pregunta.get("niveles")
    if niveles is None:
        return
    if not isinstance(niveles, list):
        informe.error(etiqueta, "'niveles' debe ser una lista")
        return
    categoria = pregunta.get("categoria")

    # Sin una categoría válida no se sabe cuántos niveles corresponden. El enum ya
    # se reportó como error en _validar_campos: asumir 5 acá agregaría un segundo
    # error inventado sobre el mismo problema.
    exigidos = NIVELES_POR_CATEGORIA.get(categoria)
    if exigidos is not None and len(niveles) != exigidos:
        informe.error(etiqueta, "tiene %d nivel(es); una pregunta de %s exige exactamente %d"
                      % (len(niveles), categoria, exigidos))

    nombres = []
    puntajes = []

    for posicion, nivel in enumerate(niveles, start=1):
        if not isinstance(nivel, dict):
            informe.error(etiqueta, "el nivel %d no es un bloque de campos" % posicion)
            continue
        nombre = nivel.get("nombre")
        donde = "%s · nivel '%s'" % (etiqueta, nombre) if nombre else "%s · nivel %d" % (etiqueta, posicion)

        for campo in CAMPOS_NIVEL:
            if campo not in nivel or nivel[campo] is None:
                informe.error(donde, "falta el campo '%s'" % campo)

        if isinstance(nombre, str) and nombre:
            if nombre in nombres:
                informe.error(etiqueta, "hay dos niveles llamados '%s'; el criterio citado "
                                        "en la corrección quedaría ambiguo" % nombre)
            nombres.append(nombre)

        puntos = nivel.get("puntos")
        if puntos is not None:
            if not _es_numero(puntos):
                informe.error(donde, "'puntos' no es un número")
            else:
                if puntos < 0:
                    informe.error(donde, "'puntos' no puede ser negativo")
                if maximo is not None and puntos > maximo:
                    informe.error(donde, "vale %s pts, más que el 'puntaje_maximo' (%s) de la pregunta"
                                  % (_num(puntos), _num(maximo)))
                puntajes.append(puntos)

        descriptor = nivel.get("descriptor")
        if descriptor is not None:
            _validar_descriptor(descriptor, categoria, donde, informe)

    if puntajes and maximo is not None and max(puntajes) != maximo:
        informe.error(etiqueta, "el nivel más alto vale %s pts pero el 'puntaje_maximo' de la "
                                "pregunta es %s" % (_num(max(puntajes)), _num(maximo)))
    # Dos niveles empatados en 0 son la forma normal de una pregunta cerrada
    # ("incorrecto" y "en blanco" valen lo mismo). Empatados en un valor mayor a
    # 0, en cambio, son dos niveles que no discriminan nada.
    empatados = [p for p in puntajes if p > 0 and puntajes.count(p) > 1]
    if empatados:
        informe.aviso(etiqueta, "hay dos niveles que valen %s pts; verificá que sea a propósito, "
                                "porque no discriminan entre sí" % _num(empatados[0]))

    # En una abierta no hay un "en blanco" que empate con el peor nivel: dos ceros
    # son dos descriptores que no separan nada. En una cerrada es lo esperable.
    if categoria in CATEGORIAS_ABIERTAS and puntajes.count(0) > 1:
        informe.aviso(etiqueta, "tiene %d niveles en 0 pts; en una pregunta de %s eso deja "
                                "descriptores que no discriminan entre sí"
                      % (puntajes.count(0), categoria))

    # El espejo .md y el brief del corrector muestran los niveles en el orden del
    # archivo. Con 5 niveles, uno traspapelado se lee como si la escala saltara.
    if len(puntajes) == len(niveles) and puntajes != sorted(puntajes, reverse=True):
        informe.aviso(etiqueta, "los niveles no están ordenados de mayor a menor puntaje; "
                                "así se los muestra al docente y al corrector")


def _validar_descriptor(descriptor, categoria, donde, informe):
    if not isinstance(descriptor, str) or not descriptor.strip():
        informe.error(donde, "el 'descriptor' está vacío")
        return

    normalizado = normalizar(descriptor)
    vetada = next((f for f in FRASES_VETADAS if f in normalizado), None)

    if vetada:
        # Excepción medible: se saca la frase vetada y se cuenta qué queda. Si
        # sobreviven palabras de contenido, el descriptor sí dice algo observable
        # y la frase vetada es sólo un adorno → aviso. Si no queda casi nada, la
        # frase vaga ERA el descriptor → error.
        resto = normalizado.replace(vetada, " ")
        contenido = [p for p in re.findall(r"[a-z0-9]+", resto) if p not in PALABRAS_FUNCIONALES]
        if len(contenido) < MINIMO_PALABRAS_CONTENIDO:
            informe.error(donde, "descriptor vago sin conducta observable: %r" % descriptor)
            return
        informe.aviso(donde, "contiene \"%s\", pero declara conducta observable" % vetada)

    if categoria in CATEGORIAS_ABIERTAS and len(palabras(descriptor)) < MINIMO_PALABRAS_ABIERTA:
        informe.error(donde, "descriptor demasiado corto para ser observable en una pregunta "
                             "de %s: %r" % (categoria, descriptor))


def _validar_penalizaciones(pregunta, etiqueta, maximo, informe):
    penalizaciones = pregunta.get("penalizaciones")
    if penalizaciones is None:
        return
    if not isinstance(penalizaciones, list):
        informe.error(etiqueta, "'penalizaciones' debe ser una lista (vacía si no hay)")
        return

    total = 0
    for penalizacion in penalizaciones:
        if not isinstance(penalizacion, str) or not penalizacion.strip():
            informe.error(etiqueta, "hay una penalización vacía o que no es texto")
            continue
        if not PENALIZACION_CON_PUNTAJE.search(penalizacion):
            informe.error(etiqueta, "penalización sin puntaje numérico explícito "
                                    "(tiene que terminar en \": -N\"): %r" % penalizacion)
            continue
        total += float(PUNTAJE_PENALIZACION.search(penalizacion).group(1).replace(",", "."))

    if maximo is not None and total > maximo:
        informe.aviso(etiqueta, "las penalizaciones suman -%s, más que el 'puntaje_maximo' "
                                "(%s) de la pregunta" % (_num(total), _num(maximo)))


def _validar_suma(datos, suma, informe):
    maximo = datos.get("puntaje_maximo")
    if not _es_numero(maximo):
        return
    if abs(suma - maximo) > 1e-9:
        informe.error("examen", "Σ 'puntaje_maximo' de las preguntas = %s, pero el "
                                "'puntaje_maximo' del examen es %s" % (_num(suma), _num(maximo)))


def _es_numero(valor):
    # bool es subclase de int en Python: 'puntaje_maximo: true' no es un puntaje.
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _num(valor):
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor)


# --- Entrada de línea de comandos --------------------------------------------

def revisar(ruta, forzar_mini_parser=False):
    """Carga y valida un archivo. Devuelve (informe, codigo)."""
    informe = Informe(ruta)
    try:
        datos = cargar(ruta, forzar_mini_parser=forzar_mini_parser)
    except ErrorDeParseo as exc:
        informe.error("archivo", str(exc))
        return informe, 2
    validar(datos, informe)
    return informe, (0 if informe.valida else 1)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Valida rúbricas .yaml contra .claude/rules/rubricas.md.")
    parser.add_argument("archivos", nargs="+", help="uno o más .yaml de rubricas/")
    parser.add_argument("--json", action="store_true", dest="como_json",
                        help="salida JSON en vez de texto")
    parser.add_argument("--mini-parser", action="store_true",
                        help="ignorar PyYAML y usar el parser propio (para pruebas)")
    args = parser.parse_args(argv)

    informes = []
    codigo = 0
    for ruta in args.archivos:
        informe, codigo_archivo = revisar(ruta, forzar_mini_parser=args.mini_parser)
        informes.append(informe)
        codigo = max(codigo, codigo_archivo)

    if args.como_json:
        print(json.dumps([i.como_dict() for i in informes], ensure_ascii=False, indent=2))
    else:
        print("\n\n".join(i.como_texto() for i in informes))

    return codigo


if __name__ == "__main__":
    sys.exit(main())
