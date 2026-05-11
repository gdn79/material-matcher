const authView = document.getElementById("auth-view");
const workspaceView = document.getElementById("workspace-view");
const workspaceSelect = document.getElementById("workspace-select");
const workspaceTitle = document.getElementById("workspace-title");
const workspaceLead = document.getElementById("workspace-lead");
const stateSummary = document.getElementById("state-summary");
const libraryGrid = document.getElementById("library-grid");
const exportEvaluation = document.getElementById("export-evaluation");
const rankerEvaluation = document.getElementById("ranker-evaluation");
const exportHistory = document.getElementById("export-history");
const flash = document.getElementById("flash");
const resultsBody = document.getElementById("results-body");
const trainingBody = document.getElementById("training-body");
const trainingSummary = document.getElementById("training-summary");
const referenceBody = document.getElementById("reference-body");
const replaceModal = document.getElementById("decision-replace-modal");
const replaceForm = document.getElementById("decision-replace-form");
const replaceKsrCode = document.getElementById("replace-ksr-code");
const replaceOldSignature = document.getElementById("replace-old-signature");
const replaceDecisionStatus = document.getElementById("replace-decision-status");
const replaceComment = document.getElementById("replace-comment");
const replacePurchaseSearch = document.getElementById("replace-purchase-search");
const replaceCompatibleOnly = document.getElementById("replace-compatible-only");
const replacePurchaseSelect = document.getElementById("replace-purchase-select");
const replacePurchaseMeta = document.getElementById("replace-purchase-meta");
const replaceSuggestionsMeta = document.getElementById("replace-suggestions-meta");
const detailEmpty = document.getElementById("detail-empty");
const detailCard = document.getElementById("detail-card");
const detailKsr = document.getElementById("detail-ksr");
const detailCandidates = document.getElementById("detail-candidates");
const statusMatchId = document.getElementById("status-match-id");
const statusValue = document.getElementById("status-value");
const statusComment = document.getElementById("status-comment");
const ksrPath = document.getElementById("ksr-path");
const tabButtons = document.querySelectorAll(".tab-button");
const tabPanels = document.querySelectorAll(".tab-panel");
const trainingStatusFilter = document.getElementById("training-status-filter");
const trainingConfidenceFilter = document.getElementById("training-confidence-filter");
const trainingSearch = document.getElementById("training-search");

const SESSION_KEY = "ksr_workspace_session";
let currentWorkspace = null;
let currentResults = [];
let currentTrainingQueue = [];
let currentTrainingMetrics = null;
let currentBatchPreview = null;
let currentPurchases = [];
let currentReplaceEstimateUnit = "";
let currentReplaceSuggestions = [];

async function request(url, options = {}, workspaceAware = true) {
  const headers = new Headers(options.headers || {});
  if (workspaceAware && currentWorkspace?.workspace_id) {
    headers.set("X-Workspace-Id", currentWorkspace.workspace_id);
  }

  const response = await fetch(url, { ...options, headers });
  const contentType = response.headers.get("Content-Type") || "";
  const raw = await response.text();
  const payload = contentType.includes("application/json") && raw ? JSON.parse(raw) : raw;

  if (!response.ok) {
    const error = new Error(typeof payload === "string" ? payload : payload.error || `HTTP ${response.status}`);
    error.payload = payload;
    error.status = response.status;
    throw error;
  }
  return payload || {};
}

function showFlash(message, isError = false) {
  flash.hidden = false;
  flash.textContent = message;
  flash.classList.toggle("error", isError);
}

function clearFlash() {
  flash.hidden = true;
  flash.textContent = "";
  flash.classList.remove("error");
}

function activateTab(tabId) {
  tabButtons.forEach((button) => button.classList.toggle("active", button.dataset.tab === tabId));
  tabPanels.forEach((panel) => {
    panel.hidden = panel.id !== tabId;
  });
}

function saveSession(workspace) {
  localStorage.setItem(SESSION_KEY, JSON.stringify(workspace));
}

function clearSession() {
  localStorage.removeItem(SESSION_KEY);
}

function renderTrainingSummary() {
  const metrics = currentTrainingMetrics;
  if (!metrics) {
    trainingSummary.innerHTML = "";
    return;
  }
  const cleanAddCount = currentTrainingQueue.filter((item) => item.quantity_guidance?.confirmable_add).length;
  const cleanReplaceCount = currentTrainingQueue.filter((item) => item.quantity_guidance?.confirmable_replace).length;
  const previewHtml = currentBatchPreview
    ? `
      <div class="summary-chip">Batch mode: <strong>${currentBatchPreview.mode}</strong></div>
      <div class="summary-chip">Preview eligible: <strong>${currentBatchPreview.eligible_count}</strong></div>
      <div class="summary-chip">Preview skipped: <strong>${currentBatchPreview.skipped_count}</strong></div>
      <div class="summary-chip">Preview queue: <strong>${currentBatchPreview.queue_size}</strong></div>
      <div class="batch-preview-list">
        ${(currentBatchPreview.eligible || []).slice(0, 5).map((item) => {
          const projection = item.projection || {};
          return `<div class="muted">#${item.match_id} · ${item.ksr_code || "—"} · ${item.ksr_name || "—"} · ${projection.status || "unknown"} · ${(item.candidate_names || []).join(" + ")}</div>`;
        }).join("")}
        ${(currentBatchPreview.eligible || []).length > 5 ? `<div class="muted">И еще ${(currentBatchPreview.eligible || []).length - 5} строк.</div>` : ""}
      </div>
    `
    : "";
  trainingSummary.innerHTML = `
    <div class="summary-chip">Всего reviewable: <strong>${metrics.total_reviewable}</strong></div>
    <div class="summary-chip">На проверке: <strong>${metrics.review_count}</strong></div>
    <div class="summary-chip">Labeled: <strong>${metrics.labeled_count}</strong></div>
    <div class="summary-chip">Подтверждено: <strong>${metrics.confirmed_count}</strong></div>
    <div class="summary-chip">Отклонено: <strong>${metrics.rejected_count}</strong></div>
    <div class="summary-chip">Labeled rate: <strong>${metrics.labeled_rate}</strong></div>
    <div class="summary-chip">Review rate: <strong>${metrics.review_rate}</strong></div>
    <div class="summary-chip">Confirmation rate: <strong>${metrics.confirmation_rate}</strong></div>
    <div class="summary-chip">Rejection rate: <strong>${metrics.rejection_rate}</strong></div>
    <div class="summary-chip">Confirmed top-1 precision: <strong>${metrics.confirmed_top1_precision}</strong></div>
    <div class="summary-chip">Clean add in queue: <strong>${cleanAddCount}</strong></div>
    <div class="summary-chip">Clean replace in queue: <strong>${cleanReplaceCount}</strong></div>
    ${previewHtml}
  `;
}

function formatCoverage(summary) {
  if (!summary) return "Количество не рассчитано";
  if (summary.status === "unknown") return "Количество не распознано";
  if (summary.status === "incompatible_unit") return "Единицы не приведены";
  if (summary.status === "empty") return "Фактические позиции не выбраны";
  const ratio = summary.coverage_ratio == null ? "—" : `${Math.round(summary.coverage_ratio * 100)}%`;
  const selected = summary.selected_quantity == null ? "—" : summary.selected_quantity;
  return `Покрытие: ${selected} / ${summary.estimate_quantity ?? "—"} ${summary.estimate_unit || ""} · ${ratio}`;
}

function formatCoverageDetail(summary) {
  if (!summary) return "";
  const parts = [formatCoverage(summary)];
  parts.push(summary.is_closed ? "Строка закрыта" : "Строка не закрыта");
  const remaining = summary.remaining_quantity;
  if (remaining != null && !isNaN(remaining) && remaining > 0) {
    parts.push(`Остаток: ${Number(remaining).toFixed(2)} ${summary.estimate_unit || ""}`);
  }
  const overflow = summary.overflow_quantity;
  if (overflow != null && !isNaN(overflow) && overflow > 0) {
    parts.push(`Перелив: ${Number(overflow).toFixed(2)} ${summary.estimate_unit || ""}`);
  }
  return parts.join(" · ");
}

function renderQuantityWarning(summary) {
  if (!summary) return "";
  if (summary.status === "overflow") {
    return `<div class="warning-note danger">Выбранные фактические позиции превышают норматив на ${summary.overflow_quantity ?? 0} ${summary.estimate_unit || ""}.</div>`;
  }
  if (summary.status === "partial") {
    return `<div class="warning-note">Норматив закрыт не полностью. Остаток: ${summary.remaining_quantity ?? 0} ${summary.estimate_unit || ""}.</div>`;
  }
  if (summary.status === "incompatible_unit") {
    return `<div class="warning-note danger">Выбранные фактические позиции имеют несовместимые единицы измерения.</div>`;
  }
  if (summary.is_closed) {
    return `<div class="warning-note ok">Сметная строка количественно закрыта выбранными фактическими позициями.</div>`;
  }
  return "";
}

function renderCandidateQuantityHint(item, candidate, selectedIds) {
  const projection = candidate.quantity_projection;
  if (!projection) {
    return `<div class="candidate-hint">Количественный прогноз недоступен.</div>`;
  }
  if (selectedIds.has(candidate.purchase_id)) {
    return `<div class="candidate-hint">Позиция уже участвует в покрытии этого норматива.</div>`;
  }
  if (projection.status === "incompatible_unit") {
    return `<div class="candidate-hint">Если добавить, единицы останутся несовместимыми с нормативом.</div>`;
  }
  if (projection.status === "unknown" || projection.coverage_ratio == null) {
    return `<div class="candidate-hint">Количественный прогноз недоступен: не удалось привести количество.</div>`;
  }
  const ratioPercent = Math.round(projection.coverage_ratio * 100);
  if (projection.status === "partial") {
    return `<div class="candidate-hint">Если добавить, покрытие будет около ${ratioPercent}%. Строка останется не закрыта, остаток: ${projection.remaining_quantity ?? 0} ${projection.estimate_unit || ""}.</div>`;
  }
  if (projection.status === "full") {
    return `<div class="candidate-hint">Если добавить, покрытие будет около ${ratioPercent}%. Строка закроется без заметного перелива.</div>`;
  }
  if (projection.status === "overflow") {
    return `<div class="candidate-hint">Если добавить, покрытие будет около ${ratioPercent}%. Появится перелив: ${projection.overflow_quantity ?? 0} ${projection.estimate_unit || ""}.</div>`;
  }
  return `<div class="candidate-hint">Если добавить, покрытие будет около ${ratioPercent}%.</div>`;
}

function renderQuantityGuidance(matchId, guidance, selectedIds) {
  if (!guidance?.projection || !guidance?.candidate_names?.length) {
    return "";
  }
  const addProjection = guidance.add_projection || guidance.projection;
  const replaceProjection = guidance.replace_projection || guidance.projection;
  const addRatioPercent = addProjection.coverage_ratio == null ? "—" : Math.round(addProjection.coverage_ratio * 100);
  const replaceRatioPercent = replaceProjection.coverage_ratio == null ? "—" : Math.round(replaceProjection.coverage_ratio * 100);
  const missingIds = (guidance.candidate_ids || []).filter((id) => !selectedIds.has(id));
  const extraSelected = Array.from(selectedIds).filter((id) => !(guidance.candidate_ids || []).includes(id));
  return `
    <div class="warning-note ok">
      Рекомендуемая комбинация: ${guidance.candidate_names.join(" + ")}.
      <div class="muted top-gap">Preview add: ${addRatioPercent}% · статус: ${addProjection.status}</div>
      <div class="muted">Preview replace: ${replaceRatioPercent}% · статус: ${replaceProjection.status}</div>
      <div class="muted top-gap">
        Preview: добавить ${missingIds.length || 0} поз.
        ${extraSelected.length ? ` · заменить ${extraSelected.length} текущих поз.` : ""}
      </div>
      ${missingIds.length || extraSelected.length
        ? `<div class="inline-actions top-gap">
            <button type="button" class="small-button" data-apply-guidance="${matchId}:add">Добавить рекомендацию</button>
            <button type="button" class="small-button ghost-button" data-apply-guidance="${matchId}:replace">Заменить текущий набор</button>
            ${guidance.confirmable_add ? `<button type="button" class="small-button success-button" data-apply-confirm-guidance="${matchId}:add">Добавить и подтвердить</button>` : ""}
            ${guidance.confirmable_replace ? `<button type="button" class="small-button success-button" data-apply-confirm-guidance="${matchId}:replace">Заменить и подтвердить</button>` : ""}
          </div>`
        : `<div class="muted top-gap">Рекомендованная комбинация уже выбрана.</div>`}
    </div>
  `;
}

function renderAllocations(summary) {
  const allocations = summary?.allocations || [];
  if (!allocations.length) return "";
  const groups = [
    {
      title: "Закрывающие позиции",
      items: allocations.filter((item) => item.status === "used_full" || item.status === "used_partial"),
    },
    {
      title: "Избыточные позиции",
      items: allocations.filter((item) => item.status === "overflow_only"),
    },
    {
      title: "Несовместимые позиции",
      items: allocations.filter((item) => item.status === "incompatible_unit"),
    },
  ].filter((group) => group.items.length);
  return `
    <div class="allocation-list">
      ${groups
        .map(
          (group) => `
            <section class="allocation-group">
              <h4>${group.title}</h4>
              ${group.items
                .map(
                  (item) => `
                    <div class="allocation-item">
                      <strong>${item.purchase_name || "Фактическая строка"}</strong>
                      <div class="muted">
                        Выбрано: ${item.purchase_quantity ?? "—"} ${item.purchase_unit || ""}
                        · В покрытие ушло: ${item.allocated_quantity ?? 0} ${item.allocated_unit || ""}
                        · Статус: ${item.status}
                      </div>
                    </div>
                  `
                )
                .join("")}
            </section>
          `
        )
        .join("")}
    </div>
  `;
}

function renderExportEvaluation(state) {
  const latestExport = state.latest_export;
  const evaluation = state.latest_export_evaluation;
  if (!latestExport || !evaluation) {
    exportEvaluation.innerHTML = `<div class="muted">Экспортов с оценкой пока нет. Сначала выгрузите обучающий датасет.</div>`;
    return;
  }
  const splits = evaluation.splits || {};
  const health = evaluation.health_checks || {};
  const splitCards = ["train", "test"]
    .filter((split) => splits[split])
    .map((split) => {
      const item = splits[split];
      return `
        <article class="evaluation-card">
          <strong>${split.toUpperCase()}</strong>
          <div class="muted">Строк: ${item.rows}</div>
          <div class="muted">Групп: ${item.groups}</div>
          <div class="muted">Positive: ${item.positive_rows}</div>
          <div class="muted">Negative: ${item.negative_rows}</div>
        </article>
      `;
    })
    .join("");
  const healthItems = [
    ["Есть train split", health.has_train_split],
    ["Есть test split", health.has_test_split],
    ["Train содержит positive", health.train_has_positive],
    ["Train содержит negative", health.train_has_negative],
    ["Test содержит positive", health.test_has_positive],
    ["Test содержит negative", health.test_has_negative],
    ["Разделение по группам не пустое", health.group_split_non_empty],
  ];
  exportEvaluation.innerHTML = `
    <div class="muted">Версия: ${latestExport.version} · ${latestExport.created_at || "—"}</div>
    <div class="evaluation-grid">${splitCards}</div>
    <article class="health-card">
      <strong>Проверки пригодности</strong>
      <div class="health-list">
        ${healthItems
          .map(
            ([label, ok]) => `<div class="${ok ? "health-ok" : "health-warn"}">${ok ? "OK" : "WARN"} · ${label}</div>`
          )
          .join("")}
      </div>
    </article>
  `;
}

function renderRankerEvaluation(state) {
  const report = state.latest_ranker_report;
  if (!report) {
    rankerEvaluation.innerHTML = `<div class="muted">Ranker еще не обучался в этом рабочем пространстве.</div>`;
    return;
  }
  const train = report.train_metrics || {};
  const test = report.test_metrics || {};
  rankerEvaluation.innerHTML = `
    <article class="evaluation-card">
      <strong>Mode</strong>
      <div class="muted">${report.model?.mode || "—"}</div>
      <div class="muted">Train rows: ${report.train_count ?? "—"}</div>
      <div class="muted">Test rows: ${report.test_count ?? "—"}</div>
    </article>
    <div class="evaluation-grid">
      <article class="evaluation-card">
        <strong>Train</strong>
        <div class="muted">Accuracy: ${train.accuracy ?? "—"}</div>
        <div class="muted">Precision: ${train.precision ?? "—"}</div>
        <div class="muted">Recall: ${train.recall ?? "—"}</div>
      </article>
      <article class="evaluation-card">
        <strong>Test</strong>
        <div class="muted">Accuracy: ${test.accuracy ?? "—"}</div>
        <div class="muted">Precision: ${test.precision ?? "—"}</div>
        <div class="muted">Recall: ${test.recall ?? "—"}</div>
      </article>
    </div>
  `;
}

function renderExportHistory(state) {
  const exports = state.exports || [];
  if (!exports.length) {
    exportHistory.innerHTML = `<div class="muted">Экспортов пока нет.</div>`;
    return;
  }
  exportHistory.innerHTML = `
    <div class="history-list">
      ${exports
        .map(
          (item) => `
            <article class="history-card">
              <strong>v${item.version} · ${item.export_kind || "export"}</strong>
              <div class="muted">Строк: ${item.row_count ?? "—"}</div>
              <div class="muted">Создан: ${item.created_at || "—"}</div>
              <div class="muted">${item.csv_path || ""}</div>
            </article>
          `
        )
        .join("")}
    </div>
  `;
}

async function loadWorkspaces() {
  const workspaces = await request("/api/workspaces", {}, false);
  workspaceSelect.innerHTML = workspaces.length
    ? workspaces
        .map((workspace) => `<option value="${workspace.workspace_id}">${workspace.name} · ${workspace.owner_name}</option>`)
        .join("")
    : `<option value="">Нет пространств</option>`;
  return workspaces;
}

async function activateWorkspace(workspace) {
  currentWorkspace = workspace;
  saveSession(workspace);
  authView.hidden = true;
  workspaceView.hidden = false;
  workspaceTitle.textContent = workspace.name;
  workspaceLead.textContent = `Владелец: ${workspace.owner_name}. Внутри проекта хранятся КСР, закупки, результаты сопоставления и ручные решения.`;
  activateTab("overview-tab");
  await refreshWorkspace();
}

async function restoreSession() {
  const raw = localStorage.getItem(SESSION_KEY);
  if (!raw) return;
  const saved = JSON.parse(raw);
  const workspaces = await loadWorkspaces();
  const actual = workspaces.find((item) => item.workspace_id === saved.workspace_id);
  if (actual) {
    await activateWorkspace(actual);
  }
}

async function refreshWorkspace() {
  await loadState();
  await loadResults();
  await loadTrainingMetrics();
  await loadTrainingQueue();
  await loadDecisions();
}

async function loadPurchases() {
  currentPurchases = await request("/api/purchases");
  return currentPurchases;
}

async function loadReplacementSuggestions(ksrCode, search = "") {
  const query = new URLSearchParams({ ksr_code: ksrCode, limit: "20" });
  if (search.trim()) query.set("search", search.trim());
  currentReplaceSuggestions = await request(`/api/decisions/suggestions?${query.toString()}`);
  return currentReplaceSuggestions;
}

async function loadState() {
  const state = await request("/api/state");
  ksrPath.value = state.default_ksr_path || "";
  stateSummary.innerHTML = Object.entries({
    workspace_id: state.workspace_id,
    ksr_count: state.ksr_count,
    purchase_count: state.purchase_count,
    match_count: state.match_count,
    decision_count: state.decision_count,
    export_count: state.export_count,
    ranker_path: state.ranker_path || "—",
    ranker_trained_at: state.ranker_trained_at || "—",
  })
    .map(([key, value]) => `<dt>${key}</dt><dd>${value ?? "—"}</dd>`)
    .join("");

  libraryGrid.innerHTML = state.library.length
    ? state.library
        .map(
          (item) => `
            <article class="library-card">
              <strong>${item.original_name}</strong>
              <div class="library-meta">Тип: ${item.file_kind}</div>
              <div class="library-meta">Импортировано: ${item.imported_count} строк</div>
              <div class="library-meta">${item.created_at}</div>
              <div class="library-meta">Файл: ${item.source_path.split(/[\\/]/).pop()}</div>
            </article>
          `
        )
        .join("")
    : `<article class="library-card"><strong>Файлы еще не загружены</strong><div class="library-meta">После импорта КСР и закупок они появятся здесь.</div></article>`;

  renderExportEvaluation(state);
  renderRankerEvaluation(state);
  renderExportHistory(state);
  await loadPurchases();
}

async function loadResults() {
  const status = document.getElementById("status-filter").value;
  const confidence = document.getElementById("confidence-filter").value;
  const query = new URLSearchParams();
  if (status) query.set("status", status);
  if (confidence) query.set("confidence", confidence);
  let results;
  try { results = await request("/api/match/results?" + query.toString()); }
  catch (e) { showFlash("loadResults error: " + e.message, true); return; }
  currentResults = results;
  if (results.length) {
    resultsBody.innerHTML = results.map(function(r) {
      var k = r.ksr_item;
      return "<tr><td>" + (k ? k.ksr_code : "—") + "</td>"
        + "<td>" + (r.score != null ? r.score : "—") + "</td>"
        + "<td>" + (r.confidence || "") + "</td>"
        + "<td>" + (r.status || "") + "</td>"
        + "<td>" + (r.purchase_candidates || []).length + "</td>"
        + "<td><button type=\"button\" data-open-id=\"" + (r.match_id || "") + "\">Открыть</button></td></tr>";
    }).join("");
    [].slice.call(document.querySelectorAll("[data-open-id]")).forEach(function(b) {
      b.addEventListener("click", function() { openDetail(Number(b.dataset.openId)); });
    });
  } else {
    resultsBody.innerHTML = "<tr><td colspan=\"6\" class=\"muted\">Результатов пока нет.</td></tr>";
  }
}

async function loadTrainingQueue() {
  const query = new URLSearchParams();
  if (trainingStatusFilter.value) query.set("status", trainingStatusFilter.value);
  if (trainingConfidenceFilter.value) query.set("confidence", trainingConfidenceFilter.value);
  if (trainingSearch.value.trim()) query.set("search", trainingSearch.value.trim());
  const queue = await request(`/api/training/queue?${query.toString()}`);
  currentTrainingQueue = queue;
  trainingBody.innerHTML = queue.length
    ? queue
        .map((item) => {
          const selectedCandidates = item.selected_candidates || [];
          const selected = item.selected_candidate;
          const selectedHtml = selectedCandidates.length
            ? `<strong>${selectedCandidates.map((candidate) => candidate.raw_name).join(" + ")}</strong><div class="muted">${formatCoverageDetail(item.quantity_summary)}</div>${renderQuantityWarning(item.quantity_summary)}`
            : "Нет кандидата";
          return `
            <tr>
              <td><strong>${item.ksr_item.ksr_code}</strong><div class="muted">${item.ksr_item.name_raw}</div></td>
              <td>${selectedHtml}</td>
              <td>${item.score ?? "—"}<div class="muted">${item.confidence ?? ""}</div></td>
              <td>
                <div class="inline-actions">
                  <button type="button" class="small-button" data-queue-open="${item.match_id}">Открыть</button>
                  ${selected ? `<button type="button" class="small-button" data-queue-select="${item.match_id}:${selected.purchase_id}">Сделать основным</button>` : ""}
                  <button type="button" class="small-button success-button" data-queue-confirm="${item.match_id}">Подтвердить</button>
                  <button type="button" class="small-button danger-button" data-queue-reject="${item.match_id}">Отклонить</button>
                </div>
              </td>
            </tr>
          `;
        })
        .join("")
    : `<tr><td colspan="4" class="muted">Очередь обучения пока пуста. Сначала выполните сопоставление.</td></tr>`;

  document.querySelectorAll("[data-queue-open]").forEach((button) => {
    button.addEventListener("click", () => {
      openDetail(Number(button.dataset.queueOpen));
      activateTab("matching-tab");
    });
  });
  document.querySelectorAll("[data-queue-select]").forEach((button) => {
    button.addEventListener("click", () => {
      const [matchId, purchaseId] = button.dataset.queueSelect.split(":").map(Number);
      selectCandidate(matchId, purchaseId, true, true);
    });
  });
  document.querySelectorAll("[data-queue-confirm]").forEach((button) => {
    button.addEventListener("click", () => quickDecision(Number(button.dataset.queueConfirm), "confirmed"));
  });
  document.querySelectorAll("[data-queue-reject]").forEach((button) => {
    button.addEventListener("click", () => quickDecision(Number(button.dataset.queueReject), "rejected"));
  });
  renderTrainingSummary();
}

async function loadTrainingMetrics() {
  currentTrainingMetrics = await request("/api/training/metrics");
  renderTrainingSummary();
}

async function loadDecisions() {
  const decisions = await request("/api/decisions");
  referenceBody.innerHTML = decisions.length
    ? decisions
        .map(
          (item) => `
            <tr>
              <td><strong>${item.ksr_code}</strong><div class="muted">${item.ksr_name || "—"}</div></td>
              <td><strong>${item.purchase_name || "—"}</strong><div class="muted">${item.purchase_unit || ""}</div></td>
              <td><span class="pill ${item.decision}">${item.decision}</span></td>
              <td>${item.comment || "—"}</td>
              <td>${item.created_at || "—"}</td>
              <td>
                <div class="inline-actions">
                  <button type="button" class="small-button" data-decision-replace="1" data-ksr-code="${item.ksr_code}" data-purchase-signature="${item.purchase_signature}" data-decision-status="${item.decision}">Заменить</button>
                  <button type="button" class="small-button danger-button" data-decision-delete="1" data-ksr-code="${item.ksr_code}" data-purchase-signature="${item.purchase_signature}">Удалить</button>
                </div>
              </td>
            </tr>
          `
        )
        .join("")
    : `<tr><td colspan="6" class="muted">Подтвержденных или отклоненных сопоставлений пока нет.</td></tr>`;

  document.querySelectorAll("[data-decision-delete]").forEach((button) => {
    button.addEventListener("click", async () => {
      await deleteDecision(button.dataset.ksrCode, button.dataset.purchaseSignature);
    });
  });
  document.querySelectorAll("[data-decision-replace]").forEach((button) => {
    button.addEventListener("click", async () => {
      await replaceDecision(button.dataset.ksrCode, button.dataset.purchaseSignature, button.dataset.decisionStatus);
    });
  });
}

function openDetail(matchId) {
  const item = currentResults.find((entry) => entry.match_id === matchId) || currentTrainingQueue.find((entry) => entry.match_id === matchId);
  if (!item) return;

  detailEmpty.hidden = true;
  detailCard.hidden = false;
  statusMatchId.value = matchId;
  statusValue.value = item.status;
  statusComment.value = item.review_comment || "";

  const selectedIds = new Set((item.selected_candidates || []).map((candidate) => candidate.purchase_id));
  detailKsr.innerHTML = item.ksr_item
    ? `
      <strong>${item.ksr_item.ksr_code}</strong>
      <p>${item.ksr_item.name_raw}</p>
      <p class="muted">Ед: ${item.ksr_item.unit ?? "—"}</p>
      <p class="muted">${item.ksr_item.book ?? ""}</p>
      <p class="muted">${item.ksr_item.group ?? ""}</p>
    `
    : "<p>Нормативная позиция не найдена.</p>";

  detailCandidates.innerHTML = item.purchase_candidates.length
    ? item.purchase_candidates
        .map(
          (candidate) => `
            <div class="candidate-card">
              <strong>${candidate.raw_name}</strong>
              <div class="muted">Score: ${candidate.score} · ${candidate.confidence}</div>
              <div class="muted">Ед: ${candidate.unit ?? "—"} · Кол-во: ${candidate.quantity ?? "—"} · Цена: ${candidate.price ?? "—"}</div>
              ${renderCandidateQuantityHint(item, candidate, selectedIds)}
              <ul>${candidate.reasons.map((reason) => `<li>${reason}</li>`).join("")}</ul>
              <button type="button" class="small-button" data-select-candidate="${item.match_id}:${candidate.purchase_id}:true">${selectedIds.has(candidate.purchase_id) ? "Добавлено" : "Добавить"}</button>
              ${selectedIds.has(candidate.purchase_id) ? `<button type="button" class="small-button danger-button" data-select-candidate="${item.match_id}:${candidate.purchase_id}:false">Убрать</button>` : ""}
              <button type="button" class="small-button" data-set-primary="${item.match_id}:${candidate.purchase_id}">Сделать основным</button>
            </div>
          `
        )
        .join("")
    : "<p>Кандидаты не найдены.</p>";

  document.querySelectorAll("[data-select-candidate]").forEach((button) => {
    button.addEventListener("click", () => {
      const [matchIdValue, purchaseIdValue, selectedValue] = button.dataset.selectCandidate.split(":");
      selectCandidate(Number(matchIdValue), Number(purchaseIdValue), selectedValue !== "false");
    });
  });
  document.querySelectorAll("[data-set-primary]").forEach((button) => {
    button.addEventListener("click", () => {
      const [matchIdValue, purchaseIdValue] = button.dataset.setPrimary.split(":");
      selectCandidate(Number(matchIdValue), Number(purchaseIdValue), true, true);
    });
  });
  document.querySelectorAll("[data-apply-guidance]").forEach((button) => {
    button.addEventListener("click", () => {
      const [matchIdValue, modeValue] = button.dataset.applyGuidance.split(":");
      applyQuantityGuidance(Number(matchIdValue), modeValue || "add");
    });
  });
  document.querySelectorAll("[data-apply-confirm-guidance]").forEach((button) => {
    button.addEventListener("click", () => {
      const [matchIdValue, modeValue] = button.dataset.applyConfirmGuidance.split(":");
      applyAndConfirmQuantityGuidance(Number(matchIdValue), modeValue || "add");
    });
  });
}

function formToPayload(form) {
  const fileInput = form.querySelector('input[type="file"]');
  if (fileInput && fileInput.files.length > 0) {
    return { body: new FormData(form) };
  }
  const payload = {};
  new FormData(form).forEach((value, key) => {
    if (value) payload[key] = value;
  });
  return {
    body: JSON.stringify(payload),
    headers: { "Content-Type": "application/json" },
  };
}

async function submitImport(form, endpoint, title) {
  clearFlash();
  const submitButton = form.querySelector('button[type="submit"]');
  if (submitButton) { submitButton.disabled = true; submitButton.textContent = "Загрузка..."; }
  try {
    const { body, headers } = formToPayload(form);
    const result = await request(endpoint, { method: "POST", body, headers });
    await refreshWorkspace();
    activateTab("overview-tab");
    showFlash(`${title}: импортировано ${result.imported} строк.`);
  } catch (error) {
    showFlash(error.message, true);
  } finally {
    if (submitButton) { submitButton.disabled = false; submitButton.textContent = "Загрузить"; }
  }
}

async function saveMatchDecision(matchId, status, comment = "", force = false) {
  await request(`/api/match/${matchId}/status`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status, comment, force }),
  });
}

async function selectCandidate(matchId, purchaseId, selected = true, makePrimary = false) {
  clearFlash();
  try {
    await request(`/api/match/${matchId}/select`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ purchase_id: purchaseId, selected }),
    });
    if (makePrimary) {
      const item = currentResults.find((entry) => entry.match_id === matchId) || currentTrainingQueue.find((entry) => entry.match_id === matchId);
      const selectedIds = (item?.selected_candidates || []).map((candidate) => candidate.purchase_id).filter((id) => id !== purchaseId);
      for (const id of selectedIds) {
        await request(`/api/match/${matchId}/select`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ purchase_id: id, selected: false }),
        });
      }
      await request(`/api/match/${matchId}/select`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ purchase_id: purchaseId, selected: true }),
      });
      for (const id of selectedIds) {
        await request(`/api/match/${matchId}/select`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ purchase_id: id, selected: true }),
        });
      }
    }
    await refreshWorkspace();
    openDetail(matchId);
    activateTab("matching-tab");
    showFlash(makePrimary ? "Основной кандидат изменен." : selected ? "Фактическая позиция добавлена." : "Фактическая позиция убрана.");
  } catch (error) {
    showFlash(error.message, true);
  }
}

async function applyQuantityGuidance(matchId, mode = "add") {
  clearFlash();
  try {
    const item = currentResults.find((entry) => entry.match_id === matchId) || currentTrainingQueue.find((entry) => entry.match_id === matchId);
    const guidanceIds = item?.quantity_guidance?.candidate_ids || [];
    const selectedIds = new Set((item?.selected_candidates || []).map((candidate) => candidate.purchase_id));
    const missingIds = guidanceIds.filter((id) => !selectedIds.has(id));
    const removableIds = Array.from(selectedIds).filter((id) => !guidanceIds.includes(id));

    if (!missingIds.length && (mode !== "replace" || !removableIds.length)) {
      showFlash("Рекомендованная комбинация уже применена.");
      return;
    }
    if (mode === "replace" && removableIds.length) {
      for (const purchaseId of removableIds) {
        await request(`/api/match/${matchId}/select`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ purchase_id: purchaseId, selected: false }),
        });
      }
    }
    for (const purchaseId of missingIds) {
      await request(`/api/match/${matchId}/select`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ purchase_id: purchaseId, selected: true }),
      });
    }
    await refreshWorkspace();
    openDetail(matchId);
    activateTab("matching-tab");
    showFlash(mode === "replace" ? "Рекомендованная комбинация заменила текущий набор." : "Рекомендованная комбинация добавлена.");
  } catch (error) {
    showFlash(error.message, true);
  }
}

async function applyAndConfirmQuantityGuidance(matchId, mode = "add") {
  clearFlash();
  try {
    await applyQuantityGuidance(matchId, mode);
    const item = currentResults.find((entry) => entry.match_id === matchId) || currentTrainingQueue.find((entry) => entry.match_id === matchId);
    await saveMatchDecision(matchId, "confirmed", "Подтверждено по clean quantity guidance");
    await refreshWorkspace();
    openDetail(matchId);
    activateTab("matching-tab");
    showFlash(mode === "replace" ? "Рекомендация применена и строка подтверждена." : "Рекомендация добавлена и строка подтверждена.");
  } catch (error) {
    showFlash(error.message, true);
  }
}

async function quickDecision(matchId, status) {
  clearFlash();
  try {
    await saveMatchDecision(
      matchId,
      status,
      status === "confirmed" ? "Подтверждено из очереди обучения" : "Отклонено из очереди обучения"
    );
    await refreshWorkspace();
    showFlash(`Решение сохранено: ${status}.`);
  } catch (error) {
    if (error.payload?.code === "confirmation_required") {
      const quantityStatus = error.payload?.details?.quantity_status;
      const label = quantityStatus === "overflow" ? "есть перелив" : "единицы несовместимы";
      if (window.confirm(`Подтверждение рискованно: ${label}. Продолжить принудительно?`)) {
        await saveMatchDecision(
          matchId,
          status,
          status === "confirmed" ? "Подтверждено из очереди обучения (принудительно)" : "Отклонено из очереди обучения",
          true
        );
        await refreshWorkspace();
        showFlash(`Решение сохранено принудительно: ${status}.`);
        return;
      }
    }
    showFlash(error.message, true);
  }
}

async function applyCleanGuidanceBatch(mode = "add") {
  clearFlash();
  const title = mode === "replace" ? "Clean replace batch" : "Clean add batch";
  try {
    const payload = {
      mode,
      status: trainingStatusFilter.value || "review",
      confidence: trainingConfidenceFilter.value || null,
      search: trainingSearch.value.trim() || null,
      limit: 200,
    };
    const preview = await request("/api/training/preview-clean-guidance", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    currentBatchPreview = preview;
    renderTrainingSummary();
    if (!preview.eligible_count) {
      showFlash(`${title}: в текущем фильтре нет clean-строк для batch-применения.`);
      return;
    }
    const sample = (preview.eligible || []).slice(0, 3).map((item) => `#${item.match_id} ${item.ksr_name || item.ksr_code}`).join("\n");
    const confirmationText = `${title}: будет подтверждено ${preview.eligible_count} строк(и).\n\nПервые строки:\n${sample}${preview.eligible_count > 3 ? "\n..." : ""}\n\nПродолжить?`;
    if (!window.confirm(confirmationText)) {
      showFlash(`${title}: preview обновлен, применение отменено.`);
      return;
    }
    const result = await request("/api/training/apply-clean-guidance", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    currentBatchPreview = null;
    await refreshWorkspace();
    showFlash(`${title}: применено ${result.applied_count} из ${result.eligible_count} clean-строк. Пропущено: ${result.skipped_count}.`);
  } catch (error) {
    showFlash(error.message, true);
  }
}

async function deleteDecision(ksrCode, purchaseSignature) {
  clearFlash();
  if (!window.confirm("Удалить решение из справочника?")) return;
  try {
    await request("/api/decisions/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ksr_code: ksrCode, purchase_signature: purchaseSignature }),
    });
    await refreshWorkspace();
    showFlash("Решение удалено из справочника.");
  } catch (error) {
    showFlash(error.message, true);
  }
}

function openReplaceModal(ksrCode, oldPurchaseSignature, decision) {
  replaceKsrCode.value = ksrCode;
  replaceOldSignature.value = oldPurchaseSignature;
  replaceDecisionStatus.value = decision;
  replaceComment.value = "";
  replacePurchaseSearch.value = "";
  replaceCompatibleOnly.checked = true;
  currentReplaceEstimateUnit = inferDecisionUnit(ksrCode) || "";
  replaceModal.hidden = false;
  refreshReplacePurchaseOptions().catch((error) => showFlash(error.message, true));
}

function closeReplaceModal() {
  replaceModal.hidden = true;
}

function inferDecisionUnit(ksrCode) {
  const row = currentResults.find((item) => item.ksr_item?.ksr_code === ksrCode)
    || currentTrainingQueue.find((item) => item.ksr_item?.ksr_code === ksrCode);
  return row?.ksr_item?.unit || "";
}

async function refreshReplacePurchaseOptions() {
  const search = (replacePurchaseSearch.value || "").trim().toLowerCase();
  const compatibleOnly = replaceCompatibleOnly.checked;
  const normalizedEstimateUnit = (currentReplaceEstimateUnit || "").trim().toLowerCase();
  const suggestions = await loadReplacementSuggestions(replaceKsrCode.value, search);
  const suggestionIds = new Set(suggestions.map((item) => String(item.id)));
  const baseList = suggestions.length ? suggestions : currentPurchases;
  const filtered = baseList.filter((item) => {
    const haystack = `${item.raw_name} ${item.source_id} ${item.unit || ""} ${item.quantity || ""}`.toLowerCase();
    const passesSearch = !search || haystack.includes(search);
    const passesUnit = !compatibleOnly || !normalizedEstimateUnit || ((item.unit || "").trim().toLowerCase() === normalizedEstimateUnit);
    return passesSearch && passesUnit;
  });

  replacePurchaseSelect.innerHTML = filtered.length
    ? filtered
        .map(
          (item) =>
            `<option value="${item.id}">${item.raw_name} · ${item.quantity ?? "—"} ${item.unit || ""} · ${item.source_id}${suggestionIds.has(String(item.id)) ? " · suggested" : ""}</option>`
        )
        .join("")
    : `<option value="">Нет подходящих фактических позиций</option>`;
  const selected = filtered[0];
  replacePurchaseMeta.textContent = selected
    ? `Найдено: ${filtered.length}. Первая позиция: ${selected.raw_name} · ${selected.quantity ?? "—"} ${selected.unit || ""}`
    : `Найдено: 0`;
  replaceSuggestionsMeta.textContent = suggestions.length
    ? `Рекомендованных кандидатов: ${suggestions.length}. Источник: matcher + ranker.`
    : `Рекомендованные кандидаты не найдены, показан общий список закупок.`;
}

async function replaceDecision(ksrCode, oldPurchaseSignature, decision) {
  await loadPurchases();
  openReplaceModal(ksrCode, oldPurchaseSignature, decision);
}

async function trainRanker() {
  clearFlash();
  try {
    const result = await request("/api/ranker/train", { method: "POST" });
    await loadState();
    showFlash(
      `Ranker обучен. Mode: ${result.mode}. Train: ${result.train_count}, test: ${result.test_count}. `
      + `Test precision: ${result.test_metrics?.precision ?? "—"}, recall: ${result.test_metrics?.recall ?? "—"}.`
    );
  } catch (error) {
    showFlash(error.message, true);
  }
}

document.getElementById("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearFlash();
  try {
    const payload = Object.fromEntries(new FormData(event.currentTarget).entries());
    const workspace = await request(
      "/api/session/login",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      false
    );
    await activateWorkspace(workspace);
    showFlash(`Вход выполнен: ${workspace.name}`);
  } catch (error) {
    showFlash(error.message, true);
  }
});

document.getElementById("create-workspace-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearFlash();
  try {
    const payload = Object.fromEntries(new FormData(event.currentTarget).entries());
    const workspace = await request(
      "/api/workspaces",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      false
    );
    await loadWorkspaces();
    await activateWorkspace(workspace);
    showFlash(`Рабочее пространство создано: ${workspace.name}`);
  } catch (error) {
    showFlash(error.message, true);
  }
});

document.getElementById("delete-workspace-button").addEventListener("click", async () => {
  clearFlash();
  if (!currentWorkspace) return;
  if (!window.confirm(`Удалить workspace "${currentWorkspace.name}"?`)) return;
  try {
    await request(`/api/workspaces/${currentWorkspace.workspace_id}`, { method: "DELETE" }, false);
    currentWorkspace = null;
    clearSession();
    workspaceView.hidden = true;
    authView.hidden = false;
    await loadWorkspaces();
    showFlash("Workspace удален.");
  } catch (error) {
    showFlash(error.message, true);
  }
});

document.getElementById("logout-button").addEventListener("click", async () => {
  currentWorkspace = null;
  clearSession();
  workspaceView.hidden = true;
  authView.hidden = false;
  await loadWorkspaces();
});

tabButtons.forEach((button) => {
  button.addEventListener("click", () => activateTab(button.dataset.tab));
});

document.getElementById("ksr-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await submitImport(event.currentTarget, "/api/import/ksr", "КСР");
  } catch (error) {
    showFlash(error.message, true);
  }
});

document.getElementById("purchase-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await submitImport(event.currentTarget, "/api/import/purchase", "Закупка");
  } catch (error) {
    showFlash(error.message, true);
  }
});

// sync file input ↔ path text for both upload forms
["ksr-form", "purchase-form"].forEach(function(formId) {
  var form = document.getElementById(formId);
  var fileInput = form.querySelector('input[type="file"]');
  var pathInput = form.querySelector('input[name="path"]');
  if (fileInput && pathInput) {
    fileInput.addEventListener("change", function() {
      if (this.files.length > 0) {
        pathInput.value = this.files[0].name;
      }
    });
    pathInput.addEventListener("input", function() {
      if (this.value.trim()) {
        fileInput.value = "";
      }
    });
  }
});

const loadingOverlay = document.getElementById("loading-overlay");
const loadingProgress = document.getElementById("loading-progress");
const loadingTotal = document.getElementById("loading-total");

// ... existing code ...

document.getElementById("run-match").addEventListener("click", async () => {
  clearFlash();
  try {
    const result = await request("/api/match/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ top_n: 5 }),
    });
    if (result.error) { showFlash(result.error, true); return; }
    if (!result.started) { showFlash("Сопоставление уже запущено", true); return; }
    loadingOverlay.hidden = false;
    loadingProgress.textContent = "0";
    loadingTotal.textContent = "0";
    // poll progress
    var poll = setInterval(async function() {
      try {
        var s = await request("/api/state");
        var p = s.matching_progress;
        if (!p) return;
        if (p.total) { loadingProgress.textContent = p.processed; loadingTotal.textContent = p.total; }
        if (p.done) {
          clearInterval(poll);
          loadingOverlay.hidden = true;
          if (p.error) { showFlash("Ошибка сопоставления: " + p.error, true); return; }
          await refreshWorkspace();
          activateTab("matching-tab");
          showFlash("Сопоставление выполнено. Обработано строк: " + (p.processed || "?") + ".");
        }
      } catch(e) { /* ignore polling errors */ }
    }, 3000);
  } catch (error) {
    showFlash(error.message, true);
  }
});

document.getElementById("refresh-training").addEventListener("click", async () => {
  clearFlash();
  try {
    await loadTrainingQueue();
    showFlash("Очередь обучения обновлена.");
  } catch (error) {
    showFlash(error.message, true);
  }
});

document.getElementById("train-ranker").addEventListener("click", async () => {
  await trainRanker();
});

document.getElementById("batch-add-guidance").addEventListener("click", async () => {
  await applyCleanGuidanceBatch("add");
});

document.getElementById("batch-replace-guidance").addEventListener("click", async () => {
  await applyCleanGuidanceBatch("replace");
});

document.getElementById("export-training").addEventListener("click", async () => {
  clearFlash();
  try {
    const result = await request("/api/training/export", { method: "POST" });
    const checks = result.evaluation?.health_checks || {};
    const exportSummary = [
      `Датасет собран: ${result.exported} строк.`,
      `Train split: ${checks.has_train_split ? "ok" : "missing"}`,
      `Test split: ${checks.has_test_split ? "ok" : "missing"}`,
      `Train +/-: ${checks.train_has_positive && checks.train_has_negative ? "ok" : "warn"}`,
      `Test +/-: ${checks.test_has_positive && checks.test_has_negative ? "ok" : "warn"}`,
    ].join(" ");
    showFlash(`${exportSummary} CSV: ${result.csv_path}`);
  } catch (error) {
    showFlash(error.message, true);
  }
});

document.getElementById("status-filter").addEventListener("change", () => loadResults().catch((error) => showFlash(error.message, true)));
document.getElementById("confidence-filter").addEventListener("change", () => loadResults().catch((error) => showFlash(error.message, true)));
trainingStatusFilter.addEventListener("change", () => loadTrainingQueue().catch((error) => showFlash(error.message, true)));
trainingConfidenceFilter.addEventListener("change", () => loadTrainingQueue().catch((error) => showFlash(error.message, true)));
trainingSearch.addEventListener("input", () => loadTrainingQueue().catch((error) => showFlash(error.message, true)));

document.getElementById("status-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  clearFlash();
  try {
    await saveMatchDecision(statusMatchId.value, statusValue.value, statusComment.value);
    await refreshWorkspace();
    openDetail(Number(statusMatchId.value));
    showFlash("Решение сохранено.");
  } catch (error) {
    if (error.payload?.code === "confirmation_required") {
      const quantityStatus = error.payload?.details?.quantity_status;
      const label = quantityStatus === "overflow" ? "есть перелив" : "единицы несовместимы";
      if (window.confirm(`Подтверждение рискованно: ${label}. Продолжить принудительно?`)) {
        await saveMatchDecision(statusMatchId.value, statusValue.value, statusComment.value, true);
        await refreshWorkspace();
        openDetail(Number(statusMatchId.value));
        showFlash("Решение сохранено принудительно.");
        return;
      }
    }
    showFlash(error.message, true);
  }
});

document.querySelectorAll("[data-close-replace]").forEach((button) => {
  button.addEventListener("click", () => closeReplaceModal());
});

replacePurchaseSearch.addEventListener("input", () => refreshReplacePurchaseOptions().catch((error) => showFlash(error.message, true)));
replaceCompatibleOnly.addEventListener("change", () => refreshReplacePurchaseOptions().catch((error) => showFlash(error.message, true)));
replacePurchaseSelect.addEventListener("change", () => {
  const selected = currentPurchases.find((item) => String(item.id) === String(replacePurchaseSelect.value));
  replacePurchaseMeta.textContent = selected
    ? `${selected.raw_name} · ${selected.quantity ?? "—"} ${selected.unit || ""} · ${selected.source_id}`
    : replacePurchaseMeta.textContent;
});

replaceForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearFlash();
  try {
    await request("/api/decisions/replace", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ksr_code: replaceKsrCode.value,
        old_purchase_signature: replaceOldSignature.value,
        new_purchase_id: Number(replacePurchaseSelect.value),
        decision: replaceDecisionStatus.value,
        comment: replaceComment.value,
      }),
    });
    closeReplaceModal();
    await refreshWorkspace();
    showFlash("Решение в справочнике заменено.");
  } catch (error) {
    showFlash(error.message, true);
  }
});

(async () => {
  try {
    activateTab("overview-tab");
    await loadWorkspaces();
    await restoreSession();
  } catch (error) {
    showFlash(error.message, true);
  }
})();
