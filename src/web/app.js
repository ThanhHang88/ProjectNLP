const state = {
  isDemo: false,
  demoDocId: null,
  imageBase64: null,
  sourceType: "upload_text",
  activePoll: null,
  searchPage: 1,
  searchLimit: 20,
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function makeIcon(name, extraClass = "text-[18px]") {
  const span = el("span", `material-symbols-outlined ${extraClass}`, name);
  span.setAttribute("aria-hidden", "true");
  return span;
}

function statusBadgeClass(status) {
  const s = (status || "unchecked").toLowerCase();
  if (s === "valid") return "bg-success-container text-on-success-container";
  if (s === "warning") return "bg-warning-container text-on-warning-container";
  if (s === "invalid") return "bg-light-error-container text-light-on-error-container";
  return "bg-light-surface-container text-light-on-surface-variant";
}

function makeStatusBadge(status) {
  const label = (status || "unchecked").toUpperCase();
  const badge = el(
    "span",
    `inline-flex items-center px-2.5 py-0.5 rounded-full font-label text-label-sm whitespace-nowrap ${statusBadgeClass(status)}`,
    label
  );
  badge.setAttribute("role", "status");
  return badge;
}

function renderEmptyResults(msg) {
  const container = document.getElementById("resultsContainer");
  container.textContent = "";
  const box = el(
    "div",
    "bg-light-surface-container-low border border-dashed border-light-outline-variant rounded p-gutter-xl text-center font-body text-body-sm text-light-on-surface-variant"
  );
  box.textContent = msg;
  container.appendChild(box);
}

function setJobStatus(text, tone = "neutral", iconName = null) {
  const jobStatus = document.getElementById("jobStatus");
  jobStatus.textContent = "";
  jobStatus.className = "inline-flex items-center gap-1.5 font-body text-body-sm tabular-nums";
  if (tone === "success") jobStatus.classList.add("text-success");
  else if (tone === "error") jobStatus.classList.add("text-light-error");
  else jobStatus.classList.add("text-light-on-surface-variant");

  if (iconName) {
    jobStatus.appendChild(makeIcon(iconName, "text-[18px]"));
  }
  jobStatus.appendChild(el("span", null, text));
}

// Tab switching
const ACTIVE_TAB_CLASSES = ["bg-light-primary", "text-light-on-primary", "active"];
const INACTIVE_TAB_CLASSES = [
  "text-light-on-surface-variant",
  "hover:text-light-on-surface",
  "hover:bg-light-surface-container",
];

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.remove(...ACTIVE_TAB_CLASSES);
      b.classList.add(...INACTIVE_TAB_CLASSES);
      b.setAttribute("aria-selected", "false");
    });
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));

    btn.classList.remove(...INACTIVE_TAB_CLASSES);
    btn.classList.add(...ACTIVE_TAB_CLASSES);
    btn.setAttribute("aria-selected", "true");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    if (btn.dataset.tab === "search") loadSearch();
  });
});

// Mode toggle
const modeSelect = document.getElementById("modeSelect");
const methodWrap = document.getElementById("methodWrap");
modeSelect.addEventListener("change", () => {
  methodWrap.classList.toggle("hidden", modeSelect.value === "compare");
});

// Load benchmark demo samples
async function loadSamples() {
  try {
    const res = await fetch("/api/samples");
    const data = await res.json();
    const sel = document.getElementById("sampleSelect");
    (data.samples || []).forEach((s) => {
      const opt = el("option", null, `${s.id} (${s.dataset}/${s.lang})`);
      opt.value = s.id;
      sel.appendChild(opt);
    });
  } catch (e) {
    console.error(e);
  }
}

document.getElementById("sampleSelect").addEventListener("change", async (e) => {
  const docId = e.target.value;
  if (!docId) {
    exitDemoMode();
    return;
  }
  const res = await fetch(`/api/samples/${encodeURIComponent(docId)}`);
  if (!res.ok) return;
  const doc = await res.json();
  state.isDemo = true;
  state.demoDocId = doc.id;
  document.getElementById("rawText").value = doc.raw_text || "";
  document.getElementById("demoBanner").classList.remove("hidden");
});

function exitDemoMode() {
  state.isDemo = false;
  state.demoDocId = null;
  document.getElementById("sampleSelect").value = "";
  document.getElementById("demoBanner").classList.add("hidden");
}

document.getElementById("clearDemoBtn").addEventListener("click", () => {
  exitDemoMode();
  document.getElementById("rawText").value = "";
});

document.getElementById("clearInputBtn").addEventListener("click", () => {
  exitDemoMode();
  state.imageBase64 = null;
  state.sourceType = "upload_text";
  document.getElementById("rawText").value = "";
  document.getElementById("imgFileInput").value = "";
  document.getElementById("imagePreviewWrap").classList.add("hidden");
  document.getElementById("ocrStatus").textContent = "";
  document.getElementById("jobStatus").textContent = "";
  renderEmptyResults("Chưa có kết quả. Nhập văn bản hoá đơn và bấm Trích rút thông tin.");
});

// File uploads (.txt & image OCR via Tesseract.js)
document.getElementById("txtFileInput").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  exitDemoMode();
  state.sourceType = "upload_text";
  document.getElementById("rawText").value = await file.text();
});

function setOcrStatus(text, tone = "neutral") {
  const elStatus = document.getElementById("ocrStatus");
  elStatus.textContent = text;
  elStatus.className = "font-body text-body-sm tabular-nums";
  if (tone === "success") elStatus.classList.add("text-success");
  else if (tone === "error") elStatus.classList.add("text-light-error");
  else elStatus.classList.add("text-light-on-surface-variant");
}

async function runVisionOcr(imageDataUrl) {
  if (!imageDataUrl) return;

  const ocrBtn = document.getElementById("runOcrBtn");
  const extractBtn = document.getElementById("runExtractBtn");
  const provider = document.getElementById("ocrProviderSelect").value || "gemini";
  const providerLabel = provider === "deepseek" ? "DeepSeek Vision" : "Gemini Vision";

  ocrBtn.disabled = true;
  extractBtn.disabled = true;
  setOcrStatus(`Đang đọc ảnh bằng ${providerLabel}...`);

  try {
    const res = await fetch("/api/ocr", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image_base64: imageDataUrl, provider }),
    });
    const data = await res.json();
    if (!res.ok) {
      setOcrStatus(data.error || `Lỗi OCR ${providerLabel}`, "error");
      return;
    }
    const text = (data.text || "").trim();
    document.getElementById("rawText").value = text;
    if (text) {
      setOcrStatus(
        `Hoàn tất OCR [${data.model_version}] (${text.length} ký tự · ${data.latency_ms} ms)`,
        "success"
      );
    } else {
      setOcrStatus("Không nhận diện được chữ từ ảnh.", "error");
    }
  } catch (err) {
    setOcrStatus(`Lỗi kết nối OCR: ${err.message}`, "error");
  } finally {
    ocrBtn.disabled = false;
    extractBtn.disabled = false;
  }
}

document.getElementById("imgFileInput").addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (!file) return;
  exitDemoMode();
  state.sourceType = "upload_image";
  const reader = new FileReader();
  reader.onload = () => {
    state.imageBase64 = reader.result;
    document.getElementById("imagePreview").src = reader.result;
    document.getElementById("imagePreviewWrap").classList.remove("hidden");
    runVisionOcr(reader.result);
  };
  reader.readAsDataURL(file);
});

document.getElementById("runOcrBtn").addEventListener("click", () => {
  runVisionOcr(state.imageBase64);
});

document.getElementById("removeImgBtn").addEventListener("click", () => {
  state.imageBase64 = null;
  state.sourceType = "upload_text";
  document.getElementById("imgFileInput").value = "";
  document.getElementById("imagePreviewWrap").classList.add("hidden");
  setOcrStatus("");
});

// Extract & Polling
const runBtn = document.getElementById("runExtractBtn");

runBtn.addEventListener("click", async () => {
  const rawText = document.getElementById("rawText").value;
  const isCompare = modeSelect.value === "compare";
  const methods = isCompare
    ? ["deepseek-fs", "qwen2.5-3b"]
    : [document.getElementById("methodSelect").value];

  const payload = {
    raw_text: rawText,
    methods,
    allow_fallback: document.getElementById("fallbackToggle").checked,
    allow_repair: document.getElementById("repairToggle").checked,
    is_demo: state.isDemo,
    doc_id: state.isDemo ? state.demoDocId : null,
    image_base64: state.imageBase64,
  };

  runBtn.disabled = true;
  setJobStatus("Đang tạo job...", "neutral");
  renderEmptyResults("Đang xử lý...");

  try {
    const res = await fetch("/api/extract", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      setJobStatus(data.error || "Lỗi tạo job", "error", "error");
      renderEmptyResults(data.error || "Không thể tạo job trích rút.");
      runBtn.disabled = false;
      return;
    }
    pollJob(data.job_id, rawText);
  } catch (err) {
    setJobStatus(`Lỗi kết nối: ${err.message}`, "error", "error");
    runBtn.disabled = false;
  }
});

async function pollJob(jobId, rawText) {
  const start = Date.now();
  const timer = setInterval(async () => {
    try {
      const res = await fetch(`/api/jobs/${jobId}`);
      const job = await res.json();
      const elapsed = ((Date.now() - start) / 1000).toFixed(1);

      if (job.status === "done") {
        clearInterval(timer);
        runBtn.disabled = false;
        setJobStatus(`Hoàn tất (${elapsed}s)`, "success", "check_circle");
        renderJobResults(job, rawText);
      } else if (job.status === "failed") {
        clearInterval(timer);
        runBtn.disabled = false;
        setJobStatus(`Thất bại (${elapsed}s)`, "error", "error");
        renderJobResults(job, rawText);
      } else {
        setJobStatus(`Đang chạy: ${job.status} (${elapsed}s)`, "neutral");
      }
    } catch (err) {
      clearInterval(timer);
      runBtn.disabled = false;
      setJobStatus(`Lỗi polling: ${err.message}`, "error", "error");
    }
  }, 600);
}

function makeTelemetryItem(term, value, tabular = false) {
  const wrap = el("div", "flex flex-col");
  wrap.appendChild(el("dt", "font-label text-label-sm text-light-on-surface-variant", term));
  wrap.appendChild(
    el(
      "dd",
      `font-mono text-mono-xs text-light-on-surface ${tabular ? "tabular-nums" : ""}`,
      value
    )
  );
  return wrap;
}

function renderJobResults(job, rawText) {
  const container = document.getElementById("resultsContainer");
  container.textContent = "";

  if (job.errors && job.errors.length > 0) {
    job.errors.forEach((err) => {
      const box = el(
        "div",
        "bg-light-error-container border border-light-error/30 rounded p-gutter-md flex flex-col gap-gutter-xs"
      );
      const top = el("div", "flex items-center gap-gutter-sm");
      top.appendChild(
        el(
          "span",
          "inline-flex items-center px-2.5 py-0.5 rounded-full bg-light-error text-light-on-error font-label text-label-sm",
          `${err.method}: ${err.code}`
        )
      );
      box.appendChild(top);
      box.appendChild(el("p", "font-body text-body-sm text-light-on-error-container", err.message));
      container.appendChild(box);
    });
  }

  const results = job.results || [];
  results.forEach((r, idx) => {
    const card = el(
      "div",
      idx > 0
        ? "pt-gutter-lg border-t border-light-outline-variant flex flex-col gap-gutter-lg"
        : "flex flex-col gap-gutter-lg"
    );

    // Model & Normalized Telemetry Summary
    const summary = el(
      "div",
      "bg-light-surface-container-low border border-light-outline-variant rounded p-gutter-md flex flex-col gap-gutter-md"
    );
    const head = el("div", "flex flex-wrap items-center justify-between gap-gutter-sm");
    const badgesLeft = el("div", "flex flex-wrap items-center gap-gutter-sm");
    badgesLeft.appendChild(el("span", "font-mono text-mono-sm font-medium text-light-on-surface", r.requested_method));
    if (r.fallback_from) {
      badgesLeft.appendChild(
        el(
          "span",
          "inline-flex items-center px-2 py-0.5 rounded-full bg-warning-container text-on-warning-container font-label text-label-sm",
          `Fallback → ${r.actual_method}`
        )
      );
    }
    if (r.repaired) {
      badgesLeft.appendChild(
        el(
          "span",
          "inline-flex items-center px-2 py-0.5 rounded-full bg-light-secondary-container text-light-on-secondary-container font-label text-label-sm",
          "Repaired JSON"
        )
      );
    }
    head.appendChild(badgesLeft);
    head.appendChild(makeStatusBadge(r.validation_status));
    summary.appendChild(head);

    const dl = el(
      "dl",
      "grid grid-cols-2 gap-x-gutter-lg gap-y-gutter-sm pt-gutter-sm border-t border-light-outline-variant"
    );
    dl.appendChild(makeTelemetryItem("Ngôn ngữ", r.lang || "—"));
    dl.appendChild(makeTelemetryItem("Độ trễ", `${Number(r.latency_ms ?? 0).toLocaleString("en-US")} ms`, true));
    dl.appendChild(makeTelemetryItem("Chuẩn hoá ngày (ISO)", r.date_iso || "—", true));
    const totalFmt =
      r.total_num !== null && r.total_num !== undefined
        ? `${Number(r.total_num).toLocaleString("en-US")} ${r.currency || ""}`.trim()
        : "—";
    dl.appendChild(makeTelemetryItem("Chuẩn hoá tổng tiền", totalFmt, true));
    summary.appendChild(dl);
    card.appendChild(summary);

    // Validation Notes
    if (r.validation_notes && r.validation_notes.length > 0) {
      const notesBox = el(
        "div",
        "bg-warning-container/60 border border-warning/20 rounded p-gutter-md flex flex-col gap-gutter-xs"
      );
      notesBox.appendChild(el("span", "font-label text-label-sm text-on-warning-container", "Cảnh báo kiểm tra:"));
      const ul = el("ul", "list-disc list-inside font-mono text-mono-xs text-on-warning-container space-y-0.5");
      r.validation_notes.forEach((n) => ul.appendChild(el("li", null, n)));
      notesBox.appendChild(ul);
      card.appendChild(notesBox);
    }

    // Editable Extracted Fields
    const form = el("div", "flex flex-col gap-gutter-lg");
    const editGrid = el("div", "grid grid-cols-1 sm:grid-cols-2 gap-gutter-lg");
    const inputs = {};
    ["seller", "address", "date", "total"].forEach((f) => {
      const lbl = el("label", "flex flex-col gap-gutter-xs");
      lbl.appendChild(el("span", "font-label text-label-sm text-light-on-surface-variant", f));
      const inp = document.createElement("input");
      inp.type = "text";
      inp.value = r.fields[f] || "";
      inp.className =
        "w-full rounded border border-light-outline-variant bg-light-surface-container-lowest px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary focus:outline-none transition-colors duration-state-change" +
        (f === "date" || f === "total" ? " tabular-nums" : "");
      inputs[f] = inp;
      lbl.appendChild(inp);
      editGrid.appendChild(lbl);
    });
    form.appendChild(editGrid);

    const saveWrap = el("div", "pt-gutter-md border-t border-light-outline-variant flex flex-col gap-gutter-sm");
    const saveBtn = el(
      "button",
      job.is_demo
        ? "w-full inline-flex items-center justify-center gap-gutter-sm px-gutter-lg py-gutter-sm rounded bg-light-surface-container-high text-light-on-surface-variant font-label text-label-lg cursor-not-allowed"
        : "w-full inline-flex items-center justify-center gap-gutter-sm px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-lg hover:bg-light-primary-container disabled:opacity-60 transition-colors duration-state-change focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-primary"
    );
    saveBtn.type = "button";
    saveBtn.disabled = Boolean(job.is_demo);
    saveBtn.appendChild(makeIcon(job.is_demo ? "lock" : "save", "text-[18px]"));
    saveBtn.appendChild(el("span", null, job.is_demo ? "Đã khoá lưu (Demo Dry-run)" : "Lưu vào CSDL"));
    saveWrap.appendChild(saveBtn);

    const saveMsg = el("p", "font-body text-body-sm text-light-on-surface-variant text-center");
    if (job.is_demo) {
      saveMsg.textContent = "Chuyển sang chế độ tài liệu mới để lưu bản ghi vào CSDL.";
    }
    saveWrap.appendChild(saveMsg);

    saveBtn.addEventListener("click", async () => {
      saveBtn.disabled = true;
      const finalFields = {};
      Object.keys(inputs).forEach((k) => {
        finalFields[k] = inputs[k].value.trim() || null;
      });
      const res = await fetch("/api/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          raw_text: rawText,
          lang: r.lang,
          source_type: state.sourceType,
          ocr_engine: state.sourceType === "upload_image" ? "vision_api" : "manual",
          method: r.requested_method,
          fields: r.fields,
          final_fields: finalFields,
          raw_output: r.raw_output,
          valid_json: r.valid_json,
          latency_ms: r.latency_ms,
          tokens_in: r.tokens_in,
          tokens_out: r.tokens_out,
          model_version: r.model_version,
          requested_method: r.requested_method,
          actual_method: r.actual_method,
          fallback_from: r.fallback_from,
          repaired: r.repaired,
          attempts: r.attempts,
        }),
      });
      const out = await res.json();
      if (res.ok) {
        saveMsg.className = "font-body text-body-sm text-success text-center";
        saveMsg.textContent = `Đã lưu (${out.doc_id}${out.reviewed ? ", đã duyệt sửa tay" : ""})`;
      } else {
        saveMsg.className = "font-body text-body-sm text-light-error text-center";
        saveMsg.textContent = out.error || "Lưu thất bại";
        saveBtn.disabled = false;
      }
    });

    form.appendChild(saveWrap);
    card.appendChild(form);
    container.appendChild(card);
  });
}

// Tab 2: Search & Export
function buildFilterQuery() {
  const q = new URLSearchParams();
  const map = {
    seller: "fSeller",
    dataset: "fDataset",
    method: "fMethod",
    validation_status: "fStatus",
    currency: "fCurrency",
    date_from: "fDateFrom",
    date_to: "fDateTo",
    min_total: "fMinTotal",
    max_total: "fMaxTotal",
  };
  Object.entries(map).forEach(([k, id]) => {
    const val = document.getElementById(id).value.trim();
    if (val) q.set(k, val);
  });
  return q.toString();
}

function makeStatCard(label, valueText, extraRightText = null) {
  const card = el(
    "div",
    "bg-light-surface-container-lowest border border-light-outline-variant rounded-md px-gutter-lg py-gutter-md flex flex-col gap-gutter-xs"
  );
  card.appendChild(el("span", "font-label text-label-sm text-light-on-surface-variant", label));
  if (extraRightText) {
    const row = el("div", "flex items-center justify-between gap-gutter-sm");
    row.appendChild(el("span", "font-headline text-headline-lg text-light-on-surface tabular-nums", valueText));
    row.appendChild(el("span", "font-label text-label-sm text-light-on-surface-variant tabular-nums", extraRightText));
    card.appendChild(row);
  } else {
    card.appendChild(el("span", "font-headline text-headline-lg text-light-on-surface tabular-nums", valueText));
  }
  return card;
}

function getPageItems(current, total) {
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1);
  }
  const items = [1];
  const start = Math.max(2, current - 1);
  const end = Math.min(total - 1, current + 1);
  if (start > 2) items.push("...");
  for (let i = start; i <= end; i += 1) items.push(i);
  if (end < total - 1) items.push("...");
  items.push(total);
  return items;
}

function renderPagination(pagination, rowCount) {
  const page = pagination?.page || 1;
  const limit = pagination?.limit || state.searchLimit;
  const total = pagination?.total ?? rowCount;
  const totalPages = pagination?.total_pages || 1;

  state.searchPage = page;

  const infoEl = document.getElementById("paginationInfo");
  if (total === 0 || rowCount === 0) {
    infoEl.textContent = "0 bản ghi";
  } else {
    const startIdx = (page - 1) * limit + 1;
    const endIdx = startIdx + rowCount - 1;
    infoEl.textContent = `Hiển thị ${startIdx.toLocaleString("en-US")}–${endIdx.toLocaleString("en-US")} / ${total.toLocaleString("en-US")} bản ghi`;
  }

  document.getElementById("prevPageBtn").disabled = page <= 1;
  document.getElementById("nextPageBtn").disabled = page >= totalPages;

  const container = document.getElementById("pageNumbers");
  container.textContent = "";
  getPageItems(page, totalPages).forEach((item) => {
    if (item === "...") {
      container.appendChild(
        el("span", "px-2 py-1 font-label text-label-sm text-light-on-surface-variant select-none", "…")
      );
      return;
    }
    const isActive = item === page;
    const btn = el(
      "button",
      isActive
        ? "min-w-[32px] px-2.5 py-1 rounded bg-light-primary text-light-on-primary font-label text-label-sm tabular-nums"
        : "min-w-[32px] px-2.5 py-1 rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface hover:bg-light-surface-container-low font-label text-label-sm tabular-nums transition-colors duration-state-change",
      String(item)
    );
    btn.type = "button";
    if (isActive) btn.setAttribute("aria-current", "page");
    btn.addEventListener("click", () => {
      if (item !== state.searchPage) {
        state.searchPage = item;
        loadSearch();
      }
    });
    container.appendChild(btn);
  });
}

async function loadSearch() {
  const qs = buildFilterQuery();
  const params = new URLSearchParams(qs);
  params.set("page", String(state.searchPage));
  params.set("limit", String(state.searchLimit));
  const res = await fetch(`/api/extractions?${params.toString()}`);
  const data = await res.json();

  const statsBar = document.getElementById("statsBar");
  statsBar.textContent = "";
  statsBar.appendChild(makeStatCard("Tổng bản ghi", Number(data.stats.count || 0).toLocaleString("en-US")));
  statsBar.appendChild(
    makeStatCard("Độ trễ trung bình", `${Number(data.stats.avg_latency_ms || 0).toLocaleString("en-US")} ms`)
  );

  const byCur = data.stats.by_currency || [];
  const knownCur = byCur.filter((c) => c.currency && c.currency !== "UNKNOWN");
  const unknownCur = byCur.find((c) => c.currency === "UNKNOWN");
  const unknownNote = unknownCur ? `${Number(unknownCur.count).toLocaleString("en-US")} UNKNOWN` : null;

  if (knownCur.length === 0 && unknownCur) {
    statsBar.appendChild(
      makeStatCard(
        `Tổng [UNKNOWN] · ${Number(unknownCur.count).toLocaleString("en-US")} mẫu`,
        Number(unknownCur.sum_total || 0).toLocaleString("en-US")
      )
    );
  } else {
    knownCur.forEach((c, idx) => {
      const isLast = idx === knownCur.length - 1;
      statsBar.appendChild(
        makeStatCard(
          `Tổng [${c.currency}] · ${Number(c.count).toLocaleString("en-US")} mẫu`,
          Number(c.sum_total || 0).toLocaleString("en-US"),
          isLast ? unknownNote : null
        )
      );
    });
  }

  const tbody = document.getElementById("searchTbody");
  tbody.textContent = "";
  const rows = data.rows || [];
  renderPagination(data.pagination, rows.length);
  if (rows.length === 0) {
    const tr = document.createElement("tr");
    const td = el(
      "td",
      "px-gutter-lg py-gutter-xl text-center font-body text-body-md text-light-on-surface-variant",
      "Không tìm thấy bản ghi phù hợp với bộ lọc."
    );
    td.colSpan = 7;
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }

  rows.forEach((r) => {
    const tr = el("tr", "hover:bg-light-surface-container-low/70 transition-colors duration-state-change");

    // ID / Nguồn
    const idTd = el("td", "px-gutter-lg py-gutter-md");
    const idWrap = el("div", "flex flex-col");
    idWrap.appendChild(el("span", "font-mono text-mono-xs text-light-on-surface", r.doc_id));
    idWrap.appendChild(el("span", "font-label text-label-sm text-light-on-surface-variant", `${r.dataset}/${r.split}`));
    idTd.appendChild(idWrap);
    tr.appendChild(idTd);

    // Method
    const methodText = r.fallback_from ? `${r.requested_method}→${r.actual_method}` : r.method;
    tr.appendChild(
      el("td", "px-gutter-lg py-gutter-md font-mono text-mono-xs text-light-on-surface-variant whitespace-nowrap", methodText)
    );

    // Seller
    const sellerText = (r.final_seller || r.seller || "—") + (r.reviewed ? " ✓" : "");
    tr.appendChild(el("td", "px-gutter-lg py-gutter-md font-body text-body-md text-light-on-surface", sellerText));

    // Date (ISO)
    tr.appendChild(
      el(
        "td",
        "px-gutter-lg py-gutter-md font-mono text-mono-xs text-light-on-surface tabular-nums whitespace-nowrap",
        r.date_iso || r.date || "—"
      )
    );

    // Total
    const totalText =
      r.total_num !== null && r.total_num !== undefined
        ? `${Number(r.total_num).toLocaleString("en-US")} ${r.currency}`
        : r.total || "—";
    tr.appendChild(
      el(
        "td",
        "px-gutter-lg py-gutter-md font-body text-body-md text-light-on-surface text-right tabular-nums whitespace-nowrap",
        totalText
      )
    );

    // Trạng thái
    const stTd = el("td", "px-gutter-lg py-gutter-md whitespace-nowrap");
    stTd.appendChild(makeStatusBadge(r.validation_status || "unchecked"));
    tr.appendChild(stTd);

    // Độ trễ
    tr.appendChild(
      el(
        "td",
        "px-gutter-lg py-gutter-md font-mono text-mono-xs text-light-on-surface-variant text-right tabular-nums whitespace-nowrap",
        `${Number(r.latency_ms ?? 0).toLocaleString("en-US")} ms`
      )
    );

    tbody.appendChild(tr);
  });
}

document.getElementById("filterForm").addEventListener("submit", (e) => {
  e.preventDefault();
  state.searchPage = 1;
  loadSearch();
});

document.getElementById("filterForm").addEventListener("reset", () => {
  state.searchPage = 1;
  setTimeout(loadSearch, 0);
});

document.getElementById("prevPageBtn").addEventListener("click", () => {
  if (state.searchPage > 1) {
    state.searchPage -= 1;
    loadSearch();
  }
});

document.getElementById("nextPageBtn").addEventListener("click", () => {
  state.searchPage += 1;
  loadSearch();
});

document.getElementById("pageSizeSelect").addEventListener("change", (e) => {
  state.searchLimit = Number(e.target.value) || 20;
  state.searchPage = 1;
  loadSearch();
});

document.getElementById("exportJsonBtn").addEventListener("click", () => {
  window.location.href = `/api/export?format=json&${buildFilterQuery()}`;
});

document.getElementById("exportCsvBtn").addEventListener("click", () => {
  window.location.href = `/api/export?format=csv&${buildFilterQuery()}`;
});

loadSamples();
