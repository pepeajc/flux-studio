# 0003 — Base de conocimiento compartida para opencode y Claude Code

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Fase:** 0

## Contexto

El proyecto se desarrollará con agentes de código, tanto **opencode** como **Claude Code**, en sesiones distintas. Hace falta que ambos partan del mismo contexto y que el conocimiento sobreviva entre sesiones, sin mantener dos copias.

Comportamiento documentado de cada herramienta (consultado el 2026-12-04):

- **opencode** lee `AGENTS.md` desde el directorio de trabajo hacia la raíz del proyecto. En un directorio con `AGENTS.md` ignora `CLAUDE.md`. Admite `instructions` en `opencode.json` para cargar archivos extra. Lee skills de `.opencode/skills`, y por compatibilidad de `.claude/skills` y `.agents/skills`. Fuente: <https://opencode.ai/docs/instructions>, <https://opencode.ai/docs/skills>.
- **Claude Code** lee `CLAUDE.md`, que admite imports `@ruta`, y los `CLAUDE.md` de subdirectorios al trabajar en ellos. Lee skills de `.claude/skills`.

## Decisión

- **`AGENTS.md` es la fuente única** de instrucciones: en la raíz, en `frontend/` y en `backend/`.
- Cada `CLAUDE.md` contiene solo `@AGENTS.md`; el de la raíz importa además `docs/STATUS.md`.
- `opencode.json` añade `docs/STATUS.md` en `instructions`, para que ambos agentes arranquen conociendo el estado.
- Las skills compartidas van en **`.claude/skills/`**, que leen las dos herramientas.
- El conocimiento duradero vive en `docs/` (estado, arquitectura, desarrollo, convenciones, glosario, ADRs, investigación). Nunca en memorias privadas de una sola herramienta.

## Alternativas consideradas

- **Symlink `CLAUDE.md → AGENTS.md`** — funciona, pero no permite que Claude Code importe además `STATUS.md`, y los symlinks se llevan mal con algunos editores y con Windows.
- **Contenido duplicado en `CLAUDE.md` y `AGENTS.md`** — se desincroniza.
- **Skills en `.opencode/skills`** — Claude Code no las vería.

## Consecuencias

- Toda instrucción nueva va en un `AGENTS.md`, nunca en un `CLAUDE.md`.
- `STATUS.md` debe mantenerse corto, porque se carga en cada sesión.
- Si alguna herramienta cambia su forma de descubrir archivos, revisar este ADR.
