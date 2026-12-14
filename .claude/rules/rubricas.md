---
paths:
  - "rubricas/**"
---

# Estructura obligatoria de una rúbrica

La fuente de verdad es el `.yaml`. El `.md` del mismo nombre es un espejo generado,
solo para lectura y aprobación del docente: nunca se califica leyendo el `.md`. El
`.calibracion.md` es un tercer archivo, separado: guarda las respuestas piloto con las
que se probó la rúbrica y **no forma parte de ella**.

Cada pregunta del `.yaml` declara **todos** estos campos:

| Campo | Contenido |
|---|---|
| `id` | `P1`, `P2`, … único dentro del examen |
| `categoria` | `seleccion_multiple`, `verdadero_falso`, `desarrollo`, `razonamiento_critico`, `razonamiento_matematico` |
| `enunciado` | el texto literal de la pregunta, como aparece en el examen |
| `puntaje_maximo` | número; la suma de todos debe dar el `puntaje_maximo` del examen |
| `niveles` | la cantidad que exige la categoría (ver abajo), cada uno con `nombre`, `puntos` y `descriptor` observable |
| `penalizaciones` | lista de elementos que restan puntos (lista vacía si no hay) |
| `respuesta_modelo` | la respuesta perfecta de ejemplo escrita por el docente |

**Cuántos niveles.** Las preguntas abiertas (`desarrollo`, `razonamiento_critico`,
`razonamiento_matematico`) llevan **exactamente 5**: entre "lo logró" y "lo logró a
medias" hay respuestas reales que en una escala de 3 caen todas en el mismo cajón. La
escala por defecto es `logrado` · `casi_logrado` · `parcial` · `incipiente` ·
`no_logrado`, pero los nombres los elige el docente: lo que se verifica es la cantidad,
no cómo se llaman.

Las preguntas cerradas (`seleccion_multiple`, `verdadero_falso`) llevan **exactamente
3**: no hay un cuarto estado entre marcar bien, marcar mal y no marcar. Ahí
`respuesta_modelo` es la opción correcta y los `niveles` se reducen a correcto /
incorrecto / en blanco.

Cada elemento de `penalizaciones` termina con el puntaje que resta, explícito:
`"Afirma que la mitocondria realiza fotosíntesis: -5"`. Sin ese número, cuánto resta
queda a criterio de quien corrige.

El `nivel` más alto vale exactamente el `puntaje_maximo` de la pregunta. En una
pregunta abierta, dos niveles con el mismo puntaje son dos descriptores que no
discriminan entre sí: el validador lo avisa. También avisa si los niveles no están
escritos de mayor a menor puntaje, que es el orden en que se los muestra al docente y al
corrector.

## Calibración

`rubricas/<examen>.calibracion.md` guarda, por cada pregunta abierta, **una respuesta
piloto del docente por cada nivel** —cinco en la escala de 5 niveles—. Sirven para probar
que los descriptores separan respuestas reales, no sólo que están bien escritos. El
número no es una constante: es la cantidad de niveles que esa pregunta declara en el
`.yaml`.

Un bloque por piloto, con este formato exacto:

```markdown
## P1 · piloto 1

esperado: logrado
asignado: logrado
cita: "ahí se produce el ATP"

respuesta:
> La mitocondria es donde ocurre la fosforilación oxidativa y ahí se
> produce el ATP que la célula usa como energía.
```

| Campo | Contenido |
|---|---|
| `esperado` | el nivel que el docente le pone a esa respuesta, con el `nombre` tal cual figura en el `.yaml` |
| `asignado` | el nivel que le puso el calificador ciego, o `dudoso` si no pudo elegir |
| `cita` | fragmento **literal** de la respuesta que justifica el nivel asignado |
| `respuesta` | la respuesta piloto, en líneas que empiezan con `> ` |

Los campos van sueltos, uno por línea: no es YAML. Todo lo que no encaje en este formato
corta con exit 2 y el número de línea.

Este archivo lo escribe `generar-rubrica` y no lo lee nadie durante la corrección: el
`.yaml` sigue siendo la única autoridad de la calificación.

## Reglas duras

- Estas reglas **se verifican con un script, no a ojo**:
  `python3 .claude/scripts/validar-rubrica.py rubricas/<examen>.yaml`.
  Exit 0 = la rúbrica se puede usar; exit ≠ 0 = no se corrige con ella. `generar-rubrica`
  no la da por terminada sin exit 0 y `corregir-tanda` no arranca sin exit 0. Qué revisa
  cada regla está en `.claude/scripts/LEEME.md`.
- Si a una pregunta le falta cualquiera de esos campos, **esa pregunta no se puede
  calificar**: se frena, se le avisa al docente qué falta y se marca `estado = dudoso`.
  No se inventa el criterio faltante ni se deduce del enunciado.
- Si `Σ puntaje_maximo` de las preguntas ≠ `puntaje_maximo` del examen, se frena y se
  avisa antes de corregir nada.
- Los descriptores se **calibran antes de congelar la rúbrica**, con un script:
  `python3 .claude/scripts/calibrar-rubrica.py comparar rubricas/<examen>.yaml rubricas/<examen>.calibracion.md`.
  Si el nivel que asignó el calificador ciego no coincide con el que esperaba el docente,
  el descriptor no discrimina y se reescribe **con él** antes de seguir. Una pregunta sin
  pilotos no frena, pero queda registrada como `sin calibrar` y se le avisa al docente.
  Con pilotos de menos, en cambio, frena: media calibración deja descriptores sin probar
  y da falsa confianza.
- El punto de congelamiento es el **espejo `.md`**: se escribe recién con exit 0 del
  validador y exit 0 de la calibración. Reescribir un descriptor antes de eso es parte del
  procedimiento, no una excepción, y exige **aprobación explícita nueva** del docente.
- Una rúbrica **aprobada por el docente es inmutable durante la corrección**.
  `corregir-tanda` la lee, nunca la edita. Cambiarla exige volver a `generar-rubrica`.
- Los `descriptor` de cada nivel se escriben en términos observables en la respuesta
  del alumno ("menciona X y lo relaciona con Y"), no en términos de calidad subjetiva
  ("responde bien", "demuestra comprensión").
