#!/usr/bin/env python3
"""Pruebas de validar-rubrica.py. Solo stdlib: python3 .claude/scripts/probar-validador.py

Cada prueba toma una rúbrica de ejemplos/ y comprueba que el validador atrape
exactamente el error que ese archivo fue escrito para tener. Si una regla se
rompe, cae la prueba de esa regla y no las demás.
"""

import importlib.util
import os
import subprocess
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
VALIDADOR = os.path.join(AQUI, "validar-rubrica.py")
EJEMPLOS = os.path.join(AQUI, "ejemplos")


def _cargar_modulo():
    """Importa el validador pese al guion del nombre de archivo."""
    spec = importlib.util.spec_from_file_location("validar_rubrica", VALIDADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


v = _cargar_modulo()


def ejemplo(nombre):
    return os.path.join(EJEMPLOS, nombre)


def revisar(nombre, mini=False):
    return v.revisar(ejemplo(nombre), forzar_mini_parser=mini)


def mensajes(items):
    return " | ".join("%s %s" % (i["donde"], i["mensaje"]) for i in items)


class RubricaValida(unittest.TestCase):

    def test_pasa_sin_errores_ni_advertencias(self):
        informe, codigo = revisar("valida.yaml")
        self.assertEqual(codigo, 0, mensajes(informe.errores))
        self.assertEqual(informe.errores, [])
        self.assertEqual(informe.advertencias, [], mensajes(informe.advertencias))

    def test_dos_niveles_en_cero_no_son_advertencia(self):
        # "incorrecto" y "en blanco" valen 0 en P3: es la forma normal de una
        # pregunta cerrada, no un descuido.
        informe, _ = revisar("valida.yaml")
        self.assertNotIn("valen", mensajes(informe.advertencias))


class SumaDelExamen(unittest.TestCase):

    def test_suma_que_no_cierra_es_error(self):
        informe, codigo = revisar("rota-suma-no-cierra.yaml")
        self.assertEqual(codigo, 1)
        self.assertIn("Σ 'puntaje_maximo' de las preguntas = 90", mensajes(informe.errores))


class CamposObligatorios(unittest.TestCase):

    def setUp(self):
        self.informe, self.codigo = revisar("rota-campos-faltantes.yaml")
        self.texto = mensajes(self.informe.errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_detecta_cada_campo_faltante(self):
        for campo in ("respuesta_modelo", "enunciado", "penalizaciones"):
            self.assertIn("falta el campo obligatorio '%s'" % campo, self.texto)

    def test_detecta_categoria_fuera_del_enum(self):
        self.assertIn("categoría 'opinion' fuera del enum", self.texto)

    def test_detecta_id_repetido(self):
        self.assertIn("el 'id' está repetido", self.texto)


class Niveles(unittest.TestCase):

    def setUp(self):
        self.informe, self.codigo = revisar("rota-niveles.yaml")
        self.texto = mensajes(self.informe.errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_exige_los_cinco_niveles_de_una_abierta(self):
        self.assertIn("tiene 4 nivel(es); una pregunta de desarrollo exige exactamente 5",
                      self.texto)

    def test_rechaza_nombres_repetidos(self):
        self.assertIn("hay dos niveles llamados 'parcial'", self.texto)

    def test_nivel_mas_alto_debe_valer_el_maximo_de_la_pregunta(self):
        self.assertIn("el nivel más alto vale 15 pts pero el 'puntaje_maximo' de la pregunta es 30",
                      self.texto)


class Escala(unittest.TestCase):
    """La cantidad de niveles la fija la categoría, no una constante única."""

    def setUp(self):
        self.informe, self.codigo = revisar("rota-escala.yaml")
        self.errores = mensajes(self.informe.errores)
        self.avisos = mensajes(self.informe.advertencias)

    def test_una_cerrada_no_admite_cinco_niveles(self):
        self.assertEqual(self.codigo, 1)
        self.assertIn("tiene 5 nivel(es); una pregunta de verdadero_falso exige exactamente 3",
                      self.errores)

    def test_dos_niveles_en_cero_si_son_aviso_en_una_abierta(self):
        # En P3 de valida.yaml dos ceros son normales porque es cerrada; acá no.
        self.assertIn("tiene 2 niveles en 0 pts", self.avisos)

    def test_avisa_si_la_escala_no_baja(self):
        self.assertIn("no están ordenados de mayor a menor puntaje", self.avisos)

    def test_las_dos_categorias_de_razonamiento_son_validas(self):
        for categoria in ("razonamiento_critico", "razonamiento_matematico"):
            self.assertIn(categoria, v.CATEGORIAS)
            self.assertIn(categoria, v.CATEGORIAS_ABIERTAS)
            self.assertEqual(v.NIVELES_POR_CATEGORIA[categoria], 5)

    def test_sin_categoria_valida_no_se_reclama_la_cantidad(self):
        # P2 de ese archivo tiene categoría 'opinion' y 3 niveles: cuántos
        # niveles le tocan es indecidible, y el enum ya se reportó. Inventar un
        # segundo error sobre el mismo problema sería ruido.
        informe, _ = revisar("rota-campos-faltantes.yaml")
        self.assertNotIn("nivel(es)", mensajes(informe.errores))


class Descriptores(unittest.TestCase):

    def setUp(self):
        self.informe, self.codigo = revisar("rota-descriptores-vagos.yaml")
        self.errores = mensajes(self.informe.errores)
        self.avisos = mensajes(self.informe.advertencias)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_frase_vaga_sola_es_error(self):
        self.assertIn("descriptor vago sin conducta observable", self.errores)
        self.assertIn("Demuestra comprensión del tema.", self.errores)

    def test_descriptor_corto_en_pregunta_abierta_es_error(self):
        self.assertIn("descriptor demasiado corto para ser observable", self.errores)

    def test_frase_vetada_con_contenido_observable_es_solo_aviso(self):
        # "Relaciona correctamente el aumento de temperatura con un aumento de
        # la evaporación del océano." dice correctamente, pero además dice qué
        # tiene que hacer el alumno.
        self.assertIn('contiene "correctamente"', self.avisos)
        self.assertNotIn("aumento de la evaporación", self.errores)

    def test_descriptor_corto_pasa_en_pregunta_cerrada(self):
        # "Marca la opción b." en P3 de valida.yaml no da error.
        informe, codigo = revisar("valida.yaml")
        self.assertEqual(codigo, 0)


class Penalizaciones(unittest.TestCase):

    def setUp(self):
        self.informe, self.codigo = revisar("rota-penalizaciones.yaml")

    def test_exige_puntaje_numerico(self):
        self.assertEqual(self.codigo, 1)
        self.assertIn("penalización sin puntaje numérico explícito", mensajes(self.informe.errores))
        self.assertIn("Errores de ortografía", mensajes(self.informe.errores))

    def test_penalizacion_con_puntaje_no_se_reporta(self):
        self.assertNotIn("Confunde masa con peso", mensajes(self.informe.errores))

    def test_avisa_si_superan_el_puntaje_de_la_pregunta(self):
        self.assertIn("las penalizaciones suman -35", mensajes(self.informe.advertencias))


class ArchivosIlegibles(unittest.TestCase):

    def test_yaml_mal_formado_da_dos_con_numero_de_linea(self):
        informe, codigo = revisar("rota-yaml-invalido.yaml")
        self.assertEqual(codigo, 2)
        self.assertIn("línea 8", mensajes(informe.errores))
        self.assertIn("tabulador", mensajes(informe.errores))

    def test_archivo_inexistente_da_dos_sin_traceback(self):
        informe, codigo = v.revisar(ejemplo("no-existe.yaml"))
        self.assertEqual(codigo, 2)
        self.assertIn("no se pudo leer el archivo", mensajes(informe.errores))


class MiniParser(unittest.TestCase):
    """El fallback tiene que dar el mismo resultado que PyYAML, no uno parecido."""

    ARCHIVOS = (
        "valida.yaml",
        "rota-suma-no-cierra.yaml",
        "rota-campos-faltantes.yaml",
        "rota-niveles.yaml",
        "rota-descriptores-vagos.yaml",
        "rota-penalizaciones.yaml",
    )

    def test_mismo_veredicto_que_el_camino_normal(self):
        for nombre in self.ARCHIVOS:
            con_mini, codigo_mini = revisar(nombre, mini=True)
            normal, codigo_normal = revisar(nombre, mini=False)
            self.assertEqual(codigo_mini, codigo_normal, nombre)
            self.assertEqual(mensajes(con_mini.errores), mensajes(normal.errores), nombre)

    def test_misma_estructura_que_pyyaml(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML no está instalado; se ejercita solo el mini-parser")
        for nombre in self.ARCHIVOS:
            texto = open(ejemplo(nombre), encoding="utf-8").read()
            self.assertEqual(v.parsear_rubrica(texto), yaml.safe_load(texto), nombre)

    def test_rechaza_lo_que_no_entiende_en_vez_de_adivinar(self):
        casos = (
            ("examen: x\npreguntas: [{id: P1}]\n", "no soportado"),
            ("examen: &ancla x\n", "anclas"),
            ("enunciado: |\n  varias lineas\n", "multilínea"),
            ("examen: x\nexamen: y\n", "repetido"),
        )
        for texto, esperado in casos:
            with self.assertRaises(v.ErrorDeParseo) as ctx:
                v.parsear_rubrica(texto)
            self.assertIn(esperado, str(ctx.exception), texto)

    def test_acepta_lista_vacia_en_linea(self):
        # 'penalizaciones: []' es la forma que pide la regla para "si no hay".
        self.assertEqual(v.parsear_rubrica("penalizaciones: []\n"), {"penalizaciones": []})


class LineaDeComandos(unittest.TestCase):

    def _correr(self, *args):
        proceso = subprocess.Popen(
            [sys.executable, VALIDADOR] + list(args),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        salida, error = proceso.communicate()
        return proceso.returncode, salida.decode("utf-8"), error.decode("utf-8")

    def test_exit_cero_en_rubrica_valida(self):
        codigo, salida, _ = self._correr(ejemplo("valida.yaml"))
        self.assertEqual(codigo, 0)
        self.assertIn("APROBADA", salida)

    def test_exit_uno_en_rubrica_rota(self):
        codigo, salida, _ = self._correr(ejemplo("rota-niveles.yaml"))
        self.assertEqual(codigo, 1)
        self.assertIn("RECHAZADA", salida)

    def test_varios_archivos_devuelven_el_peor_codigo(self):
        codigo, salida, _ = self._correr(ejemplo("valida.yaml"), ejemplo("rota-niveles.yaml"))
        self.assertEqual(codigo, 1)
        self.assertIn("APROBADA", salida)
        self.assertIn("RECHAZADA", salida)

    def test_salida_json(self):
        import json
        codigo, salida, _ = self._correr("--json", ejemplo("rota-suma-no-cierra.yaml"))
        datos = json.loads(salida)
        self.assertEqual(codigo, 1)
        self.assertFalse(datos[0]["valida"])
        self.assertEqual(len(datos[0]["errores"]), 1)

    def test_nunca_imprime_traceback(self):
        for archivo in ("rota-yaml-invalido.yaml", "no-existe.yaml"):
            codigo, salida, error = self._correr(ejemplo(archivo))
            self.assertEqual(codigo, 2, archivo)
            self.assertNotIn("Traceback", error + salida, archivo)


if __name__ == "__main__":
    unittest.main(verbosity=2)
