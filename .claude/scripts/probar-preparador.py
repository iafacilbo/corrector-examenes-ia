#!/usr/bin/env python3
"""Pruebas de preparar-rubrica.py. Solo stdlib: python3 .claude/scripts/probar-preparador.py

La prueba más importante es `Aprobacion`: si 'volcar' escribe el .yaml con una
sola pregunta sin aprobar, el borrador automático deja de ser una propuesta y
pasa a ser un default silencioso, que es exactamente lo que la rúbrica no puede
tener. Todo lo demás de este archivo es forma; eso es la garantía.
"""

import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
PREPARADOR = os.path.join(AQUI, "preparar-rubrica.py")
VALIDADOR = os.path.join(AQUI, "validar-rubrica.py")
EJEMPLOS = os.path.join(AQUI, "ejemplos")
BORRADORES = os.path.join(EJEMPLOS, "borrador")


def _cargar(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


p = _cargar("preparar_rubrica", PREPARADOR)
v = _cargar("validar_rubrica", VALIDADOR)


def borrador(nombre):
    return os.path.join(BORRADORES, "borrador-%s.md" % nombre)


def revisar(nombre):
    return p.revisar(borrador(nombre))


def mensajes(items):
    return " | ".join("%s %s" % (i["donde"], i["mensaje"]) for i in items)


def volcar(nombre):
    """Vuelca a un archivo temporal. Devuelve (informe, codigo, texto o None)."""
    destino = os.path.join(tempfile.mkdtemp(), "salida.yaml")
    informe, codigo = p.volcar(borrador(nombre), destino)
    texto = io.open(destino, encoding="utf-8").read() if os.path.exists(destino) else None
    return informe, codigo, texto


class BorradorValido(unittest.TestCase):

    def setUp(self):
        self.informe, self.codigo, _, _ = revisar("aprobado")

    def test_pasa_sin_errores_ni_advertencias(self):
        self.assertEqual(self.codigo, 0, mensajes(self.informe.errores))
        self.assertEqual(self.informe.errores, [])
        self.assertEqual(self.informe.advertencias, [], mensajes(self.informe.advertencias))

    def test_el_bloque_de_varias_lineas_queda_en_una_sola(self):
        _, _, _, preguntas = revisar("aprobado")
        rubrica = p.como_rubrica({}, preguntas)
        enunciado = rubrica["preguntas"][1]["enunciado"]
        self.assertNotIn("\n", enunciado)
        self.assertIn("de la piel. ¿Por qué?", enunciado)


class Aprobacion(unittest.TestCase):
    """Nada entra al .yaml sin aprobación explícita pregunta por pregunta."""

    def test_sin_aprobar_no_se_escribe_nada(self):
        informe, codigo, texto = volcar("sin-aprobar")
        self.assertEqual(codigo, 1)
        self.assertIsNone(texto, "escribió el .yaml con una pregunta sin aprobar")

    def test_nombra_las_preguntas_que_faltan(self):
        informe, _, _ = volcar("sin-aprobar")
        self.assertIn("no se vuelca: P2 sin aprobar", mensajes(informe.errores))

    def test_sin_aprobar_igual_verifica(self):
        # Un borrador recién escrito está entero en 'no'. Eso no es un error:
        # es el estado normal antes de que el docente lo lea.
        informe, codigo, _, _ = revisar("sin-aprobar")
        self.assertEqual(codigo, 0)
        self.assertIn("P2 sin aprobar: el docente todavía no la revisó",
                      mensajes(informe.advertencias))

    def test_aprobado_solo_acepta_si_o_no(self):
        pregunta = p.PreguntaBorrador("P1", 1)
        pregunta.campos["aprobado"] = "casi"
        pregunta.sin_penalizaciones = True
        informe = p.InformeBorrador("x")
        p.validar_borrador({"examen": "x", "puntaje_maximo": "10"}, [pregunta], informe)
        self.assertIn("'aprobado: casi' no es 'si' ni 'no'", mensajes(informe.errores))


class YamlEmitido(unittest.TestCase):

    def setUp(self):
        self.informe, self.codigo, self.texto = volcar("aprobado")

    def test_se_escribe(self):
        self.assertEqual(self.codigo, 0, mensajes(self.informe.errores))
        self.assertIsNotNone(self.texto)

    def test_lo_lee_el_mini_parser(self):
        # Es la razón de que el enunciado se una en una sola línea: el
        # mini-parser no soporta bloques '|', y un borrador generado no puede
        # terminar rompiendo el parseo del validador.
        datos = v.parsear_rubrica(self.texto)
        self.assertEqual(len(datos["preguntas"]), 3)

    def test_pasa_el_validador_sin_observaciones(self):
        destino = os.path.join(tempfile.mkdtemp(), "salida.yaml")
        io.open(destino, "w", encoding="utf-8").write(self.texto)
        informe, codigo = v.revisar(destino)
        self.assertEqual(codigo, 0, mensajes(informe.errores))
        self.assertEqual(informe.advertencias, [], mensajes(informe.advertencias))

    def test_no_usa_nada_fuera_del_subconjunto(self):
        self.assertNotIn("\t", self.texto)
        for prohibido in (": |", ": >", ": {", ": &", ": *"):
            self.assertNotIn(prohibido, self.texto)

    def test_las_penalizaciones_vacias_van_como_lista_vacia(self):
        self.assertIn("penalizaciones: []", self.texto)

    def test_escapa_las_comillas_del_texto(self):
        self.assertEqual(p._escalar('dijo "hola"'), '"dijo \\"hola\\""')
        self.assertEqual(v.parsear_rubrica("x: %s" % p._escalar('dijo "hola"')),
                         {"x": 'dijo "hola"'})


class Huecos(unittest.TestCase):

    def setUp(self):
        self.informe, self.codigo, _, _ = revisar("con-huecos")
        self.texto = mensajes(self.informe.errores)

    def test_rechaza(self):
        self.assertEqual(self.codigo, 1)

    def test_nombra_el_hueco_del_descriptor(self):
        self.assertIn("{el concepto central}", self.texto)

    def test_tambien_mira_la_respuesta_modelo(self):
        self.assertIn("P1 · respuesta_modelo quedó un hueco", self.texto)


class Ilegible(unittest.TestCase):
    """Una página que no se leyó deja el enunciado vacío, no inventado."""

    def test_el_enunciado_vacio_es_error(self):
        informe, codigo, _, _ = revisar("ilegible")
        self.assertEqual(codigo, 1)
        self.assertIn("el campo 'enunciado' está vacío", mensajes(informe.errores))


class ReglasDeLaRubrica(unittest.TestCase):
    """El borrador corre el mismo validador: una regla se escribe una sola vez."""

    def test_la_cantidad_de_niveles_la_exige_la_categoria(self):
        _, _, cabecera, preguntas = revisar("aprobado")
        preguntas[0].niveles.pop()
        informe = p.InformeBorrador("x")
        v.validar(p.como_rubrica(cabecera, preguntas), informe)
        self.assertIn("tiene 4 nivel(es); una pregunta de desarrollo exige exactamente 5",
                      mensajes(informe.errores))

    def test_la_suma_del_examen_se_verifica_igual(self):
        _, _, cabecera, preguntas = revisar("aprobado")
        preguntas[0].campos["puntaje_maximo"] = "30"
        preguntas[0].niveles[0] = ("logrado", "30", preguntas[0].niveles[0][2])
        informe = p.InformeBorrador("x")
        v.validar(p.como_rubrica(cabecera, preguntas), informe)
        self.assertIn("Σ 'puntaje_maximo' de las preguntas = 90", mensajes(informe.errores))


class ArchivosIlegibles(unittest.TestCase):

    def test_formato_roto_da_dos_con_numero_de_linea(self):
        informe, codigo, _, _ = revisar("formato-roto")
        self.assertEqual(codigo, 2)
        self.assertIn("línea 12", mensajes(informe.errores))

    def test_archivo_inexistente_da_dos_sin_traceback(self):
        informe, codigo, _, _ = p.revisar(borrador("no-existe"))
        self.assertEqual(codigo, 2)
        self.assertIn("no se pudo leer el archivo", mensajes(informe.errores))


class Banco(unittest.TestCase):

    def setUp(self):
        self.banco = p.cargar_banco()

    def test_todas_las_categorias_abiertas_tienen_plantillas_generales(self):
        for categoria in v.CATEGORIAS_ABIERTAS:
            self.assertIsNotNone(p.plantillas_de(self.banco, "cualquiera", categoria),
                                 "falta el fallback general de %s" % categoria)

    def test_cada_bloque_trae_un_nivel_por_cada_uno_que_exige_la_categoria(self):
        for (materia, categoria), bloque in self.banco.items():
            self.assertEqual(len(bloque["niveles"]),
                             v.NIVELES_POR_CATEGORIA[categoria],
                             "%s · %s" % (materia, categoria))

    def test_cada_bloque_declara_su_eje(self):
        for clave, bloque in self.banco.items():
            self.assertTrue(bloque["eje"], "%s · %s sin eje" % clave)

    def test_toda_plantilla_pasa_el_chequeo_de_descriptores(self):
        # Sin esto el banco generaría descriptores que el validador rechaza:
        # rúbricas plausibles y rotas más rápido de lo que el docente las detecta.
        for (materia, categoria), bloque in self.banco.items():
            for nombre, plantilla in bloque["niveles"]:
                sin_huecos = p.HUECO.sub(" ", plantilla)
                informe = p.InformeBorrador("banco")
                v._validar_descriptor(sin_huecos, categoria, "%s · %s · %s"
                                      % (materia, categoria, nombre), informe)
                self.assertEqual(informe.errores, [], mensajes(informe.errores))

    def test_los_nombres_de_nivel_son_los_mismos_en_todo_el_banco(self):
        esperados = {5: ["logrado", "casi_logrado", "parcial", "incipiente", "no_logrado"]}
        for clave, bloque in self.banco.items():
            nombres = [n for n, _ in bloque["niveles"]]
            self.assertEqual(nombres, esperados[len(nombres)], "%s · %s" % clave)


class LineaDeComandos(unittest.TestCase):

    def correr(self, *argumentos):
        proceso = subprocess.Popen([sys.executable, PREPARADOR] + list(argumentos),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        salida, error = proceso.communicate()
        return proceso.returncode, salida.decode("utf-8"), error.decode("utf-8")

    def test_verificar_valido_da_cero(self):
        codigo, salida, _ = self.correr("verificar", borrador("aprobado"))
        self.assertEqual(codigo, 0)
        self.assertIn("borrador LISTO", salida)

    def test_volcar_sin_aprobar_da_uno(self):
        destino = os.path.join(tempfile.mkdtemp(), "salida.yaml")
        codigo, salida, _ = self.correr("volcar", borrador("sin-aprobar"), destino)
        self.assertEqual(codigo, 1)
        self.assertIn("borrador NO LISTO", salida)
        self.assertFalse(os.path.exists(destino))

    def test_json_es_json(self):
        import json
        codigo, salida, _ = self.correr("verificar", borrador("con-huecos"), "--json")
        self.assertEqual(codigo, 1)
        self.assertFalse(json.loads(salida)["valida"])

    def test_plantillas_imprime_el_banco(self):
        codigo, salida, _ = self.correr("plantillas", "matematica", "razonamiento_matematico")
        self.assertEqual(codigo, 0)
        self.assertIn("matematica · razonamiento_matematico", salida)
        self.assertIn("{la expresión o ecuación}", salida)

    def test_plantillas_cae_a_general_cuando_no_hay_materia(self):
        codigo, salida, _ = self.correr("plantillas", "geografia", "desarrollo")
        self.assertEqual(codigo, 0)
        self.assertIn("no hay banco propio de 'geografia'", salida)

    def test_plantillas_de_una_categoria_cerrada_da_dos(self):
        codigo, _, error = self.correr("plantillas", "matematica", "seleccion_multiple")
        self.assertEqual(codigo, 2)
        self.assertIn("No hay plantillas", error)

    def test_sin_subcomando_da_dos_con_la_ayuda(self):
        codigo, salida, _ = self.correr()
        self.assertEqual(codigo, 2)
        self.assertIn("verificar", salida)

    def test_nunca_imprime_traceback(self):
        for argumentos in (("verificar", borrador("formato-roto")),
                           ("verificar", borrador("no-existe")),
                           ("plantillas", "matematica", "inventada")):
            _, salida, error = self.correr(*argumentos)
            self.assertNotIn("Traceback", salida + error)


if __name__ == "__main__":
    unittest.main(verbosity=2)
