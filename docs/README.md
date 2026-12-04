# Base de conocimiento de Flux Studio

Todo lo que una persona o un agente necesita saber para continuar el proyecto vive aquí, versionado con el código. Si no está escrito aquí, no se puede dar por sabido en la siguiente sesión.

## Índice

| Documento | Qué contiene | Cuándo se actualiza |
|---|---|---|
| [STATUS.md](STATUS.md) | Fase activa, progreso, siguiente paso, bloqueos, registro de sesiones | Al final de cada tarea |
| [BACKLOG.md](BACKLOG.md) | Tareas pendientes fuera del paso actual, deuda técnica y revisiones futuras (`B-NN`) | Al detectar algo pendiente y al cerrarlo |
| [FLUX_STUDIO_PLAN.md](FLUX_STUDIO_PLAN.md) | Especificación original: visión, fases, API, modelo de datos | Rara vez; los cambios de rumbo se registran como ADR y se anotan aquí |
| [architecture.md](architecture.md) | Arquitectura **tal como está construida** (no la planeada) | Al cambiar estructura, endpoints o flujos |
| [development.md](development.md) | Instalación, comandos, puertos, variables de entorno, problemas conocidos | Al cambiar tooling o descubrir un problema |
| [design.md](design.md) | Principios visuales, tokens y componentes de UI | Al cambiar tokens o añadir un componente compartido |
| [conventions.md](conventions.md) | Estilo de código, idioma, commits, tests, contratos | Cuando se acuerda una convención nueva |
| [glossary.md](glossary.md) | Vocabulario de dominio | Cuando aparece un término nuevo |
| [decisions/](decisions/) | ADRs: decisiones con contexto, alternativas y consecuencias | Cada decisión con alternativas reales |
| [research/](research/) | Investigación de modelos, compatibilidad, licencias y benchmarks | Antes y durante las fases 4–6 |

Las reglas para agentes están en [`../AGENTS.md`](../AGENTS.md) y en `frontend/AGENTS.md` / `backend/AGENTS.md`.

## Cómo se mantiene

- **Plan vs. realidad.** `FLUX_STUDIO_PLAN.md` es la intención; `architecture.md` es lo que existe. Si divergen, manda `architecture.md` y la divergencia se explica en un ADR.
- **Hechos verificables.** Cualquier afirmación sobre modelos, memoria, rendimiento o licencias lleva fuente y fecha, o se marca como *no verificado*.
- **Breve y enlazado.** Mejor un enlace a la fuente que copiar su contenido. Un tema, un sitio.
- **Mismo cambio.** La documentación se actualiza en el mismo cambio que el código que describe.

## Agentes soportados

| Herramienta | Qué carga automáticamente |
|---|---|
| opencode | `AGENTS.md` (raíz y del subdirectorio de trabajo) + `docs/STATUS.md` vía `opencode.json` · skills de `.claude/skills/` |
| Claude Code | `CLAUDE.md` → importa `AGENTS.md` + `docs/STATUS.md`; `frontend/CLAUDE.md` y `backend/CLAUDE.md` importan su `AGENTS.md` · skills de `.claude/skills/` |

Detalle y motivo: [ADR 0003](decisions/0003-agent-knowledge-base.md).
