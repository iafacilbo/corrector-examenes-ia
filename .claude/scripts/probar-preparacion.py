#!/usr/bin/env python3
"""Pruebas de preparar-correccion.py. Solo stdlib: python3 .claude/scripts/probar-preparacion.py

La clase que importa es NoFiltrarAlAlumno: es el punto entero de la fase. Si el
brief deja ver de quién es la hoja —el nombre, o las otras respuestas de la misma
persona— el corrector deja de ser ciego y "dejarse influir por el alumno", que
CLAUDE.md prohíbe por nombre, vuelve a depender de que el modelo se acuerde.

Es la gemela de NoFiltrarElNivelEsperado en probar-calibrador.py: allá lo que no
puede filtrarse es el nivel que esperaba el docente, acá es la identidad.

Los ejemplos declaran su 'origen' con rutas relativas al proyecto, así que el
módulo se para en la raíz del proyecto antes de correr nada.
"""

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
PREPARADOR = os.path.join(AQUI, "preparar-correccion.py")
EJEMPLOS = os.path.join(AQUI, "ejemplos")
RUBRICA = os.path.join(EJEMPLOS, "valida.yaml")
PROYECTO = os.path.dirname(os.path.dirname(AQUI))

EXAMENES = os.path.join(".claude", "scripts", "ejemplos", "tanda")

# Los dos alumnos de los fixtures, y los pedazos de sus nombres. Ninguno de estos
# textos puede aparecer en el brief.
ALUMNOS = ("juan-perez", "maria-gomez", "juan", "perez", "maria", "gomez")


def _cargar_modulo():
    """Importa el preparador pese al guion del nombre de archivo."""
    spec = importlib.util.spec_from_file_location("preparar_correccion", PREPARADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


p = _cargar_modulo()


def setUpModule():
    os.chdir(PROYECTO)


def archivo(nombre):
    ruta = os.path.join(EJEMPLOS, "transcripciones", nombre)
    if os.path.isfile(ruta):
        return ruta
    return os.path.join(EJEMPLOS, "correccion", nombre)


def preparar(*transcripciones, **opciones):
    manifiesto = opciones.pop("manifiesto", "manifiesto-valido.md")
    rubrica = opciones.pop("rubrica", RUBRICA)
    examenes = opciones.pop("examenes", EXAMENES)
    pregunta = opciones.pop("pregunta", None)
    assert not opciones, opciones
    return p.preparar(rubrica, archivo(manifiesto), [archivo(n) for n in transcripciones],
                      pregunta=pregunta, dir_examenes=examenes)


def los_dos(**opciones):
    return preparar("juan-perez.transcripcion.md", "maria-gomez.transcripcion.md",
                    **opciones)


def mensajes(items):
    return " | ".join("%s %s" % (i["donde"], i["mensaje"]) for i in items)


def bloque_de(brief, identificador):
    for pregunta in brief["preguntas"]:
        if pregunta["id"] == identificador:
            return pregunta
    return None


class NoFiltrarAlAlumno(unittest.TestCase):
    """Si el brief deja ver de quién es la hoja, el corrector no es ciego."""

    def setUp(self):
        self.informe, self.brief, self.mapa, self.codigo = los_dos()
        self.serializado = (json.dumps(self.brief, ensure_ascii=False)
                            + p.brief_como_texto(self.brief)).lower()

    def test_ningun_nombre_de_alumno_aparece_en_la_salida(self):
        for nombre in ALUMNOS:
            self.assertNotIn(nombre, self.serializado)

    def test_las_respuestas_solo_traen_lo_que_describe_la_hoja(self):
        for pregunta in self.brief["preguntas"]:
            for respuesta in pregunta["respuestas"]:
                # 'ilegible' y 'en_blanco' describen la hoja, no a quien la escribió.
                self.assertEqual(sorted(respuesta.keys()),
                                 ["en_blanco", "ilegible", "texto", "token"])

    def test_el_brief_no_trae_ningun_puntaje_ya_asignado(self):
        # 'nivel' y 'cita' son campos de la calificación, no del material previo.
        for pregunta in self.brief["preguntas"]:
            crudo = json.dumps(pregunta["respuestas"], ensure_ascii=False)
            for campo in ("nivel", "cita", "puntaje", "asignado", "estado"):
                self.assertNotIn(campo, crudo)

    def test_el_bloque_de_una_pregunta_no_contiene_las_respuestas_de_otra(self):
        # La otra mitad de la ceguera: ni siquiera las del mismo alumno.
        p1 = json.dumps(bloque_de(self.brief, "P1")["respuestas"], ensure_ascii=False)
        self.assertIn("consume mucho ATP", json.dumps(
            bloque_de(self.brief, "P2")["respuestas"], ensure_ascii=False))
        self.assertNotIn("consume mucho ATP", p1)

    def test_el_token_no_deja_recuperar_al_alumno(self):
        for pregunta in self.brief["preguntas"]:
            for respuesta in pregunta["respuestas"]:
                for nombre in ALUMNOS:
                    self.assertNotIn(nombre, respuesta["token"].lower())

    def test_el_mapa_si_nombra_a_los_alumnos(self):
        # El mapa es lo contrario del brief; por eso son dos corridas distintas.
        self.assertIn("juan-perez", p.mapa_como_texto(self.mapa))


class Token(unittest.TestCase):

    def test_es_determinista(self):
        self.assertEqual(p.token_de("juan-perez", "P1", "hola"),
                         p.token_de("juan-perez", "P1", "hola"))

    def test_cambia_si_cambia_una_letra_de_la_respuesta(self):
        self.assertNotEqual(p.token_de("juan-perez", "P1", "hola"),
                            p.token_de("juan-perez", "P1", "holo"))

    def test_dos_alumnos_con_la_misma_respuesta_no_colisionan(self):
        self.assertNotEqual(p.token_de("juan-perez", "P1", "hola"),
                            p.token_de("maria-gomez", "P1", "hola"))

    def test_la_misma_respuesta_en_otra_pregunta_da_otro_token(self):
        self.assertNotEqual(p.token_de("juan-perez", "P1", "hola"),
                            p.token_de("juan-perez", "P2", "hola"))

    def test_lleva_el_id_de_la_pregunta_al_frente(self):
        self.assertTrue(p.token_de("juan-perez", "P1", "hola").startswith("P1-"))

    def test_ignora_los_saltos_de_linea(self):
        self.assertEqual(p.token_de("juan-perez", "P1", "hola\nque tal"),
                         p.token_de("juan-perez", "P1", "hola que  tal"))


class Barajado(unittest.TestCase):

    def setUp(self):
        self.brief = los_dos()[1]
        self.invertido = preparar("maria-gomez.transcripcion.md",
                                  "juan-perez.transcripcion.md")[1]

    def test_no_depende_del_orden_de_los_argumentos(self):
        self.assertEqual(self.brief, self.invertido)

    def test_no_pierde_ni_duplica_respuestas(self):
        tokens = [r["token"] for q in self.brief["preguntas"] for r in q["respuestas"]]
        # P1 y P2 tienen las dos hojas; P3 solo la de juan-perez (la otra no se detectó).
        self.assertEqual(len(tokens), 5)
        self.assertEqual(len(set(tokens)), 5)

    def test_el_orden_lo_fija_el_hash_del_texto_y_nada_mas(self):
        # Si el orden dependiera del alumno o del orden de los argumentos, la
        # posición en la lista ya diría de quién es cada hoja.
        for pregunta in self.brief["preguntas"]:
            tokens = [r["token"] for r in pregunta["respuestas"]]
            por_hash = [r["token"] for r in sorted(
                pregunta["respuestas"],
                key=lambda r: hashlib.sha1(r["texto"].encode("utf-8")).hexdigest())]
            self.assertEqual(tokens, por_hash)


class Estados(unittest.TestCase):

    def setUp(self):
        self.informe, self.brief, _, self.codigo = los_dos()
        self.avisos = mensajes(self.informe.advertencias)

    def test_la_ilegible_se_emite_marcada(self):
        ilegibles = [r for r in bloque_de(self.brief, "P1")["respuestas"] if r["ilegible"]]
        self.assertEqual(len(ilegibles), 1)
        self.assertIn("[ILEGIBLE]", ilegibles[0]["texto"])

    def test_la_ilegible_se_marca_tambien_en_el_texto_del_brief(self):
        self.assertIn("(ilegible)", p.brief_como_texto(self.brief))

    def test_la_no_detectada_no_se_emite(self):
        tokens = [r["token"] for r in bloque_de(self.brief, "P3")["respuestas"]]
        self.assertNotIn(p.token_de("maria-gomez", "P3", ""), tokens)
        self.assertEqual(len(tokens), 1)

    def test_avisa_que_la_no_detectada_va_directo_a_dudoso(self):
        self.assertIn("no se manda a calificar", self.avisos)

    def test_la_transcripta_se_emite_limpia(self):
        limpias = [r for r in bloque_de(self.brief, "P2")["respuestas"]
                   if not r["ilegible"]]
        self.assertEqual(len(limpias), 2)


class Cobertura(unittest.TestCase):

    def test_incluye_las_preguntas_cerradas(self):
        # El calibrador las filtra porque no hay descriptor que discriminar; acá
        # una seleccion_multiple se califica igual contra sus niveles.
        brief = los_dos()[1]
        self.assertIsNotNone(bloque_de(brief, "P3"))

    def test_brief_vacio_da_exit_cero_con_aviso(self):
        # Una tanda donde no se detectó nada es legítima: todo va a dudoso.
        informe, brief, _, codigo = preparar("todo-no-detectado.transcripcion.md")
        self.assertEqual(codigo, 0)
        self.assertEqual(brief["preguntas"], [])
        self.assertIn("no hay ninguna respuesta para calificar",
                      mensajes(informe.advertencias))

    def test_avisa_la_pregunta_que_se_queda_sin_respuestas(self):
        informe = preparar("todo-no-detectado.transcripcion.md")[0]
        self.assertIn("ninguna respuesta para calificar: no entra en el brief",
                      mensajes(informe.advertencias))

    def test_avisa_dos_hojas_con_la_respuesta_identica(self):
        informe = preparar("juan-perez.transcripcion.md",
                           "gemela.transcripcion.md")[0]
        self.assertIn("idéntica palabra por palabra", mensajes(informe.advertencias))


class RespuestaEnBlanco(unittest.TestCase):
    """Una hoja sin contestar SÍ entra al brief; la que no entra es la no_detectada."""

    def setUp(self):
        self.informe, self.brief, _, self.codigo = preparar("transcripcion-en-blanco.md",
                                                            pregunta="P2")
        self.respuestas = bloque_de(self.brief, "P2")["respuestas"]

    def test_entra_al_brief_en_vez_de_ir_directo_a_dudoso(self):
        self.assertEqual(self.codigo, 0, mensajes(self.informe.errores))
        self.assertEqual(len(self.respuestas), 1)
        self.assertTrue(self.respuestas[0]["en_blanco"])

    def test_viaja_sin_texto_porque_no_hay_ninguno(self):
        self.assertEqual(self.respuestas[0]["texto"], "")

    def test_el_brief_la_marca_para_que_el_ciego_sepa_que_es(self):
        # Sin la marca, el ciego ve un token con nada al lado y tiene que adivinar
        # si la hoja está vacía o si el brief se armó mal.
        self.assertIn("(en blanco", p.brief_como_texto(self.brief))

    def test_el_pie_le_dice_que_va_sin_cita(self):
        self.assertIn("va SIN cita", p.brief_como_texto(self.brief))

    def test_dos_hojas_en_blanco_no_son_la_misma_respuesta(self):
        # Falso positivo del aviso de duplicados: no hay respuesta que comparar.
        informe = preparar("transcripcion-en-blanco.md",
                           "transcripcion-en-blanco-gemela.md")[0]
        self.assertNotIn("idéntica palabra por palabra", mensajes(informe.advertencias))


class Mapa(unittest.TestCase):

    def setUp(self):
        _, self.brief, self.mapa, _ = los_dos()

    def test_cubre_exactamente_los_tokens_del_brief(self):
        del_brief = set(r["token"] for q in self.brief["preguntas"]
                        for r in q["respuestas"])
        self.assertEqual(set(f[0] for f in self.mapa), del_brief)

    def test_no_incluye_las_no_detectadas(self):
        self.assertNotIn(p.token_de("maria-gomez", "P3", ""),
                         [f[0] for f in self.mapa])

    def test_no_imprime_ninguna_respuesta(self):
        texto = p.mapa_como_texto(self.mapa)
        self.assertNotIn("mitocondria", texto)

    def test_es_determinista(self):
        self.assertEqual(self.mapa, preparar("maria-gomez.transcripcion.md",
                                             "juan-perez.transcripcion.md")[2])


class Pregunta(unittest.TestCase):

    def test_emite_solo_la_pregunta_pedida(self):
        brief = los_dos(pregunta="P2")[1]
        self.assertEqual([q["id"] for q in brief["preguntas"]], ["P2"])

    def test_una_pregunta_ajena_a_la_rubrica_rechaza(self):
        informe, brief, _, codigo = los_dos(pregunta="P9")
        self.assertEqual(codigo, 1)
        self.assertIsNone(brief)
        self.assertIn("las preguntas son: P1, P2, P3", mensajes(informe.errores))


class TranscripcionQueNoVerifica(unittest.TestCase):

    def setUp(self):
        self.informe, self.brief, _, self.codigo = preparar(
            "transcripcion-estados-rotos.md")

    def test_no_arma_el_brief(self):
        self.assertEqual(self.codigo, 1)
        self.assertIsNone(self.brief)

    def test_manda_a_correr_el_verificador(self):
        self.assertIn("verificar-transcripcion.py", mensajes(self.informe.errores))


class RubricaQueNoValida(unittest.TestCase):

    def test_no_arma_el_brief(self):
        informe, brief, _, codigo = los_dos(
            rubrica=os.path.join(EJEMPLOS, "rota-suma-no-cierra.yaml"))
        self.assertEqual(codigo, 1)
        self.assertIsNone(brief)
        self.assertIn("validar-rubrica.py", mensajes(informe.errores))


class ArchivosIlegibles(unittest.TestCase):

    def test_manifiesto_inexistente_da_dos(self):
        self.assertEqual(los_dos(manifiesto="no-existe.md")[3], 2)

    def test_transcripcion_fuera_de_formato_da_dos(self):
        self.assertEqual(preparar("transcripcion-formato-roto.md")[3], 2)

    def test_rubrica_fuera_de_formato_da_dos(self):
        self.assertEqual(los_dos(
            rubrica=os.path.join(EJEMPLOS, "rota-yaml-invalido.yaml"))[3], 2)


class LineaDeComandos(unittest.TestCase):

    def correr(self, *argumentos):
        proceso = subprocess.Popen(
            [sys.executable, PREPARADOR] + list(argumentos),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=PROYECTO)
        salida, error = proceso.communicate()
        return (proceso.returncode, salida.decode("utf-8", "replace"),
                error.decode("utf-8", "replace"))

    def caso(self, *nombres):
        nombres = nombres or ("juan-perez.transcripcion.md",
                              "maria-gomez.transcripcion.md")
        return ([RUBRICA, archivo("manifiesto-valido.md")]
                + [archivo(n) for n in nombres] + ["--examenes", EXAMENES])

    def test_stdout_no_nombra_a_ningun_alumno(self):
        codigo, salida, _ = self.correr(*self.caso())
        self.assertEqual(codigo, 0, salida)
        for nombre in ALUMNOS:
            self.assertNotIn(nombre, salida.lower())

    def test_los_avisos_van_a_stderr_y_no_a_stdout(self):
        # El informe nombra alumnos: si saliera por stdout, un
        # `preparar-correccion.py > brief.txt` filtraría los nombres.
        codigo, salida, error = self.correr(*self.caso())
        self.assertEqual(codigo, 0, error)
        self.assertIn("AVISO", error)
        self.assertNotIn("AVISO", salida)

    def test_el_mapa_si_nombra_alumnos(self):
        codigo, salida, _ = self.correr(*(self.caso() + ["--mapa"]))
        self.assertEqual(codigo, 0, salida)
        self.assertIn("juan-perez", salida)
        self.assertNotIn("mitocondria", salida)

    def test_exit_uno_con_transcripcion_rota(self):
        codigo, _, error = self.correr(*self.caso("transcripcion-estados-rotos.md"))
        self.assertEqual(codigo, 1)
        self.assertIn("RECHAZADA", error)

    def test_salida_json(self):
        codigo, salida, _ = self.correr(*(self.caso() + ["--json"]))
        self.assertEqual(codigo, 0, salida)
        datos = json.loads(salida)
        self.assertEqual(sorted(datos.keys()), ["brief", "informe"])
        self.assertNotIn("juan-perez", json.dumps(datos["brief"], ensure_ascii=False))

    def test_salida_json_del_mapa(self):
        codigo, salida, _ = self.correr(*(self.caso() + ["--mapa", "--json"]))
        self.assertEqual(codigo, 0, salida)
        datos = json.loads(salida)
        self.assertEqual(sorted(datos["mapa"][0].keys()),
                         ["alumno", "pregunta", "token"])

    def test_nunca_imprime_traceback(self):
        for argumentos in (self.caso("transcripcion-formato-roto.md"),
                           [RUBRICA, archivo("no-existe.md")] + [archivo(
                               "juan-perez.transcripcion.md"), "--examenes", EXAMENES]):
            codigo, salida, error = self.correr(*argumentos)
            self.assertNotIn("Traceback", salida + error)
            self.assertEqual(codigo, 2, salida + error)


if __name__ == "__main__":
    unittest.main(verbosity=1)
