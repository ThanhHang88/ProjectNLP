const state = {
  isDemo: false,
  demoDocId: null,
  imageBase64: null,
  sourceType: "upload_text",
  activePoll: null,
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

// Tab switching
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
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
  document.getElementById("imagePreviewWrap").classList.add("hidden");
  document.getElementById("resultsContainer").textContent = "Chưa có kết quả.";
});

// File uploads (.txt & image preview base64)
document.getElementById("txtFileInput").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  exitDemoMode();
  state.sourceType = "upload_text";
  document.getElementById("rawText").value = await file.text();
});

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
  };
  reader.readAsDataURL(file);
});

// Extract & Polling
const runBtn = document.getElementById("runExtractBtn");
const jobStatus = document.getElementById("jobStatus");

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
  jobStatus.textContent = "Đang tạo job...";
  document.getElementById("resultsContainer").textContent = "Đang xử lý...";

  try {
    const res = await fetch("/api/extract", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      jobStatus.textContent = data.error || "Lỗi tạo job";
      runBtn.disabled = false;
      return;
    }
    pollJob(data.job_id, rawText);
  } catch (err) {
    jobStatus.textContent = `Lỗi kết nối: ${err.message}`;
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
      jobStatus.textContent = `Trạng thái: ${job.status} (${elapsed}s)`;

      if (job.status === "done" || job.status === "failed") {
        clearInterval(timer);
        runBtn.disabled = false;
        renderJobResults(job, rawText);
      }
    } catch (err) {
      clearInterval(timer);
      runBtn.disabled = false;
      jobStatus.textContent = `Lỗi polling: ${err.message}`;
    }
  }, 600);
}

function renderJobResults(job, rawText) {
  const container = document.getElementById("resultsContainer");
  container.textContent = "";

  if (job.errors && job.errors.length > 0) {
    job.errors.forEach((err) => {
      const box = el("div", "result-box");
      const badge = el("span", "badge badge-invalid", `${err.method}: ${err.code}`);
      box.appendChild(badge);
      box.appendChild(el("p", "meta-line", err.message));
      container.appendChild(box);
    });
  }

  (job.results || []).forEach((r) => {
    const box = el("div", "result-box");
    const head = el("div", "result-head");

    const title = el("strong", null, `${r.requested_method}`);
    head.appendChild(title);

    const statusBadge = el("span", `badge badge-${r.validation_status}`, r.validation_status.toUpperCase());
    head.appendChild(statusBadge);

    if (r.fallback_from) {
      head.appendChild(el("span", "badge badge-meta", `Fallback → ${r.actual_method}`));
    }
    if (r.repaired) {
      head.appendChild(el("span", "badge badge-meta", "Repaired JSON"));
    }
    box.appendChild(head);

    const meta = el(
      "div",
      "meta-line",
      `Ngôn ngữ: ${r.lang} | Chuẩn hoá: date_iso=${r.date_iso || "—"}, total_num=${r.total_num ?? "—"} ${r.currency} | Độ trễ: ${r.latency_ms ?? 0} ms`
    );
    box.appendChild(meta);

    if (r.validation_notes && r.validation_notes.length > 0) {
      const ul = el("ul", "notes-list");
      r.validation_notes.forEach((n) => ul.appendChild(el("li", null, n)));
      box.appendChild(ul);
    }

    const editGrid = el("div", "edit-grid");
    const inputs = {};
    ["seller", "address", "date", "total"].forEach((f) => {
      const wrap = el("div");
      wrap.appendChild(el("label", "field-label", f));
      const inp = document.createElement("input");
      inp.type = "text";
      inp.value = r.fields[f] || "";
      inputs[f] = inp;
      wrap.appendChild(inp);
      editGrid.appendChild(wrap);
    });
    box.appendChild(editGrid);

    const saveRow = el("div", "action-row");
    const saveBtn = el("button", "btn btn-primary btn-sm", job.is_demo ? "Đã khoá lưu (Demo Dry-run)" : "Lưu vào CSDL");
    saveBtn.type = "button";
    saveBtn.disabled = Boolean(job.is_demo);
    const saveMsg = el("span", "status-text");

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
        saveMsg.textContent = `Đã lưu (${out.doc_id}${out.reviewed ? ", đã duyệt sửa tay" : ""})`;
      } else {
        saveMsg.textContent = out.error || "Lưu thất bại";
        saveBtn.disabled = false;
      }
    });

    saveRow.appendChild(saveBtn);
    saveRow.appendChild(saveMsg);
    box.appendChild(saveRow);
    container.appendChild(box);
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

async function loadSearch() {
  const qs = buildFilterQuery();
  const res = await fetch(`/api/extractions?${qs}`);
  const data = await res.json();

  const statsBar = document.getElementById("statsBar");
  statsBar.textContent = "";
  statsBar.appendChild(el("strong", null, `Tổng bản ghi: ${data.stats.count}`));
  statsBar.appendChild(el("span", null, `Độ trễ TB: ${data.stats.avg_latency_ms} ms`));
  (data.stats.by_currency || []).forEach((c) => {
    statsBar.appendChild(
      el("span", null, `Tổng [${c.currency}]: ${Number(c.sum_total).toLocaleString("en-US")} (${c.count} mẫu)`)
    );
  });

  const tbody = document.getElementById("searchTbody");
  tbody.textContent = "";
  (data.rows || []).forEach((r) => {
    const tr = document.createElement("tr");
    tr.appendChild(el("td", null, `${r.doc_id} (${r.dataset}/${r.split})`));
    tr.appendChild(el("td", null, r.fallback_from ? `${r.requested_method}→${r.actual_method}` : r.method));
    tr.appendChild(el("td", null, (r.final_seller || r.seller || "—") + (r.reviewed ? " ✓" : "")));
    tr.appendChild(el("td", null, r.date_iso || r.date || "—"));
    tr.appendChild(el("td", null, r.total_num !== null ? `${Number(r.total_num).toLocaleString("en-US")} ${r.currency}` : (r.total || "—")));
    const stTd = document.createElement("td");
    stTd.appendChild(el("span", `badge badge-${r.validation_status || "valid"}`, r.validation_status || "unchecked"));
    tr.appendChild(stTd);
    tr.appendChild(el("td", null, `${r.latency_ms ?? 0} ms`));
    tbody.appendChild(tr);
  });
}

document.getElementById("filterForm").addEventListener("submit", (e) => {
  e.preventDefault();
  loadSearch();
});

document.getElementById("exportJsonBtn").addEventListener("click", () => {
  window.location.href = `/api/export?format=json&${buildFilterQuery()}`;
});
document.getElementById("exportCsvBtn").addEventListener("click", () => {
  window.location.href = `/api/export?format=csv&${buildFilterQuery()}`;
});

loadSamples();
