#!/usr/bin/env python3
"""Pruebas de calibrar-rubrica.py. Solo stdlib: python3 .claude/scripts/probar-calibrador.py

Cada prueba toma una calibración de ejemplos/calibracion/ y comprueba que el
script atrape exactamente el problema que ese archivo fue escrito para tener. Si
una regla se rompe, cae la prueba de esa regla y no las demás.

La prueba más importante es NoFiltrarElNivelEsperado: si `preparar` deja escapar
qué nivel esperaba el docente, el calificador deja de ser ciego y toda la
calibración se vuelve teatro.
"""

import importlib.util
import json
import os
import subprocess
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
CALIBRADOR = os.path.join(AQUI, "calibrar-rubrica.py")
EJEMPLOS = os.path.join(AQUI, "ejemplos")
RUBRICA = os.path.join(EJEMPLOS, "valida.yaml")


def _cargar_modulo():
    """Importa el calibrador pese al guion del nombre de archivo."""
    spec = importlib.util.spec_from_file_location("calibrar_rubrica", CALIBRADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


c = _cargar_modulo()


def calibracion(nombre):
    return os.path.join(EJEMPLOS, "calibracion", "calibracion-%s.md" % nombre)


def comparar(nombre, rubrica=RUBRICA):
    informe, tabla, codigo = c.comparar(rubrica, calibracion(nombre))
    return informe, tabla, codigo


def preparar(nombre, rubrica=RUBRICA):
    return c.preparar(rubrica, calibracion(nombre))


def mensajes(items):
    return " | ".join("%s %s" % (i["donde"], i["mensaje"]) for i in items)


class CalibracionValida(unittest.TestCase):

    def setUp(self):
        self.informe, self.tabla, self.codigo = comparar("valida")

    def test_pasa_sin_errores_ni_advertencias(self):
        self.assertEqual(self.codigo, 0, mensajes(self.informe.errores))
        self.assertEqual(self.informe.errores, [])
        self.assertEqual(self.informe.advertencias, [], mensajes(self.informe.advertencias))

    def test_la_tabla_muestra_los_diez_pilotos(self):
        # Dos preguntas abiertas de cinco niveles: un piloto por descriptor.
        self.assertEqual(self.tabla.count("coincide"), 10)

    def test_no_se_calibra_la_pregunta_cerrada(self):
        # P3 es selección múltiple: no tiene pilotos y eso no es un aviso.
        self.assertNotIn("P3", self.tabla)
        self.assertNotIn("P3", mensajes(self.informe.advertencias))


class Desacuerdo(unittest.TestCase):
    """El caso que justifica todo el script: el descriptor no discrimina."""

    def setUp(self):
        self.informe, self.tabla, self.codigo = comparar("desacuerdo")
        self.texto = mensajes(self.informe.errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_nombra_el_nivel_esperado_y_el_asignado(self):
        self.assertIn("el docente esperaba 'parcial' y el calificador ciego asignó "
                      "'no_logrado'", self.texto)

    def test_dudoso_tambien_es_calibracion_fallida(self):
        self.assertIn("P2 · piloto 5", self.texto)
        self.assertIn("no pudo elegir entre dos niveles", self.texto)

    def test_la_tabla_marca_los_dos_veredictos(self):
        self.assertIn("NO COINCIDE", self.tabla)
        self.assertIn("DUDOSO", self.tabla)


class Citas(unittest.TestCase):

    def test_cita_que_no_esta_en_la_respuesta_es_error(self):
        informe, _, codigo = comparar("cita-inventada")
        self.assertEqual(codigo, 1)
        self.assertIn("no aparece literal en la respuesta piloto", mensajes(informe.errores))

    def test_cita_literal_no_se_reporta(self):
        informe, _, _ = comparar("valida")
        self.assertNotIn("cita", mensajes(informe.errores))

    def test_falta_de_cita_es_error(self):
        informe, _, codigo = comparar("sin-asignar")
        self.assertEqual(codigo, 1)
        # Sin 'asignado' ni siquiera se llega a mirar la cita: primero falta lo otro.
        self.assertIn("la calificación ciega no se corrió", mensajes(informe.errores))

    def test_la_cita_se_compara_ignorando_los_saltos_de_linea(self):
        # La respuesta viene partida en renglones '> '; la cita, en uno solo.
        informe, _, codigo = comparar("valida")
        self.assertEqual(codigo, 0, mensajes(informe.errores))


class Cobertura(unittest.TestCase):

    def setUp(self):
        self.informe, _, self.codigo = comparar("cobertura-parcial")
        self.texto = mensajes(self.informe.errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_exige_un_piloto_por_nivel(self):
        self.assertIn("tiene 2 piloto(s); la calibración exige 5", self.texto)

    def test_rechaza_dos_pilotos_para_el_mismo_nivel(self):
        self.assertIn("hay dos pilotos esperando el nivel 'logrado'", self.texto)

    def test_pregunta_sin_pilotos_avisa_pero_no_frena(self):
        informe, _, codigo = comparar("sin-pilotos")
        self.assertEqual(codigo, 0, mensajes(informe.errores))
        self.assertIn("P2 sin calibrar", mensajes(informe.advertencias))


class PilotosQueExige(unittest.TestCase):
    """El número sale de la rúbrica, no de una constante del calibrador.

    Antes había un 3 acá y otro 3 en validar-rubrica.py, independientes. Con 5
    niveles en las abiertas y 3 en las cerradas, cualquier constante local vuelve
    a desincronizarse en el próximo cambio de escala.
    """

    def test_es_la_cantidad_de_niveles_de_esa_pregunta(self):
        for cantidad in (3, 5, 7):
            pregunta = {"niveles": [{"nombre": "n%d" % i} for i in range(cantidad)]}
            self.assertEqual(c.pilotos_que_exige(pregunta), cantidad)

    def test_la_rubrica_de_referencia_pide_cinco_en_las_abiertas(self):
        rubrica = c.cargar_rubrica_validada(RUBRICA, c.InformeCalibracion(RUBRICA))
        for _, pregunta in c.preguntas_de(rubrica):
            if c.es_abierta(pregunta):
                self.assertEqual(c.pilotos_que_exige(pregunta), 5)


class NivelesDeLaRubrica(unittest.TestCase):
    """Los nombres de nivel salen del .yaml, no de una lista fija en el script."""

    def setUp(self):
        self.informe, _, self.codigo = comparar("nivel-inexistente")
        self.texto = mensajes(self.informe.errores)

    def test_rechaza_un_esperado_que_no_es_nivel_de_esa_pregunta(self):
        self.assertEqual(self.codigo, 1)
        self.assertIn("'esperado: sobresaliente' no es un nivel de P1", self.texto)

    def test_enumera_los_niveles_reales(self):
        self.assertIn("logrado, casi_logrado, parcial, incipiente, no_logrado", self.texto)

    def test_no_encima_un_error_de_comparacion_redundante(self):
        # Ya se dijo que el nivel no existe; compararlo sería el mismo problema
        # contado dos veces.
        self.assertEqual(len(self.informe.errores), 1, self.texto)

    def test_acepta_los_nombres_de_una_pregunta_cerrada(self):
        # P3 usa correcto/incorrecto/en_blanco y no da error de nivel.
        informe, _, _ = comparar("preguntas-ajenas")
        self.assertNotIn("no es un nivel de P3", mensajes(informe.errores))


class PreguntasAjenas(unittest.TestCase):

    def setUp(self):
        self.informe, _, self.codigo = comparar("preguntas-ajenas")

    def test_piloto_para_una_pregunta_inexistente_es_error(self):
        self.assertEqual(self.codigo, 1)
        self.assertIn("P9 hay pilotos para una pregunta que no está en la rúbrica",
                      mensajes(self.informe.errores))

    def test_piloto_en_pregunta_cerrada_es_solo_aviso(self):
        self.assertIn("P3 es una pregunta de seleccion_multiple",
                      mensajes(self.informe.advertencias))


class Respuestas(unittest.TestCase):

    def setUp(self):
        self.informe, _, self.codigo = comparar("respuesta-repetida")
        self.texto = mensajes(self.informe.errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_dos_pilotos_con_la_misma_respuesta_no_prueban_nada(self):
        self.assertIn("repite palabra por palabra la respuesta de otro piloto", self.texto)

    def test_exige_el_bloque_respuesta(self):
        self.assertIn("no tiene el bloque 'respuesta:'", self.texto)


class RubricaQueNoValida(unittest.TestCase):
    """Calibrar va después de validar: sin niveles no hay contra qué comparar."""

    def test_frena_y_manda_al_validador(self):
        informe, _, codigo = comparar("valida", rubrica=os.path.join(EJEMPLOS, "rota-niveles.yaml"))
        self.assertEqual(codigo, 1)
        self.assertIn("no pasa validar-rubrica.py", mensajes(informe.errores))


class ArchivosIlegibles(unittest.TestCase):

    def test_formato_roto_da_dos_con_numero_de_linea(self):
        informe, _, codigo = comparar("formato-roto")
        self.assertEqual(codigo, 2)
        self.assertIn("línea 7", mensajes(informe.errores))

    def test_archivo_inexistente_da_dos_sin_traceback(self):
        informe, _, codigo = c.comparar(RUBRICA, calibracion("no-existe"))
        self.assertEqual(codigo, 2)
        self.assertIn("no se pudo leer el archivo", mensajes(informe.errores))

    def test_rubrica_inexistente_da_dos(self):
        _, _, codigo = c.comparar(os.path.join(EJEMPLOS, "no-existe.yaml"), calibracion("valida"))
        self.assertEqual(codigo, 2)


class Parser(unittest.TestCase):
    """El formato es estricto a propósito: ante lo que no entiende, corta."""

    def test_lee_una_respuesta_de_varios_renglones(self):
        pilotos = c.parsear_calibracion(
            "## P1 · piloto 1\n\nesperado: logrado\n\nrespuesta:\n> uno\n> dos\n")
        self.assertEqual(len(pilotos), 1)
        self.assertEqual(pilotos[0].respuesta, "uno\ndos")
        self.assertEqual(pilotos[0].esperado, "logrado")

    def test_ignora_el_preambulo_para_el_docente(self):
        pilotos = c.parsear_calibracion(
            "# Calibración\n\nTexto libre que explica el archivo.\n\n"
            "## P1 · piloto 1\n\nesperado: logrado\n")
        self.assertEqual(len(pilotos), 1)

    def test_saca_las_comillas_de_la_cita(self):
        pilotos = c.parsear_calibracion('## P1 · piloto 1\n\ncita: "algo: con dos puntos"\n')
        self.assertEqual(pilotos[0].cita, "algo: con dos puntos")

    def test_rechaza_lo_que_no_entiende_en_vez_de_adivinar(self):
        casos = (
            ("## P1 piloto 1\n", "encabezado de piloto mal formado"),
            ("## P1 · piloto 1\nnivel: logrado\n", "se esperaba"),
            ("## P1 · piloto 1\nesperado: a\nesperado: b\n", "repetido"),
            ("## P1 · piloto 1\nrespuesta:\n> a\n\nrespuesta:\n> b\n", "'respuesta' repetida"),
        )
        for texto, esperado in casos:
            with self.assertRaises(c.ErrorDeParseo) as ctx:
                c.parsear_calibracion(texto)
            self.assertIn(esperado, str(ctx.exception), texto)


class NoFiltrarElNivelEsperado(unittest.TestCase):
    """Si el brief deja ver qué esperaba el docente, el ciego no es ciego."""

    def setUp(self):
        self.informe, self.brief, self.codigo = preparar("valida")
        self.serializado = json.dumps(self.brief, ensure_ascii=False)

    def test_prepara_sin_errores(self):
        self.assertEqual(self.codigo, 0, mensajes(self.informe.errores))

    def test_el_brief_no_menciona_el_nivel_esperado(self):
        self.assertNotIn("esperado", self.serializado)

    def test_las_respuestas_no_llevan_ninguna_etiqueta_de_nivel(self):
        for pregunta in self.brief["preguntas"]:
            for respuesta in pregunta["respuestas"]:
                self.assertEqual(sorted(respuesta.keys()), ["id", "texto"])

    def test_el_brief_lleva_la_rubrica_completa_de_la_pregunta(self):
        p1 = self.brief["preguntas"][0]
        self.assertEqual(p1["id"], "P1")
        self.assertEqual(len(p1["niveles"]), 5)
        self.assertIn("fosforilación oxidativa", p1["niveles"][0]["descriptor"])
        self.assertTrue(p1["respuesta_modelo"])
        self.assertEqual(p1["penalizaciones"],
                         ["Afirma que la mitocondria realiza fotosíntesis: -5"])


class Barajado(unittest.TestCase):

    def setUp(self):
        _, self.brief, _ = preparar("valida")
        self.pilotos = c.leer_calibracion(calibracion("valida"))

    def _textos(self, brief, identificador):
        for pregunta in brief["preguntas"]:
            if pregunta["id"] == identificador:
                return [r["texto"] for r in pregunta["respuestas"]]
        return []

    def test_es_determinista_entre_corridas(self):
        _, otro, _ = preparar("valida")
        self.assertEqual(self._textos(self.brief, "P1"), self._textos(otro, "P1"))

    def test_no_conserva_el_orden_del_archivo(self):
        # En el archivo los pilotos van de mayor a menor nivel; si el brief
        # respetara ese orden, el ciego lo deduciría sin leer nada.
        del_archivo = [c._espacios(p.respuesta)
                       for p in self.pilotos if p.pregunta == "P1"]
        self.assertNotEqual(self._textos(self.brief, "P1"), del_archivo)

    def test_no_pierde_ni_duplica_respuestas(self):
        del_archivo = sorted(c._espacios(p.respuesta)
                             for p in self.pilotos if p.pregunta == "P1")
        self.assertEqual(sorted(self._textos(self.brief, "P1")), del_archivo)

    def test_los_identificadores_son_correlativos(self):
        self.assertEqual([r["id"] for r in self.brief["preguntas"][0]["respuestas"]],
                         ["P1-a", "P1-b", "P1-c", "P1-d", "P1-e"])


class Preparar(unittest.TestCase):

    def test_no_incluye_la_pregunta_cerrada(self):
        _, brief, _ = preparar("valida")
        self.assertEqual([p["id"] for p in brief["preguntas"]], ["P1", "P2"])

    def test_no_incluye_preguntas_sin_pilotos(self):
        informe, brief, codigo = preparar("sin-pilotos")
        self.assertEqual(codigo, 0)
        self.assertEqual([p["id"] for p in brief["preguntas"]], ["P1"])
        self.assertIn("P2 sin calibrar", mensajes(informe.advertencias))

    def test_funciona_sin_asignaciones_todavia(self):
        # Es el estado normal: el docente cargó los pilotos y el ciego no corrió.
        _, brief, codigo = preparar("sin-asignar")
        self.assertEqual(codigo, 0)
        self.assertEqual(len(brief["preguntas"]), 2)

    def test_frena_si_la_estructura_esta_mal(self):
        informe, brief, codigo = preparar("cobertura-parcial")
        self.assertEqual(codigo, 1)
        self.assertIsNone(brief)
        self.assertTrue(informe.errores)


class LineaDeComandos(unittest.TestCase):

    def _correr(self, *args):
        proceso = subprocess.Popen(
            [sys.executable, CALIBRADOR] + list(args),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        salida, error = proceso.communicate()
        return proceso.returncode, salida.decode("utf-8"), error.decode("utf-8")

    def test_exit_cero_en_calibracion_valida(self):
        codigo, salida, _ = self._correr("comparar", RUBRICA, calibracion("valida"))
        self.assertEqual(codigo, 0)
        self.assertIn("calibración APROBADA", salida)

    def test_exit_uno_en_desacuerdo(self):
        codigo, salida, _ = self._correr("comparar", RUBRICA, calibracion("desacuerdo"))
        self.assertEqual(codigo, 1)
        self.assertIn("calibración RECHAZADA", salida)

    def test_salida_json_de_comparar(self):
        codigo, salida, _ = self._correr("comparar", "--json", RUBRICA,
                                         calibracion("cita-inventada"))
        datos = json.loads(salida)
        self.assertEqual(codigo, 1)
        self.assertFalse(datos["valida"])
        self.assertEqual(len(datos["errores"]), 1)

    def test_salida_json_de_preparar(self):
        codigo, salida, _ = self._correr("preparar", "--json", RUBRICA, calibracion("valida"))
        datos = json.loads(salida)
        self.assertEqual(codigo, 0)
        self.assertEqual(len(datos["brief"]["preguntas"]), 2)
        self.assertNotIn("esperado", salida)

    def test_sin_subcomando_muestra_la_ayuda(self):
        codigo, salida, _ = self._correr()
        self.assertEqual(codigo, 2)
        self.assertIn("preparar", salida)

    def test_nunca_imprime_traceback(self):
        for archivo in (calibracion("formato-roto"), calibracion("no-existe")):
            for comando in ("preparar", "comparar"):
                codigo, salida, error = self._correr(comando, RUBRICA, archivo)
                self.assertEqual(codigo, 2, archivo)
                self.assertNotIn("Traceback", error + salida, archivo)


if __name__ == "__main__":
    unittest.main(verbosity=2)
