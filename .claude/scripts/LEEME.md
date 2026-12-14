# Scripts del corrector

Siete scripts, dos mitades. La de la **rúbrica** contesta si el criterio sirve; la de la
**corrección** contesta si cada nota está justificada. En las dos vale lo mismo: el modelo
hace el juicio —leer la letra, elegir el nivel— y el script hace la comprobación. Nada
avanza sin exit 0.

| Script | Pregunta que contesta |
|---|---|
| `preparar-rubrica.py` | ¿el borrador está **aprobado**? ¿puede entrar al `.yaml`? |
| `validar-rubrica.py` | ¿está **bien formada**? (7 campos, los niveles que exige la categoría, Σ puntajes, descriptores observables) |
| `calibrar-rubrica.py` | ¿**discrimina**? ¿los descriptores separan una respuesta real por nivel? |
| `verificar-transcripcion.py` | ¿esta transcripción **se puede calificar**? |
| `preparar-correccion.py` | ¿qué ve quien califica? Todo menos **de quién es la hoja** |
| `verificar-calificacion.py` | ¿esta nota está **justificada**? Las tres reglas de `CLAUDE.md` |
| `registrar-notas.py` | ¿se puede **escribir** en el CSV maestro? |
| `cerrar-tanda.py` | ¿la tanda está **terminada**? Las tres evidencias |

Antes, todas esas preguntas eran prosa que había que acordarse de cumplir; ahora son un
exit code. El pipeline, con el exit 0 como puerta entre etapa y etapa:

```
examenes/tanda-3roA.pdf                       (solo lectura, protegido por hook)
        ↓
resultados/tanda/manifiesto.md                 ┐
resultados/tanda/<alumno>.transcripcion.md     ┘→ verificar-transcripcion.py
        ↓
un brief ciego por pregunta                     → preparar-correccion.py
        ↓
resultados/tanda/<alumno>.calificacion.md       → verificar-calificacion.py  ★
        ↓
resultados/notas.csv + informes/<alumno>.md     → registrar-notas.py
        ↓
las tres evidencias, en pantalla                → cerrar-tanda.py
```

## Dónde entran en el flujo

- **`generar-rubrica`**, si hay PDF del examen, lee el examen y propone un borrador; el
  `.yaml` lo escribe `preparar-rubrica.py volcar`, que se niega mientras quede una
  pregunta sin aprobar. Después lo valida; con exit 0 pide las respuestas piloto y
  calibra. Si cualquiera de los tres falla, no escribe el espejo `.md` ni habilita
  `corregir-tanda`: vuelve al docente con el informe.
- **`corregir-tanda`** valida antes de transcribir el primer examen: exit ≠ 0 → frena. La
  calibración la mira pero **no frena** con ella; avisa qué preguntas quedaron sin probar.
  De ahí en adelante, cada paso llama a su script y el siguiente no arranca sin exit 0.
- **Los dos hooks**, gemelos, disparan solos al escribir:

  | Hook | Se activa con | Corre |
  |---|---|---|
  | `validar-rubrica-al-escribir.py` | `rubricas/*.borrador.md` · `*.yaml` · `*.calibracion.md` | preparador · validador · calibrador |
  | `verificar-correccion-al-escribir.py` | `resultados/tanda/manifiesto.md` · `*.transcripcion.md` · `*.calificacion.md` | verificador de transcripción · de calificación |

  Ninguno bloquea la escritura (un borrador puede estar a medias), pero hacen imposible
  dejar algo roto sin enterarse: el informe vuelve como contexto en la misma respuesta. El
  espejo `rubricas/<examen>.md` y los `informes/<alumno>.md` no disparan nada: son archivos
  generados para que el docente lea.

---

# `preparar-rubrica.py` — ¿el borrador está aprobado?

Armar una rúbrica desde cero eran 14 preguntas de entrevista por cada pregunta del examen,
tipeando cada enunciado literal a mano. Leer el examen y proponer un borrador saca casi
toda esa fricción y abre el riesgo opuesto: que la rúbrica deje de ser del docente y se
llene de defaults plausibles que nadie miró.

Este script es el mecanismo que lo impide. El borrador vive **fuera** del `.yaml`, con un
`aprobado:` por pregunta que arranca en `no`, y nada llega al `.yaml` mientras alguno siga
en `no`. "Nada entra sin aprobación explícita pregunta por pregunta" deja de ser una
promesa y pasa a ser un exit code.

```bash
# ver las plantillas del banco antes de redactar
python3 .claude/scripts/preparar-rubrica.py plantillas filosofia desarrollo

# revisar el borrador recién escrito
python3 .claude/scripts/preparar-rubrica.py verificar rubricas/X.borrador.md

# escribir el .yaml, sólo si está aprobado entero
python3 .claude/scripts/preparar-rubrica.py volcar rubricas/X.borrador.md rubricas/X.yaml
```

| Exit | Significa |
|---|---|
| `0` | todo en orden |
| `1` | al menos un error: el borrador no se puede volcar |
| `2` | no se pudo leer o parsear alguno de los archivos |

## Qué verifica

**De la aprobación**
- toda pregunta tiene `aprobado:`, y vale `si` o `no`. Sin ese campo no hay nada que
  diga que el docente la leyó
- `verificar` marca las `no` como **aviso**: un borrador recién escrito está entero en
  `no`, y eso es el estado normal, no un error
- `volcar` las convierte en **error** y nombra cuáles. Con una sola pendiente no escribe
  el archivo: no lo escribe a medias ni lo escribe y avisa

**Del contenido**
- las mismas reglas de la rúbrica, corridas por `validar-rubrica.py` sobre el borrador
  convertido a su esquema. La regla se escribe una sola vez y los mensajes son idénticos
- ningún `{hueco}` de plantilla sin rellenar, en descriptores, enunciado, respuesta modelo
  ni penalizaciones. La plantilla cruda no es un criterio
- cada pregunta dice algo sobre penalizaciones: la lista, o `penalizaciones: ninguna`
  explícito. El silencio no se interpreta como "no hay"

**Del `.yaml` que emite**
- se escribe en el subconjunto exacto que acepta el mini-parser: un escalar por línea,
  entrecomillado y con los escapes puestos, sin bloques `|`, sin flow style salvo la lista
  vacía, sin anclas y sin tabuladores
- los bloques `>` de varios renglones se unen en **una sola línea**: por eso el enunciado
  largo del examen no rompe el parseo
- antes de escribir, el texto emitido se vuelve a parsear y se compara contra lo que el
  borrador decía. Si el emisor y el parser se desincronizan se descubre acá, y no
  corrigiendo 40 exámenes con una rúbrica que dice otra cosa

**Del banco de descriptores** (`.claude/descriptores/banco.md`)
- bloques `## <materia> · <categoria>` con un `eje:` y una plantilla por nivel
- si la materia no tiene plantillas para esa categoría, se usan las de `general`
- una prueba verifica que **toda** plantilla, con los huecos quitados, pase el chequeo de
  descriptores del validador: un banco que genere descriptores rechazados produciría
  rúbricas plausibles y rotas más rápido de lo que el docente puede detectarlas

## Qué NO verifica

Que el docente haya leído de verdad lo que aprobó. `aprobado: si` es lo único que el
script sabe, y lo sabe porque alguien lo escribió; el borrador presentado de a una
pregunta es lo que hace que ese `si` signifique algo.

Tampoco verifica que los descriptores sean **buenos**: que discriminen lo sigue probando
`calibrar-rubrica.py`, después, contra respuestas reales.

Y no lee el PDF. El examen lo lee el modelo —como en `corregir-tanda` con el manifiesto—
y este script verifica lo que escribió. Una página que no se pudo leer deja el `enunciado:`
vacío, que es un error del borrador; nunca se rellena por inferencia.

---

# `validar-rubrica.py` — ¿está bien formada?

```bash
python3 .claude/scripts/validar-rubrica.py rubricas/parcial-1-biologia.yaml
python3 .claude/scripts/validar-rubrica.py rubricas/*.yaml     # varios archivos
python3 .claude/scripts/validar-rubrica.py --json <archivo>    # salida programática
```

| Exit | Significa |
|---|---|
| `0` | rúbrica válida — se puede corregir con ella (puede traer avisos, se imprimen igual) |
| `1` | tiene errores — **no se corrige** hasta arreglarlos con el docente |
| `2` | el archivo no se pudo leer o el YAML está mal formado |

Salida típica de una rúbrica con problemas:

```
rubricas/parcial-1-biologia.yaml

  ERROR   examen · Σ 'puntaje_maximo' de las preguntas = 90, pero el 'puntaje_maximo' del examen es 100
  ERROR   P2 · falta el campo obligatorio 'respuesta_modelo'
  ERROR   P3 · tiene 4 nivel(es); una pregunta de desarrollo exige exactamente 5
  AVISO   P7 · nivel 'logrado' · contiene "correctamente", pero declara conducta observable

  3 errores, 1 advertencia → rúbrica RECHAZADA
```

**ERROR** frena la corrección. **AVISO** no frena: es algo para que el docente mire.

## Qué verifica

**Del examen**
- `examen` presente y no vacío (avisa si no es kebab-case: de ahí sale el nombre del archivo)
- `puntaje_maximo` numérico y mayor que 0
- `preguntas` es una lista y no está vacía
- `Σ puntaje_maximo` de las preguntas = `puntaje_maximo` del examen

**De cada pregunta** — los 7 campos de la tabla de `rubricas.md`, sin excepción
- están los 7: `id`, `categoria`, `enunciado`, `puntaje_maximo`, `niveles`,
  `penalizaciones`, `respuesta_modelo`
- `id` con forma `P1`, `P2`, … y único en el examen
- `categoria` dentro del enum: `seleccion_multiple`, `verdadero_falso`, `desarrollo`,
  `razonamiento_critico`, `razonamiento_matematico`
- `enunciado` y `respuesta_modelo` no vacíos ni dejados en `…` / `TODO`
- `puntaje_maximo` numérico y no negativo

**De los niveles**
- la cantidad que exige la categoría: **5** en las abiertas (`desarrollo`,
  `razonamiento_critico`, `razonamiento_matematico`), **3** en las cerradas, donde no hay
  un cuarto estado entre marcar bien, marcar mal y no marcar. Si la `categoria` no es
  válida no se reclama la cantidad: cuántos niveles corresponden es indecidible, y el enum
  ya se reportó
- cada uno con `nombre`, `puntos` y `descriptor`
- dos niveles no pueden llamarse igual: el criterio que cita la corrección
  (`P3 · nivel Logrado = 3 pts`) quedaría ambiguo
- ningún nivel vale más que el `puntaje_maximo` de la pregunta, y **el más alto vale
  exactamente ese máximo**
- avisa si dos niveles valen lo mismo con un valor mayor que 0 (no discriminan). Dos
  niveles en 0 no avisan en una cerrada: es su forma normal, donde "incorrecto" y "en
  blanco" valen igual. En una **abierta** sí avisan, porque ahí no hay ningún "en blanco"
  que justifique el empate
- avisa si los niveles no están escritos de mayor a menor puntaje: es el orden en que los
  ven el docente, en el espejo `.md`, y el corrector, en su brief

**De los descriptores** — la regla de "observable, no subjetivo"
- no vacíos
- lista vetada de vaguedad: `responde bien`, `responde mal`, `demuestra comprensión`,
  `buena respuesta`, `entiende el tema`, `muestra dominio`, `satisfactorio`, `adecuado`,
  `suficiente`, `correctamente` (se comparan sin tildes y en minúscula)
- **la excepción medible**: si al sacar la frase vetada quedan al menos 4 palabras de
  contenido, el descriptor sí dice qué tiene que hacer el alumno y la frase vetada es
  sólo un adorno → **aviso**, pasa. Si no queda casi nada, la frase vaga *era* el
  descriptor → **error**.

  ```
  "Demuestra comprensión del tema."                       → ERROR
  "Relaciona correctamente el aumento de temperatura
   con un aumento de la evaporación del océano."          → AVISO, pasa
  ```
- en las categorías abiertas, además, menos de 6 palabras es error: no alcanza para
  ser observable. En las cerradas no aplica — "Marca la opción b." es correcto y corto.

**De las penalizaciones**
- es una lista (vacía permitida: `penalizaciones: []`)
- **cada una termina en `: -N`**, con el puntaje explícito. Sin ese número, cuánto resta
  queda a criterio de quien corrige, que es justo lo que `CLAUDE.md` prohíbe.

  ```yaml
  penalizaciones:
    - "Afirma que la mitocondria realiza fotosíntesis: -5"   # bien
    - "Errores de ortografía"                                # ERROR
  ```
- avisa si las penalizaciones de una pregunta suman más que su `puntaje_maximo`

## Qué NO verifica

Que la rúbrica esté **bien formada**, no que sea **buena**. Que un descriptor sea
observable no garantiza que separe dos respuestas reales: de eso se ocupa el calibrador.
Y la lista de vaguedad es cerrada: un descriptor vago con vocabulario original pasa.

## PyYAML

El validador usa PyYAML si está instalado y, si no, un mini-parser propio incluido en el
script, restringido a la forma exacta del esquema de rúbricas. **No hace falta instalar
nada.** Ante cualquier construcción YAML fuera de ese subconjunto (flow style `{a: 1}`,
anclas `&`, bloques `|` y `>`, tabuladores) corta con exit 2 y el número de línea: nunca
adivina. Las pruebas comprueban que los dos caminos den el mismo resultado.

---

# `calibrar-rubrica.py` — ¿discrimina?

El validador no puede saber si "Menciona producción de ATP sin ubicar el proceso" separa de
verdad una respuesta parcial de una lograda. Eso sólo se sabe probándolo, y hoy se prueba
tarde: corrigiendo el examen 15 de 40.

La calibración es el test unitario de la rúbrica. El docente aporta **una respuesta piloto
por cada nivel** de cada pregunta abierta —cinco en la escala de 5 niveles— en
`rubricas/<examen>.calibracion.md`. Un calificador
**ciego** las evalúa contra la rúbrica candidata sin saber qué esperaba el docente. Si el
nivel asignado no coincide, el descriptor es ambiguo y se reescribe antes de congelar.

```bash
# 1. arma el brief del calificador ciego (baraja y oculta el nivel esperado)
python3 .claude/scripts/calibrar-rubrica.py preparar rubricas/X.yaml rubricas/X.calibracion.md --json

# 2. …un subagente por pregunta abierta califica a ciegas y se vuelcan 'asignado' y 'cita'…

# 3. revela las etiquetas del docente y compara
python3 .claude/scripts/calibrar-rubrica.py comparar rubricas/X.yaml rubricas/X.calibracion.md
```

| Exit | Significa |
|---|---|
| `0` | los descriptores separaron los pilotos como el docente esperaba |
| `1` | al menos un desacuerdo, o la calibración está incompleta |
| `2` | alguno de los dos archivos no se pudo leer o está mal formado |

Salida de `comparar`:

```
rubricas/parcial-1-biologia.calibracion.md

  piloto         esperado    asignado    veredicto
  P1 · piloto 1  logrado     logrado     coincide
  P1 · piloto 2  parcial     no_logrado  NO COINCIDE
  P1 · piloto 3  no_logrado  no_logrado  coincide

  ERROR   P1 · piloto 2 · el docente esperaba 'parcial' y el calificador ciego asignó 'no_logrado': el descriptor no separa lo que el docente separa

  1 error, 0 advertencias → calibración RECHAZADA
```

El formato del `.calibracion.md` está en `.claude/rules/rubricas.md`. Es estricto a
propósito: lo que no encaja da exit 2 con el número de línea, nunca se adivina.

## Qué verifica

**De la cobertura**
- la rúbrica pasa primero el validador; si no, frena y manda a correrlo (calibrar una
  rúbrica sin niveles no significa nada)
- cada pregunta abierta tiene **un piloto por nivel**: tantos como niveles declare esa
  pregunta en el `.yaml`, no un número fijo de este script. Media calibración da falsa
  confianza
- una pregunta abierta **sin ningún piloto** no frena: **avisa** `sin calibrar`. Es la
  decisión del docente, pero queda registrada
- avisa si hay pilotos en una pregunta cerrada (no aportan) y da error si apuntan a una
  pregunta que no está en la rúbrica

**De los niveles**
- `esperado` tiene que ser uno de los `nombre` de nivel **reales de esa pregunta en el
  `.yaml`**: los nombres los pone el docente (`logrado`/`casi_logrado`/`parcial`/
  `incipiente`/`no_logrado`, `correcto`/`incorrecto`/`en_blanco`), el script no los tiene
  hardcodeados
- `asignado` tiene que ser un nivel de esa pregunta o `dudoso`

**De las respuestas piloto**
- cada piloto tiene su bloque `respuesta:` y no está vacío
- dos pilotos de la misma pregunta no pueden ser la misma respuesta: no probarían nada

**De la calificación ciega**
- están `asignado` y `cita` en todos los pilotos
- **la `cita` aparece literal dentro de la respuesta piloto**. Si no, está inventada. Es la
  regla 1 de `CLAUDE.md` (cita textual) verificada mecánicamente: si el ciego no puede
  señalar en la hoja qué justificó el nivel, la calibración no vale
- `asignado ≠ esperado` → **error**: el descriptor no separa lo que el docente separa
- `asignado: dudoso` → **error** también: el ciego no pudo elegir entre dos niveles, que es
  exactamente lo que un descriptor que discrimina tendría que evitar

**Del brief ciego** (`preparar`)
- no emite nunca el nivel esperado — hay una prueba dedicada a eso
- baraja las respuestas ordenándolas por el hash de su texto: determinista entre
  corridas, y sin relación con el orden del archivo, donde vienen de mayor a menor nivel

## Qué NO verifica

Que el ciego sea ciego de verdad: eso lo garantiza **quien llama al script**. `preparar` no
emite el nivel esperado, pero si el prompt del calificador se arma de memoria en vez de
copiar esa salida, la etiqueta se filtra igual y la calibración se vuelve teatro.

Tampoco verifica que los pilotos sean buenos. Que coincidan prueba que la rúbrica separa
**esas respuestas**; cinco pilotos parecidos entre sí pasan sin decir nada. Y la cita se
chequea como substring: detecta citas inventadas, no citas ciertas pero irrelevantes.

---

---

# `verificar-transcripcion.py` — ¿se puede calificar?

```bash
# solo el manifiesto, para que el docente lo confirme antes de transcribir
python3 .claude/scripts/verificar-transcripcion.py rubricas/X.yaml resultados/tanda/manifiesto.md

# el manifiesto y las transcripciones ya escritas
python3 .claude/scripts/verificar-transcripcion.py rubricas/X.yaml \
    resultados/tanda/manifiesto.md resultados/tanda/*.transcripcion.md
```

| Exit | Significa |
|---|---|
| `0` | se puede segmentar y calificar (puede traer avisos) |
| `1` | al menos un error — **no se pasa a calificar** |
| `2` | algún archivo no se pudo leer o está fuera de formato (corta con el número de línea) |

## Qué verifica

**Del manifiesto** — que es la única fuente honesta del "cuántos alumnos hay", porque el
escaneo llega como un PDF único y contar archivos en `examenes/` da 1, no 30
- están `examen`, `origen` y `paginas_totales`, y el `examen` es el de la rúbrica
- el `origen` cuelga de `examenes/` y existe
- cada alumno es kebab-case (de ahí salen `<alumno>.transcripcion.md` e `informes/<alumno>.md`)
  y no está repetido
- `paginas: N-M` bien formado, dentro del total, sin empezar después de terminar
- **dos alumnos no pueden compartir una página**: ahí se mezclan dos exámenes
- avisa qué páginas quedaron sin dueño (puede ser la carátula, o una hoja que se pasó por alto)

**De cada transcripción**
- están `alumno`, `examen` y `origen`, con la forma `<archivo> · paginas N-M`
- el alumno figura en el manifiesto, y las páginas que declara son las que el manifiesto le
  asigna
- hay un bloque por cada `id` de la rúbrica, sin repetidos y sin ninguno ajeno
- `estado` ∈ `transcripta` | `ilegible` | `en_blanco` | `no_detectada`, y cada uno con su forma:

  | estado | la respuesta | qué significa |
  |---|---|---|
  | `transcripta` | no vacía y **sin** `[ILEGIBLE]` | contestó y se lee |
  | `ilegible` | con `[ILEGIBLE]` marcando qué parte | contestó y algo no se lee |
  | `en_blanco` | vacía | **la pregunta está en la hoja** y no contestó |
  | `no_detectada` | vacía | la pregunta **no aparece** en la hoja |

  Los dos últimos van los dos sin texto y significan cosas opuestas para la corrección.
  Una hoja **en blanco la contesta la rúbrica**: los descriptores dicen qué nivel le toca
  ("o deja la respuesta en blanco"), así que se califica. Que una pregunta **no aparezca**
  no lo contesta nadie —puede ser un escaneo mal partido— y va a dudoso. Mientras fueron
  el mismo estado, toda respuesta en blanco terminaba en dudoso aunque la rúbrica ya la
  hubiera decidido.

## Qué NO verifica

Que la transcripción sea **coherente**, no que sea **fiel**. Que el bloque de P2 diga lo que
el alumno escribió en la hoja no lo puede saber ningún script: eso lo confirma el docente
mirando el escaneo. Lo mismo con el manifiesto: comprueba que los rangos sean coherentes
entre sí, no que la página 4 sea de verdad la hoja de bruno-diaz.

Un `transcripta` inventado de punta a punta pasa. Lo que sí impide es lo contrario:
rellenar una pregunta declarada ilegible o no detectada, que es el error que `CLAUDE.md`
prohíbe por nombre.

---

# `preparar-correccion.py` — el corrector ciego

`CLAUDE.md` prohíbe "dejarse influir por el alumno": el nombre, el rendimiento previo y el
puntaje de las otras preguntas no entran en la calificación de esta respuesta. Este script
convierte esa promesa en mecanismo, igual que `calibrar-rubrica.py preparar` hizo con el
nivel esperado del docente.

```bash
# un bloque por pregunta, para pegarlo LITERAL como prompt del subagente
python3 .claude/scripts/preparar-correccion.py rubricas/X.yaml \
    resultados/tanda/manifiesto.md resultados/tanda/*.transcripcion.md --pregunta P1

# ya calificado: de vuelta del token al alumno
python3 .claude/scripts/preparar-correccion.py ... --mapa
```

| Exit | Significa |
|---|---|
| `0` | brief armado (los avisos salen por **stderr**, no por stdout) |
| `1` | la transcripción o la rúbrica no verifican, o `--pregunta` no existe |
| `2` | algún archivo no se pudo leer o está fuera de formato |

## Qué verifica

- Corre primero el verificador de transcripciones: no se arma un brief sobre algo que no se
  puede calificar.
- El brief **sí** dice de qué pregunta se trata, con sus niveles y descriptores —sin
  eso no hay contra qué calificar—, y **no** dice de quién es la hoja, qué contestó ese
  alumno en las otras preguntas, ni ningún puntaje ya asignado. Hay una prueba dedicada a
  que el nombre y las otras respuestas nunca aparezcan en la salida: es el punto entero del
  script.
- Las `no_detectada` no se emiten (van directo a dudoso); las `ilegible` y las `en_blanco`
  se emiten **marcadas**, porque las dos se califican. La marca importa: sin ella el ciego
  ve un token con nada al lado y no sabe si la hoja está vacía o si el brief se armó mal.
- Cada respuesta viaja con un token opaco `P1-9f3c2a11` = `P1` + `sha1("<alumno>|P1|<texto>")[:8]`.
  Es determinista, así que el mapa token → alumno **no se guarda**: se vuelve a derivar con
  `--mapa`. Que el brief y el mapa sean dos corridas distintas es el mecanismo.
- En modo texto el brief sale por stdout y el informe por stderr **a propósito**: el informe
  nombra alumnos, así que `preparar-correccion.py ... > brief.txt` da un archivo limpio por
  construcción.

## Qué NO verifica

Que el ciego sea ciego de verdad: eso lo garantiza **quien llama al script**. Si el prompt
del subagente se arma de memoria en vez de copiar esta salida, el nombre se filtra igual y
el paso pasa a ser teatro. Mismo límite que ya tiene el calibrador.

El agente principal **no** es ciego: armó el brief y tiene todo en contexto. La ceguera es
del subagente que califica, y por eso se corrige **de a una pregunta por subagente**, no de
a un alumno: así ninguno ve dos respuestas de la misma persona.

---

# `verificar-calificacion.py` ★ — ¿la nota está justificada?

El corazón del programa: las tres reglas de validez de `CLAUDE.md`, convertidas en exit
code. `registrar-notas.py` y `cerrar-tanda.py` lo llaman ellos mismos.

```bash
python3 .claude/scripts/verificar-calificacion.py rubricas/X.yaml \
    resultados/tanda/*.calificacion.md
```

| Exit | Significa |
|---|---|
| `0` | se puede registrar (puede traer avisos) |
| `1` | al menos un error — **no se registra** |
| `2` | algún archivo no se pudo leer o está fuera de formato |

## Qué verifica

**Las tres reglas**

1. **Cita textual** — la `cita` aparece literal, como substring, dentro de la respuesta de
   **esa** pregunta en el `.transcripcion.md` del alumno. Si no, está inventada. Y si
   aparece en otra pregunta, lo dice: es la cita equivocada.

   **La única excepción es una respuesta `en_blanco`**: se califica y va **sin** cita,
   porque de una hoja vacía no sale ninguna. La cita está para probar que quien calificó no
   inventó la respuesta, y ahí no hay nada que inventar: la evidencia es la hoja vacía, que
   la transcripción ya verificó. Si igual trae una cita, es error. Una `no_detectada`, en
   cambio, sigue sin poder calificarse.
2. **Criterio explícito** — el `nivel` es un `nombre` real de **esa** pregunta en el `.yaml`
   y el `puntaje` es exactamente los `puntos` de ese nivel. Sin penalizaciones (decisión
   cerrada del docente), el criterio y el puntaje son la misma cosa: no hay margen entre el
   nivel citado y el número escrito. **Toda penalización declarada es error automático**,
   porque la rúbrica no declara ninguna.
3. **Suma recalculada** — `total = Σ puntajes` recalculado desde el archivo, **no
   arrastrado**, y `total ≤ puntaje_maximo` del examen.

**De la forma**
- hay un bloque por cada `id` de la rúbrica; `estado` ∈ `ok` | `dudoso`
- un `ok` lleva `nivel`, `puntaje`, `cita` y `explicacion`
- un `dudoso` lleva `motivo` ∈ `ilegible` | `ambigua` | `no_detectada` | `criterio_faltante`
  y **no lleva puntaje ni cita**: un dudoso no vale 0, vale "todavía no"
- el `motivo` tiene que coincidir con la hoja: no se declara `ilegible` lo que la
  transcripción dio por transcripto, ni se califica `ok` una pregunta `no_detectada`
- con al menos un dudoso, el alumno no puede quedar `pendiente_revision`: queda `dudoso`
- avisa si falta el `token`, que es lo que prueba que ese bloque se escribió para esa
  respuesta

## Qué NO verifica

Que la calificación esté **justificada**, no que sea **justa**. Que el nivel elegido sea el
que corresponde lo decide quien califica: un nivel mal elegido con cita cierta pasa.

La cita se compara como substring, ignorando espacios de más y mayúsculas pero **no** los
acentos: detecta citas inventadas, no citas ciertas pero irrelevantes.

Tampoco discute cuánto vale una hoja en blanco: si el nivel elegido le da puntos, **avisa**
pero no frena, porque el que decide eso es la rúbrica y no el script.

Tampoco comprueba que quien calificó estuviera ciego —el token prueba de qué respuesta es
la calificación, no quién la escribió ni con qué a la vista— ni cuenta alumnos: eso es el
cierre.

---

# `registrar-notas.py` — escribir el CSV maestro

```bash
python3 .claude/scripts/registrar-notas.py rubricas/X.yaml resultados/tanda/*.calificacion.md
python3 .claude/scripts/registrar-notas.py ... --csv OTRO.csv --informes OTRO/ --forzar
```

| Exit | Significa |
|---|---|
| `0` | escribió (o no había nada que cambiar) |
| `1` | alguna calificación no verifica, o hay conflicto con una fila ya validada. **No escribe nada** |
| `2` | algún archivo no se pudo leer, o el CSV existente tiene otras columnas |

## Qué verifica

- **Llama él mismo a `verificar-calificacion.py`** y sólo escribe con exit 0: no confía en
  que alguien lo haya corrido antes, porque "no se registra nada antes de verificar" tiene
  que ser mecánico y no una costumbre.
- Es **todo o nada**: con 29 calificaciones buenas y 1 rota no registra las 29. Un CSV a
  medias se lee igual que uno completo.
- **Toda fila nueva entra como `pendiente_revision`.** El `ok` lo escribe el docente cuando
  valida la nota.
- Una fila que el docente ya validó **no se pisa**: si los puntajes cambiaron, frena con
  exit 1 nombrando el conflicto, y sólo `--forzar` la sobrescribe (devolviéndola a
  `pendiente_revision`, porque la validación anterior era de otros números). Si es idéntica,
  conserva el `ok`. Esa es una decisión cerrada del proyecto, no una precaución del script.
- Las columnas salen de la rúbrica: un examen de 6 preguntas da 6 columnas sin tocar el
  script. Un CSV de otro examen da exit 2 antes de mezclar dos planillas.
- La celda sin calificar dice `dudoso`, nunca vacío ni `0`: vacío se lee como "no lo
  corrigió" y `0` como "sacó cero", y uno de los dos es una injusticia.
- Escritura atómica y determinista: dos corridas seguidas dan el mismo archivo byte a byte.

## Qué NO verifica

Registra lo que la calificación dice, ya verificada; no vuelve a juzgar si el nivel elegido
era el que correspondía.

El `total` de una fila con dudosos es la suma **sólo de las preguntas calificadas**: es un
parcial, no la nota. Por eso esa fila queda en `dudoso`.

Y no cuenta alumnos contra el manifiesto: el conteo entrada/salida es del cierre.

---

# `cerrar-tanda.py` — ¿la tanda está terminada?

Las tres evidencias que `CLAUDE.md` exige antes de decir que una tanda está corregida,
calculadas y no narradas.

```bash
python3 .claude/scripts/cerrar-tanda.py rubricas/X.yaml resultados/tanda/manifiesto.md
```

Sin calificaciones en la línea de comandos toma las del directorio del manifiesto, que es
donde el pipeline las deja.

| Exit | Significa |
|---|---|
| `0` | la tanda está cerrada: las tres evidencias dan y todo verifica |
| `1` | el conteo no coincide, o alguna calificación no verifica → **no está terminada** |
| `2` | algún archivo no se pudo leer o está fuera de formato |

Salida:

```
CONTEO ENTRADA/SALIDA

  5 en el manifiesto  =  5 filas en resultados/notas.csv  =  5 informes

TABLA RESUMEN

  alumno        P1      P2  P3      P4  total  estado
  ana-quiroga   25      25  25      25  100    pendiente_revision
  carla-mendez  dudoso  25  dudoso  25  50     dudoso

CASOS DUDOSOS

  carla-mendez · P1 · ilegible · La parte que decide entre parcial y logrado no se lee.
```

## Qué verifica

- **Re-verifica antes de contar**: llama a `verificar-calificacion.py` igual que el
  registrador. Cerrar una tanda significa "las tres evidencias dan **y** todo verifica", no
  "alguien verificó en algún momento". Una calificación editada a mano después de registrar
  frena el cierre.
- **El conteo se compara por nombre, no por número.** Un informe de más y una fila de menos
  dan 5 = 5 y serían un cierre falso. Cada diferencia se nombra: `falta el informe de
  carla-mendez`, no "los números no coinciden".
- El manifiesto y la rúbrica tienen que ser del mismo examen.
- Si no existe el CSV, manda a correr `registrar-notas.py`: hay calificaciones sin registrar.
- Una tanda **con** dudosos cierra igual (exit 0): un dudoso es una evidencia, no un error.
  Lo que no puede pasar es que quede escondido.
- Avisa siempre cuántas notas siguen sin validar por el docente.

## Qué NO verifica

Cuenta contra el manifiesto, y el manifiesto lo confirmó un humano: **un alumno cuya hoja
nunca entró al manifiesto es invisible para este conteo**. Por eso el manifiesto se confirma
con el docente antes de transcribir.

Tampoco lee los informes: comprueba que estén, no que digan lo que corresponde. Y no
escribe nada — cerrar no es un estado que se guarde, es una comprobación que se corre.

# Pruebas

```bash
python3 .claude/scripts/probar-preparador.py      # 33 pruebas — borrador y banco
python3 .claude/scripts/probar-validador.py       # 35
python3 .claude/scripts/probar-calibrador.py      # 52
python3 .claude/scripts/probar-transcripcion.py   # 64
python3 .claude/scripts/probar-preparacion.py     # 48
python3 .claude/scripts/probar-corrector.py       # 63
python3 .claude/scripts/probar-registro.py        # 66 — registro y cierre
```

Solo stdlib, sin red. Cada prueba toma un archivo de `ejemplos/` escrito para tener
exactamente un error y comprueba que el script atrape ese error. Ninguna escribe fuera de
su directorio temporal: `resultados/` no se toca.

| Archivo de `ejemplos/` | Para qué está |
|---|---|
| `valida.yaml` | rúbrica de referencia: 0 errores, 0 avisos. Sirve de plantilla |
| `rota-suma-no-cierra.yaml` | las preguntas suman 90 y el examen declara 100 |
| `rota-campos-faltantes.yaml` | campos ausentes, categoría fuera del enum, `id` repetido |
| `rota-niveles.yaml` | 4 niveles en una abierta, dos con el mismo nombre, nivel más alto por debajo del máximo |
| `rota-escala.yaml` | 5 niveles en una cerrada (error); dos niveles en 0 y puntajes desordenados en una abierta (avisos) |
| `rota-descriptores-vagos.yaml` | frase vaga sola (error), descriptor corto (error), frase vetada con contenido observable (aviso) |
| `rota-penalizaciones.yaml` | penalización sin puntaje, y penalizaciones que superan la pregunta |
| `rota-yaml-invalido.yaml` | tabulador: tiene que dar exit 2 con número de línea, no un traceback |

Las de `ejemplos/calibracion/` se corren todas contra `valida.yaml`:

| Archivo de `ejemplos/calibracion/` | Para qué está |
|---|---|
| `calibracion-valida.md` | calibración de referencia: los diez pilotos caen donde el docente esperaba |
| `calibracion-desacuerdo.md` | el caso que justifica el script: un `NO COINCIDE` y un `DUDOSO` |
| `calibracion-cita-inventada.md` | la cita del ciego no aparece en la respuesta piloto |
| `calibracion-cobertura-parcial.md` | una pregunta con 2 pilotos de los 5 que exigen sus niveles, y dos pilotos esperando el mismo nivel |
| `calibracion-nivel-inexistente.md` | `esperado` que no es un nivel de esa pregunta |
| `calibracion-sin-asignar.md` | estado intermedio legítimo: pilotos cargados, ciego sin correr |
| `calibracion-sin-pilotos.md` | una pregunta abierta sin pilotos: avisa `sin calibrar`, no frena |
| `calibracion-respuesta-repetida.md` | dos pilotos con la misma respuesta, y uno sin bloque `respuesta:` |
| `calibracion-preguntas-ajenas.md` | pilotos para una pregunta inexistente (error) y para una cerrada (aviso) |
| `calibracion-formato-roto.md` | línea fuera del formato: exit 2 con número de línea, no un traceback |

Las de `ejemplos/borrador/` se corren contra `preparar-rubrica.py`:

| Archivo de `ejemplos/borrador/` | Para qué está |
|---|---|
| `borrador-aprobado.md` | borrador de referencia: las tres preguntas aprobadas, vuelca sin observaciones |
| `borrador-sin-aprobar.md` | **la prueba que importa**: P2 sin aprobar y el `.yaml` no se escribe |
| `borrador-con-huecos.md` | plantillas del banco sin rellenar, en un descriptor y en la respuesta modelo |
| `borrador-ilegible.md` | la página no se pudo leer: el enunciado queda vacío, no inventado |
| `borrador-formato-roto.md` | línea que no es campo del borrador: exit 2 con número de línea |

Las de `ejemplos/transcripciones/` — manifiestos y transcripciones, también contra
`valida.yaml`:

| Archivo | Para qué está |
|---|---|
| `manifiesto-valido.md` · `juan-perez` · `maria-gomez` | la tanda de referencia: dos alumnos que verifican |
| `manifiesto-roto.md` | alumno no kebab-case, repetido, rangos solapados, invertido y fuera del total |
| `manifiesto-ajeno.md` | manifiesto de otro examen y con un origen que no existe |
| `manifiesto-formato-roto.md` · `manifiesto-campo-desconocido.md` | exit 2 con número de línea, no un traceback |
| `transcripcion-estados-rotos.md` | `transcripta` con `[ILEGIBLE]`, `ilegible` sin marca, `no_detectada` con texto |
| `transcripcion-preguntas.md` | bloque repetido, bloque ajeno a la rúbrica, pregunta faltante |
| `transcripcion-cabecera-rota.md` · `transcripcion-alumno-ajeno.md` | examen ajeno a la rúbrica y páginas que no son las del manifiesto; alumno que no figura en el manifiesto |
| `transcripcion-vacia.md` · `transcripcion-sin-respuesta.md` | sin bloques; bloque sin `respuesta:` |
| `transcripcion-en-blanco.md` · `-gemela.md` | una hoja sin contestar (válida); la segunda, para probar que dos en blanco no son "la misma respuesta" |
| `transcripcion-en-blanco-con-texto.md` | `en_blanco` con texto adentro: si escribió algo, el estado es otro |
| `hoja-en-blanco.transcripcion.md` | la pareja de las calificaciones `-en-blanco`: su P3 no trae nada marcado |

Las de `ejemplos/correccion/` — una calificación rota por cada chequeo del verificador:

| Archivo | Para qué está |
|---|---|
| `calificacion-valida.md` | referencia: pasa sin errores, con los tokens reales |
| `calificacion-con-dudosos.md` | referencia del otro caso: dudosos bien declarados |
| `calificacion-cita-inventada.md` · `calificacion-cita-de-otra-pregunta.md` | regla 1 |
| `calificacion-nivel-inexistente.md` · `calificacion-puntaje-ajeno-al-nivel.md` | regla 2 |
| `calificacion-penalizacion-inventada.md` | penalización declarada donde la rúbrica no tiene ninguna |
| `calificacion-total-que-no-suma.md` · `calificacion-total-sobre-el-maximo.md` | regla 3 |
| `calificacion-dudoso-con-puntaje.md` · `calificacion-motivo-invalido.md` | un dudoso no lleva puntaje, y el motivo es de la lista |
| `calificacion-ok-sobre-ilegible.md` · `calificacion-no-detectada-calificada.md` | el motivo tiene que coincidir con la hoja |
| `calificacion-en-blanco.md` | referencia: una hoja en blanco calificada **sin cita**, con el nivel que la rúbrica le da |
| `calificacion-en-blanco-con-cita.md` · `-con-puntos.md` · `-motivo-ilegible.md` | cita salida de una hoja vacía (error); puntos sobre una hoja vacía (aviso); dudoso con motivo imposible (error) |
| `calificacion-alumno-ok-con-dudoso.md` | un alumno con un dudoso adentro no queda `pendiente_revision` |
| `calificacion-preguntas.md` · `calificacion-campos-faltantes.md` | pregunta faltante; campos obligatorios |
| `calificacion-token-ajeno.md` · `calificacion-alumno-renombrado.md` | el token es de otra respuesta; la cabecera no coincide |
| `calificacion-formato-roto.md` · `calificacion-sin-transcripcion.md` | exit 2: formato, y calificación sin su transcripción |

Y `ejemplos/tanda/` es la tanda de prueba entera: `tanda-ejemplo.pdf` (carátula + 5 alumnos
× 2 hojas), su manifiesto y las 5 transcripciones y calificaciones. Cubre a propósito un
examen en 100 y uno en 0, una respuesta ilegible, una pregunta no detectada y una ambigua
entre dos niveles. Se regenera con `generar-tanda.py`, que no es parte del pipeline: se
versiona para que el fixture sea reproducible y se vea de dónde salió cada caso.

Estos ejemplos viven acá y no en `rubricas/`, `examenes/` ni `resultados/` a propósito: ahí
sólo van archivos reales del docente, y ninguno roto.
