---
name: corregir-tanda
description: Corrige una tanda completa de exámenes escaneados contra una rúbrica aprobada, siguiendo el pipeline transcribir → segmentar → calificar → verificar → registrar, y produce el CSV maestro de notas más un informe por alumno con citas textuales y criterios aplicados. Usá esta skill cuando el usuario quiera calificar, corregir o evaluar exámenes, parciales o pruebas escaneadas; cuando pida "las notas del curso"; o cuando mencione procesar los PDFs de examenes/.
---

# Corregir tanda

Corregir todos los exámenes de `examenes/` contra una rúbrica aprobada de `rubricas/`.

**Cada paso llama a su script y el paso siguiente no arranca sin exit 0 del anterior.**
El modelo hace el juicio —leer la letra, elegir el nivel—; los scripts comprueban que ese
juicio esté justificado. Ninguno de los dos hace el trabajo del otro.

Los siete scripts, sus exit codes y —sobre todo— **qué NO verifica cada uno** están en
`.claude/scripts/LEEME.md`. Leelo si un informe no se entiende.

## Antes de empezar

1. Confirmá qué rúbrica se aplica. Si no existe la rúbrica del examen, **frená** y
   ofrecé correr `generar-rubrica`. No se corrige sin rúbrica.
2. Validá la rúbrica:

   ```bash
   python3 .claude/scripts/validar-rubrica.py rubricas/<examen>.yaml
   ```

   **Exit ≠ 0 → frená acá**: mostrá el informe completo, decile al docente que la rúbrica
   se arregla en `generar-rubrica` y no empieces el pipeline. Ni transcribas. No corrijas
   la rúbrica vos ni deduzcas el criterio que falta.
3. Mirá si está calibrada:

   ```bash
   python3 .claude/scripts/calibrar-rubrica.py comparar rubricas/<examen>.yaml rubricas/<examen>.calibracion.md
   ```

   Esto **no frena**. Si el archivo no existe, o hay preguntas `sin calibrar`, nombrale
   cuáles al docente antes de arrancar: esos descriptores nunca se probaron contra una
   respuesta real, así que es más probable que caigan en dudosos.
4. Listá `examenes/` y decí con qué vas a trabajar. Los escaneos llegan como **un solo PDF
   con toda la tanda**: contar archivos da 1, no 30. El número de alumnos sale del
   manifiesto, no del `ls`.

## Pipeline — en este orden, sin saltear ni fusionar pasos

### 1. Manifiesto — quién es quién en el PDF

Leé el PDF y proponé `resultados/tanda/manifiesto.md`: alumno → rango de páginas.

```markdown
examen: primer-parcial-ciencias-naturales
origen: examenes/tanda-3roA.pdf
paginas_totales: 61

## ana-quiroga

paginas: 2-3
```

**Confirmalo con el docente antes de transcribir nada.** Es la única fuente honesta del
"cuántos alumnos hay", y un alumno mal partido arrastra el error hasta la nota. Si una
hoja no se puede asignar a nadie, decilo: no la repartas por descarte.

```bash
python3 .claude/scripts/verificar-transcripcion.py rubricas/<examen>.yaml resultados/tanda/manifiesto.md
```

### 2. Transcribir

Un `resultados/tanda/<alumno>.transcripcion.md` por alumno, un bloque por pregunta de la
rúbrica, con uno de estos cuatro estados:

| estado | cuándo |
|---|---|
| `transcripta` | contestó y se lee |
| `ilegible` | contestó y hay algo que no se lee → va marcado `[ILEGIBLE]` |
| `en_blanco` | **la pregunta está en la hoja** y no contestó nada |
| `no_detectada` | la pregunta **no aparece** en la hoja |

Los dos últimos van sin texto y **no son lo mismo**. Una hoja en blanco la contesta la
rúbrica: sus descriptores dicen qué nivel le toca, así que se califica. Que una pregunta no
aparezca puede ser un escaneo mal partido, y eso sí va a dudoso.

Lo que no se lee va como `[ILEGIBLE]` dentro de la respuesta. **Nunca se completa por
inferencia**: "lo que seguramente quiso decir" no existe.

### 3. Segmentar

Cada respuesta va al `id` que le corresponde de la rúbrica. Una pregunta de la rúbrica que
no aparece en la hoja es `no_detectada`; algo que no mapea a ningún `id` se informa, no se
fuerza dentro del más parecido.

Los pasos 2 y 3 se comprueban juntos:

```bash
python3 .claude/scripts/verificar-transcripcion.py rubricas/<examen>.yaml \
    resultados/tanda/manifiesto.md resultados/tanda/*.transcripcion.md
```

**Exit ≠ 0 → no se califica.** Calificar contra una transcripción que no verifica es
calificar contra un texto que nadie garantiza.

### 4. Calificar a ciegas

```bash
python3 .claude/scripts/preparar-correccion.py rubricas/<examen>.yaml \
    resultados/tanda/manifiesto.md resultados/tanda/*.transcripcion.md --pregunta P1
```

Eso emite un brief por respuesta con **sólo** el enunciado, los niveles de esa pregunta y el texto de
esa respuesta, identificada por un token opaco. **No trae** el nombre del alumno, las otras
respuestas ni ningún puntaje ya asignado: así se cumple "no dejarse influir por el alumno".

Lanzá **un subagente por pregunta** y pegale el bloque **literal** de esa salida. Si el
prompt se rearma de memoria, la ceguera se pierde y el paso pasa a ser teatro.

Reglas del juicio, que ningún script puede comprobar por vos:

- La rúbrica manda, aunque la respuesta parezca obviamente buena o mala. Lo que no está en
  la rúbrica no suma ni resta.
- No premies ni castigues redacción, letra u ortografía salvo que la rúbrica lo diga.
- Si la parte que decide el puntaje contiene `[ILEGIBLE]`, o la respuesta es genuinamente
  ambigua entre dos niveles, **no elijas**: `estado: dudoso` con su `motivo`.
- Una respuesta **en blanco se califica igual**, con el nivel que la rúbrica le dé a una
  hoja sin contestar, y **va sin `cita`**: de una hoja vacía no sale ninguna. Sólo va a
  dudoso —`criterio_faltante`— si ningún descriptor la contempla.
- Si ningún nivel cubre la respuesta, el motivo es `criterio_faltante`: la rúbrica está
  incompleta y eso se le avisa al docente. No se improvisa el criterio que falta.

Volcá cada resultado en `resultados/tanda/<alumno>.calificacion.md`, con `cita` literal,
`nivel`, `puntaje`, `explicacion` y el `token` que emitió el brief.

### 5. Verificar

```bash
python3 .claude/scripts/verificar-calificacion.py rubricas/<examen>.yaml \
    resultados/tanda/*.calificacion.md
```

Las tres reglas de validez de `CLAUDE.md`, hechas exit code: la **cita** aparece literal en
la respuesta de esa pregunta; el **nivel** es uno real de esa pregunta y el `puntaje` es
exactamente el de ese nivel; el **total** es la suma recalculada y no supera el máximo.

**Exit ≠ 0 → no se registra nada.** Se arregla el bloque contra la rúbrica, o la pregunta
va a dudoso. No se ajusta el puntaje para que cierre la suma ni se busca una cita que
encaje.

### 6. Registrar

```bash
python3 .claude/scripts/registrar-notas.py rubricas/<examen>.yaml \
    resultados/tanda/*.calificacion.md
```

Escribe `resultados/notas.csv` y `resultados/informes/<alumno>.md`. Vuelve a correr el
verificador él mismo y no escribe con exit ≠ 0: es todo o nada, porque un CSV a medias se
lee igual que uno completo.

Si una fila ya está en `ok` con otros puntajes, **frena con exit 1**. `--forzar` la pisa, y
sólo se usa después de decírselo al docente y que él lo confirme.

### 7. Cerrar la tanda

```bash
python3 .claude/scripts/cerrar-tanda.py rubricas/<examen>.yaml resultados/tanda/manifiesto.md
```

Imprime las **tres evidencias obligatorias** de `CLAUDE.md`, calculadas y no narradas:
conteo entrada/salida (comparado por nombre), tabla resumen y lista de casos dudosos.

**Exit ≠ 0 → la tanda no está terminada.** No la declares corregida: mostrá el informe y
decí qué falta.

## Cierre

Mostrale al docente la salida de `cerrar-tanda.py` tal cual —esas son las tres
evidencias— y terminá recordando que **todas las notas están en `pendiente_revision` y
ninguna es definitiva hasta que él las valide**.

Si quedaron dudosos, listalos como lo que son: preguntas que necesitan su decisión, no
notas más bajas.
