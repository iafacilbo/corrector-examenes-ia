🇺🇸 [English](README.md) | 🇪🇸 Español

# Corrector de exámenes con IA y validación obligatoria

> *EN: A Claude Code skill that grades scanned handwritten exams against a YAML rubric — every score must carry a verbatim quote, an explicit rubric criterion and a recomputed total, or it goes to the teacher as a doubtful case.*

**La IA califica solo cuando puede demostrarlo: cada puntaje lleva la cita textual de la respuesta del alumno, el criterio exacto de la rúbrica y una suma recalculada. Lo que no se puede justificar se deriva al docente.**

![Claude Code](https://img.shields.io/badge/Claude%20Code-D97757?style=flat-square&logo=anthropic&logoColor=white) ![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) ![YAML](https://img.shields.io/badge/YAML-CB171E?style=flat-square&logo=yaml&logoColor=white) ![Hooks de seguridad](https://img.shields.io/badge/Hooks%20de%20seguridad-4B5563?style=flat-square) ![Tailwind CSS](https://img.shields.io/badge/Tailwind%20CSS-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white) ![361 pruebas](https://img.shields.io/badge/361%20pruebas-2EA44F?style=flat-square) ![Licencia MIT](https://img.shields.io/badge/Licencia%20MIT-yellow?style=flat-square)

---

## Problema

Corregir exámenes escritos a mano consume horas de trabajo docente y es difícil de mantener consistente entre el primer y el último examen de la pila. Los asistentes de IA genéricos "ponen notas" sin justificación verificable, alucinan contenido cuando la letra es ilegible y se dejan influir por el nombre o por respuestas anteriores.

## Solución

Una **skill de Claude Code** con un pipeline obligatorio y verificadores deterministas en Python:

```
transcribir → segmentar → calificar → verificar → registrar
```

Una calificación es válida **solo si cumple las tres condiciones**:

1. **Cita textual** de la respuesta del alumno que justifica el puntaje.
2. **Criterio explícito** de la rúbrica (p. ej. `P3 · criterio 2 · nivel Logrado = 3 pts`).
3. **Suma recalculada**: `total = Σ parciales` y `total ≤ puntaje máximo`.

Si falta cualquiera, la pregunta queda como **caso dudoso** y no se registra. La nota final siempre la valida un humano.

### Componentes

| Componente | Descripción |
|---|---|
| `.claude/skills/generar-rubrica` | Convierte el examen modelo del docente en una rúbrica YAML de niveles observables, con calibración sobre respuestas piloto |
| `.claude/skills/corregir-tanda` | Corrige una tanda completa de exámenes escaneados siguiendo el pipeline |
| `.claude/scripts/` | Validador de rúbricas, verificador de transcripciones y calificaciones, registro de notas, cierre de tanda |
| `.claude/hooks/` | Hooks que **impiden modificar los escaneos originales**, **bloquean la salida de datos de alumnos** a la web y validan cada archivo recién escrito |
| `rubricas/` | Rúbricas de ejemplo (filosofía, historia, ciencias) en YAML + espejo legible en Markdown |
| `web/index.html` | Prototipo de interfaz web (rúbrica → carga de PDFs → auditoría de calificaciones) |
| `resultados/` | Salida de ejemplo: `notas.csv` + informe por alumno con cita, criterio y explicación |

## Arquitectura

```mermaid
flowchart TD
    A["Escaneos PDF<br/>examenes/ (solo lectura)"] --> T["Transcribir<br/>(visión del modelo)"]
    R["Rúbrica YAML aprobada<br/>rubricas/"] --> C
    T --> VT{"verificar-transcripcion.py"}
    VT -->|"ilegible / no detectada"| D["Casos dudosos<br/>→ docente"]
    VT --> S["Segmentar por pregunta"] --> C["Calificar<br/>cita + criterio + puntaje"]
    C --> VC{"verificar-calificacion.py"}
    VC -->|"falla alguna de las 3 reglas"| D
    VC --> REG["registrar-notas.py<br/>notas.csv + informes/"]
    REG --> H["Revisión y validación<br/>del docente"]
    HK["Hooks: proteger-examenes ·<br/>proteger-datos-alumnos"] -.vigilan.-> T
    HK -.vigilan.-> C
```

## Capturas

Prototipo de interfaz web (`web/index.html`):

![Interfaz web del corrector](docs/capturas/web-app.png)

## Resultados

- **361 pruebas automatizadas** en 7 suites (validador, preparador, calibrador, transcripción, corrector, registro, preparación), todas aprobadas.
- Cada error típico de un corrector con IA tiene un caso de prueba que el verificador debe atrapar: cita inventada, cita de otra pregunta, puntaje fuera de nivel, penalización inventada, total que no suma, alumno renombrado, respuesta en blanco con puntos, entre otros (`.claude/scripts/ejemplos/`).
- Presentado como herramienta en los talleres de posgrado de la UCB.

## Mi rol

Concepción, diseño de las reglas de validez, desarrollo de la skill, verificadores en Python, hooks de protección y prototipo web.

## Cómo ejecutarlo

Requisitos: [Claude Code](https://docs.anthropic.com/claude-code) y Python 3.10+ con `pyyaml`.

```bash
pip install pyyaml
# correr las pruebas de los verificadores
for f in .claude/scripts/probar-*.py; do python3 "$f"; done
```

Uso en Claude Code, desde la raíz del repositorio:

1. `/generar-rubrica` — a partir del examen con respuestas ideales.
2. Copiar los escaneos a `examenes/`.
3. `/corregir-tanda` — produce `resultados/notas.csv`, informes y la lista de casos dudosos.

> **Datos:** los exámenes y resultados de ejemplo son ficticios (respuestas redactadas para pruebas, con nombres de deportistas famosos como alias). No se incluyen exámenes reales de estudiantes.

## Autor

**Ivan Fabricio Pedraza Araujo** — IA aplicada a educación y automatización · [IA FACIL BOLIVIA](https://github.com/iafacilbo) · Docente de posgrado UCB.

Licencia: [MIT](LICENSE).
