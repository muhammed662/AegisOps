const state = {
  incidents: [],
  selectedIncidentId: null,
  investigationRunning: false,
};

const elements = {
  refreshButton: document.querySelector("#refresh-button"),
  total: document.querySelector("#total-incidents"),
  firing: document.querySelector("#firing-incidents"),
  resolved: document.querySelector("#resolved-incidents"),
  loadStatus: document.querySelector("#load-status"),
  tableBody: document.querySelector("#incident-table-body"),
  emptyDetail: document.querySelector("#empty-detail"),
  incidentDetail: document.querySelector("#incident-detail"),
  alertName: document.querySelector("#detail-alert-name"),
  status: document.querySelector("#detail-status"),
  service: document.querySelector("#detail-service"),
  severity: document.querySelector("#detail-severity"),
  started: document.querySelector("#detail-started"),
  summary: document.querySelector("#detail-summary"),
  investigateButton: document.querySelector("#investigate-button"),
  message: document.querySelector("#investigation-message"),
  result: document.querySelector("#investigation-result"),
  analyzer: document.querySelector("#result-analyzer"),
  diagnosis: document.querySelector("#result-diagnosis"),
  actions: document.querySelector("#result-actions"),
  aiStatus: document.querySelector("#result-ai-status"),
  confidence: document.querySelector("#result-confidence"),
  timeStatus: document.querySelector("#result-time-status"),
    decisionBanner: document.querySelector("#decision-banner"),
  decisionTitle: document.querySelector("#decision-title"),
  decisionDescription: document.querySelector(
    "#decision-description",
  ),
  toolTrace: document.querySelector("#tool-trace"),
};


function formatDate(value) {
  if (!value) {
    return "—";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return date.toLocaleString();
}


async function requestJson(url, options = {}) {
  const response = await fetch(url, options);

  if (!response.ok) {
    let message = `HTTP ${response.status}`;

    try {
      const body = await response.json();
      message = body.detail || message;
    } catch {
      // Use the normal HTTP message.
    }

    throw new Error(message);
  }

  return response.json();
}


function createCell(text) {
  const cell = document.createElement("td");
  cell.textContent = text ?? "—";
  return cell;
}


function createBadge(status) {
  const badge = document.createElement("span");
  badge.className = `incident-badge ${status}`;
  badge.textContent = status;
  return badge;
}


function updateSummary() {
  elements.total.textContent = state.incidents.length;

  elements.firing.textContent = state.incidents.filter(
    (incident) => incident.status === "firing",
  ).length;

  elements.resolved.textContent = state.incidents.filter(
    (incident) => incident.status === "resolved",
  ).length;
}


function renderTable() {
  elements.tableBody.replaceChildren();

  if (state.incidents.length === 0) {
    const row = document.createElement("tr");
    const cell = createCell(
      "No incidents have been received.",
    );

    cell.colSpan = 5;
    cell.className = "empty-cell";
    row.appendChild(cell);
    elements.tableBody.appendChild(row);
    return;
  }

  for (const incident of state.incidents) {
    const row = document.createElement("tr");
    row.dataset.incidentId = incident.id;

    if (incident.id === state.selectedIncidentId) {
      row.classList.add("selected");
    }

    const statusCell = document.createElement("td");
    statusCell.appendChild(
      createBadge(incident.status),
    );

    row.append(
      statusCell,
      createCell(incident.alert_name),
      createCell(incident.service),
      createCell(incident.severity),
      createCell(formatDate(incident.starts_at)),
    );

    row.addEventListener("click", () => {
      selectIncident(incident.id);
    });

    elements.tableBody.appendChild(row);
  }
}


function selectIncident(incidentId) {
  const incident = state.incidents.find(
    (item) => item.id === incidentId,
  );

  if (!incident) {
    return;
  }

  state.selectedIncidentId = incident.id;
  renderTable();

  elements.emptyDetail.classList.add("hidden");
  elements.incidentDetail.classList.remove("hidden");
  elements.result.classList.add("hidden");
  elements.message.textContent = "";
  elements.message.classList.remove("error");

  elements.alertName.textContent = incident.alert_name;
  elements.status.textContent = incident.status;
  elements.status.className = (
    `incident-badge ${incident.status}`
  );
  elements.service.textContent = incident.service;
  elements.severity.textContent = incident.severity;
  elements.started.textContent = formatDate(
    incident.starts_at,
  );
  elements.summary.textContent = (
    incident.summary || "No summary provided."
  );
}


async function loadIncidents() {
  elements.loadStatus.textContent = "Loading";

  try {
    state.incidents = await requestJson(
      "/api/v1/incidents?limit=100",
    );

    updateSummary();
    renderTable();
    elements.loadStatus.textContent = "Live";
  } catch (error) {
    elements.loadStatus.textContent = "Unavailable";
    elements.tableBody.replaceChildren();

    const row = document.createElement("tr");
    const cell = createCell(error.message);

    cell.colSpan = 5;
    cell.className = "empty-cell";
    row.appendChild(cell);
    elements.tableBody.appendChild(row);
  }
}


function renderToolTrace(agent) {
  elements.toolTrace.replaceChildren();

  const steps = agent?.tool_trace || [];

  if (steps.length === 0) {
    const message = document.createElement("p");
    message.textContent = "No tool calls were recorded.";
    elements.toolTrace.appendChild(message);
    return;
  }

  for (const step of steps) {
    const item = document.createElement("div");
    item.className = "tool-step";

    const tool = document.createElement("code");
    tool.textContent = (
      `${step.tool_name} `
      + JSON.stringify(step.arguments || {})
    );

    const status = document.createElement("span");
    status.textContent = step.status || "unknown";

    item.append(tool, status);
    elements.toolTrace.appendChild(item);
  }
}


function renderInvestigation(investigation) {
  const analysis = investigation.evidence?.analysis || {};
  const ai = analysis.ai || {};
  const agent = analysis.agent || {};
  const timing = analysis.time_alignment || {};

  elements.analyzer.textContent = (
    investigation.analyzer || "unknown"
  );

  elements.diagnosis.textContent = (
    investigation.diagnosis
    || "No diagnosis was produced."
  );

  elements.actions.replaceChildren();

  const actions = investigation.recommended_actions || [];

  for (const action of actions) {
    const item = document.createElement("li");
    item.textContent = action;
    elements.actions.appendChild(item);
  }

  if (actions.length === 0) {
    const item = document.createElement("li");
    item.textContent = "No actions were recommended.";
    elements.actions.appendChild(item);
  }

  elements.aiStatus.textContent = (
    ai.status || "unavailable"
  );

  elements.confidence.textContent = (
    typeof ai.confidence === "number"
      ? `${Math.round(ai.confidence * 100)}%`
      : "—"
  );

    elements.timeStatus.textContent = (
    timing.status || "unknown"
  );

  elements.decisionBanner.classList.remove(
    "hidden",
    "accepted",
    "blocked",
    "unavailable",
  );

  if (
    ai.status === "completed"
    && ai.used_as_final === true
  ) {
    elements.decisionBanner.classList.add(
      "accepted",
    );
    elements.decisionTitle.textContent = (
      "AI diagnosis used as final"
    );
    elements.decisionDescription.textContent = (
      "The evidence passed the safety checks."
    );
  } else if (ai.status === "completed") {
    elements.decisionBanner.classList.add(
      "blocked",
    );
    elements.decisionTitle.textContent = (
      "AI analysis kept as advisory"
    );
    elements.decisionDescription.textContent = (
      ai.not_used_reason
      || "A safety guard prevented the AI output "
      + "from replacing the final diagnosis."
    );
  } else {
    elements.decisionBanner.classList.add(
      "unavailable",
    );
    elements.decisionTitle.textContent = (
      "AI analysis unavailable"
    );
    elements.decisionDescription.textContent = (
      ai.error
      || "The dependable non-AI result was used."
    );
  }

  renderToolTrace(agent);

  renderToolTrace(agent);
  elements.result.classList.remove("hidden");
}


function wait(milliseconds) {
  return new Promise((resolve) => {
    window.setTimeout(resolve, milliseconds);
  });
}


async function pollInvestigation(investigationId) {
  for (let attempt = 1; attempt <= 120; attempt += 1) {
    const investigation = await requestJson(
      `/api/v1/investigations/${investigationId}`,
    );

    elements.message.textContent = (
      `Investigation #${investigationId}: `
      + investigation.status
    );

    if (investigation.status === "completed") {
      renderInvestigation(investigation);
      return;
    }

    if (investigation.status === "failed") {
      throw new Error(
        investigation.error_message
        || "The investigation failed.",
      );
    }

    await wait(5000);
  }

  throw new Error(
    "The investigation did not finish within ten minutes.",
  );
}


async function runInvestigation() {
  if (
    state.selectedIncidentId === null
    || state.investigationRunning
  ) {
    return;
  }

  state.investigationRunning = true;
  elements.investigateButton.disabled = true;
  elements.investigateButton.textContent = "Investigating…";
  elements.result.classList.add("hidden");
  elements.message.classList.remove("error");

  try {
    const investigation = await requestJson(
      (
        `/api/v1/incidents/${state.selectedIncidentId}`
        + "/investigations"
      ),
      {
        method: "POST",
      },
    );

    elements.message.textContent = (
      `Investigation #${investigation.id} queued.`
    );

    await pollInvestigation(investigation.id);
  } catch (error) {
    elements.message.textContent = error.message;
    elements.message.classList.add("error");
  } finally {
    state.investigationRunning = false;
    elements.investigateButton.disabled = false;
    elements.investigateButton.textContent = "Run investigation";
  }
}


elements.refreshButton.addEventListener(
  "click",
  loadIncidents,
);

elements.investigateButton.addEventListener(
  "click",
  runInvestigation,
);

loadIncidents();