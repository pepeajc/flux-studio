---
name: finish-task
description: Cierra una tarea de Flux Studio según la «Definición de terminado» de AGENTS.md. Ejecuta make check, actualiza docs/STATUS.md y el resto de la base de conocimiento afectada, y redacta el resumen final. Úsala al terminar cualquier cambio de código o documentación en este repositorio, o cuando se pida «cerrar la tarea», «actualizar el estado» o «documentar lo hecho».
---

# finish-task

Sigue estos pasos en orden. No te saltes ninguno; si uno no aplica, dilo en el resumen.

## 1. Verificar

```bash
make check
```

- Si falla, corrige y vuelve a ejecutarlo. No des la tarea por terminada en rojo.
- Si algo no se puede verificar automáticamente (por ejemplo, la UI en el navegador o un modelo real), dilo explícitamente.

## 2. Revisar el cambio

```bash
git status --short
git diff --stat
```

Comprueba que:

- No hay archivos de `storage/`, `models/`, `.env`, bases de datos ni pesos.
- Todo comportamiento nuevo tiene tests.
- Si cambió un schema en `backend/app/schemas/`, los generados están al día (`make check` lo verifica; si cambia un nombre público, ajusta los alias de `frontend/src/types/api.ts`).

## 3. Actualizar la base de conocimiento

Revisa cada documento y actualiza solo los que el cambio afecta:

| Si el cambio… | Actualiza |
|---|---|
| Siempre | `docs/STATUS.md`: criterios marcados, «Siguiente paso», bloqueos, fila en «Registro de sesiones», fecha de «Última actualización» |
| Añade o cambia estructura, endpoints o flujos | `docs/architecture.md` (refleja lo construido, no lo planeado) |
| Cambia comandos, variables de entorno o puertos, o aparece un problema conocido | `docs/development.md` y el `.env.example` correspondiente |
| Implica una decisión con alternativas reales | Nuevo ADR en `docs/decisions/` a partir de `0000-template.md` |
| Introduce un término de dominio | `docs/glossary.md` |
| Deja algo pendiente o cierra algo pendiente | `docs/BACKLOG.md` (nueva entrada `B-NN`, o moverla a «Hechas» con la fecha y el commit) |
| Cambia reglas de trabajo de un paquete | `frontend/AGENTS.md` o `backend/AGENTS.md` (nunca un `CLAUDE.md`) |
| Investiga modelos, licencias o rendimiento | `docs/research/`, con fuente y fecha, o marcado `[no verificado]` / `[medido]` |

Mantén `docs/STATUS.md` corto, porque se carga en cada sesión. Mueve el detalle a los otros documentos.

## 4. Resumen final para la persona

Responde con estos apartados, de forma breve:

- **Hecho:** qué cambió y por qué.
- **Archivos:** los principales que se tocaron.
- **Verificación:** comandos ejecutados y su resultado real.
- **Pendiente o bloqueos:** lo que no se hizo o no se pudo verificar.
- **Siguiente paso:** el que figura en `docs/STATUS.md`.

No hagas commit salvo que se pida. Si se pide, usa Conventional Commits en inglés (ver `docs/conventions.md`).
