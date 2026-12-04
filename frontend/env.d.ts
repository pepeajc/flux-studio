/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the FastAPI API, including `/api/v1`. See `.env.example`. */
  readonly VITE_API_BASE_URL?: string
  /** Development only: set to 'false' to disable the simulated engine. */
  readonly VITE_ENABLE_MOCK_ENGINE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
