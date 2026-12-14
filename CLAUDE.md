# Corrector de exámenes

Skill de Claude Code que permite a un docente calificar exámenes escaneados sin leer
cada respuesta a mano. El entregable final es la skill: no se propone convertirlo en
app web, API ni servicio en la nube.

- `examenes/` — escaneos de entrada, tal como los entregó el docente.
- `rubricas/` — rúbricas aprobadas (`.yaml` fuente de verdad + `.md` espejo legible).
- `resultados/` — `notas.csv` maestro + `informes/<alumno>.md`.

## Pipeline obligatorio

`transcribir → segmentar → calificar → verificar → registrar`

No se saltean pasos ni se fusionan dos en uno. No se registra nada antes de verificar.

## Una calificación es válida solo si cumple las tres

1. **Cita textual**: la cita literal de la respuesta del alumno que justifica el puntaje.
2. **Criterio explícito**: el criterio y nivel exacto de la rúbrica aplicado
   (ej: `P3 · criterio 2 · nivel Logrado = 3 pts`).
3. **Suma recalculada**: `total = Σ parciales` y `total ≤ puntaje_maximo` del examen.

Si falta cualquiera de las tres, la calificación **no se registra**: la pregunta va a
casos dudosos con `estado = dudoso`.

## Errores prohibidos

- **Calificar con criterio propio.** La rúbrica manda, aunque la respuesta parezca
  obviamente buena o obviamente mala. Lo que no está en la rúbrica no suma ni resta.
- **Dejarse influir por el alumno.** El nombre, el rendimiento previo y el puntaje de
  otras preguntas no entran en la calificación de esta respuesta.
- **Rellenar lo ilegible.** Nunca inferir "lo que seguramente quiso decir". Letra
  ilegible, respuesta ambigua o pregunta no detectada → caso dudoso, no interpretación.

## Decisiones cerradas — no re-discutir

- La **rúbrica es la única autoridad**. No se ajustan, ponderan ni flexibilizan
  criterios sobre la marcha. Si la rúbrica es incompleta, se frena y se avisa al
  docente; no se improvisa el criterio faltante.
- La **nota final la valida un humano**. Ninguna nota es definitiva ni se publica sin
  revisión del docente.
- Las filas del CSV ya validadas por el docente (`estado = ok`) no se sobrescriben en
  una corrida posterior sin avisarle explícitamente y pedirle confirmación.

## Evidencia antes de declarar terminada una tanda

Las tres, en pantalla, antes de decir que está corregida:

1. **Conteo entrada/salida**: exámenes en `examenes/` = filas en `notas.csv` =
   informes en `resultados/informes/`. Si los tres números no coinciden, no está lista.
2. **Tabla resumen**: alumno → nota final → puntaje por pregunta.
3. **Lista de casos dudosos**: cada examen o pregunta que quedó sin calificar y por qué
   (ilegible, ambiguo, pregunta no detectada, criterio faltante en la rúbrica).
