# PulseOps

PulseOps is a lightweight service operations dashboard backed by a FastAPI API. It reads the bundled 30-day usage dataset and presents overall KPIs, service summaries, daily records, data-quality notices, and operational alerts.

## Requirements

- Python 3.10 or newer

## Install

From the repository root:

```powershell
python -m pip install -r backend/requirements.txt
```

## Run

From the `backend` directory, start the application with one command:

```powershell
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000/> for the dashboard. The same-origin API is available under `/api` and the frontend assets are served from `/static`.

## API

- `GET /api/overview`
- `GET /api/services`
- `GET /api/usage` (optional `service` query parameter)
- `GET /api/alerts`

Run the backend unit suite from `backend` with:

```powershell
python -m unittest discover -s test -v
```
