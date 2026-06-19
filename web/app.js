const state = {
  presets: [],
  runs: [],
  selectedPreset: null,
  selectedRunId: null,
  pollHandle: null,
  runCategory: "manual",
  trajectoryCategory: "manual",
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json();
}

function setActiveTab(tab) {
  document.querySelectorAll(".tab").forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === tab);
  });
  document.querySelectorAll(".panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tab}`);
  });
}

function renderPresets() {
  const list = document.getElementById("presetList");
  list.innerHTML = "";
  state.presets.forEach((preset) => {
    const item = document.createElement("button");
    item.className = `preset ${state.selectedPreset === preset.preset_id ? "active" : ""}`;
    item.innerHTML = `<strong>${preset.title}</strong><br><small>${preset.description}</small>`;
    item.onclick = () => {
      state.selectedPreset = preset.preset_id;
      document.getElementById("taskText").value = preset.task_text;
      renderPresets();
    };
    list.appendChild(item);
  });
}

function renderRuns() {
  const list = document.getElementById("runList");
  list.innerHTML = "";
  state.runs.forEach((run) => {
    const item = document.createElement("button");
    item.className = `run-item ${state.selectedRunId === run.run_id ? "active" : ""}`;
    item.innerHTML = `<strong>${run.name}</strong><br><small>${run.mode} · ${run.status} · ${new Date(run.created_at).toLocaleString("ru-RU")}</small>`;
    item.onclick = async () => {
      state.selectedRunId = run.run_id;
      renderRuns();
      await loadRunDetails(run.run_id);
      setActiveTab("logs");
    };
    list.appendChild(item);
  });
}

function renderSystemInfo(info) {
  const root = document.getElementById("systemInfo");
  root.innerHTML = "";
  Object.entries(info).forEach(([key, value]) => {
    const card = document.createElement("div");
    card.className = "sys-card";
    card.innerHTML = `<strong>${key}</strong><div>${Array.isArray(value) ? value.join(", ") : value}</div>`;
    root.appendChild(card);
  });
}

function renderLogs(run) {
  const summary = document.getElementById("runSummary");
  summary.innerHTML = `
    <strong>${run.name}</strong><br>
    <small>Режим: ${run.mode} · Модель: ${run.model} · Статус: ${run.status}</small><br>
    <small>Источник: ${run.task_source}</small>
    ${run.result ? `<div><strong>Результат:</strong> ${run.result}</div>` : ""}
    ${run.error ? `<div><strong>Ошибка:</strong> ${run.error}</div>` : ""}
  `;

  const logView = document.getElementById("logView");
  logView.innerHTML = "";
  run.events.forEach((event) => {
    const div = document.createElement("div");
    div.className = `log-entry ${event.kind || ""}`;
    const payload = [];
    if (event.sql) payload.push(`SQL: ${event.sql}`);
    if (event.user) payload.push(`Пользователь: ${event.user}`);
    div.innerHTML = `<span class="kind">[${event.kind || "info"}]</span> ${event.message}${payload.length ? `\n${payload.join("\n")}` : ""}`;
    logView.appendChild(div);
  });
  logView.scrollTop = logView.scrollHeight;
}

async function loadRunDetails(runId) {
  const run = await api(`/api/runs/${runId}`);
  renderLogs(run);
  if (run.status === "running" || run.status === "queued") {
    startPolling(runId);
  }
}

function startPolling(runId) {
  clearInterval(state.pollHandle);
  state.pollHandle = setInterval(async () => {
    const run = await api(`/api/runs/${runId}`);
    renderLogs(run);
    state.runs = await api("/api/runs");
    renderRuns();
    if (run.status !== "running" && run.status !== "queued") {
      clearInterval(state.pollHandle);
      await loadTrajectories();
    }
  }, 1500);
}

async function loadTrajectories() {
  const list = document.getElementById("trajectoryList");
  const trajectories = await api(`/api/trajectories?category=${state.trajectoryCategory}&limit=500`);
  const summary = await api(`/api/trajectories/summary?category=${state.trajectoryCategory}`);
  document.getElementById("trajectorySummary").innerHTML = `
    <strong>Всего:</strong> ${summary.total}<br>
    <small>Успешных: ${summary.completed} · Неуспешных: ${summary.failed}</small>
  `;
  list.innerHTML = "";
  trajectories.forEach((item) => {
    const button = document.createElement("button");
    button.className = "run-item";
    button.innerHTML = `<strong>${item.task_name}</strong><br><small>${item.mode} · ${item.status} · spans: ${item.span_count}</small>`;
    button.onclick = async () => {
      const data = await api(`/api/trajectories/${item.run_id}`);
      document.getElementById("trajectoryView").textContent = JSON.stringify(data, null, 2);
      setActiveTab("trajectories");
    };
    list.appendChild(button);
  });
}

async function refreshRuns() {
  state.runs = await api(`/api/runs?category=${state.runCategory}&limit=500`);
  renderRuns();
}

async function startRun() {
  const payload = {
    name: document.getElementById("runName").value || "Ручной запуск",
    mode: document.getElementById("runMode").value,
    model: document.getElementById("modelSelect").value,
    max_steps: Number(document.getElementById("maxSteps").value),
    task_text: document.getElementById("taskText").value,
    task_source: state.selectedPreset || "custom",
  };
  const run = await api("/api/runs", { method: "POST", body: JSON.stringify(payload) });
  state.selectedRunId = run.run_id;
  await refreshRuns();
  await loadRunDetails(run.run_id);
  setActiveTab("logs");
}

async function init() {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.onclick = () => setActiveTab(tab.dataset.tab);
  });
  document.getElementById("startRunBtn").onclick = startRun;
  document.getElementById("runCategory").onchange = async (event) => {
    state.runCategory = event.target.value;
    await refreshRuns();
  };
  document.getElementById("trajectoryCategory").onchange = async (event) => {
    state.trajectoryCategory = event.target.value;
    await loadTrajectories();
  };
  document.getElementById("bootstrapBtn").onclick = async () => {
    const result = await api("/api/bootstrap", { method: "POST" });
    alert(result.exec_ok ? "Учебная среда пересоздана." : "Не удалось пересоздать среду.");
  };

  const system = await api("/api/system");
  renderSystemInfo(system);
  const modelSelect = document.getElementById("modelSelect");
  (system.available_models || [system.default_model]).forEach((model) => {
    const option = document.createElement("option");
    option.value = model;
    option.textContent = model;
    if (model === system.default_model) option.selected = true;
    modelSelect.appendChild(option);
  });

  state.presets = await api("/api/presets");
  if (state.presets.length > 0) {
    state.selectedPreset = state.presets[0].preset_id;
    document.getElementById("taskText").value = state.presets[0].task_text;
  }
  renderPresets();
  await refreshRuns();
  await loadTrajectories();
}

init().catch((error) => {
  document.getElementById("taskText").value = `Ошибка инициализации: ${error.message}`;
});
