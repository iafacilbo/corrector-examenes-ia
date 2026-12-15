🇺🇸 English | 🇪🇸 [Español](README.es.md)

# AI Exam Grader with Mandatory Validation

> A Claude Code skill that grades scanned handwritten exams against a YAML rubric — every score must carry a verbatim quote, an explicit rubric criterion and a recomputed total, or it goes to the teacher as a doubtful case.

**The AI grades only when it can prove it: every score carries the verbatim quote from the student's answer, the exact rubric criterion and a recomputed sum. Anything that cannot be justified is handed back to the teacher.**

![Claude Code](https://img.shields.io/badge/Claude%20Code-D97757?style=flat-square&logo=anthropic&logoColor=white) ![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) ![YAML](https://img.shields.io/badge/YAML-CB171E?style=flat-square&logo=yaml&logoColor=white) ![Safety hooks](https://img.shields.io/badge/Safety%20hooks-4B5563?style=flat-square) ![Tailwind CSS](https://img.shields.io/badge/Tailwind%20CSS-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white) ![361 tests](https://img.shields.io/badge/361%20tests-2EA44F?style=flat-square) ![MIT License](https://img.shields.io/badge/MIT%20License-yellow?style=flat-square)

---

## Problem

Grading handwritten exams consumes hours of teaching time and is hard to keep consistent between the first and the last exam in the pile. Generic AI assistants "assign grades" without verifiable justification, hallucinate content when handwriting is illegible and let themselves be swayed by the student's name or by previous answers.

## Solution

A **Claude Code skill** with a mandatory pipeline and deterministic Python verifiers:

```
transcribe → segment → grade → verify → record
```

A grade is valid **only if it meets all three conditions**:

1. **Verbatim quote** from the student's answer that justifies the score.
2. **Explicit rubric criterion** (e.g. `P3 · criterion 2 · level Achieved = 3 pts`).
3. **Recomputed sum**: `total = Σ partials` and `total ≤ maximum score`.

If any is missing, the question is left as a **doubtful case** and is not recorded. The final grade is always validated by a human.

### Components

| Component | Description |
|---|---|
| `.claude/skills/generar-rubrica` | Turns the teacher's model exam into a YAML rubric of observable levels, calibrated on pilot answers |
| `.claude/skills/corregir-tanda` | Grades a full batch of scanned exams following the pipeline |
| `.claude/scripts/` | Rubric validator, transcription and grade verifiers, grade recorder, batch close-out |
| `.claude/hooks/` | Hooks that **prevent modifying the original scans**, **block student data from leaving** to the web and validate every newly written file |
| `rubricas/` | Sample rubrics (philosophy, history, science) in YAML + a readable Markdown mirror |
| `web/index.html` | Web interface prototype (rubric → PDF upload → grade audit) |
| `resultados/` | Sample output: `notas.csv` + per-student report with quote, criterion and explanation |

## Architecture

```mermaid
flowchart TD
    A["PDF scans<br/>examenes/ (read-only)"] --> T["Transcribe<br/>(model vision)"]
    R["Approved YAML rubric<br/>rubricas/"] --> C
    T --> VT{"verificar-transcripcion.py"}
    VT -->|"illegible / not detected"| D["Doubtful cases<br/>→ teacher"]
    VT --> S["Segment by question"] --> C["Grade<br/>quote + criterion + score"]
    C --> VC{"verificar-calificacion.py"}
    VC -->|"any of the 3 rules fails"| D
    VC --> REG["registrar-notas.py<br/>notas.csv + informes/"]
    REG --> H["Teacher review<br/>and validation"]
    HK["Hooks: proteger-examenes ·<br/>proteger-datos-alumnos"] -.guard.-> T
    HK -.guard.-> C
```

## Screenshots

Web interface prototype (`web/index.html`):

![Grader web interface](docs/capturas/web-app.png)

## Results

- **361 automated tests** across 7 suites (validator, preparer, calibrator, transcription, grader, recorder, preparation), all passing.
- Every typical error of an AI grader has a test case that the verifier must catch: invented quote, quote from a different question, score outside the level, invented penalty, total that does not add up, renamed student, blank answer with points, among others (`.claude/scripts/ejemplos/`).
- Presented as a tool in UCB postgraduate workshops.

## My role

Concept, design of the validity rules, skill development, Python verifiers, protection hooks and web prototype.

## How to run it

Requirements: [Claude Code](https://docs.anthropic.com/claude-code) and Python 3.10+ with `pyyaml`.

```bash
pip install pyyaml
# run the verifier tests
for f in .claude/scripts/probar-*.py; do python3 "$f"; done
```

Usage in Claude Code, from the repository root:

1. `/generar-rubrica` — from the exam with ideal answers.
2. Copy the scans into `examenes/`.
3. `/corregir-tanda` — produces `resultados/notas.csv`, reports and the list of doubtful cases.

> **Data:** the sample exams and results are fictitious (answers written for testing, using names of famous athletes as aliases). No real student exams are included.

> **Note:** the skills, prompts and rubrics are written in Spanish, because they were built for Spanish-speaking teachers.

## Author

**Ivan Fabricio Pedraza Araujo** — Applied AI for education and automation · [IA FACIL BOLIVIA](https://github.com/iafacilbo) · UCB postgraduate lecturer.

License: [MIT](LICENSE).
