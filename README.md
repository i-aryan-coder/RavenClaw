# AI Drone Intelligence Academic Prototype

Phase 0 establishes the local development foundation for an academic, simulated-data prototype. It does not connect to operational systems, control drones, recommend attack decisions, or automate use of force.

## Current Phase 0 Capabilities

- FastAPI backend skeleton.
- PostgreSQL service with PostGIS and pgvector-ready image.
- Redis service for later async processing.
- React + TypeScript dashboard shell.
- Backend health endpoint.
- Frontend health check against the backend.
- Docker Compose local development stack.

## Repository Layout

```text
backend/   FastAPI service
frontend/  React TypeScript dashboard
infra/     Local infrastructure configuration
```

## Local Development

Copy environment examples:

```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

Start services:

```powershell
docker compose up --build
```

Useful URLs:

- Backend API: http://localhost:8000
- Backend health: http://localhost:8000/health
- Frontend: http://localhost:5173

## Safety Boundary

This prototype is for simulated, synthetic, or public data only. It is designed for evidence-grounded analyst assistance and human review, not operational targeting or autonomous decision-making.

