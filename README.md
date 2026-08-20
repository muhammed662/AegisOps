# AegisOps

AegisOps is a Kubernetes-native incident investigation system that combines Prometheus alerts, Kubernetes evidence, rule-based diagnosis, and a local AI agent.

When an alert fires, AegisOps records it as an incident. An investigation can then be started from the web console. The AI agent selects approved read-only Kubernetes tools, collects evidence, and generates a structured diagnosis. Deterministic safety checks prevent stale or unreliable AI output from becoming the final result.

## Key Features

- FastAPI application with health, metrics, product, order, incident, and investigation APIs
- PostgreSQL persistence inside Kubernetes
- Prometheus metrics and recording rules
- Grafana dashboards for application and cluster monitoring
- Alertmanager webhook integration
- Incident creation and resolution tracking
- Rule-based Kubernetes diagnosis
- Local AI analysis using Ollama and Qwen
- Agent-selected Kubernetes evidence collection
- Read-only Kubernetes RBAC
- Tool-call validation and audit trail
- AI confidence validation and fallback handling
- Evidence time-alignment safety guard
- Web-based incident investigation console
- Automated test suite

## Architecture

```mermaid
flowchart TD
    A[FastAPI Service] --> B[Prometheus]
    B --> C[Alertmanager]
    C --> D[Incident Webhook API]
    D --> E[(PostgreSQL)]
    E --> F[Incident Console]

    F --> G[Investigation Service]
    G --> H[Rule-Based Analyzer]
    G --> I[AI Agent]

    I --> J[Approved Read-Only Tools]
    J --> K[Kubernetes API]
    I --> L[Ollama / Qwen]

    H --> M[Time-Alignment Guard]
    L --> M
    M --> F
```

## Investigation Workflow

1. Prometheus monitors the AegisOps API.
2. An alert rule detects a failure or abnormal condition.
3. Alertmanager sends a webhook to AegisOps.
4. AegisOps stores or updates the incident in PostgreSQL.
5. A user starts an investigation from the incident console.
6. The rule-based analyzer creates a dependable baseline diagnosis.
7. The AI agent selects from approved Kubernetes tools.
8. AegisOps validates and executes the selected read-only tools.
9. Qwen analyzes the collected evidence.
10. A deterministic guard checks whether the evidence matches the incident time.
11. AegisOps stores the diagnosis, recommended actions, confidence, and tool trace.
12. The result is displayed in the web console.

## Agent Tools

The AI agent can request only these approved read-only tools:

| Tool | Purpose |
|---|---|
| `get_pods` | Inspect pod phase, readiness, container state, and restart count |
| `get_workloads` | Inspect Deployment and StatefulSet replica health |
| `get_events` | Retrieve recent Kubernetes events |
| `get_logs` | Retrieve a limited number of recent container log lines |

Tool requests are validated before execution. Unknown tools, unapproved namespaces, repeated calls, and excessive limits are rejected.

## Safety Controls

AegisOps treats AI output as untrusted until it passes validation.

Implemented safeguards include:

- Read-only Kubernetes RBAC
- Namespace restrictions
- Tool allowlist
- Tool argument validation
- Event and log limits
- Duplicate tool-call rejection
- Maximum agent steps and tool calls
- Structured AI response schema
- AI confidence normalization
- Rule-based fallback when Ollama fails
- Complete tool-call audit trace
- No automatic remediation
- Fifteen-minute evidence time-alignment window

If evidence is collected too long after a resolved incident, the AI result is stored only as advisory information. The deterministic time guard produces the final diagnosis.

## Incident Console

The built-in web console provides:

- Total, firing, and resolved incident counts
- Incident status and severity
- Incident details
- Investigation trigger
- Investigation progress polling
- Final diagnosis
- Recommended actions
- AI status and confidence
- Evidence timing status
- Safety-decision banner
- Read-only agent tool trace

After starting the application, open:

```text
http://127.0.0.1:8000/console
```

When using the Kubernetes port-forward described below, open:

```text
http://127.0.0.1:8082/console
```

## Technology Stack

| Area | Technologies |
|---|---|
| Backend | Python, FastAPI, Pydantic |
| Database | PostgreSQL, SQLAlchemy |
| Containers | Docker, Docker Compose |
| Orchestration | Kubernetes, Minikube, Kustomize |
| Monitoring | Prometheus, Grafana, Alertmanager |
| Kubernetes monitoring | kube-prometheus-stack |
| AI runtime | Ollama |
| AI model | Qwen 3.5 2B |
| Testing | Pytest, FastAPI TestClient |
| Frontend | HTML, CSS, JavaScript |
| Version control | Git |

## Project Structure

```text
AegisOps/
├── app/
│   ├── investigation/
│   │   ├── agent.py
│   │   ├── agent_tools.py
│   │   ├── ai_prompt.py
│   │   ├── diagnosis.py
│   │   ├── kubernetes_evidence.py
│   │   ├── ollama_client.py
│   │   └── service.py
│   ├── routers/
│   │   └── incidents.py
│   ├── static/
│   │   ├── app.js
│   │   ├── index.html
│   │   └── styles.css
│   ├── database.py
│   ├── logging_config.py
│   ├── main.py
│   ├── metrics.py
│   ├── models.py
│   └── schemas.py
├── kubernetes/
│   └── base/
├── monitoring/
│   ├── alerts/
│   ├── dashboards/
│   ├── aegisops-servicemonitor.yaml
│   ├── minikube-recording-rules.yaml
│   └── values.yaml
├── tests/
├── Dockerfile
├── docker-compose.yml
├── pytest.ini
└── requirements.txt
```

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Service information |
| `GET` | `/health` | Application and database health |
| `GET` | `/health/live` | Kubernetes liveness check |
| `GET` | `/health/ready` | Kubernetes readiness check |
| `GET` | `/metrics` | Prometheus metrics |
| `GET` | `/products` | List products |
| `POST` | `/products` | Create a product |
| `GET` | `/orders` | List orders |
| `POST` | `/orders` | Create an order |
| `POST` | `/api/v1/alerts/alertmanager` | Receive Alertmanager webhooks |
| `GET` | `/api/v1/incidents` | List incidents |
| `GET` | `/api/v1/incidents/{id}` | Retrieve an incident |
| `POST` | `/api/v1/incidents/{id}/investigations` | Start an investigation |
| `GET` | `/api/v1/investigations/{id}` | Retrieve an investigation |
| `GET` | `/console` | Open the incident console |
| `GET` | `/docs` | OpenAPI documentation |

## Local Development

### 1. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the tests

```bash
pytest -v
```

### 4. Start the local application

```bash
uvicorn app.main:app \
  --host 127.0.0.1 \
  --port 8090 \
  --reload
```

Open:

```text
http://127.0.0.1:8090/console
```

The local application uses SQLite when `DATABASE_URL` is not configured.

## Local AI Setup

Install Ollama, then download the model:

```bash
ollama pull qwen3.5:2b
```

Confirm the model:

```bash
ollama list
```

The default AI configuration is:

```text
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3.5:2b
OLLAMA_TIMEOUT_SECONDS=180
```

For Minikube, the API connects to Ollama through:

```text
http://host.minikube.internal:11434
```

## Kubernetes Deployment

### 1. Start Minikube

```bash
minikube start
```

### 2. Build the image inside Minikube

```bash
minikube image build \
  -t aegisops-api:0.7.2 .
```

### 3. Apply the Kubernetes manifests

```bash
kubectl apply -k kubernetes/base
```

### 4. Watch the rollout

```bash
kubectl rollout status \
  deployment/aegisops-api \
  -n aegisops-demo \
  --timeout=5m
```

### 5. Access the incident console

```bash
kubectl port-forward \
  -n aegisops-demo \
  service/aegisops-api 8082:80
```

Open:

```text
http://127.0.0.1:8082/console
```

## Monitoring Setup

Add the Prometheus community Helm repository:

```bash
helm repo add \
  prometheus-community \
  https://prometheus-community.github.io/helm-charts

helm repo update
```

Install the monitoring stack:

```bash
helm upgrade --install \
  aegisops-monitoring \
  prometheus-community/kube-prometheus-stack \
  --version 88.1.3 \
  --namespace monitoring \
  --create-namespace \
  --values monitoring/values.yaml \
  --wait \
  --timeout 15m
```

Apply the AegisOps monitoring resources:

```bash
kubectl apply \
  -f monitoring/aegisops-servicemonitor.yaml

kubectl apply \
  -f monitoring/minikube-recording-rules.yaml

kubectl apply \
  -f monitoring/alerts/aegisops-alert-rules.yaml

kubectl apply \
  -f monitoring/dashboards/aegisops-overview-configmap.yaml
```

## Running a Demo

1. Start Minikube and Ollama.
2. Deploy the AegisOps API.
3. Start the API port-forward.
4. Open the incident console.
5. Select an incident.
6. Click **Run investigation**.
7. Watch the status change from `queued` to `running` to `completed`.
8. Review the diagnosis, recommended actions, evidence timing, and tool trace.
9. Open Grafana to demonstrate metrics and alerting.

## Current Limitations

- Designed for a local Minikube environment
- Ollama response time depends on available CPU and GPU resources
- Recent Kubernetes evidence may not explain old incidents
- No authentication or role-based access for the web console
- No automatic remediation
- Local tests currently use the default SQLite database
- Historical Prometheus evidence is not yet collected automatically

## Roadmap

- Isolate automated tests in a temporary database
- Query historical Prometheus metrics for incident-time evidence
- Add authentication and user roles
- Add investigation history to the console
- Add CI/CD pipeline evidence tools
- Add optional cloud deployment
- Add downloadable investigation reports

## Project Status

AegisOps is a functional local prototype demonstrating:

- Kubernetes observability
- Alert-driven incident management
- Agentic read-only evidence collection
- Local AI-assisted diagnosis
- Deterministic AI safety controls
- Human-triggered investigations
- Auditable investigation results
