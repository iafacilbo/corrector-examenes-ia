#!/usr/bin/env python3
"""Pruebas de registrar-notas.py y cerrar-tanda.py — los dos últimos pasos.

    python3 .claude/scripts/probar-registro.py

Solo stdlib. Del registro, las dos clases que importan son FilaValidada y
NoEscribeSiAlgoFalla. La primera es la decisión cerrada de que una nota que el
docente ya validó no se pisa en una corrida posterior sin avisarle. La segunda es
que registrar es todo o nada: con 29 calificaciones buenas y 1 rota no se
registran las 29, porque un CSV a medias se lee igual que uno completo.

Del cierre, la que importa es ConteoDelCierre, y dentro de ella
test_los_numeros_pueden_coincidir_y_el_cierre_fallar: el conteo entrada/salida de
CLAUDE.md se compara por nombre, no por número, porque un informe de más y una
fila de menos dan 2 = 2 y serían un cierre falso.

Las pruebas escriben en un directorio temporal propio y nunca tocan resultados/:
para eso están --csv y --informes.
"""

import csv
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
REGISTRADOR = os.path.join(AQUI, "registrar-notas.py")
CERRADOR = os.path.join(AQUI, "cerrar-tanda.py")
EJEMPLOS = os.path.join(AQUI, "ejemplos")
RUBRICA = os.path.join(EJEMPLOS, "valida.yaml")
TRANSCRIPCIONES = os.path.join(EJEMPLOS, "transcripciones")
MANIFIESTO = os.path.join(TRANSCRIPCIONES, "manifiesto-valido.md")
PROYECTO = os.path.dirname(os.path.dirname(AQUI))

COLUMNAS = ["alumno", "P1", "P2", "P3", "total", "estado"]


def _cargar_modulo(nombre, ruta):
    """Importa un script pese al guion del nombre de archivo."""
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


r = _cargar_modulo("registrar_notas", REGISTRADOR)
cierre = _cargar_modulo("cerrar_tanda", CERRADOR)


def setUpModule():
    os.chdir(PROYECTO)


def archivo(nombre):
    return os.path.join(EJEMPLOS, "correccion", nombre)


def mensajes(informes, campo="errores"):
    salida = []
    for informe in informes:
        salida.extend("%s %s" % (i["donde"], i["mensaje"])
                      for i in getattr(informe, campo))
    return " | ".join(salida)


class Base(unittest.TestCase):

    def setUp(self):
        self.directorio = tempfile.mkdtemp(prefix="probar-registro-")
        self.csv = os.path.join(self.directorio, "notas.csv")
        self.informes = os.path.join(self.directorio, "informes")

    def tearDown(self):
        shutil.rmtree(self.directorio, ignore_errors=True)

    def correr(self, *nombres, **opciones):
        forzar = opciones.pop("forzar", False)
        rubrica = opciones.pop("rubrica", RUBRICA)
        assert not opciones, opciones
        return r.registrar(rubrica, [archivo(n) for n in nombres], ruta_csv=self.csv,
                           dir_informes=self.informes,
                           dir_transcripciones=TRANSCRIPCIONES, forzar=forzar)

    def sembrar(self, *filas):
        """Deja un CSV previo, como el de una corrida anterior."""
        with open(self.csv, "w", encoding="utf-8", newline="") as f:
            escritor = csv.DictWriter(f, fieldnames=COLUMNAS, lineterminator="\n")
            escritor.writeheader()
            for fila in filas:
                escritor.writerow(fila)

    def filas(self):
        with open(self.csv, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    def crudo(self):
        with open(self.csv, encoding="utf-8", newline="") as f:
            return f.read()

    def fila(self, alumno):
        for fila in self.filas():
            if fila["alumno"] == alumno:
                return fila
        return None


def validada(alumno="juan-perez", p1="40", p2="40", p3="20", total="100"):
    return {"alumno": alumno, "P1": p1, "P2": p2, "P3": p3, "total": total,
            "estado": "ok"}


class CsvNuevo(Base):

    def setUp(self):
        Base.setUp(self)
        self.informes_corrida, self.codigo = self.correr("calificacion-valida.md",
                                                         "calificacion-con-dudosos.md")

    def test_escribe_y_da_exit_cero(self):
        self.assertEqual(self.codigo, 0, mensajes(self.informes_corrida))
        self.assertTrue(os.path.isfile(self.csv))

    def test_las_columnas_salen_de_la_rubrica(self):
        # Un examen de 6 preguntas tiene 6 columnas sin tocar el script.
        with open(self.csv, encoding="utf-8", newline="") as f:
            self.assertEqual(next(csv.reader(f)), COLUMNAS)

    def test_una_fila_por_alumno(self):
        self.assertEqual([f["alumno"] for f in self.filas()],
                         ["juan-perez", "maria-gomez"])

    def test_las_filas_van_en_orden_alfabetico(self):
        alumnos = [f["alumno"] for f in self.filas()]
        self.assertEqual(alumnos, sorted(alumnos))

    def test_toda_fila_nueva_entra_pendiente_de_revision(self):
        # La nota final la valida un humano: 'ok' no lo escribe la corrida.
        self.assertEqual(self.fila("juan-perez")["estado"], "pendiente_revision")

    def test_registra_el_puntaje_de_cada_pregunta(self):
        self.assertEqual(self.fila("juan-perez")["P1"], "40")
        self.assertEqual(self.fila("juan-perez")["total"], "100")


class Dudosos(Base):

    def setUp(self):
        Base.setUp(self)
        self.correr("calificacion-con-dudosos.md")

    def test_la_celda_dudosa_dice_dudoso(self):
        # Ni vacía ni 0: vacío se lee como "no lo corrigió" y 0 como "sacó cero".
        self.assertEqual(self.fila("maria-gomez")["P1"], "dudoso")
        self.assertEqual(self.fila("maria-gomez")["P3"], "dudoso")

    def test_la_pregunta_calificada_lleva_su_puntaje(self):
        self.assertEqual(self.fila("maria-gomez")["P2"], "0")

    def test_el_alumno_con_dudosos_queda_dudoso(self):
        self.assertEqual(self.fila("maria-gomez")["estado"], "dudoso")

    def test_el_total_suma_solo_las_calificadas(self):
        self.assertEqual(self.fila("maria-gomez")["total"], "0")


class Idempotencia(Base):

    def test_dos_corridas_dan_el_mismo_archivo_byte_a_byte(self):
        self.correr("calificacion-valida.md", "calificacion-con-dudosos.md")
        primera = self.crudo()
        self.correr("calificacion-valida.md", "calificacion-con-dudosos.md")
        self.assertEqual(self.crudo(), primera)

    def test_no_duplica_filas(self):
        self.correr("calificacion-valida.md")
        self.correr("calificacion-valida.md")
        self.assertEqual(len(self.filas()), 1)

    def test_no_depende_del_orden_de_los_argumentos(self):
        self.correr("calificacion-valida.md", "calificacion-con-dudosos.md")
        primera = self.crudo()
        os.remove(self.csv)
        self.correr("calificacion-con-dudosos.md", "calificacion-valida.md")
        self.assertEqual(self.crudo(), primera)

    def test_conserva_las_filas_de_alumnos_ajenos_a_la_corrida(self):
        self.sembrar({"alumno": "pedro-luna", "P1": "20", "P2": "20", "P3": "0",
                      "total": "40", "estado": "pendiente_revision"})
        self.correr("calificacion-valida.md")
        self.assertEqual(self.fila("pedro-luna")["total"], "40")
        self.assertEqual(len(self.filas()), 2)


class FilaValidada(Base):
    """Una nota que el docente ya validó no se pisa sin avisarle."""

    def test_una_fila_ok_con_otros_puntajes_frena(self):
        self.sembrar(validada(p2="20", total="80"))
        informes, codigo = self.correr("calificacion-valida.md")
        self.assertEqual(codigo, 1)
        self.assertIn("P2 pasaría de 20 a 40", mensajes(informes))
        self.assertIn("--forzar", mensajes(informes))

    def test_y_no_toca_el_csv(self):
        self.sembrar(validada(p2="20", total="80"))
        antes = self.crudo()
        self.correr("calificacion-valida.md")
        self.assertEqual(self.crudo(), antes)

    def test_ni_escribe_los_informes(self):
        self.sembrar(validada(p2="20", total="80"))
        self.correr("calificacion-valida.md")
        self.assertFalse(os.path.isdir(self.informes))

    def test_una_fila_ok_identica_no_se_degrada(self):
        # Re-correr la tanda entera no puede desvalidar lo que el docente aprobó.
        self.sembrar(validada())
        informes, codigo = self.correr("calificacion-valida.md")
        self.assertEqual(codigo, 0, mensajes(informes))
        self.assertEqual(self.fila("juan-perez")["estado"], "ok")
        self.assertIn("se deja como está", mensajes(informes, "advertencias"))

    def test_forzar_pisa_la_fila_y_la_devuelve_a_pendiente_de_revision(self):
        # Si los puntajes cambiaron, la validación anterior era de otros números.
        self.sembrar(validada(p2="20", total="80"))
        informes, codigo = self.correr("calificacion-valida.md", forzar=True)
        self.assertEqual(codigo, 0, mensajes(informes))
        self.assertEqual(self.fila("juan-perez")["estado"], "pendiente_revision")
        self.assertEqual(self.fila("juan-perez")["P2"], "40")
        self.assertIn("se pisó una fila validada", mensajes(informes, "advertencias"))

    def test_una_fila_pendiente_se_pisa_sin_drama(self):
        self.sembrar(dict(validada(p2="20", total="80"), estado="pendiente_revision"))
        informes, codigo = self.correr("calificacion-valida.md")
        self.assertEqual(codigo, 0, mensajes(informes))
        self.assertEqual(self.fila("juan-perez")["P2"], "40")


class NoEscribeSiAlgoFalla(Base):

    def test_una_calificacion_rota_no_escribe_nada(self):
        informes, codigo = self.correr("calificacion-cita-inventada.md")
        self.assertEqual(codigo, 1)
        self.assertFalse(os.path.isfile(self.csv))
        self.assertFalse(os.path.isdir(self.informes))

    def test_una_rota_entre_varias_buenas_tampoco_escribe_las_buenas(self):
        informes, codigo = self.correr("calificacion-valida.md",
                                       "calificacion-cita-inventada.md")
        self.assertEqual(codigo, 1)
        self.assertFalse(os.path.isfile(self.csv))
        self.assertIn("no se registra nada", mensajes(informes))

    def test_no_toca_un_csv_que_ya_existia(self):
        self.sembrar({"alumno": "pedro-luna", "P1": "20", "P2": "20", "P3": "0",
                      "total": "40", "estado": "pendiente_revision"})
        antes = self.crudo()
        self.correr("calificacion-cita-inventada.md")
        self.assertEqual(self.crudo(), antes)

    def test_una_calificacion_fuera_de_formato_da_dos(self):
        self.assertEqual(self.correr("calificacion-formato-roto.md")[1], 2)

    def test_una_rubrica_rota_no_escribe_nada(self):
        _, codigo = self.correr("calificacion-valida.md",
                                rubrica=os.path.join(EJEMPLOS, "rota-niveles.yaml"))
        self.assertEqual(codigo, 1)
        self.assertFalse(os.path.isfile(self.csv))


class CsvAjeno(Base):

    def test_un_csv_de_otro_examen_da_dos(self):
        with open(self.csv, "w", encoding="utf-8", newline="") as f:
            f.write("alumno,P1,P2,P3,P4,total,estado\n")
        informes, codigo = self.correr("calificacion-valida.md")
        self.assertEqual(codigo, 2)
        self.assertIn("no se mezclan dos exámenes", mensajes(informes))


class Informes(Base):

    def setUp(self):
        Base.setUp(self)
        self.correr("calificacion-valida.md", "calificacion-con-dudosos.md")

    def leer(self, alumno):
        with open(os.path.join(self.informes, "%s.md" % alumno),
                  encoding="utf-8") as f:
            return f.read()

    def test_escribe_un_informe_por_alumno(self):
        self.assertEqual(sorted(os.listdir(self.informes)),
                         ["juan-perez.md", "maria-gomez.md"])

    def test_trae_enunciado_respuesta_cita_criterio_y_explicacion(self):
        texto = self.leer("juan-perez")
        self.assertIn("Explicá el rol de la mitocondria", texto)
        self.assertIn("> La mitocondria es donde ocurre", texto)
        self.assertIn('Cita: "ahí se produce el ATP"', texto)
        self.assertIn("Criterio: P1 · nivel logrado = 40 pts", texto)
        self.assertIn("Explicación: Ubica la fosforilación", texto)

    def test_cierra_con_el_desglose_y_el_total(self):
        texto = self.leer("juan-perez")
        self.assertIn("## Desglose", texto)
        self.assertIn("| **Total** |  | **100** | **100** |", texto)
        self.assertIn("no arrastrado", texto)

    def test_el_dudoso_dice_el_motivo_y_no_inventa_puntaje(self):
        texto = self.leer("maria-gomez")
        self.assertIn("## P3 · dudoso (no_detectada)", texto)
        self.assertIn("Sin calificar: no_detectada", texto)
        self.assertIn("| P3 | dudoso | — | 20 |", texto)

    def test_dice_que_la_nota_la_valida_el_docente(self):
        self.assertIn("Nota provisoria: la valida el docente", self.leer("juan-perez"))


class InformeDeHojaEnBlanco(Base):
    """El informe de una pregunta sin contestar: se califica y no tiene cita."""

    def setUp(self):
        Base.setUp(self)
        self.correr("calificacion-en-blanco.md")
        with open(os.path.join(self.informes, "hoja-en-blanco.md"),
                  encoding="utf-8") as f:
            self.texto = f.read()

    def test_no_escribe_una_cita_que_no_existe(self):
        self.assertNotIn('Cita: "None"', self.texto)

    def test_explica_por_que_no_hay_cita(self):
        self.assertIn("Sin cita: la hoja está en blanco", self.texto)

    def test_dice_que_la_pregunta_estaba_y_no_la_contestó(self):
        self.assertIn("la dejó sin contestar", self.texto)

    def test_igual_lleva_su_criterio_y_su_puntaje(self):
        self.assertIn("Criterio: P3 · nivel en_blanco = 0 pts", self.texto)


class LineaDeComandos(Base):

    def correr_cli(self, *argumentos):
        proceso = subprocess.Popen(
            [sys.executable, REGISTRADOR] + list(argumentos),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=PROYECTO)
        salida = proceso.communicate()[0].decode("utf-8", "replace")
        return proceso.returncode, salida

    def caso(self, *nombres):
        return ([RUBRICA] + [archivo(n) for n in nombres]
                + ["--transcripciones", TRANSCRIPCIONES, "--csv", self.csv,
                   "--informes", self.informes])

    def test_exit_cero_y_escribe(self):
        codigo, salida = self.correr_cli(*self.caso("calificacion-valida.md"))
        self.assertEqual(codigo, 0, salida)
        self.assertIn("pendiente_revision", self.crudo())

    def test_exit_uno_con_calificacion_rota(self):
        codigo, salida = self.correr_cli(*self.caso("calificacion-cita-inventada.md"))
        self.assertEqual(codigo, 1)
        self.assertIn("RECHAZADA", salida)

    def test_salida_json(self):
        codigo, salida = self.correr_cli(*(self.caso("calificacion-valida.md")
                                           + ["--json"]))
        self.assertEqual(codigo, 0, salida)
        self.assertTrue(all(i["valida"] for i in json.loads(salida)))

    def test_nunca_imprime_traceback(self):
        for nombre in ("calificacion-formato-roto.md", "calificacion-sin-transcripcion.md"):
            codigo, salida = self.correr_cli(*self.caso(nombre))
            self.assertNotIn("Traceback", salida)
            self.assertEqual(codigo, 2, salida)


# --- cerrar-tanda.py: las tres evidencias ------------------------------------

class BaseCierre(Base):
    """Registra primero: sin CSV ni informes no hay nada que cerrar."""

    CALIFICACIONES = ("calificacion-valida.md", "calificacion-con-dudosos.md")

    def setUp(self):
        Base.setUp(self)
        _, codigo = self.correr(*self.CALIFICACIONES)
        self.assertEqual(codigo, 0, "el registro previo tiene que dar 0")

    def cerrar(self, *nombres, **opciones):
        manifiesto = opciones.pop("manifiesto", MANIFIESTO)
        rutas = opciones.pop("rutas", None)
        assert not opciones, opciones
        if rutas is None:
            rutas = [archivo(n) for n in (nombres or self.CALIFICACIONES)]
        return cierre.cerrar(RUBRICA, manifiesto, rutas, ruta_csv=self.csv,
                             dir_informes=self.informes,
                             dir_transcripciones=TRANSCRIPCIONES)

    def informe_de(self, alumno, texto="da igual\n"):
        with open(os.path.join(self.informes, "%s.md" % alumno), "w",
                  encoding="utf-8") as f:
            f.write(texto)


class CierreCompleto(BaseCierre):

    def setUp(self):
        BaseCierre.setUp(self)
        self.informes_, self.evidencias, self.codigo = self.cerrar()

    def test_una_tanda_completa_cierra(self):
        self.assertEqual(self.codigo, 0, mensajes(self.informes_))

    def test_el_conteo_compara_las_tres_listas(self):
        conteo = self.evidencias["conteo"]
        self.assertTrue(conteo["coincide"])
        self.assertEqual(conteo["manifiesto"], ["juan-perez", "maria-gomez"])
        self.assertEqual(conteo["csv"], ["juan-perez", "maria-gomez"])
        self.assertEqual(conteo["informes"], ["juan-perez", "maria-gomez"])

    def test_la_tabla_trae_puntaje_por_pregunta_y_total(self):
        juan = self.evidencias["resumen"][0]
        self.assertEqual(juan["alumno"], "juan-perez")
        self.assertEqual(juan["puntajes"], {"P1": "40", "P2": "40", "P3": "20"})
        self.assertEqual(juan["total"], "100")
        self.assertEqual(juan["estado"], "pendiente_revision")

    def test_la_celda_sin_calificar_dice_dudoso(self):
        maria = self.evidencias["resumen"][1]
        self.assertEqual(maria["puntajes"], {"P1": "dudoso", "P2": "0", "P3": "dudoso"})
        self.assertEqual(maria["estado"], "dudoso")

    def test_lista_los_dudosos_con_alumno_pregunta_y_motivo(self):
        self.assertEqual([(d["alumno"], d["pregunta"], d["motivo"])
                          for d in self.evidencias["dudosos"]],
                         [("maria-gomez", "P1", "ilegible"),
                          ("maria-gomez", "P3", "no_detectada")])

    def test_un_dudoso_no_impide_cerrar(self):
        # Un dudoso es una evidencia, no un error: lo que no puede pasar es que
        # quede escondido.
        self.assertTrue(self.evidencias["dudosos"])
        self.assertEqual(self.codigo, 0)

    def test_recuerda_que_la_nota_la_valida_el_docente(self):
        avisos = mensajes(self.informes_, "advertencias")
        self.assertIn("sin validar por el docente", avisos)
        self.assertIn("2 preguntas quedan sin calificar", avisos)


class ConteoDelCierre(BaseCierre):

    def test_falta_un_informe_y_la_tanda_no_esta_terminada(self):
        os.remove(os.path.join(self.informes, "maria-gomez.md"))
        informes, evidencias, codigo = self.cerrar()
        self.assertEqual(codigo, 1)
        self.assertIn("maria-gomez está en el manifiesto y no tiene informe",
                      mensajes(informes))
        self.assertFalse(evidencias["conteo"]["coincide"])

    def test_un_informe_de_mas_frena(self):
        self.informe_de("pedro-luna")
        _, _, codigo = self.cerrar()
        self.assertEqual(codigo, 1)

    def test_falta_la_fila_en_el_csv(self):
        self.sembrar(validada("juan-perez"))
        informes, _, codigo = self.cerrar()
        self.assertEqual(codigo, 1)
        self.assertIn("no tiene fila", mensajes(informes))

    def test_una_fila_ajena_al_manifiesto_frena(self):
        self.sembrar(validada("juan-perez"), validada("maria-gomez"),
                     validada("pedro-luna"))
        informes, _, codigo = self.cerrar()
        self.assertEqual(codigo, 1)
        self.assertIn("una fila de pedro-luna", mensajes(informes))

    def test_los_numeros_pueden_coincidir_y_el_cierre_fallar(self):
        # La prueba que justifica comparar por nombre: 2 = 2 = 2 y aun así la
        # tanda está mal.
        os.remove(os.path.join(self.informes, "maria-gomez.md"))
        self.informe_de("pedro-luna")
        informes, evidencias, codigo = self.cerrar()
        conteo = evidencias["conteo"]
        self.assertEqual(len(conteo["manifiesto"]), len(conteo["csv"]))
        self.assertEqual(len(conteo["csv"]), len(conteo["informes"]))
        self.assertEqual(codigo, 1)
        self.assertIn("maria-gomez", mensajes(informes))
        self.assertIn("pedro-luna", mensajes(informes))


class ElCierreReVerifica(BaseCierre):

    def test_una_calificacion_rota_frena_aunque_el_conteo_de(self):
        informes, evidencias, codigo = self.cerrar("calificacion-cita-inventada.md",
                                                   "calificacion-con-dudosos.md")
        self.assertEqual(codigo, 1)
        self.assertIn("sin verificar: 1 de 2 calificaciones", mensajes(informes))

    def test_y_no_calcula_ninguna_evidencia(self):
        _, evidencias, _ = self.cerrar("calificacion-cita-inventada.md",
                                       "calificacion-con-dudosos.md")
        self.assertIsNone(evidencias["conteo"])
        self.assertEqual(evidencias["resumen"], [])
        self.assertEqual(evidencias["dudosos"], [])

    def test_una_calificacion_fuera_de_formato_da_dos(self):
        _, _, codigo = self.cerrar("calificacion-formato-roto.md")
        self.assertEqual(codigo, 2)


class CierreSinRegistro(BaseCierre):

    def test_sin_csv_manda_a_registrar(self):
        os.remove(self.csv)
        informes, _, codigo = self.cerrar()
        self.assertEqual(codigo, 1)
        self.assertIn("corré registrar-notas.py antes de cerrar", mensajes(informes))

    def test_sin_calificaciones_no_hay_tanda(self):
        informes, _, codigo = self.cerrar(rutas=[])
        self.assertEqual(codigo, 1)
        self.assertIn("la tanda no se corrigió todavía", mensajes(informes))

    def test_un_manifiesto_de_otro_examen_frena(self):
        informes, _, codigo = self.cerrar(
            manifiesto=os.path.join(TRANSCRIPCIONES, "manifiesto-ajeno.md"))
        self.assertEqual(codigo, 1)
        self.assertIn("no se cierra una tanda contra otra rúbrica", mensajes(informes))

    def test_un_manifiesto_fuera_de_formato_da_dos(self):
        informes, _, codigo = self.cerrar(
            manifiesto=os.path.join(TRANSCRIPCIONES, "manifiesto-formato-roto.md"))
        self.assertEqual(codigo, 2)
        self.assertIn("línea 9", mensajes(informes))


class CalificacionesDelDirectorio(BaseCierre):
    """Sin rutas en la línea de comandos, las toma de donde las deja el pipeline."""

    # En una tanda de verdad los archivos se llaman <alumno>.calificacion.md; en
    # ejemplos/ tienen nombre de caso de prueba. Se copian con el nombre real,
    # que es lo que el glob del cierre busca.
    ALUMNOS = (("juan-perez", "calificacion-valida.md"),
               ("maria-gomez", "calificacion-con-dudosos.md"))

    def armar_tanda(self):
        tanda = os.path.join(self.directorio, "tanda")
        os.makedirs(tanda)
        shutil.copy(MANIFIESTO, os.path.join(tanda, "manifiesto.md"))
        for alumno, nombre in self.ALUMNOS:
            shutil.copy(archivo(nombre),
                        os.path.join(tanda, "%s.calificacion.md" % alumno))
            shutil.copy(os.path.join(TRANSCRIPCIONES, "%s.transcripcion.md" % alumno),
                        tanda)
        return os.path.join(tanda, "manifiesto.md")

    def test_toma_las_del_directorio_del_manifiesto(self):
        manifiesto = self.armar_tanda()
        informes, evidencias, codigo = cierre.cerrar(
            RUBRICA, manifiesto, ruta_csv=self.csv, dir_informes=self.informes)
        self.assertEqual(codigo, 0, mensajes(informes))
        self.assertTrue(evidencias["conteo"]["coincide"])

    def test_no_confunde_una_transcripcion_con_una_calificacion(self):
        directorio = os.path.dirname(self.armar_tanda())
        self.assertEqual(
            [os.path.basename(p)
             for p in cierre.calificaciones_del_directorio(directorio)],
            ["juan-perez.calificacion.md", "maria-gomez.calificacion.md"])


class LineaDeComandosCierre(BaseCierre):

    def correr_cli(self, *argumentos):
        proceso = subprocess.Popen(
            [sys.executable, CERRADOR] + list(argumentos),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=PROYECTO)
        salida = proceso.communicate()[0].decode("utf-8", "replace")
        return proceso.returncode, salida

    def caso(self, manifiesto=MANIFIESTO):
        return ([RUBRICA, manifiesto]
                + [archivo(n) for n in self.CALIFICACIONES]
                + ["--transcripciones", TRANSCRIPCIONES, "--csv", self.csv,
                   "--informes", self.informes])

    def test_exit_cero_y_las_tres_evidencias_en_pantalla(self):
        codigo, salida = self.correr_cli(*self.caso())
        self.assertEqual(codigo, 0, salida)
        self.assertIn("CONTEO ENTRADA/SALIDA", salida)
        self.assertIn("TABLA RESUMEN", salida)
        self.assertIn("CASOS DUDOSOS", salida)
        self.assertIn("tanda CERRADA", salida)

    def test_la_tabla_alinea_alumno_preguntas_total_y_estado(self):
        _, salida = self.correr_cli(*self.caso())
        self.assertIn("alumno       P1      P2  P3      total  estado", salida)
        self.assertIn("juan-perez   40      40  20      100    pendiente_revision", salida)
        self.assertIn("maria-gomez  dudoso  0   dudoso  0      dudoso", salida)

    def test_no_ahoga_las_evidencias_con_informes_vacios(self):
        _, salida = self.correr_cli(*self.caso())
        self.assertNotIn("Sin observaciones", salida)

    def test_una_tanda_incompleta_no_cierra(self):
        os.remove(os.path.join(self.informes, "maria-gomez.md"))
        codigo, salida = self.correr_cli(*self.caso())
        self.assertEqual(codigo, 1)
        self.assertIn("tanda NO CERRADA", salida)

    def test_salida_json(self):
        codigo, salida = self.correr_cli(*(self.caso() + ["--json"]))
        self.assertEqual(codigo, 0, salida)
        datos = json.loads(salida)
        self.assertTrue(datos["conteo"]["coincide"])
        self.assertEqual(len(datos["resumen"]), 2)
        self.assertEqual([d["pregunta"] for d in datos["dudosos"]], ["P1", "P3"])

    def test_nunca_imprime_traceback(self):
        for nombre in ("manifiesto-formato-roto.md", "manifiesto-campo-desconocido.md"):
            codigo, salida = self.correr_cli(
                *self.caso(os.path.join(TRANSCRIPCIONES, nombre)))
            self.assertNotIn("Traceback", salida)
            self.assertEqual(codigo, 2, salida)


if __name__ == "__main__":
    unittest.main(verbosity=1)
