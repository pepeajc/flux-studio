# Estado del proyecto

> Documento vivo. Se actualiza al final de **cada** tarea (ver «Definición de terminado» en `AGENTS.md`).
> Los agentes lo cargan automáticamente (Claude Code vía `CLAUDE.md`, opencode vía `opencode.json`).

**Última actualización:** 2026-12-04
**Fase activa:** Fase 0 — Base de desarrollo → ✅ completada, pendiente de confirmación para pasar a Fase 1.

## Siguiente paso

Fase 1 — Shell de producto y contratos (ver `FLUX_STUDIO_PLAN.md` §7):

1. Navegación: Editor, History, Models, Settings (Diagnóstico pasa a Settings o se mantiene como sección).
2. Sistema de diseño básico y layout de escritorio a partir de los tokens de `frontend/src/assets/main.css`.
3. Endpoints `GET /system/resources` y `GET /models` (registro estático, sin ML) con schemas y tipos espejo.
4. Pantalla de estado del sistema y de modelos con estados loading/error/empty.

## Progreso por fase

| Fase | Estado | Aceptación |
|---|---|---|
| 0 — Base de desarrollo | ✅ Hecha | FE y BE arrancan por separado y juntos; Vue consulta `/health`; `make check` pasa |
| 1 — Shell y contratos | ⏳ Siguiente | — |
| 2 — Editor sin IA | — | — |
| 3 — Jobs y almacenamiento | — | — |
| 4 — Motor FAST | — | — |
| 5 — Motor QUALITY | — | — |
| 6 — LoRA Studio | — | — |

### Fase 0 — criterios

- [x] Monorepo + Git inicializado (sin commits todavía).
- [x] Vue + Vite + TS + Router + Pinia + Vitest + ESLint/Oxlint + Prettier.
- [x] FastAPI con configuración (`pydantic-settings`) y `GET /api/v1/health`.
- [x] CORS solo para `localhost:5173` / `127.0.0.1:5173` y solo en `development`.
- [x] Integración: `VITE_API_BASE_URL`, `services/api.ts`, vista Diagnóstico con estados de conexión.
- [x] Tests: backend 4 (health + CORS), frontend 8 (cliente API + vista). Lint y tipos en verde.
- [x] Verificado en navegador real: la vista muestra «Conectado» contra el backend.
- [x] Scripts (`Makefile`, `scripts/dev.sh`) y documentación de instalación.
- [x] Base de conocimiento para agentes (AGENTS.md, docs/, ADRs, skill `finish-task`).

## Bloqueos y riesgos abiertos

- Ninguno bloqueante.
- `npm audit`: 5 vulnerabilidades *moderate* en dependencias de desarrollo (`minimatch` vía `editorconfig` ← `@vue/test-utils`). El fix propuesto es un downgrade con breaking change; se deja hasta que upstream actualice. Revisar en cada fase.
- Riesgo principal del producto sigue siendo la viabilidad de Kontext en el M4 (Fase 5). Ver `docs/research/README.md`.

## Registro de sesiones

| Fecha | Resumen |
|---|---|
| 2026-12-04 | Fase 0 completa: scaffold FE/BE, health end-to-end, Makefile, base de conocimiento para agentes (Claude Code + opencode). ADR 0001–0003. |
