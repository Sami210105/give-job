"use strict";
const $ = (s) => document.querySelector(s),
  esc = (v) =>
    String(v ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
const icons = {
  new: "○",
  ready: "◈",
  draft: "✎",
  sent: "✓",
  replied: "↗",
  skipped: "–",
  sending: "…",
  uncertain: "!",
};
let state = { jobs: [], resumes: [], profile: {} },
  page = "jobs",
  filter = "all",
  search = "",
  toastTimer;
const statusName = (s) =>
  ({
    new: "Not reviewed",
    ready: "Ready to draft",
    draft: "Draft ready",
    sent: "Sent",
    replied: "Replied",
    skipped: "Skipped",
    sending: "Sending",
    uncertain: "Check Gmail",
  })[s] || s;
async function api(path, method = "GET", data) {
  const options = { method, headers: { "X-Give-Job": "local" } };
  if (data instanceof FormData) options.body = data;
  else if (data !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }
  const r = await fetch(path, options);
  let v;
  try {
    v = await r.json();
  } catch {
    v = { detail: "Unexpected server response." };
  }
  if (!r.ok)
    throw Error(
      typeof v.detail === "string" ? v.detail : JSON.stringify(v.detail || v),
    );
  return v;
}
function notify(message, error = false) {
  const t = $("#toast");
  t.textContent = message;
  t.className = "show" + (error ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = ""), 6500);
}
async function refresh() {
  state = await api("/api/state");
  $("#accountName").textContent = state.profile.name || "Your workspace";
  $("#avatar").textContent = (state.profile.name || "Give Job")
    .split(/\s+/)
    .map((x) => x[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
  $("#gmailStatus").textContent = state.gmail_connected
    ? "Gmail connected"
    : "Gmail disconnected";
  $("#topConnect").textContent = state.gmail_connected
    ? "✓ Gmail connected"
    : "Connect Gmail";
  render();
}
function heading(title, desc, actions = "") {
  return `<div class="heading"><div><h1>${title}</h1><p>${desc}</p></div><div class="actions">${actions}</div></div>`;
}
function field(label, name, value = "", placeholder = "", type = "text") {
  return `<div class="field"><label for="${name}">${label}</label><input id="${name}" name="${name}" type="${type}" value="${esc(value)}" placeholder="${esc(placeholder)}"></div>`;
}
function area(label, name, value = "", placeholder = "", rows = 5) {
  return `<div class="field"><label for="${name}">${label}</label><textarea id="${name}" name="${name}" rows="${rows}" placeholder="${esc(placeholder)}">${esc(value)}</textarea></div>`;
}
function btn(label, cls = "primary", attrs = "") {
  return `<button type="button" class="${cls}" ${attrs}>${label}</button>`;
}
function formData(form) {
  return Object.fromEntries(new FormData(form));
}
function modal(title, sub, content) {
  $("#modalTitle").textContent = title;
  $("#modalSubtitle").textContent = sub;
  $("#modalContent").innerHTML = `<div class="modal-body">${content}</div>`;
  if (!$("#modal").open) $("#modal").showModal();
}
function close() {
  if ($("#modal").open) $("#modal").close();
}
function go(next) {
  page = next;
  document
    .querySelectorAll(".nav")
    .forEach((b) => b.classList.toggle("active", b.dataset.page === page));
  $("#breadcrumb").textContent = {
    jobs: "Applications",
    resumes: "Resumes",
    settings: "Settings",
  }[page];
  render();
}
async function act(button, fn) {
  if (button.disabled) return;
  const old = button.textContent;
  button.disabled = true;
  button.textContent = "Working…";
  try {
    await fn();
  } catch (e) {
    notify(e.message, true);
  } finally {
    button.disabled = false;
    button.textContent = old;
  }
}
function stats() {
  let j = state.jobs;
  return [
    ["Applications", j.length, "▤", "Total job listings"],
    [
      "Awaiting review",
      j.filter((x) => ["new", "ready"].includes(x.status)).length,
      "◷",
      "Descriptions & matching",
    ],
    [
      "Drafts ready",
      j.filter((x) => x.status === "draft").length,
      "✎",
      "Ready for your review",
    ],
    [
      "Sent",
      j.filter((x) => ["sent", "replied"].includes(x.status)).length,
      "↗",
      `${j.filter((x) => x.status === "replied").length} replies recorded`,
    ],
  ]
    .map(
      ([label, n, ico, sub]) =>
        `<div class="stat"><div class="stat-top">${label}<span class="metric-icon">${ico}</span></div><strong>${n}</strong><small>${sub}</small></div>`,
    )
    .join("");
}
function displayTitle(j) {
  return j.title || "Untitled job";
}
function host(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}
function renderRows() {
  const rows = state.jobs.filter(
    (j) =>
      (filter === "all" || j.status === filter) &&
      `${j.title} ${j.company} ${j.email} ${j.url}`
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  $("#jobTable").innerHTML = rows.length
    ? `<div class="table-scroll"><table><thead><tr><th>Role / company</th><th>Recipient</th><th>Status</th><th>Match</th><th></th></tr></thead><tbody>${rows.map((j) => `<tr><td><span class="job-title" title="${esc(displayTitle(j))}">${esc(displayTitle(j))}</span><span class="job-sub">${esc(j.company || host(j.url))}</span></td><td><span class="job-sub" title="${esc(j.email)}">${esc(j.email)}</span></td><td><span class="badge ${esc(j.status)}">${icons[j.status] || ""} ${statusName(j.status)}</span></td><td>${j.match_score == null ? "—" : `<span class="score">${j.match_score}%</span>`}</td><td>${btn("Open →", "subtle", `data-job="${j.id}"`)}</td></tr>`).join("")}</tbody></table></div><div class="table-footer">Showing ${rows.length} of ${state.jobs.length} applications</div>`
    : `<div class="empty"><div class="empty-icon">${state.jobs.length ? "⌕" : "▤"}</div><h3>${state.jobs.length ? "No matching applications" : "Your next opportunity starts here"}</h3><p>${state.jobs.length ? "Try another status or search term." : "Import a spreadsheet of job links and recruiter emails, or add your first application manually."}</p>${state.jobs.length ? "" : btn("+ Import job list", "primary", 'id="emptyImport"')}</div>`;
  document
    .querySelectorAll("[data-job]")
    .forEach((b) => (b.onclick = () => openJob(+b.dataset.job)));
  if ($("#emptyImport")) $("#emptyImport").onclick = openImport;
}
function renderJobs() {
  $("#mainContent").innerHTML =
    heading(
      "Applications",
      "Organize opportunities, tailor your outreach, and track every application.",
      `${btn("↓ Export", "secondary", 'id="exportBtn"')}${btn("✦ Prepare all", "secondary", 'id="prepareBtn"')}${btn("+ Add job", "secondary", 'id="addBtn"')}${btn("↑ Import jobs", "primary", 'id="importBtn"')}`,
    ) +
    `<div class="stats">${stats()}</div><div class="panel"><div class="panel-head"><div><h2>Job pipeline</h2><p>From job listing to a personalized application.</p></div></div><div class="toolbar"><input class="search" id="search" placeholder="⌕  Search jobs or companies" value="${esc(search)}" aria-label="Search jobs"><select id="filter" aria-label="Filter status"><option value="all">All statuses</option>${Object.keys(
      icons,
    )
      .map(
        (s) =>
          `<option value="${s}" ${filter === s ? "selected" : ""}>${statusName(s)}</option>`,
      )
      .join(
        "",
      )}</select></div><div id="jobTable"></div></div>${!state.resumes.length || !state.profile.name ? `<div class="setup-tip"><span class="metric-icon">✦</span><div><b>Complete your application profile</b><p>Add a name, introduction and PDF resumes to generate your first personalized draft.</p></div>${btn("Get started →", "secondary", 'id="setupBtn"')}</div>` : ""}`;
  $("#search").oninput = (e) => {
    search = e.target.value;
    renderRows();
  };
  $("#filter").onchange = (e) => {
    filter = e.target.value;
    renderRows();
  };
  $("#importBtn").onclick = openImport;
  $("#prepareBtn").onclick = prepareAll;
  $("#addBtn").onclick = openAdd;
  $("#exportBtn").onclick = () => (location.href = "/api/export");
  if ($("#setupBtn"))
    $("#setupBtn").onclick = () =>
      go(state.profile.name ? "resumes" : "settings");
  renderRows();
}
function renderResumes() {
  $("#mainContent").innerHTML =
    heading(
      "Resume library",
      "Keep tailored resume versions on hand. Your PDFs stay on this computer.",
      btn("+ Upload resume", "primary", 'id="uploadResume"'),
    ) +
    (state.resumes.length
      ? `<div class="resume-grid">${state.resumes.map((r) => `<div class="resume-card"><div class="empty-icon" style="margin:0 0 16px;width:45px;height:45px;font-size:22px">▧</div><h3>${esc(r.label)}</h3><p>${esc(r.filename)}<br>${r.text_length.toLocaleString()} characters extracted</p><div class="actions">${btn("Remove", "danger", `data-remove="${r.id}"`)}</div></div>`).join("")}</div>`
      : `<div class="panel empty"><div class="empty-icon">▧</div><h3>Add your first resume</h3><p>Upload different versions, such as AI/ML and Software Engineering, to match each role.</p>${btn("+ Upload resume", "primary", 'id="emptyResume"')}</div>`);
  $("#uploadResume").onclick = uploadResume;
  if ($("#emptyResume")) $("#emptyResume").onclick = uploadResume;
  document.querySelectorAll("[data-remove]").forEach(
    (b) =>
      (b.onclick = () => {
        if (confirm("Remove this local resume file?"))
          act(b, async () => {
            await api(`/api/resumes/${b.dataset.remove}`, "DELETE");
            await refresh();
            notify("Resume removed.");
          });
      }),
  );
}
function renderSettings() {
  const p = state.profile;
  $("#mainContent").innerHTML =
    heading(
      "Settings",
      "Manage your profile and integrations for this local workspace.",
    ) +
    `<div class="settings-grid"><section class="setting-card"><h2>Application profile</h2><p>Your introduction and links are used when writing drafts.</p><form id="profileForm">${field("Full name", "name", p.name, "e.g. Sam Taylor")}${area("Professional introduction", "intro", p.intro, "Your degree, experience and what you are looking for.", 5)}${field("GitHub URL", "github", p.github, "https://github.com/username")}${field("Portfolio URL", "portfolio", p.portfolio, "https://yourportfolio.dev")}${field("LinkedIn URL", "linkedin", p.linkedin, "https://linkedin.com/in/username", "url")}${field("Best project URL", "best_project", p.best_project, "https://github.com/username/project", "url")}<button class="primary" type="submit">Save profile</button></form></section><div><section class="setting-card"><h2>Gmail integration</h2><p>${state.gmail_connected ? "Connected on this computer. Disconnect removes saved Gmail authorization." : state.gmail_configured ? "OAuth credentials are configured. Connect your Gmail account to send reviewed drafts." : "Add your own Google OAuth credentials to .env and restart the app. See README for setup."}</p>${state.gmail_connected ? btn("Disconnect Gmail", "secondary", 'id="disconnect"') : btn("Connect Gmail", "primary", 'id="connect"')}<div class="status-note">Send-only permission. No inbox access. Reply status is recorded manually.</div></section><section class="setting-card"><h2>AI personalization</h2><p>${state.ai_provider === "semantic" ? (state.ai_configured ? "Local semantic matching (MiniLM). No API key or Ollama required." : "Install the optional local AI dependencies to enable MiniLM.") : state.ai_provider === "ollama" ? `Local Ollama model: <b>${esc(state.ai_model || "llama3.2")}</b>. No API key is needed. Start Ollama before generating.` : state.ai_configured ? "An OpenAI key is configured. You may opt in per draft." : "Set AI_PROVIDER=ollama for local generation, or configure your own OpenAI key."}</p><div class="status-note">${state.ai_provider === "semantic" ? "Ranks existing resume facts locally. First use loads the model and may take a minute; later matches are much faster. Templates remain available." : state.ai_provider === "ollama" ? "Model inference runs on this computer. Resume text stays local. The template mode remains available even if Ollama is offline." : "Cloud AI mode sends the selected resume text, profile and job description to OpenAI only when explicitly selected."}</div></section></div></div>${templateSettings()}`;
  $("#profileForm").onsubmit = (e) => {
    e.preventDefault();
    act(e.submitter, async () => {
      await api("/api/profile", "PUT", formData(e.currentTarget));
      await refresh();
      notify("Profile saved.");
    });
  };
  bindTemplateSettings();
  if ($("#connect")) $("#connect").onclick = connectGmail;
  if ($("#disconnect"))
    $("#disconnect").onclick = (e) =>
      act(e.currentTarget, async () => {
        await api("/api/gmail/disconnect", "POST");
        await refresh();
        notify("Gmail disconnected.");
      });
}
function templateSettings() {
  return `<section class="setting-card template-settings"><h2>Templates</h2><p>Reusable email messages. Variables: <code>{{name}}</code>, <code>{{intro}}</code>, <code>{{role}}</code>, <code>{{company}}</code>, <code>{{github}}</code>, <code>{{linkedin}}</code>, <code>{{portfolio}}</code>, <code>{{best_project}}</code>, <code>{{resume_highlights}}</code>, <code>{{matched_skills}}</code>, <code>{{job_description}}</code>, and <code>{{custom_1}}</code> through <code>{{custom_3}}</code>.</p><div class="template-list">${(state.templates || []).map((t) => `<div class="template-row"><strong>${esc(t.name)}</strong><div class="actions">${btn("Edit", "secondary", `data-edit-template="${esc(t.name)}"`)}${btn("Delete", "danger", `data-delete-template="${esc(t.name)}"`)}</div></div>`).join("") || '<p class="hint">No saved templates. Default draft remains available.</p>'}</div>${btn("+ Add template", "primary", 'id="addTemplate"')}</section>`;
}
function bindTemplateSettings() {
  $("#addTemplate").onclick = () => editTemplate();
  document
    .querySelectorAll("[data-edit-template]")
    .forEach(
      (b) =>
        (b.onclick = () =>
          editTemplate(
            (state.templates || []).find(
              (t) => t.name === b.dataset.editTemplate,
            ),
          )),
    );
  document.querySelectorAll("[data-delete-template]").forEach(
    (b) =>
      (b.onclick = () => {
        if (confirm(`Delete template "${b.dataset.deleteTemplate}"?`))
          act(b, async () => {
            await api(
              "/api/templates/" + encodeURIComponent(b.dataset.deleteTemplate),
              "DELETE",
            );
            await refresh();
            notify("Template deleted.");
          });
      }),
  );
}
function editTemplate(t) {
  modal(
    t ? "Edit template" : "Add template",
    "Fill placeholders from job, profile and selected resume.",
    `<form id="templateForm">${field("Template name", "templateName", t?.name || "", "e.g. Short introduction")}${area("Email message", "templateBody", t?.body || "Hello {{company}} team,\n\n{{intro}}\n\nI am applying for {{role}}.\n{{resume_highlights}}\n\nMy resume is attached.\n\nBest regards,\n{{name}}", "", 10)}<p class="hint">Only simple {{variable}} placeholders are supported. Missing links or custom values become blank.</p><div class="form-grid">${[1, 2, 3].map((i) => field("Custom " + i, "custom_" + i, t?.custom_fields?.["custom_" + i] || "")).join("")}</div><div class="modal-actions">${btn("Cancel", "secondary", "data-close")}<button type="submit" class="primary">Save template</button></div></form>`,
  );
  bindClose();
  $("#templateForm").onsubmit = (e) => {
    e.preventDefault();
    const d = formData(e.currentTarget);
    act(e.submitter, async () => {
      if (
        (state.templates || []).some(
          (x) => x.name === d.templateName.trim() && x.name !== t?.name,
        )
      )
        throw Error(
          "Template name already exists. Edit the existing template.",
        );
      await api(
        t ? "/api/templates/" + encodeURIComponent(t.name) : "/api/templates",
        t ? "PUT" : "POST",
        {
          name: d.templateName,
          body: d.templateBody,
          custom_fields: Object.fromEntries(
            [1, 2, 3].map((i) => ["custom_" + i, d["custom_" + i]]),
          ),
        },
      );
      close();
      await refresh();
      notify("Template saved.");
    });
  };
}
function render() {
  if (page === "jobs") renderJobs();
  else if (page === "resumes") renderResumes();
  else renderSettings();
}
function connectGmail() {
  if (state.gmail_connected) {
    go("settings");
    return;
  }
  if (!state.gmail_configured) {
    go("settings");
    notify("Configure Google OAuth credentials in .env first.", true);
    return;
  }
  location.href = "/auth/google";
}
function uploadResume() {
  modal(
    "Upload resume",
    "Add a text-based PDF and give it a descriptive name.",
    `<form id="resumeForm">${field("Resume label", "label", "", "e.g. AI/ML or SDE")}<div class="file-upload"><strong>Choose your PDF</strong><input type="file" name="file" accept="application/pdf,.pdf" required><small>PDF up to 8 MB</small></div><div class="modal-actions">${btn("Cancel", "secondary", "data-close")}<button type="submit" class="primary">Upload resume</button></div></form>`,
  );
  $("#resumeForm").onsubmit = (e) => {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    act(e.submitter, async () => {
      await api("/api/resumes", "POST", data);
      close();
      await refresh();
      notify("Resume uploaded and parsed.");
    });
  };
  bindClose();
}
function openImport() {
  modal(
    "Import job listings",
    "Use a CSV, XLSX or publicly readable Google Sheet.",
    `<div class="tabbar"><button class="tab active" id="fileTab">Upload file</button><button class="tab" id="sheetTab">Google Sheet</button></div><div id="importContent"></div><div class="status-note">Required headers: <b>Job URL</b> (or LINKS) and <b>Email</b>. Optional: Company, Job Title and Description. Duplicate URL/email pairs are skipped.</div>`,
  );
  importTab("file");
  $("#fileTab").onclick = () => importTab("file");
  $("#sheetTab").onclick = () => importTab("sheet");
}
function importTab(mode) {
  $("#fileTab").classList.toggle("active", mode === "file");
  $("#sheetTab").classList.toggle("active", mode === "sheet");
  $("#importContent").innerHTML =
    mode === "file"
      ? `<form id="importForm"><div class="file-upload"><strong>Select your job spreadsheet</strong><input name="file" type="file" accept=".csv,.xlsx" required><small>CSV or XLSX, up to 500 rows</small></div><div class="modal-actions"><button class="primary" type="submit">Import jobs</button></div></form>`
      : `<form id="importForm">${field("Google Sheets URL", "url", "", "https://docs.google.com/spreadsheets/d/.../edit")}<p class="hint">Private sheets are not accessed directly. Export as CSV/XLSX instead; do not change sharing just to import.</p><div class="modal-actions"><button class="primary" type="submit">Import jobs</button></div></form>`;
  $("#importForm").onsubmit = (e) => {
    e.preventDefault();
    const data =
      mode === "file"
        ? new FormData(e.currentTarget)
        : formData(e.currentTarget);
    act(e.submitter, async () => {
      const r = await api("/api/import/" + mode, "POST", data);
      close();
      await refresh();
      notify(
        `${r.added} jobs imported · ${r.duplicates} duplicates · ${r.skipped} invalid or missing email rows · ${r.fetched} descriptions fetched · ${r.fetch_failed} need manual review`,
      );
    });
  };
}
function openAdd() {
  modal(
    "Add a job",
    "Enter the listing and the recruiter email address.",
    `<form id="addForm">${field("Job listing URL", "url", "", "https://company.com/careers/role", "url")}${field("Recruiter email", "email", "", "careers@company.com", "email")}<div class="form-grid">${field("Company", "company", "", "Company name")}${field("Role", "title", "", "Software Engineering Intern")}</div>${area("Job description (optional)", "description", "", "Paste it now, or fetch it automatically from the listing.", 5)}<div class="modal-actions">${btn("Cancel", "secondary", "data-close")}<button type="submit" class="primary">Add application</button></div></form>`,
  );
  $("#addForm").onsubmit = (e) => {
    e.preventDefault();
    const data = formData(e.currentTarget);
    act(e.submitter, async () => {
      const r = await api("/api/jobs", "POST", data);
      close();
      await refresh();
      notify(
        r.added
          ? r.fetch_failed
            ? "Job added. Description needs manual entry."
            : "Job added. Description ready."
          : "This job is already in your pipeline.",
      );
    });
  };
  bindClose();
}
function bindClose() {
  document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = close));
}
function jobById(id) {
  return state.jobs.find((j) => j.id === id);
}
async function openJob(id, tab) {
  const j = jobById(id);
  if (!j) return;
  tab = tab || (j.status === "draft" ? "draft" : "details");
  modal(
    displayTitle(j),
    `${j.company || host(j.url)} · ${j.email}`,
    `<div class="tabbar"><button class="tab ${tab === "details" ? "active" : ""}" id="detailTab">Job details</button><button class="tab ${tab === "draft" ? "active" : ""}" id="draftTab">Email draft</button></div><div id="jobContent"></div>`,
  );
  $("#detailTab").onclick = () => openJob(id, "details");
  $("#draftTab").onclick = () => openJob(id, "draft");
  if (tab === "draft") await renderDraft(j);
  else {
    clearTimeout(researchTimer);
    await renderJobDetails(j);
  }
}
async function renderJobDetails(j) {
  const locked = [
    "sent",
    "replied",
    "sending",
    "uncertain",
    "skipped",
  ].includes(j.status);
  $("#jobContent").innerHTML =
    `<div class="actions" style="margin-bottom:17px"><a class="secondary" href="${esc(j.url)}" target="_blank" rel="noopener noreferrer">Open listing ↗</a><span class="badge ${esc(j.status)}">${statusName(j.status)}</span></div>${j.error ? `<div class="status-note error">${esc(j.error)}</div>` : ""}<form id="jobForm"><div class="form-grid">${field("Company", "company", j.company)}${field("Job title", "title", j.title)}</div>${area("Job description", "description", j.description, "Fetch the listing or paste its description here.", 10)}${locked ? "" : `<div class="actions">${btn("↓ Fetch description", "secondary", 'id="fetchJob"')}<button class="secondary" type="submit">Save job details</button></div>`}</form><div id="matches"></div><div class="modal-actions">${["sent", "replied"].includes(j.status) ? btn(j.status === "sent" ? "Mark replied" : "Mark as sent", "secondary", 'id="markStatus"') : j.status === "skipped" ? btn("Restore job", "secondary", 'id="markStatus"') : locked ? "" : btn("Skip job", "secondary", 'id="markStatus"')}${!locked ? btn("Create email draft →", "primary", 'id="generateNext"') : ""}</div>`;
  if (locked)
    document
      .querySelectorAll("#jobForm input,#jobForm textarea")
      .forEach((x) => (x.disabled = true));
  else {
    $("#jobForm").onsubmit = (e) => {
      e.preventDefault();
      const data = formData(e.currentTarget);
      act(e.submitter, async () => {
        if (
          j.status === "draft" &&
          !confirm(
            "Changing details will discard the existing draft. Continue?",
          )
        )
          return;
        await api(`/api/jobs/${j.id}`, "PUT", data);
        await refresh();
        await openJob(j.id, "details");
        notify("Job details saved.");
      });
    };
    $("#fetchJob").onclick = (e) =>
      act(e.currentTarget, async () => {
        await api(`/api/jobs/${j.id}/fetch`, "POST");
        await refresh();
        await openJob(j.id, "details");
        notify("Description fetched. Review it before drafting.");
      });
    $("#generateNext").onclick = () => openJob(j.id, "draft");
  }
  if ($("#markStatus"))
    $("#markStatus").onclick = (e) =>
      act(e.currentTarget, async () => {
        const status =
          j.status === "sent"
            ? "replied"
            : j.status === "replied"
              ? "sent"
              : j.status === "skipped"
                ? j.description
                  ? "ready"
                  : "new"
                : "skipped";
        await api(`/api/jobs/${j.id}/status`, "POST", { status });
        await refresh();
        await openJob(j.id, "details");
        notify("Status updated.");
      });
  if (j.description && state.resumes.length) {
    try {
      const rank = await api(`/api/jobs/${j.id}/match`);
      if ($("#matches")) $("#matches").innerHTML = matchCards(rank);
    } catch (e) {
      notify(e.message, true);
    }
  }
}
function matchCards(rank) {
  return `<h3 style="margin:22px 0 5px">Resume compatibility</h3><p class="hint">Keyword overlap, not an ATS score or hiring prediction. Add only experience you can verify.</p>${rank
    .map(
      (r) =>
        `<div class="match"><div class="match-title"><span>${esc(r.label)} ${r === rank[0] ? "· Best match" : ""}</span><span class="score">${r.score}%</span></div><div class="progress"><div style="width:${r.score}%"></div></div><div class="chips">${r.matched.map((s) => `<span class="chip">✓ ${esc(s)}</span>`).join("")}${r.missing
          .slice(0, 8)
          .map((s) => `<span class="chip miss">${esc(s)}</span>`)
          .join(
            "",
          )}</div>${r.improvement_points?.length ? `<ul class="hint improvement-points">${r.improvement_points.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}</div>`,
    )
    .join("")}`;
}
function confirmSend(j) {
  const r = state.resumes.find((x) => x.id === j.resume_id);
  modal(
    "Confirm email delivery",
    "This will send a real email from your connected Gmail account.",
    `<div class="status-note warning"><b>To:</b> ${esc(j.email)}<br><b>Subject:</b> ${esc(j.subject)}<br><b>Attachment:</b> ${esc(r?.filename || "Missing resume")}</div><pre style="white-space:pre-wrap;font:inherit;line-height:1.6;background:#f7f9f5;padding:14px;border-radius:8px;max-height:250px;overflow:auto">${esc(j.body)}</pre><label class="check"><input type="checkbox" id="confirmed"> I reviewed the email, recipient and attached resume, and consent to sending now.</label><div class="modal-actions">${btn("Back to draft", "secondary", 'id="backDraft"')}${btn("Send email", "primary", 'id="sendNow" disabled')}</div>`,
  );
  $("#confirmed").onchange = (e) =>
    ($("#sendNow").disabled = !e.target.checked);
  $("#backDraft").onclick = () => openJob(j.id, "draft");
  $("#sendNow").onclick = (e) =>
    act(e.currentTarget, async () => {
      try {
        await api(`/api/jobs/${j.id}/send`, "POST", { confirmed: true });
        close();
        await refresh();
        notify("Email sent successfully.");
      } catch (err) {
        await refresh();
        await openJob(j.id, "draft");
        throw err;
      }
    });
}
function resumeOptions(selected) {
  const id = selected || state.resumes[0]?.id;
  return state.resumes
    .map(
      (r) =>
        `<option value="${r.id}" ${r.id === id ? "selected" : ""}>${esc(r.label)} — ${esc(r.filename)}</option>`,
    )
    .join("");
}
async function prepareAll() {
  const jobs = state.jobs.filter((j) => ["new", "ready"].includes(j.status));
  if (!jobs.length) {
    notify("No new or ready applications.");
    return;
  }
  if (
    !state.profile.name ||
    !state.resumes.length ||
    !(state.templates || []).length
  ) {
    notify("Add profile, resume and template first.", true);
    return;
  }
  const templateName = state.templates[0].name;
  modal(
    "Prepare applications",
    `Generate drafts for ${jobs.length} jobs.`,
    `<div id="batchProgress"></div><div class="modal-actions">${btn("Start preparing", "primary", 'id="beginBatch"')}</div>`,
  );
  $("#beginBatch").onclick = (e) =>
    act(e.currentTarget, async () => {
      const progress = $("#batchProgress");
      let ok = 0,
        failed = [];
      for (let i = 0; i < jobs.length; i++) {
        const j = jobs[i];
        progress.innerHTML = `<p>Preparing ${i + 1} of ${jobs.length}</p><div class="progress"><div style="width:${(100 * i) / jobs.length}%"></div></div>`;
        try {
          if (!j.description) await api(`/api/jobs/${j.id}/fetch`, "POST");
          await api(`/api/jobs/${j.id}/draft`, "POST", {
            use_ai: true,
            template_name: templateName,
            template_fields: {},
          });
          ok++;
        } catch (e) {
          failed.push(`${displayTitle(j)}: ${e.message}`);
        }
      }
      progress.innerHTML = `<div class="status-note">${ok} drafts prepared. ${failed.length} need attention.</div>${failed.length ? `<ul>${failed.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}`;
      await refresh();
    });
}

let researchTimer;
let researchJobId;
function researchMarkup(r) {
  const points = r.points || [];
  return (
    "<h3>Alignment notes</h3>" +
    (points.length
      ? "<ul>" + points.map((p) => "<li>" + esc(p) + "</li>").join("") + "</ul>"
      : r.pending
        ? '<p role="status">Preparing company and role alignment notes…</p>'
        : "<p>" +
          esc(r.error || "No concrete company or role details found.") +
          "</p>") +
    (r.needs_url && !r.pending
      ? field(
          "Company website",
          "research_url",
          r.company_url || "",
          "",
          "url",
        ) + btn("Fetch company", "secondary", 'id="retryCompany"')
      : "")
  );
}
async function renderDraft(j) {
  clearTimeout(researchTimer);
  researchJobId = j.id;
  const rank =
    j.description && state.resumes.length
      ? await api("/api/jobs/" + j.id + "/match")
      : [];
  const locked = [
    "sent",
    "replied",
    "sending",
    "uncertain",
    "skipped",
  ].includes(j.status);
  const resume = j.resume_id || rank[0]?.id || state.resumes[0]?.id;
  const templates = state.templates || [];
  if (!$("#jobContent")) return;
  $("#jobContent").innerHTML =
    '<div class="outreach-workspace"><div class="outreach-editor">' +
    (!locked
      ? '<form id="generateForm"><div class="field"><label for="resumeChoice">Resume</label><select id="resumeChoice" name="resume_id">' +
        resumeOptions(resume) +
        '</select></div><div class="field"><label for="templateChoice">Template</label><select id="templateChoice" name="template_name">' +
        templates
          .map(
            (t) =>
              '<option value="' +
              esc(t.name) +
              '">' +
              esc(t.name) +
              "</option>",
          )
          .join("") +
        '</select></div><button class="primary" type="submit">Fill template</button><p id="draftError" role="alert"></p></form>'
      : "") +
    (j.body
      ? '<form id="draftForm">' +
        field("Subject", "subject", j.subject) +
        area("Email message", "body", j.body, "", 20) +
        '<div class="field"><label for="draftResume">Attachment</label><select id="draftResume" name="resume_id">' +
        resumeOptions(resume) +
        "</select></div>" +
        (!locked
          ? '<div class="modal-actions"><button class="secondary">Save edits</button>' +
            btn("Review & send →", "primary", 'id="sendReview"') +
            "</div>"
          : "") +
        "</form>"
      : "") +
    '</div><aside id="companyNotes" class="research-panel" aria-live="polite"><h3>Alignment notes</h3><p>Preparing company and role alignment notes…</p></aside></div>';
  if (locked)
    document
      .querySelectorAll(
        "#draftForm input,#draftForm textarea,#draftForm select",
      )
      .forEach((n) => (n.disabled = true));
  async function poll() {
    if (!$("#companyNotes") || researchJobId !== j.id) return;
    try {
      const r = await api("/api/jobs/" + j.id + "/company-research");
      if (!$("#companyNotes") || researchJobId !== j.id) return;
      $("#companyNotes").innerHTML = researchMarkup(r);
      if ($("#retryCompany"))
        $("#retryCompany").onclick = (e) =>
          act(e.currentTarget, async () => {
            const url = $("#research_url").value;
            await api("/api/jobs/" + j.id + "/research-url", "PUT", { url });
            await api("/api/jobs/" + j.id + "/company-research", "POST", {});
            await poll();
          });
      if (r.pending) researchTimer = setTimeout(poll, 2000);
    } catch (e) {
      if ($("#companyNotes")) $("#companyNotes").textContent = e.message;
    }
  }
  api("/api/jobs/" + j.id + "/company-research", "POST", {})
    .then(poll)
    .catch((e) => {
      if ($("#companyNotes")) $("#companyNotes").textContent = e.message;
    });
  if ($("#generateForm"))
    $("#generateForm").onsubmit = (e) => {
      e.preventDefault();
      const f = new FormData(e.currentTarget);
      act(e.submitter, async () => {
        if (!templates.length || !resume)
          throw Error("Add a template and resume first.");
        try {
          await api("/api/jobs/" + j.id + "/draft", "POST", {
            template_name: f.get("template_name"),
            resume_id: +f.get("resume_id"),
            template_fields: {},
          });
          await refresh();
          await openJob(j.id, "draft");
        } catch (err) {
          $("#draftError").textContent = err.message;
        }
      });
    };
  async function save() {
    const d = formData($("#draftForm"));
    d.resume_id = +d.resume_id;
    await api("/api/jobs/" + j.id + "/draft", "PUT", d);
    Object.assign(j, d);
  }
  if ($("#draftForm") && !locked) {
    $("#draftForm").onsubmit = (e) => {
      e.preventDefault();
      act(e.submitter, async () => {
        await save();
        notify("Draft saved.");
      });
    };
    $("#sendReview").onclick = (e) =>
      act(e.currentTarget, async () => {
        await save();
        if (!state.gmail_connected)
          throw Error("Connect Gmail before sending.");
        confirmSend(j);
      });
  }
}

function initializeApp() {
  document
    .querySelectorAll(".nav")
    .forEach((b) => (b.onclick = () => go(b.dataset.page)));
  $("#closeModal").onclick = close;
  $("#topConnect").onclick = connectGmail;
  refresh().catch((e) => notify(e.message, true));
}
initializeApp();
