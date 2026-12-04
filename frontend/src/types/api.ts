// Mirrors of the backend Pydantic schemas (backend/app/schemas). Keep both sides in sync.

/** `GET /api/v1/health` — mirrors `backend/app/schemas/health.py`. */
export interface HealthResponse {
  status: 'ok'
  app_name: string
  version: string
  api_version: 'v1'
  environment: string
}
