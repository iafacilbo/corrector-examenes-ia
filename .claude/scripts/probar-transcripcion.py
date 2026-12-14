#!/usr/bin/env python3
"""Pruebas de verificar-transcripcion.py. Solo stdlib: python3 .claude/scripts/probar-transcripcion.py

Cada prueba toma un archivo de ejemplos/transcripciones/ y comprueba que el
script atrape exactamente el problema que ese archivo fue escrito para tener. Si
una regla se rompe, cae la prueba de esa regla y no las demás.

Las pruebas que más importan son las de Estados: son las tres reglas que impiden
"rellenar lo ilegible", que es el error que CLAUDE.md prohíbe por nombre. Un
estado 'transcripta' con [ILEGIBLE] adentro, o un 'no_detectada' con texto, son
las dos formas de que alguien complete por inferencia lo que no se leyó.

Los ejemplos declaran su 'origen' con rutas relativas al proyecto, así que el
módulo se para en la raíz del proyecto antes de correr nada.
"""

import importlib.util
import json
import os
import subprocess
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
VERIFICADOR = os.path.join(AQUI, "verificar-transcripcion.py")
EJEMPLOS = os.path.join(AQUI, "ejemplos")
RUBRICA = os.path.join(EJEMPLOS, "valida.yaml")
PROYECTO = os.path.dirname(os.path.dirname(AQUI))

# El fixture vive en ejemplos/tanda/, no en examenes/, que es de solo lectura por
# hook y donde solo van escaneos reales del docente.
EXAMENES = os.path.join(".claude", "scripts", "ejemplos", "tanda")


def _cargar_modulo():
    """Importa el verificador pese al guion del nombre de archivo."""
    spec = importlib.util.spec_from_file_location("verificar_transcripcion", VERIFICADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


t = _cargar_modulo()


def setUpModule():
    os.chdir(PROYECTO)


def archivo(nombre):
    return os.path.join(EJEMPLOS, "transcripciones", nombre)


def verificar(manifiesto="manifiesto-valido.md", *transcripciones, **opciones):
    rubrica = opciones.pop("rubrica", RUBRICA)
    examenes = opciones.pop("examenes", EXAMENES)
    assert not opciones, opciones
    return t.verificar(rubrica, archivo(manifiesto),
                       [archivo(n) for n in transcripciones], dir_examenes=examenes)


def mensajes(items):
    return " | ".join("%s %s" % (i["donde"], i["mensaje"]) for i in items)


def todos(informes, campo):
    salida = []
    for informe in informes:
        salida.extend(getattr(informe, campo))
    return salida


class ManifiestoValido(unittest.TestCase):

    def setUp(self):
        self.informes, self.codigo = verificar("manifiesto-valido.md")

    def test_pasa_sin_errores_ni_advertencias(self):
        self.assertEqual(self.codigo, 0, mensajes(self.informes[0].errores))
        self.assertEqual(self.informes[0].errores, [])
        self.assertEqual(self.informes[0].advertencias, [],
                         mensajes(self.informes[0].advertencias))

    def test_sin_transcripciones_solo_devuelve_el_informe_del_manifiesto(self):
        self.assertEqual(len(self.informes), 1)


class ManifiestoRoto(unittest.TestCase):

    def setUp(self):
        self.informes, self.codigo = verificar("manifiesto-roto.md")
        self.texto = mensajes(self.informes[0].errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_exige_los_campos_de_cabecera(self):
        self.assertIn("falta el campo de cabecera 'origen'", self.texto)

    def test_el_alumno_tiene_que_ser_kebab_case(self):
        # De ahí salen <alumno>.transcripcion.md e informes/<alumno>.md.
        self.assertIn("Juan_Perez", self.texto)
        self.assertIn("no es kebab-case", self.texto)

    def test_no_admite_dos_veces_el_mismo_alumno(self):
        self.assertIn("está repetido en el manifiesto", self.texto)

    def test_un_rango_no_puede_empezar_despues_de_terminar(self):
        self.assertIn("'5-4' empieza después de terminar", self.texto)

    def test_un_rango_no_puede_pasarse_del_total_de_paginas(self):
        self.assertIn("'6-9' se pasa de las 6 páginas", self.texto)

    def test_una_pagina_no_puede_ser_de_dos_alumnos(self):
        self.assertIn("la página 2 ya es de", self.texto)

    def test_avisa_las_paginas_que_quedaron_sin_alumno(self):
        avisos = mensajes(self.informes[0].advertencias)
        self.assertIn("sin alumno asignado", avisos)
        self.assertIn("página 4", avisos)


class ManifiestoAjeno(unittest.TestCase):

    def setUp(self):
        self.informes, self.codigo = verificar("manifiesto-ajeno.md")
        self.texto = mensajes(self.informes[0].errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_el_examen_tiene_que_ser_el_de_la_rubrica(self):
        self.assertIn("es del examen 'parcial-2-quimica'", self.texto)

    def test_el_origen_tiene_que_existir(self):
        self.assertIn("no existe", self.texto)


class OrigenFueraDeExamenes(unittest.TestCase):

    def test_el_escaneo_se_lee_de_examenes_y_de_ningun_otro_lado(self):
        # El mismo manifiesto válido, pero midiendo contra examenes/ de verdad:
        # el fixture está en ejemplos/tanda/, así que tiene que rechazarlo.
        informes, codigo = verificar("manifiesto-valido.md", examenes="examenes")
        self.assertEqual(codigo, 1)
        self.assertIn("no está en examenes/", mensajes(informes[0].errores))


class TranscripcionValida(unittest.TestCase):

    def setUp(self):
        self.informes, self.codigo = verificar(
            "manifiesto-valido.md",
            "juan-perez.transcripcion.md", "maria-gomez.transcripcion.md")

    def test_pasa(self):
        self.assertEqual(self.codigo, 0, mensajes(todos(self.informes, "errores")))

    def test_devuelve_un_informe_por_archivo(self):
        self.assertEqual(len(self.informes), 3)

    def test_la_transcripcion_limpia_no_tiene_ninguna_observacion(self):
        juan = self.informes[1]
        self.assertEqual(juan.errores, [])
        self.assertEqual(juan.advertencias, [], mensajes(juan.advertencias))

    def test_ilegible_y_no_detectada_avisan_que_van_a_dudoso(self):
        # Son estados legítimos: no frenan, pero el docente tiene que verlos
        # antes de que la fase de calificación los mande a dudoso.
        maria = self.informes[2]
        self.assertEqual(maria.errores, [])
        self.assertEqual(len(maria.advertencias), 2, mensajes(maria.advertencias))
        self.assertIn("dudoso", mensajes(maria.advertencias))

    def test_no_avisa_conteo_cuando_estan_todos_los_alumnos(self):
        self.assertEqual(self.informes[0].advertencias, [],
                         mensajes(self.informes[0].advertencias))


class Estados(unittest.TestCase):
    """Las tres reglas que impiden rellenar lo que no se leyó."""

    def setUp(self):
        self.informes, self.codigo = verificar("manifiesto-valido.md",
                                               "transcripcion-estados-rotos.md")
        self.texto = mensajes(self.informes[1].errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_transcripta_no_puede_tener_ilegible_adentro(self):
        self.assertIn("está 'transcripta' pero la respuesta tiene [ILEGIBLE]", self.texto)

    def test_ilegible_tiene_que_marcar_donde(self):
        self.assertIn("no marca con [ILEGIBLE] qué parte no se lee", self.texto)

    def test_no_detectada_no_puede_traer_texto(self):
        # Es exactamente "rellenar lo ilegible": si la pregunta no aparece en la
        # hoja, no se escribe lo que seguramente quiso decir.
        self.assertIn("está 'no_detectada' pero trae texto", self.texto)


class EstadoYRespuesta(unittest.TestCase):

    def setUp(self):
        self.informes, _ = verificar("manifiesto-valido.md", "transcripcion-vacia.md")
        self.texto = mensajes(self.informes[1].errores)

    def test_transcripta_no_puede_estar_vacia(self):
        self.assertIn("está 'transcripta' pero la respuesta está vacía", self.texto)

    def test_exige_el_estado(self):
        self.assertIn("falta 'estado'", self.texto)

    def test_rechaza_un_estado_que_no_existe(self):
        self.assertIn("'estado: dudoso' no existe", self.texto)

    def test_enumera_los_estados_validos(self):
        for estado in t.ESTADOS:
            self.assertIn(estado, self.texto)


class EnBlanco(unittest.TestCase):
    """El estado que separa 'no contestó' de 'no encontré la pregunta'.

    Sin él, una respuesta en blanco sólo podía entrar como 'no_detectada', que no
    se califica, y terminaba en dudoso pese a que todos los descriptores de la
    rúbrica dicen qué nivel le toca a una hoja sin contestar.
    """

    def setUp(self):
        self.informes, self.codigo = verificar("manifiesto-valido.md",
                                               "transcripcion-en-blanco.md")

    def test_una_hoja_sin_contestar_es_una_transcripcion_valida(self):
        self.assertEqual(self.codigo, 0, mensajes(todos(self.informes, "errores")))

    def test_avisa_que_esta_pregunta_si_se_califica(self):
        self.assertIn("SÍ se califica", mensajes(self.informes[1].advertencias))

    def test_en_blanco_no_puede_traer_texto(self):
        informes, codigo = verificar("manifiesto-valido.md",
                                     "transcripcion-en-blanco-con-texto.md")
        self.assertEqual(codigo, 1)
        self.assertIn("está 'en_blanco' pero trae texto",
                      mensajes(informes[1].errores))

    def test_no_detectada_sigue_yendo_a_dudoso(self):
        # El estado nuevo no se comió al viejo: que la pregunta no aparezca en la
        # hoja no lo decide ninguna rúbrica y sigue siendo un caso del docente.
        informes, _ = verificar("manifiesto-valido.md", "maria-gomez.transcripcion.md")
        self.assertIn("no detectada en la hoja: queda como dudoso",
                      mensajes(informes[1].advertencias))


class SinRespuesta(unittest.TestCase):

    def setUp(self):
        self.informes, _ = verificar("manifiesto-valido.md",
                                     "transcripcion-sin-respuesta.md")
        self.texto = mensajes(self.informes[1].errores)

    def test_exige_el_bloque_respuesta(self):
        self.assertIn("falta el bloque 'respuesta:'", self.texto)

    def test_ilegible_vacia_es_en_realidad_no_detectada(self):
        self.assertIn("el estado es 'no_detectada'", self.texto)


class Preguntas(unittest.TestCase):

    def setUp(self):
        self.informes, self.codigo = verificar("manifiesto-valido.md",
                                               "transcripcion-preguntas.md")
        self.texto = mensajes(self.informes[1].errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_exige_un_bloque_por_cada_pregunta_de_la_rubrica(self):
        self.assertIn("P3 la rúbrica tiene esta pregunta", self.texto)

    def test_rechaza_una_pregunta_que_no_esta_en_la_rubrica(self):
        self.assertIn("P9 no es una pregunta de la rúbrica", self.texto)

    def test_enumera_las_preguntas_reales(self):
        self.assertIn("P1, P2, P3", self.texto)

    def test_rechaza_un_bloque_repetido(self):
        self.assertIn("el bloque está repetido", self.texto)


class Cabecera(unittest.TestCase):

    def setUp(self):
        self.informes, self.codigo = verificar("manifiesto-valido.md",
                                               "transcripcion-cabecera-rota.md")
        self.texto = mensajes(self.informes[1].errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_el_examen_tiene_que_ser_el_de_la_rubrica(self):
        self.assertIn("es del examen 'parcial-2-quimica'", self.texto)

    def test_las_paginas_tienen_que_ser_las_que_le_da_el_manifiesto(self):
        self.assertIn("dice páginas 3-4 y el manifiesto le asigna", self.texto)


class AlumnoAjeno(unittest.TestCase):

    def setUp(self):
        self.informes, self.codigo = verificar("manifiesto-valido.md",
                                               "transcripcion-alumno-ajeno.md")
        self.texto = mensajes(self.informes[1].errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_el_alumno_tiene_que_figurar_en_el_manifiesto(self):
        self.assertIn("'pedro-luna' no figura en el manifiesto", self.texto)

    def test_el_origen_tiene_que_ser_el_del_manifiesto(self):
        self.assertIn("y el manifiesto declara", self.texto)


class Conteo(unittest.TestCase):
    """El conteo entrada/salida de CLAUDE.md, ya en esta etapa."""

    def test_avisa_los_alumnos_del_manifiesto_que_faltan_transcribir(self):
        informes, codigo = verificar("manifiesto-valido.md",
                                     "juan-perez.transcripcion.md")
        self.assertEqual(codigo, 0)
        avisos = mensajes(informes[0].advertencias)
        self.assertIn("falta: maria-gomez", avisos)

    def test_sin_transcripciones_avisa_quienes_no_tienen_archivo(self):
        informes, _ = verificar("manifiesto-roto.md")
        self.assertIn("todavía no tienen transcripción",
                      mensajes(informes[0].advertencias))

    def test_el_conteo_avisa_pero_no_frena(self):
        _, codigo = verificar("manifiesto-valido.md", "juan-perez.transcripcion.md")
        self.assertEqual(codigo, 0)


class RubricaQueNoValida(unittest.TestCase):

    def test_frena_y_manda_al_validador(self):
        # Verificar una transcripción contra una rúbrica rota no significa nada:
        # "hay bloque para todas las preguntas" no prueba nada si faltan preguntas.
        rota = os.path.join(EJEMPLOS, "rota-suma-no-cierra.yaml")
        informes, codigo = verificar("manifiesto-valido.md", rubrica=rota)
        self.assertEqual(codigo, 1)
        self.assertIn("validar-rubrica.py", mensajes(informes[0].errores))


class ArchivosIlegibles(unittest.TestCase):

    def test_manifiesto_con_formato_roto_da_dos_con_numero_de_linea(self):
        informes, codigo = verificar("manifiesto-formato-roto.md")
        self.assertEqual(codigo, 2)
        self.assertIn("línea 9", mensajes(informes[0].errores))

    def test_campo_de_cabecera_desconocido_da_dos(self):
        # 'pagina_totales' tiene forma de campo: no se traga como prosa.
        informes, codigo = verificar("manifiesto-campo-desconocido.md")
        self.assertEqual(codigo, 2)
        self.assertIn("pagina_totales", mensajes(informes[0].errores))

    def test_transcripcion_con_formato_roto_da_dos_con_numero_de_linea(self):
        informes, codigo = verificar("manifiesto-valido.md",
                                     "transcripcion-formato-roto.md")
        self.assertEqual(codigo, 2)
        self.assertIn("línea 8", mensajes(informes[1].errores))

    def test_manifiesto_inexistente_da_dos_sin_traceback(self):
        informes, codigo = verificar("no-existe.md")
        self.assertEqual(codigo, 2)
        self.assertIn("no se pudo leer", mensajes(informes[0].errores))

    def test_rubrica_inexistente_da_dos(self):
        informes, codigo = verificar("manifiesto-valido.md",
                                     rubrica=os.path.join(EJEMPLOS, "no-existe.yaml"))
        self.assertEqual(codigo, 2)


class Parser(unittest.TestCase):

    def test_lee_una_respuesta_de_varios_renglones(self):
        cabecera, bloques = t.parsear_transcripcion(
            "alumno: x\n\n## P1\n\nestado: transcripta\nrespuesta:\n> uno\n> dos\n")
        self.assertEqual(cabecera["alumno"], "x")
        self.assertEqual(bloques[0].respuesta, "uno\ndos")

    def test_una_respuesta_con_un_solo_mayor_esta_vacia(self):
        # Es la forma de no_detectada: el bloque está, el texto no.
        _, bloques = t.parsear_transcripcion(
            "## P1\n\nestado: no_detectada\nrespuesta:\n>\n")
        self.assertEqual(bloques[0].respuesta, "")

    def test_distingue_respuesta_vacia_de_respuesta_ausente(self):
        _, bloques = t.parsear_transcripcion("## P1\n\nestado: transcripta\n")
        self.assertIsNone(bloques[0].respuesta)

    def test_ignora_la_prosa_del_preambulo(self):
        cabecera, alumnos = t.parsear_manifiesto(
            "# Titulo\n\nEsto lo lee el docente: y tiene dos puntos.\n\n"
            "examen: x\n\n## juan-perez\n\npaginas: 1-2\n")
        self.assertEqual(cabecera, {"examen": "x"})
        self.assertEqual(alumnos[0].slug, "juan-perez")

    def test_un_campo_mal_escrito_no_se_traga_como_prosa(self):
        with self.assertRaises(t.ErrorDeParseo):
            t.parsear_manifiesto("orijen: x.pdf\n\n## juan-perez\n\npaginas: 1-2\n")

    def test_rechaza_lo_que_no_entiende_en_vez_de_adivinar(self):
        with self.assertRaises(t.ErrorDeParseo):
            t.parsear_transcripcion("## P1\n\nestado: transcripta\npuntaje: 40\n")


class LineaDeComandos(unittest.TestCase):

    def correr(self, *argumentos):
        proceso = subprocess.Popen(
            [sys.executable, VERIFICADOR] + list(argumentos),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=PROYECTO)
        salida = proceso.communicate()[0].decode("utf-8", "replace")
        return proceso.returncode, salida

    def caso(self, *nombres):
        return [RUBRICA] + [archivo(n) for n in nombres] + ["--examenes", EXAMENES]

    def test_exit_cero_en_transcripcion_valida(self):
        codigo, salida = self.correr(*self.caso("manifiesto-valido.md",
                                                "juan-perez.transcripcion.md"))
        self.assertEqual(codigo, 0, salida)
        self.assertIn("APROBADA", salida)

    def test_exit_uno_con_errores(self):
        codigo, salida = self.correr(*self.caso("manifiesto-valido.md",
                                                "transcripcion-estados-rotos.md"))
        self.assertEqual(codigo, 1)
        self.assertIn("RECHAZADA", salida)

    def test_exit_dos_con_formato_roto(self):
        codigo, _ = self.correr(*self.caso("manifiesto-formato-roto.md"))
        self.assertEqual(codigo, 2)

    def test_salida_json(self):
        codigo, salida = self.correr(*(self.caso("manifiesto-valido.md",
                                                 "maria-gomez.transcripcion.md")
                                       + ["--json"]))
        self.assertEqual(codigo, 0, salida)
        informes = json.loads(salida)
        self.assertEqual(len(informes), 2)
        self.assertTrue(all(i["valida"] for i in informes))
        self.assertEqual(len(informes[1]["advertencias"]), 2)

    def test_nunca_imprime_traceback(self):
        for argumentos in (self.caso("manifiesto-formato-roto.md"),
                           self.caso("no-existe.md"),
                           self.caso("manifiesto-valido.md",
                                     "transcripcion-formato-roto.md")):
            codigo, salida = self.correr(*argumentos)
            self.assertNotIn("Traceback", salida)
            self.assertEqual(codigo, 2, salida)


if __name__ == "__main__":
    unittest.main(verbosity=1)
