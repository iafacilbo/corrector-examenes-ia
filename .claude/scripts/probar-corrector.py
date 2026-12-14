#!/usr/bin/env python3
"""Pruebas de verificar-calificacion.py. Solo stdlib: python3 .claude/scripts/probar-corrector.py

Cada ejemplo de ejemplos/correccion/ está escrito para tener exactamente un
problema, y cada prueba comprueba que el script atrape ese problema. Si una regla
se rompe, cae la prueba de esa regla y no las demás.

Las tres clases que importan son CitaTextual, CriterioExplicito y SumaRecalculada:
son las tres reglas de validez de CLAUDE.md. Si una calificación pasa sin
cumplirlas, el resto del pipeline registra una nota que nadie puede justificar.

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
VERIFICADOR = os.path.join(AQUI, "verificar-calificacion.py")
EJEMPLOS = os.path.join(AQUI, "ejemplos")
RUBRICA = os.path.join(EJEMPLOS, "valida.yaml")
TRANSCRIPCIONES = os.path.join(EJEMPLOS, "transcripciones")
PROYECTO = os.path.dirname(os.path.dirname(AQUI))


def _cargar_modulo():
    """Importa el verificador pese al guion del nombre de archivo."""
    spec = importlib.util.spec_from_file_location("verificar_calificacion", VERIFICADOR)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


c = _cargar_modulo()


def setUpModule():
    os.chdir(PROYECTO)


def archivo(nombre):
    return os.path.join(EJEMPLOS, "correccion", nombre)


def revisar(nombre, **opciones):
    rubrica = opciones.pop("rubrica", RUBRICA)
    assert not opciones, opciones
    informes, calificaciones, codigo = c.verificar(rubrica, [archivo(nombre)],
                                                   TRANSCRIPCIONES)
    return informes[0], (calificaciones[0] if calificaciones else None), codigo


def errores(nombre, **opciones):
    informe = revisar(nombre, **opciones)[0]
    return mensajes(informe.errores)


def mensajes(items):
    return " | ".join("%s %s" % (i["donde"], i["mensaje"]) for i in items)


class CalificacionValida(unittest.TestCase):

    def setUp(self):
        self.informe, self.calificacion, self.codigo = revisar("calificacion-valida.md")

    def test_pasa_sin_errores_ni_advertencias(self):
        self.assertEqual(self.codigo, 0, mensajes(self.informe.errores))
        self.assertEqual(self.informe.advertencias, [],
                         mensajes(self.informe.advertencias))

    def test_devuelve_el_total_recalculado(self):
        self.assertEqual(self.calificacion.total, 100)

    def test_devuelve_el_puntaje_de_cada_pregunta(self):
        self.assertEqual(self.calificacion.puntajes, {"P1": 40, "P2": 40, "P3": 20})

    def test_una_calificacion_sin_dudosos_queda_pendiente_de_revision(self):
        # Nunca 'ok': eso lo pone el docente cuando revisa.
        self.assertEqual(self.calificacion.estado, "pendiente_revision")

    def test_con_dudosos_el_alumno_queda_dudoso(self):
        calificacion = revisar("calificacion-con-dudosos.md")[1]
        self.assertEqual(calificacion.estado, "dudoso")
        self.assertEqual(calificacion.total, 0)
        self.assertEqual(sorted(calificacion.puntajes), ["P2"])


class CitaTextual(unittest.TestCase):
    """Regla 1 de CLAUDE.md: la cita literal que justifica el puntaje."""

    def test_una_cita_inventada_no_pasa(self):
        self.assertIn("está inventada", errores("calificacion-cita-inventada.md"))

    def test_la_cita_de_otra_pregunta_se_nombra_como_tal(self):
        texto = errores("calificacion-cita-de-otra-pregunta.md")
        self.assertIn("pero sí en la de P2", texto)
        self.assertIn("es la cita de otra pregunta", texto)

    def test_una_calificacion_ok_sin_cita_no_pasa(self):
        self.assertIn("está 'ok' y falta 'cita'",
                      errores("calificacion-campos-faltantes.md"))

    def test_la_cita_no_puede_apoyarse_en_lo_ilegible(self):
        # "Rellenar lo ilegible", que CLAUDE.md prohíbe por nombre.
        self.assertIn("no se justifica un nivel con lo que no se leyó",
                      errores("calificacion-cita-ilegible.md"))

    def test_la_cita_se_compara_ignorando_la_mayuscula_inicial(self):
        # Citar del medio de una oración bajándole la mayúscula es convención de
        # citado, no invención: lo atrapó el smoke test de la tanda de ejemplo.
        respuesta = {"estado": "transcripta", "texto": "La fotosíntesis es cuando...",
                     "otras": c.OtrasRespuestas({}, "P4")}
        informe = c.InformeCalificacion("x")
        bloque = c.BloqueDeCalificacion("P4", 1)
        bloque.campos["cita"] = "la fotosíntesis es cuando"
        c._validar_cita(bloque, respuesta, informe)
        self.assertEqual(informe.errores, [], mensajes(informe.errores))

    def test_pero_los_acentos_si_cuentan(self):
        # 'nino' y 'niño' son textos distintos: uno de los dos no está en la hoja.
        respuesta = {"estado": "transcripta", "texto": "el niño corre",
                     "otras": c.OtrasRespuestas({}, "P4")}
        informe = c.InformeCalificacion("x")
        bloque = c.BloqueDeCalificacion("P4", 1)
        bloque.campos["cita"] = "el nino corre"
        c._validar_cita(bloque, respuesta, informe)
        self.assertIn("está inventada", mensajes(informe.errores))

    def test_la_cita_se_compara_ignorando_los_saltos_de_linea(self):
        # En la hoja "ahí se produce / el ATP" viene partida en dos renglones.
        self.assertEqual(revisar("calificacion-valida.md")[2], 0)


class CriterioExplicito(unittest.TestCase):
    """Regla 2 de CLAUDE.md: el nivel exacto de la rúbrica y su puntaje."""

    def test_un_nivel_que_no_es_de_esa_pregunta_no_pasa(self):
        texto = errores("calificacion-nivel-inexistente.md")
        self.assertIn("'nivel: excelente' no es un nivel de P1", texto)
        self.assertIn("los niveles son: logrado, casi_logrado, parcial, incipiente, "
                      "no_logrado", texto)

    def test_el_puntaje_tiene_que_ser_el_del_nivel_citado(self):
        self.assertIn("vale 20 pts en la rúbrica y la calificación pone 40",
                      errores("calificacion-puntaje-ajeno-al-nivel.md"))

    def test_una_calificacion_ok_sin_explicacion_no_pasa(self):
        self.assertIn("está 'ok' y falta 'explicacion'",
                      errores("calificacion-campos-faltantes.md"))

    def test_los_niveles_no_estan_hardcodeados(self):
        # P3 es de selección múltiple: sus niveles son correcto/incorrecto/en_blanco.
        self.assertEqual(revisar("calificacion-valida.md")[2], 0)


class Penalizaciones(unittest.TestCase):
    """La rúbrica manda: no se resta nada que la rúbrica no diga."""

    def test_una_penalizacion_inventada_es_error_automatico(self):
        texto = errores("calificacion-penalizacion-inventada.md")
        self.assertIn("la rúbrica de P3 no tiene ninguna", texto)
        self.assertIn("no se resta nada que la rúbrica no diga", texto)


class SumaRecalculada(unittest.TestCase):
    """Regla 3 de CLAUDE.md: total = Σ parciales, y total ≤ máximo del examen."""

    def test_un_total_que_no_es_la_suma_no_pasa(self):
        self.assertIn("el total se recalcula, no se arrastra",
                      errores("calificacion-total-que-no-suma.md"))

    def test_un_total_sobre_el_maximo_del_examen_no_pasa(self):
        self.assertIn("se pasa del puntaje máximo del examen (100)",
                      errores("calificacion-total-sobre-el-maximo.md"))

    def test_el_total_es_opcional_y_se_calcula_igual(self):
        calificacion = revisar("calificacion-ok-sobre-ilegible.md")[1]
        self.assertEqual(calificacion.total, 0)

    def test_los_dudosos_no_suman_ni_restan(self):
        calificacion = revisar("calificacion-con-dudosos.md")[1]
        self.assertNotIn("P1", calificacion.puntajes)
        self.assertNotIn("P3", calificacion.puntajes)


class Dudosos(unittest.TestCase):

    def test_un_dudoso_exige_motivo(self):
        self.assertIn("está 'dudoso' y no dice 'motivo'",
                      errores("calificacion-motivo-invalido.md"))

    def test_el_motivo_tiene_que_ser_uno_de_los_cuatro(self):
        self.assertIn("'motivo: no me convence' no existe",
                      errores("calificacion-motivo-invalido.md"))

    def test_un_dudoso_no_lleva_puntaje_ni_cita(self):
        texto = errores("calificacion-dudoso-con-puntaje.md")
        self.assertIn("está 'dudoso' y trae 'puntaje'", texto)
        self.assertIn("está 'dudoso' y trae 'cita'", texto)

    def test_avisa_el_dudoso_sin_explicacion(self):
        # Avisa y no frena: la explicación es lo que el docente lee para
        # resolverlo, pero un dudoso sin ella sigue siendo un dudoso válido.
        informe = revisar("calificacion-motivo-invalido.md")[0]
        self.assertIn("dudoso sin 'explicacion'", mensajes(informe.advertencias))


class CoherenciaConLaHoja(unittest.TestCase):
    """Lo que la transcripción no encontró no se califica."""

    def test_una_pregunta_no_detectada_no_puede_quedar_ok(self):
        self.assertIn("no se califica lo que no está",
                      errores("calificacion-no-detectada-calificada.md"))

    def test_una_pregunta_ilegible_si_puede_quedar_ok_con_cita_legible(self):
        informe, _, codigo = revisar("calificacion-ok-sobre-ilegible.md")
        self.assertEqual(codigo, 0, mensajes(informe.errores))

    def test_pero_avisa_que_el_docente_tiene_que_mirar_la_hoja(self):
        informe = revisar("calificacion-ok-sobre-ilegible.md")[0]
        self.assertIn("calificada pese a la letra ilegible",
                      mensajes(informe.advertencias))


class HojaEnBlanco(unittest.TestCase):
    """La única excepción a la regla 1: en blanco se califica y va sin cita.

    Antes, una respuesta en blanco sólo podía transcribirse como 'no_detectada',
    que no se califica, así que terminaba en dudoso aunque los descriptores de la
    rúbrica digan qué nivel le toca a una hoja sin contestar. El caso de esta
    prueba es el más claro: el P3 de valida.yaml es una cerrada cuyo tercer nivel
    se llama 'en_blanco' y vale 0.
    """

    def setUp(self):
        self.informe, self.calificacion, self.codigo = revisar("calificacion-en-blanco.md")

    def test_una_hoja_en_blanco_se_califica(self):
        self.assertEqual(self.codigo, 0, mensajes(self.informe.errores))

    def test_y_no_queda_dudosa(self):
        self.assertEqual(self.calificacion.estado, "pendiente_revision")
        self.assertEqual(self.calificacion.puntajes, {"P1": 40, "P2": 40, "P3": 0})

    def test_no_exige_cita_porque_no_hay_de_dónde_sacarla(self):
        self.assertNotIn("falta 'cita'", mensajes(self.informe.errores))

    def test_pero_una_cita_inventada_sobre_la_hoja_vacía_no_pasa(self):
        self.assertIn("de una hoja vacía no sale ninguna cita",
                      errores("calificacion-en-blanco-con-cita.md"))

    def test_darle_puntos_a_una_hoja_en_blanco_avisa_pero_no_frena(self):
        # La rúbrica es la autoridad: si sus descriptores le dan puntos, el script
        # no está para discutirlo. Pero el docente tiene que verlo.
        informe, _, codigo = revisar("calificacion-en-blanco-con-puntos.md")
        self.assertEqual(codigo, 0, mensajes(informe.errores))
        self.assertIn("la hoja está en blanco y el nivel 'correcto' le da 20 puntos",
                      mensajes(informe.advertencias))

    def test_no_se_manda_a_dudoso_con_motivo_ilegible(self):
        self.assertIn("no hay nada marcado [ILEGIBLE]",
                      errores("calificacion-en-blanco-motivo-ilegible.md"))


class Token(unittest.TestCase):

    def test_un_token_de_otra_respuesta_no_pasa(self):
        texto = errores("calificacion-token-ajeno.md")
        self.assertIn("no es el de esta respuesta de 'juan-perez'", texto)
        self.assertIn("--mapa", texto)

    def test_sin_token_avisa_pero_no_frena(self):
        informe, _, codigo = revisar("calificacion-ok-sobre-ilegible.md")
        self.assertEqual(codigo, 0)
        self.assertIn("sin 'token': P1, P2", mensajes(informe.advertencias))

    def test_el_aviso_de_token_sale_una_sola_vez_por_archivo(self):
        informe = revisar("calificacion-cita-inventada.md")[0]
        sueltos = [a for a in informe.advertencias if a["donde"] == "tokens"]
        self.assertEqual(len(sueltos), 1)


class Preguntas(unittest.TestCase):

    def setUp(self):
        self.texto = errores("calificacion-preguntas.md")

    def test_no_admite_dos_veces_la_misma_pregunta(self):
        self.assertIn("P1 el bloque está repetido", self.texto)

    def test_no_admite_una_pregunta_ajena_a_la_rubrica(self):
        self.assertIn("P9 no es una pregunta de la rúbrica", self.texto)

    def test_exige_bloque_para_todas_las_preguntas(self):
        self.assertIn("P2 la rúbrica tiene esta pregunta", self.texto)
        self.assertIn("P3 la rúbrica tiene esta pregunta", self.texto)


class Cabecera(unittest.TestCase):

    def test_el_examen_tiene_que_ser_el_de_la_rubrica(self):
        self.assertIn("es del examen 'parcial-2-quimica'",
                      errores("calificacion-cabecera-rota.md"))

    def test_el_alumno_tiene_que_coincidir_con_la_transcripcion(self):
        # Atrapa una transcripción renombrada, que pegaría la nota en otra hoja.
        self.assertIn("la calificación dice 'renombrada'",
                      errores("calificacion-alumno-renombrado.md"))


class EstadoDelAlumno(unittest.TestCase):

    def test_ok_no_lo_escribe_la_corrida(self):
        # Decisión cerrada: la nota final la valida un humano.
        self.assertIn("lo pone el docente sobre el CSV",
                      errores("calificacion-alumno-ok-con-dudoso.md"))


class RubricaQueNoValida(unittest.TestCase):

    def test_no_se_verifica_contra_una_rubrica_rota(self):
        informe, _, codigo = revisar(
            "calificacion-valida.md",
            rubrica=os.path.join(EJEMPLOS, "rota-suma-no-cierra.yaml"))
        self.assertEqual(codigo, 1)
        self.assertIn("validar-rubrica.py", mensajes(informe.errores))


class ArchivosIlegibles(unittest.TestCase):

    def test_calificacion_fuera_de_formato_da_dos(self):
        informe, _, codigo = revisar("calificacion-formato-roto.md")
        self.assertEqual(codigo, 2)
        self.assertIn("línea 9", mensajes(informe.errores))

    def test_sin_transcripcion_da_dos(self):
        informe, _, codigo = revisar("calificacion-sin-transcripcion.md")
        self.assertEqual(codigo, 2)
        self.assertIn("la cita no se puede verificar contra nada",
                      mensajes(informe.errores))

    def test_calificacion_inexistente_da_dos(self):
        self.assertEqual(revisar("no-existe.md")[2], 2)

    def test_rubrica_fuera_de_formato_da_dos(self):
        self.assertEqual(revisar("calificacion-valida.md",
                                 rubrica=os.path.join(EJEMPLOS,
                                                      "rota-yaml-invalido.yaml"))[2], 2)


class Parser(unittest.TestCase):

    def parsear(self, texto):
        return c.parsear_calificacion(texto)

    def test_acepta_prosa_en_el_preambulo(self):
        cabecera, bloques = self.parsear(
            "# Calificación\n\nEsto lo lee el docente.\n\nalumno: juan-perez\n")
        self.assertEqual(cabecera, {"alumno": "juan-perez"})
        self.assertEqual(bloques, [])

    def test_un_campo_mal_escrito_en_el_preambulo_no_se_traga_como_prosa(self):
        with self.assertRaises(c.ErrorDeParseo):
            self.parsear("alunmo: juan-perez\n")

    def test_no_admite_texto_libre_dentro_de_un_bloque(self):
        with self.assertRaises(c.ErrorDeParseo):
            self.parsear("alumno: x\n\n## P1\n\nestado: ok\nrevisar esto\n")

    def test_no_admite_un_campo_repetido(self):
        with self.assertRaises(c.ErrorDeParseo):
            self.parsear("alumno: x\n\n## P1\n\nestado: ok\nestado: dudoso\n")

    def test_no_admite_un_titulo_dentro_de_un_bloque(self):
        with self.assertRaises(c.ErrorDeParseo):
            self.parsear("alumno: x\n\n## P1\n\n# otra cosa\n")

    def test_el_encabezado_de_pregunta_tiene_que_ser_de_una_palabra(self):
        with self.assertRaises(c.ErrorDeParseo):
            self.parsear("alumno: x\n\n## P1 y P2\n")

    def test_saca_las_comillas_de_la_cita(self):
        _, bloques = self.parsear("alumno: x\n\n## P1\n\ncita: \"ahí se produce\"\n")
        self.assertEqual(bloques[0].campo("cita"), "ahí se produce")

    def test_la_cita_puede_llevar_dos_puntos_adentro(self):
        _, bloques = self.parsear("alumno: x\n\n## P1\n\ncita: \"dice: hola\"\n")
        self.assertEqual(bloques[0].campo("cita"), "dice: hola")

    def test_el_error_de_parseo_trae_el_numero_de_linea(self):
        try:
            self.parsear("alumno: x\n\n## P1\n\nnota: 4\n")
        except c.ErrorDeParseo as exc:
            self.assertIn("línea 5", str(exc))
        else:
            self.fail("tenía que cortar")


class LineaDeComandos(unittest.TestCase):

    def correr(self, *argumentos):
        proceso = subprocess.Popen(
            [sys.executable, VERIFICADOR] + list(argumentos),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=PROYECTO)
        salida = proceso.communicate()[0].decode("utf-8", "replace")
        return proceso.returncode, salida

    def caso(self, *nombres):
        return ([RUBRICA] + [archivo(n) for n in nombres]
                + ["--transcripciones", TRANSCRIPCIONES])

    def test_exit_cero_en_calificacion_valida(self):
        codigo, salida = self.correr(*self.caso("calificacion-valida.md"))
        self.assertEqual(codigo, 0, salida)
        self.assertIn("APROBADA", salida)

    def test_exit_uno_con_errores(self):
        codigo, salida = self.correr(*self.caso("calificacion-cita-inventada.md"))
        self.assertEqual(codigo, 1)
        self.assertIn("RECHAZADA", salida)

    def test_exit_dos_con_formato_roto(self):
        self.assertEqual(self.correr(*self.caso("calificacion-formato-roto.md"))[0], 2)

    def test_varios_archivos_devuelven_el_peor_codigo(self):
        codigo, _ = self.correr(*self.caso("calificacion-valida.md",
                                           "calificacion-cita-inventada.md"))
        self.assertEqual(codigo, 1)

    def test_salida_json(self):
        codigo, salida = self.correr(*(self.caso("calificacion-valida.md",
                                                 "calificacion-con-dudosos.md")
                                       + ["--json"]))
        self.assertEqual(codigo, 0, salida)
        informes = json.loads(salida)
        self.assertEqual(len(informes), 2)
        self.assertTrue(all(i["valida"] for i in informes))

    def test_nunca_imprime_traceback(self):
        for nombre in ("calificacion-formato-roto.md", "no-existe.md",
                       "calificacion-sin-transcripcion.md"):
            codigo, salida = self.correr(*self.caso(nombre))
            self.assertNotIn("Traceback", salida)
            self.assertEqual(codigo, 2, salida)


if __name__ == "__main__":
    unittest.main(verbosity=1)
