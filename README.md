# Flux Studio

Aplicación local para editar imágenes con modelos FLUX mediante instrucciones de texto y, más adelante, entrenar adaptadores LoRA. Pensada para Apple Silicon (referencia: M4, 24 GB) para los motores locales; en otros equipos, el motor FAST puede ejecutarse en la nube (Cloudflare Workers AI) como opción explícita (ADR 0015).

**Estado:** todas las fases del plan completadas; ver [docs/STATUS.md](docs/STATUS.md).

## Arranque rápido

Requisitos: Node 22.18+, uv y Git. macOS en Apple Silicon para los motores locales; en otros equipos, el motor FAST en la nube (credenciales de Cloudflare, ver [docs/development.md](docs/development.md)). uv descarga Python 3.13 si hace falta.

```bash
make setup   # instala dependencias
make dev     # API en http://127.0.0.1:8000, app en http://localhost:5173
make check   # lint + tipos + tests
```

Más detalle en [docs/development.md](docs/development.md).

## Estructura

| Ruta | Contenido |
|---|---|
| `frontend/` | Vue 3 + TypeScript + Vite |
| `backend/` | FastAPI + Python 3.13 (uv) |
| `docs/` | Base de conocimiento: estado, arquitectura, decisiones, investigación ([índice](docs/README.md)) |
| `scripts/` | Scripts de desarrollo |

## Trabajar con agentes

El proyecto está preparado para **opencode** y **Claude Code**. Las instrucciones viven en [AGENTS.md](AGENTS.md); `CLAUDE.md` solo lo importa. Ver [ADR 0003](docs/decisions/0003-agent-knowledge-base.md).

## Licencia

El código está bajo licencia [MIT](LICENSE). Los pesos de los modelos FLUX **no** forman parte del repositorio y tienen sus propias licencias; revísalas antes de usarlos (ver [docs/research/README.md](docs/research/README.md)).
