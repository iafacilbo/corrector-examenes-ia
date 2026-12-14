#!/usr/bin/env python3
"""Genera la tanda de prueba: varios alumnos dentro de un solo PDF.

Los escaneos reales llegan como UN archivo con toda la tanda, así que sin un PDF
así no se puede probar ni la partición por alumno ni el manifiesto. Este fixture
existe para eso y vive acá, no en examenes/, por las dos mismas razones por las
que las rúbricas rotas viven en ejemplos/: en examenes/ solo van escaneos reales
del docente, y ese directorio es de solo lectura por hook.

    python3 .claude/scripts/ejemplos/tanda/generar-tanda.py

No es parte del pipeline y las pruebas no lo corren: se versiona para que el
fixture sea reproducible y para que se vea de dónde salió cada caso.

Escribe dos archivos en este mismo directorio:

    tanda-ejemplo.pdf   11 páginas: carátula + 5 alumnos x 2 hojas, contra la
                        rúbrica real primer-parcial-ciencias-naturales (P1-P4).
    tanda-biologia.pdf  1 página. No tiene contenido útil: existe para que el
                        chequeo de "el origen existe" del verificador tenga a qué
                        apuntar en las pruebas unitarias, que corren contra
                        ejemplos/valida.yaml (examen parcial-1-biologia).

LÍMITE CONOCIDO: un PDF generado con fitz tiene texto perfectamente legible. El
caso "ilegible" de carla-mendez se simula con un fragmento roto ("~~~~~", "##").
El fixture prueba que EL PIPELINE trata bien un ilegible, no que el modelo sepa
descifrar letra manuscrita real. Eso solo se prueba con un escaneo de verdad.
"""

import os
import sys

try:
    import fitz
except ImportError:
    sys.exit("Hace falta PyMuPDF (fitz) para generar el fixture: pip install pymupdf")

AQUI = os.path.dirname(os.path.abspath(__file__))

ANCHO, ALTO = fitz.paper_size("a4")
MARGEN = 60

ENUNCIADOS = [
    ("P1", "¿Cuál es la función principal de las raíces en las plantas?"),
    ("P2", "Explica la diferencia entre seres vivos (bióticos) y elementos no vivos "
           "(abióticos), y da un ejemplo de cada uno."),
    ("P3", "Describe brevemente el ciclo del agua mencionando sus tres etapas principales."),
    ("P4", "¿Qué es la fotosíntesis y por qué es importante para la vida en el planeta?"),
]

# Cada alumno cubre un caso distinto del pipeline. El nivel que le corresponde a
# cada respuesta se anota al lado para que se vea la intención del fixture, pero
# NO va al PDF: la hoja del alumno no lleva la respuesta esperada.
ALUMNOS = [
    {
        "slug": "ana-quiroga",
        "nombre": "Ana Quiroga",
        "caso": "examen perfecto: las cuatro en logrado, 100 puntos",
        "respuestas": {
            # logrado: absorción + sostén
            "P1": "Las raíces absorben el agua y los minerales del suelo y además "
                  "sostienen la planta anclándola a la tierra.",
            # logrado: explicación + un ejemplo de cada categoría
            "P2": "Los bióticos tienen vida y los abióticos no tienen vida. Por ejemplo "
                  "un perro es biótico y una piedra es abiótica.",
            # logrado: los tres términos en orden
            "P3": "Primero el agua se evapora con el calor del sol, después se condensa "
                  "formando las nubes y por último cae la precipitación en forma de lluvia.",
            # logrado: fabrica alimento + impacto
            "P4": "Es cuando la planta fabrica su propio alimento con la luz del sol, y es "
                  "importante porque libera el oxígeno que respiramos.",
        },
    },
    {
        "slug": "bruno-diaz",
        "nombre": "Bruno Díaz",
        "caso": "mezcla limpia de niveles: una lograda y tres parciales",
        "respuestas": {
            # parcial: solo una de las dos funciones
            "P1": "Las raíces sirven para chupar el agua del suelo.",
            # parcial: explica la diferencia pero no da ningún ejemplo
            "P2": "Los bióticos son los que están vivos y los abióticos son los que no "
                  "están vivos.",
            # parcial: nombra dos de los tres términos
            "P3": "El agua se evapora, sube al cielo y después cae la precipitación.",
            # parcial: fabrica alimento pero sin ningún impacto
            "P4": "La fotosíntesis es cuando las plantas fabrican su propio alimento.",
        },
    },
    {
        "slug": "carla-mendez",
        "nombre": "Carla Méndez",
        "caso": "P1 ilegible y P3 en blanco: los dos casos que van a dudoso",
        "respuestas": {
            # ilegible: la parte que decide el puntaje no se lee
            "P1": "Sirven para ~~~~~ el agua y ta##ién ###### de la planta.",
            # logrado
            "P2": "Los bióticos son seres con vida como el árbol y los abióticos son "
                  "cosas sin vida como el agua.",
            # en blanco: el enunciado está impreso y debajo no hay nada escrito
            "P3": "",
            # logrado
            "P4": "Las plantas hacen su comida con la luz y así dan el oxígeno.",
        },
    },
    {
        "slug": "diego-rojas",
        "nombre": "Diego Rojas",
        "caso": "todo fuera de tema: las cuatro en no_logrado, 0 puntos",
        "respuestas": {
            "P1": "Las raíces sirven para dar los frutos y las flores del árbol.",
            "P2": "Los bióticos son los que están en el agua y los abióticos los que vuelan.",
            "P3": "El ciclo del agua es cuando la lluvia se va por las alcantarillas de "
                  "la ciudad.",
            "P4": "La fotosíntesis es cuando los animales toman el sol para calentarse.",
        },
    },
    {
        "slug": "elena-vargas",
        "nombre": "Elena Vargas",
        "caso": "P3 genuinamente ambigua entre parcial y no_logrado",
        "respuestas": {
            # logrado
            "P1": "Las raíces absorben agua y nutrientes del suelo y también anclan la "
                  "planta a la tierra.",
            # logrado
            "P2": "Los bióticos tienen vida, como una planta, y los abióticos no tienen "
                  "vida, como una roca.",
            # ambigua a propósito: describe las tres etapas y nombra UN solo término.
            # El descriptor de parcial cubre "dos de los tres términos", "los tres en
            # otro orden" y "las tres etapas sin ningún término", y el de no_logrado
            # cubre "nombra una sola etapa". Esta respuesta cae justo en el hueco.
            "P3": "Primero el agua se evapora con el sol, luego se junta en las nubes y "
                  "al final cae la lluvia.",
            # logrado
            "P4": "Es cuando la planta fabrica su alimento con la luz solar y gracias a "
                  "eso los demás seres vivos tienen alimento.",
        },
    },
]


def escribir(pagina, y, texto, tamano=11, fuente="helv", sangria=0):
    """Escribe un párrafo con ajuste de línea y devuelve la y de la línea siguiente."""
    if not texto:
        return y
    izquierda = MARGEN + sangria
    caja = fitz.Rect(izquierda, y, ANCHO - MARGEN, ALTO - MARGEN)
    sobrante = pagina.insert_textbox(caja, texto, fontsize=tamano, fontname=fuente,
                                     align=fitz.TEXT_ALIGN_LEFT)
    if sobrante < 0:
        raise RuntimeError("no entró el texto en la hoja: %r" % texto[:40])
    # insert_textbox devuelve el espacio vertical que sobró en la caja.
    return caja.y1 - sobrante


def renglones_en_blanco(pagina, y, cuantos=2):
    """Las líneas donde el alumno escribe a mano. Vacías es una respuesta en blanco."""
    for _ in range(cuantos):
        y += 22
        pagina.draw_line(fitz.Point(MARGEN, y), fitz.Point(ANCHO - MARGEN, y),
                         color=(0.75, 0.75, 0.75), width=0.6)
    return y + 16


def caratula(documento):
    pagina = documento.new_page(width=ANCHO, height=ALTO)
    y = 160
    y = escribir(pagina, y, "ESCUELA N° 12 · 3ro A", tamano=20, fuente="hebo")
    y = escribir(pagina, y + 18, "Primer Parcial de Ciencias Naturales", tamano=16)
    y = escribir(pagina, y + 30, "Tanda escaneada completa · 5 alumnos", tamano=12)
    escribir(pagina, y + 10, "Puntaje máximo: 100 puntos · 4 preguntas de desarrollo",
             tamano=12)


def hoja(documento, alumno, numero, total, preguntas):
    pagina = documento.new_page(width=ANCHO, height=ALTO)
    y = MARGEN
    y = escribir(pagina, y, "Primer Parcial de Ciencias Naturales", tamano=10)
    y = escribir(pagina, y + 4, "Alumno: %s" % alumno["nombre"], tamano=14, fuente="hebo")
    y = escribir(pagina, y + 2, "Hoja %d de %d" % (numero, total), tamano=10)
    pagina.draw_line(fitz.Point(MARGEN, y + 8), fitz.Point(ANCHO - MARGEN, y + 8),
                     color=(0.4, 0.4, 0.4), width=1)
    y += 30

    for identificador, enunciado in preguntas:
        y = escribir(pagina, y, "%s. %s" % (identificador, enunciado),
                     tamano=11, fuente="hebo")
        y += 10
        respuesta = alumno["respuestas"][identificador]
        if respuesta:
            y = escribir(pagina, y, respuesta, tamano=11, sangria=14)
            y += 8
        y = renglones_en_blanco(pagina, y, 1 if respuesta else 3)
        y += 14


def generar_tanda(ruta):
    documento = fitz.open()
    caratula(documento)
    for alumno in ALUMNOS:
        hoja(documento, alumno, 1, 2, ENUNCIADOS[:2])
        hoja(documento, alumno, 2, 2, ENUNCIADOS[2:])
    documento.save(ruta)
    documento.close()
    return 1 + len(ALUMNOS) * 2


def generar_stub(ruta):
    """PDF de una página sin contenido útil: solo tiene que existir."""
    documento = fitz.open()
    pagina = documento.new_page(width=ANCHO, height=ALTO)
    escribir(pagina, 120, "Parcial 1 de Biología · stub del fixture", tamano=14)
    escribir(pagina, 150, "No tiene respuestas: existe solo para que el verificador "
                          "tenga un archivo al que apuntar en las pruebas.", tamano=10)
    documento.save(ruta)
    documento.close()


def main():
    tanda = os.path.join(AQUI, "tanda-ejemplo.pdf")
    stub = os.path.join(AQUI, "tanda-biologia.pdf")

    paginas = generar_tanda(tanda)
    generar_stub(stub)

    print("%s — %d páginas, %d alumnos" % (tanda, paginas, len(ALUMNOS)))
    pagina = 2
    for alumno in ALUMNOS:
        print("  paginas %d-%d  %-14s %s" % (pagina, pagina + 1, alumno["slug"],
                                             alumno["caso"]))
        pagina += 2
    print("  pagina 1 es la carátula y no es de ningún alumno")
    print("%s — 1 página (stub)" % stub)
    return 0


if __name__ == "__main__":
    sys.exit(main())
