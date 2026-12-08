# AGENTS.md — Flux Studio

Instrucciones para cualquier agente de código (opencode, Claude Code u otros). Este archivo es la **fuente única**: `CLAUDE.md` solo lo importa. No dupliques aquí lo que ya está en `docs/`; enlázalo.

## Qué es

Aplicación local (macOS, Apple M4 24 GB) para editar imágenes con modelos FLUX mediante instrucciones de texto, y más adelante entrenar LoRAs. Frontend Vue 3 + TypeScript, backend FastAPI, SQLite + filesystem. Todo corre en localhost.

- Especificación de producto: [docs/FLUX_STUDIO_PLAN.md](docs/FLUX_STUDIO_PLAN.md)
- **Estado actual y siguiente paso: [docs/STATUS.md](docs/STATUS.md) — léelo antes de empezar cualquier tarea.**
- Tareas pendientes y deuda técnica: [docs/BACKLOG.md](docs/BACKLOG.md).
- Índice de conocimiento: [docs/README.md](docs/README.md)

## Comandos

Desde la raíz (ver `make help`):

| Comando | Uso |
|---|---|
| `make setup` | Instala dependencias (`npm ci` + `uv sync`) |
| `make dev` | Backend en `127.0.0.1:8000` + frontend en `localhost:5173` |
| `make start` | Uso diario: compila el frontend y sirve app + API en `127.0.0.1:8000` (ADR 0012) |
| `make check` | Lint + tipos + tests de todo. **Obligatorio antes de dar algo por terminado.** |
| `make format` | Autoformato y autofixes |
| `make test` / `make lint` | Por separado |

Detalle, variables de entorno y problemas conocidos: [docs/development.md](docs/development.md).

## Mapa del repositorio

```text
frontend/   Vue 3 + TS + Vite + Pinia + Router  → reglas en frontend/AGENTS.md
backend/    FastAPI + Pydantic, Python 3.13, uv  → reglas en backend/AGENTS.md
docs/       Conocimiento del proyecto (estado, arquitectura, decisiones, investigación)
scripts/    Scripts de desarrollo
.claude/skills/  Skills compartidas (las leen Claude Code y opencode)
storage/, models/  Datos y pesos en runtime — ignorados por Git, nunca los versiones
```

**Antes de tocar `frontend/` o `backend/`, lee su `AGENTS.md`.**

## Reglas de trabajo

1. **Fase a fase.** Trabaja solo en la fase activa de `docs/STATUS.md`. No avances a la siguiente sin cumplir los criterios de aceptación de la actual y sin confirmación de la persona usuaria.
2. **Inspecciona antes de cambiar.** Resume el plan inmediato antes de editar. Cambios pequeños y verificables.
3. **No inventes.** Ni compatibilidad de modelos, ni cifras de memoria, ni benchmarks, ni licencias. Verifica en documentación oficial (fuente + fecha) y mide en el M4. Lo no verificado se marca como tal. Ver [docs/research/README.md](docs/research/README.md).
4. **Sin ML hasta su fase.** No instales PyTorch/MLX/diffusers ni descargues pesos antes de la Fase 4.
5. **Seguridad local.** La API escucha en `127.0.0.1`; CORS solo en `development`; nunca aceptar rutas de archivo del cliente; nada de secretos, pesos, outputs ni bases de datos en Git.
6. **Contratos sincronizados.** La fuente de los contratos son los schemas Pydantic (`backend/app/schemas`); el OpenAPI se vuelca a `frontend/src/types/openapi.json` y `openapi-typescript` genera `frontend/src/types/api.gen.ts` (ADR 0008). Tras un cambio de schema: `make api-types`, ajusta los alias de `frontend/src/types/api.ts` si cambia un nombre público, y confirma los archivos generados. `make check` falla si los generados no están al día.
7. **No crees carpetas vacías "por si acaso".** Cada módulo aparece cuando se implementa.
8. **Dependencias nuevas:** justifícalas en el resumen de la tarea; si son estructurales (UI kit, ORM, motor ML…), registra un ADR.

## Definición de terminado (cada tarea)

- [ ] `make check` pasa. Si algo no se pudo verificar, dilo explícitamente.
- [ ] Tests para el comportamiento nuevo.
- [ ] Documentación actualizada en el mismo cambio:
  - `docs/STATUS.md` → progreso, siguiente paso, bloqueos.
  - `docs/architecture.md` si cambia la estructura, un endpoint o un flujo.
  - `docs/development.md` si cambia un comando, una variable de entorno o aparece un problema conocido.
  - `docs/decisions/` si se tomó una decisión con alternativas reales.
  - `docs/glossary.md` si aparece un término de dominio nuevo.
  - `docs/BACKLOG.md` si queda algo pendiente (nueva entrada `B-NN`) o si se cierra una entrada.
- [ ] Resumen final a la persona: archivos modificados, comandos ejecutados, resultados, bloqueos.

La skill `finish-task` (`.claude/skills/finish-task/`) automatiza esta lista.

## Convenciones

Resumen (detalle en [docs/conventions.md](docs/conventions.md)):

- **Idioma:** documentación y textos de UI en español; código, identificadores, comentarios de código y commits en inglés.
- **Commits:** Conventional Commits (`feat(backend): …`, `docs: …`). Commits pequeños y atómicos. No hagas commit ni push salvo que se pida.
- **API:** REST bajo `/api/v1`, schemas Pydantic tipados, SSE para progreso (desde la Fase 3).
- **Diseño:** [docs/design.md](docs/design.md). Interfaz neutra, solo tokens, sin librerías de UI (ADR 0004).
- **Nombres de dominio:** usa el vocabulario de [docs/glossary.md](docs/glossary.md) (Job, Generation, Asset, Provider, perfil QUALITY/FAST/TRAINING).
