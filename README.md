# AegisOps

AegisOps is a Kubernetes-native Agentic AI platform for investigating application incidents and supporting safe, human-approved recovery.

## Current Status

The project is under active development.

Completed so far:

- Created the FastAPI demo service
- Added a root endpoint
- Added an application health endpoint
- Configured a Python virtual environment

## Available Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Displays basic service information |
| GET | `/health` | Reports the health of the service |
| GET | `/docs` | Opens the interactive API documentation |

## Local Setup

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate