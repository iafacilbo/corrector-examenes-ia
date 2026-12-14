---
name: generar-rubrica
description: Entrevista al docente para construir la rúbrica de evaluación de un examen antes de corregirlo, y la guarda como YAML estructurado más un espejo Markdown legible. Usá esta skill cuando el usuario quiera crear, armar, definir o cargar la rúbrica de un examen, parcial, práctico o evaluación; cuando diga que quiere "preparar el criterio de corrección"; o cuando pida corregir una tanda y todavía no exista la rúbrica correspondiente en rubricas/.
---

# Generar rúbrica

Construir, **con el docente**, la rúbrica que después usará `corregir-tanda`. La rúbrica
resultante es la única autoridad de la corrección: lo que no quede escrito acá, no se
puede calificar después.

Si tiene el examen en PDF, no se lo entrevista desde cero: se lee el examen, se le propone
un borrador y él **corrige y aprueba**, pregunta por pregunta. Lo que el PDF no puede dar
—el criterio— sigue siendo entrevista, porque no está impreso en ningún lado.

## Cómo entrevistar

Hacé las preguntas **DE UNA EN UNA**, esperando la respuesta antes de la siguiente.
Nunca las presentes todas juntas ni agrupadas por bloque. Si una respuesta es vaga
("que esté bien explicado", "lo importante del tema"), repreguntá sobre esa misma
pregunta hasta convertirla en algo observable en la hoja del alumno, antes de avanzar.

## La escala

Las preguntas **abiertas** (`desarrollo`, `razonamiento_critico`, `razonamiento_matematico`)
llevan **5 niveles**. Los nombres los elige el docente; la escala por defecto es:

`logrado` · `casi_logrado` · `parcial` · `incipiente` · `no_logrado`

Las **cerradas** (`seleccion_multiple`, `verdadero_falso`) llevan **3**: correcto,
incorrecto y en blanco. No hay un cuarto estado entre marcar bien, marcar mal y no marcar.

Elegí la categoría por lo que la pregunta le pide al alumno, no por la materia:
`desarrollo` explica o describe; `razonamiento_critico` toma posición y la sostiene;
`razonamiento_matematico` plantea un procedimiento y llega a un resultado.

## Secuencia

### Fase 0 — Leer el examen

1. Preguntá si tiene el examen en PDF y pedile la ruta. **Si no lo tiene, saltá a la
   Fase 1** y entrevistalo pregunta por pregunta: es el camino largo, pero sirve igual.

Con el PDF:

2. **Leelo** con la herramienta Read. Leer `examenes/` está permitido; escribir ahí, no.
3. **Pedile la materia** (matemática, lengua, historia, ciencias naturales, filosofía…):
   de ahí sale el banco de descriptores. Miralo antes de redactar nada:

   ```bash
   python3 .claude/scripts/preparar-rubrica.py plantillas <materia> <categoria>
   ```

   Son plantillas con `{huecos}`, no criterios. Los huecos los llena el contenido de
   **esa** pregunta. Si la materia no tiene banco propio, salen las de `general`.

4. **Escribí `rubricas/<examen>.borrador.md`** con lo que el examen dice y lo que las
   plantillas proponen. Formato exacto abajo. Toda pregunta arranca en `aprobado: no`.

5. **Lo que no se lee, no se completa.** Página borrosa, enunciado cortado, pregunta que
   no se distingue: ese `enunciado:` queda **vacío** y se lo pedís tipeado al docente.
   Nunca escribas "lo que seguramente decía". Es la misma regla que `[ILEGIBLE]` en
   `corregir-tanda`.

6. **Presentáselo pregunta por pregunta**, no todo junto: enunciado, categoría, puntaje y
   los 5 descriptores. Preguntale qué cambia. Es una **propuesta editable**, nunca un
   default: escribí `aprobado: si` sólo cuando él dijo explícitamente que esa pregunta
   está bien.

### Fase 1 — Estructura del examen

Con borrador, esto es confirmar tres cosas y seguir. Sin borrador, son cinco preguntas:

1. ¿Cómo se llama esta evaluación? (sale de ahí el nombre del archivo)
2. ¿Cuántas preguntas tiene el examen en total?
3. ¿Cuál es el puntaje máximo del examen completo?
4. ¿Cuántas preguntas hay de cada categoría?
5. ¿Cuál es la ponderación máxima de cada pregunta?

`Σ ponderaciones = puntaje máximo del examen`. El validador lo verifica, pero si ya ves
que no cierra, decilo ahí mismo y corregilo con él.

### Fase 2 — Preguntas cerradas

Para cada pregunta de selección múltiple o verdadero/falso, una a la vez:

6. el enunciado literal (si salió del PDF, alcanza con que lo confirme);
7. la opción correcta;
8. si una respuesta en blanco vale distinto que una incorrecta.

### Fase 3 — Preguntas abiertas

Para cada una, una a la vez, en este orden. Las preguntas 9 y 12 el borrador ya las trae
propuestas; el resto es criterio del docente y no sale de ningún PDF:

9. El enunciado tal cual aparece en el examen. **Con borrador: confirmalo.**
10. ¿Qué idea central necesita escribir el estudiante para obtener la calificación máxima?
11. ¿Qué elementos quitan puntos? (errores conceptuales, omisiones, contradicciones)
    Por cada uno, preguntá **cuántos puntos resta**. Una penalización sin número no
    sirve: deja a criterio de quien corrige cuánto vale. Si no hay ninguna, que lo diga.
12. Los **5 niveles ponderados**: qué tiene que contener la respuesta para cada uno y
    cuántos puntos vale. **Con borrador: leele los 5 y preguntá cuál está mal.** Ese es
    el trabajo que el banco de descriptores existe para ahorrar; lo que no ahorra es que
    los apruebe.
13. La respuesta perfecta de ejemplo.
14. Para probar que esos 5 descriptores separan respuestas reales, pedile **una respuesta
    piloto por nivel** —cinco—: la que él daría por logrado, la casi lograda, la parcial,
    la incipiente y la no lograda. Puede escribirlas o pegarlas de un examen viejo.
    Decile que no las corrija ni las mejore: sirven crudas, como las escribiría un alumno.
    Si no tiene, no insistas: esa pregunta queda registrada como **sin calibrar** y se lo
    avisás al cerrar.

Las preguntas cerradas no se calibran: en "Marca la opción b." no hay nada que
discriminar.

## El borrador — `rubricas/<examen>.borrador.md`

Archivo intermedio, fuera del `.yaml`. Campos sueltos, uno por línea, y bloques `>` para
lo que ocupa varios renglones: **no es YAML**. Lo que no encaje corta con exit 2 y el
número de línea.

```markdown
# Borrador de rúbrica — evaluacion-parcial-filosofia

examen: evaluacion-parcial-filosofia
origen: examenes/parcial-filosofia.pdf
puntaje_maximo: 100

## P1

aprobado: no
pagina: 1
categoria: desarrollo
puntaje_maximo: 25

enunciado:
> Explique por qué, según Harari, la función primaria de la información no es
> reflejar la verdad objetiva sino conectar a las personas.

nivel: logrado · 25 · Reconstruye la tesis de Harari y nombra el argumento que la sostiene.
nivel: casi_logrado · 18 · Reconstruye la tesis de Harari sin nombrar el argumento que la sostiene.
nivel: parcial · 12 · Menciona el tema que trata Harari sin reconstruir ninguna tesis.
nivel: incipiente · 5 · Nombra a Harari o el concepto sin decir qué sostiene.
nivel: no_logrado · 0 · Atribuye a Harari una tesis que no es la suya, o no lo menciona.

penalizaciones: ninguna

respuesta_modelo:
> Para Harari la información conecta antes que describir: las redes humanas se
> sostienen en relatos compartidos, no en su exactitud.
```

Cada penalización va en su propia línea, `penalizacion: <texto>: -N`, con el número
explícito. Si no hay ninguna, `penalizaciones: ninguna`.

Revisalo apenas lo escribas:

```bash
python3 .claude/scripts/preparar-rubrica.py verificar rubricas/<examen>.borrador.md
```

Las preguntas `sin aprobar` salen como AVISO: es el estado normal antes de que el docente
las lea. Un `{hueco}` de plantilla sin rellenar, en cambio, es **error**: la plantilla
cruda no es un criterio.

## Salida

Mostrá un resumen legible de toda la rúbrica y **esperá la aprobación explícita del
docente**. Recién entonces:

```bash
python3 .claude/scripts/preparar-rubrica.py volcar rubricas/<examen>.borrador.md rubricas/<examen>.yaml
```

**Se niega mientras quede una sola pregunta en `aprobado: no`**, y te dice cuáles. No lo
sortees escribiendo el `.yaml` a mano: esa negativa es la garantía de que la rúbrica sigue
siendo del docente y no un default que nadie miró.

Sin borrador —el camino de entrevista— escribí vos `rubricas/<examen>.yaml` con la
estructura que exige `.claude/rules/rubricas.md`:

```yaml
examen: parcial-1-biologia
puntaje_maximo: 100
preguntas:
  - id: P1
    categoria: desarrollo
    enunciado: "Explicá el rol de la mitocondria en la respiración celular."
    puntaje_maximo: 40
    niveles:
      - nombre: logrado
        puntos: 40
        descriptor: "Nombra la mitocondria como sitio de la fosforilación oxidativa y relaciona el proceso con la producción de ATP."
      - nombre: casi_logrado
        puntos: 30
        descriptor: "Ubica la producción de ATP en la mitocondria pero no nombra la fosforilación oxidativa."
      - nombre: parcial
        puntos: 20
        descriptor: "Menciona producción de ATP sin ubicar el proceso en la mitocondria, o al revés."
      - nombre: incipiente
        puntos: 10
        descriptor: "Nombra la mitocondria o el ATP como palabra suelta, sin describir ningún proceso."
      - nombre: no_logrado
        puntos: 0
        descriptor: "No menciona ni ATP ni fosforilación oxidativa en toda la respuesta."
    penalizaciones:
      - "Afirma que la mitocondria realiza fotosíntesis: -5"
    respuesta_modelo: "La mitocondria es el organelo donde ocurre la fosforilación oxidativa. Allí la cadena de transporte de electrones genera el gradiente de protones que la ATP sintasa usa para producir ATP."
```

Cada escalar va en **una sola línea** entre comillas: el parser no soporta bloques `|`.

## Validación — antes de darla por terminada

Con el `.yaml` escrito, corré:

```bash
python3 .claude/scripts/validar-rubrica.py rubricas/<examen>.yaml
```

- **Exit ≠ 0**: la rúbrica no sirve para corregir. Mostrale el informe completo al
  docente, arreglá **con él** cada error —no inventes el criterio faltante— y volvé a
  validar. No escribas el espejo `.md` ni le digas que puede corregir.
- **Exit 0**: la rúbrica está bien formada. Todavía no está probada: seguí con la
  calibración.

Si el validador deja avisos (`AVISO`), no frenan, pero mostráselos igual antes de cerrar.
Qué revisa cada regla está en `.claude/scripts/LEEME.md`.

## Calibración — probar que los descriptores discriminen

El validador dice que la rúbrica está **bien formada**. Que un descriptor separe dos
respuestas reales es otra cosa, y se descubre tarde: corrigiendo el examen 15 de 40. Los
pilotos de la pregunta 14 son el test unitario de la rúbrica, y hay que correrlo **antes**
del espejo `.md`, que es el punto en que la rúbrica queda congelada.

**1. Escribí `rubricas/<examen>.calibracion.md`** con los pilotos, uno por bloque. Formato
exacto en `.claude/rules/rubricas.md`:

```markdown
## P1 · piloto 1

esperado: logrado

respuesta:
> La mitocondria es donde ocurre la fosforilación oxidativa y ahí se
> produce el ATP que la célula usa como energía.
```

`esperado` es el nivel que dijo el docente, con el `nombre` tal cual está en el `.yaml`.
`asignado` y `cita` los completás vos en el paso 4.

**2. Armá el material del calificador ciego:**

```bash
python3 .claude/scripts/calibrar-rubrica.py preparar rubricas/<examen>.yaml rubricas/<examen>.calibracion.md --json
```

**3. Por cada pregunta del brief, lanzá un subagente** (`general-purpose`). Uno por
pregunta, no uno para todas. El prompt se arma **pegando el bloque de esa pregunta tal
cual sale del comando**: si lo reconstruís de memoria se filtra qué nivel esperaba el
docente y la calificación deja de ser ciega, que es lo único que hace válido este test.

> Sos el corrector. Calificá cada una de estas respuestas contra la rúbrica que sigue y
> **sólo** contra ella.
>
> - No uses tu propio criterio sobre el tema, aunque la respuesta parezca obviamente
>   buena o mala. Lo que no está en la rúbrica no suma ni resta.
> - No premies ni castigues redacción, letra u ortografía salvo que la rúbrica lo diga.
> - Si una respuesta es genuinamente ambigua entre dos niveles, **no elijas**: devolvé
>   `dudoso`.
>
> \<acá va, pegado literal, el bloque JSON de esa pregunta\>
>
> Devolvé una línea por respuesta, con este formato exacto y nada más:
>
> `<id> · <nombre del nivel, o dudoso> · "<cita>"`
>
> La cita es **una sola**, literal y textual, del fragmento de esa respuesta que justifica
> el nivel. Tiene que aparecer palabra por palabra: no la parafrasees, no la acortes con
> puntos suspensivos y no juntes dos fragmentos sueltos.

**4. Volcá el resultado** al `.calibracion.md`: agregá `asignado:` y `cita:` a cada
bloque. El subagente responde por `id` (`P1-a`, `P1-b`, …) y el archivo va por número de
piloto: emparejalos **por el texto de la respuesta**, no por el orden, que está barajado a
propósito.

**5. Compará:**

```bash
python3 .claude/scripts/calibrar-rubrica.py comparar rubricas/<examen>.yaml rubricas/<examen>.calibracion.md
```

- **Exit ≠ 0**: mostrale la tabla al docente. Un `NO COINCIDE` o un `DUDOSO` significa que
  el descriptor no separa lo que él separa. Reescribilo **con él** —no lo arregles vos— y
  volvé a pedirle **aprobación explícita** del descriptor nuevo, porque estás cambiando la
  rúbrica que ya aprobó. Después: validar de nuevo, calibrar de nuevo. Los pilotos no
  cambian; el subagente ciego se lanza otra vez, en frío.
- **Exit 0**: recién ahí escribí `rubricas/<examen>.md` — espejo legible, una tabla por
  pregunta, para que el docente la revise o la imprima — y decile que ya puede correr
  `corregir-tanda` con esta rúbrica.

Si quedaron avisos de `sin calibrar`, **nombrale cada pregunta**: son descriptores que
nunca se probaron contra una respuesta real.
