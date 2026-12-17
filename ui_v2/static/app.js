const state = {
  chatId: "", project: "", artifact: "", searchType: "all", theme: localStorage.getItem("jarvis-theme") || "dark",
  stopped: false, workMode: false, effort: "balanced", details: false, lastUser: "", lastReply: "",
};
const $ = (id) => document.getElementById(id);

async function get(route) {
  const response = await fetch(route, { cache: "no-store" });
  return response.ok ? response.json() : {};
}
async function post(route, body) {
  const response = await fetch(route, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  return response.ok ? response.json() : {};
}
function note(id, text) { const el = $(id); if (el) el.textContent = text; }
function row(title, meta, buttons) {
  const div = document.createElement("div");
  div.className = "row";
  const strong = document.createElement("strong");
  strong.textContent = title;
  div.appendChild(strong);
  if (meta) { const small = document.createElement("small"); small.textContent = meta; div.appendChild(small); }
  for (const [label, handler] of (buttons || [])) {
    const button = document.createElement("button");
    button.className = "toggle";
    button.textContent = label;
    button.addEventListener("click", handler);
    div.appendChild(button);
  }
  return div;
}
function fill(id, items) { const el = $(id); el.replaceChildren(...items); }

function render(data) {
  state.stopped = !!data.stopped;
  state.workMode = !!data.work_mode;
  state.effort = data.effort || "balanced";
  const picker = $("model-picker");
  picker.replaceChildren(...(data.models || [data.model]).map((name) => {
    const option = document.createElement("option");
    option.value = name; option.textContent = name; option.selected = name === data.model;
    return option;
  }));
  $("chat-model").replaceChildren(...picker.options);
  $("effort").value = state.effort;
  $("work-mode").textContent = "Work mode: " + (state.workMode ? "on" : "off");
  $("work-mode").setAttribute("aria-pressed", String(state.workMode));
  document.body.classList.toggle("work-mode", state.workMode);
  $("mic-status").textContent = "Voice: " + (data.mic_ready ? "local ready" : "unavailable");
  $("model-status").textContent = "Providers: " + ((data.providers || []).join(", ") || "local only");
  $("resume").hidden = !state.stopped;
  $("stop").disabled = state.stopped;
  note("effort-note", { fast: "Fast: quickest answer, minimal checks.", balanced: "Balanced: standard reasoning and checks.", high: "High: more reasoning, self-review and checks; slower." }[state.effort]);
  fill("activity", (data.activity || []).map((r) => {
    const li = document.createElement("li");
    li.textContent = r.event + (r.step ? " / " + r.step : "");
    const time = document.createElement("span"); time.textContent = r.ts; li.appendChild(time);
    return li;
  }));
}
async function refresh() { render(await get("/api/status")); }

function screen(name) {
  document.querySelectorAll(".screen").forEach((el) => { el.hidden = el.id !== "screen-" + name; });
  document.querySelectorAll(".nav-item").forEach((el) => {
    const active = el.dataset.screen === name;
    el.classList.toggle("is-active", active);
    if (active) el.setAttribute("aria-current", "page"); else el.removeAttribute("aria-current");
  });
  if (name === "chats") return;
  const load = { chats: loadChats, tasks: loadTasks, projects: loadProjects, search: runSearch,
    explore: loadExplore, artifacts: loadArtifacts, plugins: loadPlugins, models: loadModels, settings: loadSettings }[name];
  if (load) load();
}

async function loadChats() {
  const data = await get("/api/chats");
  fill("chat-list", (data.items || []).map((item) => row(item.title, item.model + " / " + item.messages + " messages",
    [[ "Open", () => openChat(item.id) ]])));
  if (!state.chatId && (data.items || []).length) await openChat(data.items[0].id);
  if (!(data.items || []).length) await newChat();
}
async function openChat(id) {
  state.chatId = id;
  const data = await get("/api/chats/" + encodeURIComponent(id));
  const chat = data.item || {};
  fill("messages", (chat.messages || []).map((m) => {
    const div = document.createElement("div");
    div.className = "msg " + (m.role === "user" ? "user" : "assistant");
    div.textContent = m.content || "";
    return div;
  }));
  $("chat-model").value = chat.model || $("chat-model").value;
  $("greeting").hidden = (chat.messages || []).length > 0;
  state.lastUser = [...(chat.messages || [])].reverse().find((m) => m.role === "user")?.content || "";
  state.lastReply = [...(chat.messages || [])].reverse().find((m) => m.role === "assistant")?.content || "";
}
async function newChat() {
  const item = (await post("/api/chats", { title: "New chat", model: $("chat-model").value })).item;
  if (item) { await loadChats(); await openChat(item.id); }
}
async function sendMessage() {
  const text = $("draft").value.trim();
  if (!text || !state.chatId) return;
  state.lastUser = text; $("draft").value = ""; $("greeting").hidden = true;
  const box = document.createElement("div"); box.className = "msg assistant"; $("messages").appendChild(box);
  const response = await fetch("/api/chat/stream", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: state.chatId, message: text }),
  });
  const reader = response.body.getReader(); const decoder = new TextDecoder(); let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    for (const chunk of buffer.split("\n\n")) {
      if (!chunk.startsWith("data: ")) continue;
      let item; try { item = JSON.parse(chunk.slice(6)); } catch { continue; }
      if (item.content) box.textContent += item.content;
      if (item.error) note("chat-note", item.error);
      if (item.stopped) { note("chat-note", "Stopped. Use Resume to clear the stop flag."); await post("/api/resume", {}); }
    }
    buffer = buffer.split("\n\n").pop();
  }
  state.lastReply = box.textContent;
  await loadChats(); await openChat(state.chatId);
}
async function regenerate() {
  if (!state.chatId || !state.lastUser) return;
  await post("/api/chats/" + encodeURIComponent(state.chatId) + "/regenerate", {});
  $("draft").value = state.lastUser;
  await sendMessage();
}
async function attachFile(file) {
  if (!file) return;
  const buffer = await file.arrayBuffer();
  const bytes = new Uint8Array(buffer); let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  const result = await post("/api/attachments", { name: file.name, content: btoa(binary) });
  if (result.name) note("chat-note", "Attached " + result.name + " (saved locally).");
}
async function voiceFile(file) {
  if (!file) return;
  const buffer = await file.arrayBuffer();
  const bytes = new Uint8Array(buffer); let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  const result = await post("/api/transcribe", { audio: btoa(binary) });
  if (result.text) $("draft").value = result.text;
  else note("chat-note", result.error || "Transcription failed");
}

async function loadTasks() {
  const data = await get("/api/tasks");
  fill("task-list", (data.items || []).map((t) => row(t.title, t.status, [
    ["Approve", async () => { await post("/api/tasks/" + t.id + "/approve", {}); loadTasks(); }],
    ["Deny", async () => { await post("/api/tasks/" + t.id + "/deny", {}); loadTasks(); }],
    ["Retry", async () => { await post("/api/tasks/" + t.id + "/retry", {}); loadTasks(); }],
  ])));
  fill("approval-list", (data.items || []).filter((t) => t.status === "open").map((t) => row(t.title, "waiting"));
  fill("task-activity", (data.items || []).flatMap((t) => (t.activity || []).map((a) => row(a.event, t.title))));
}
async function loadProjects() {
  const data = await get("/api/projects");
  fill("project-list", (data.items || []).map((p) => row(p.name, p.description,
    [["Open", async () => { state.project = p.name; const files = await get("/api/projects/" + encodeURIComponent(p.name) + "/files");
      fill("project-files", (files.items || []).map((f) => row(f.name, f.size + " bytes"))); note("project-note", p.name); }]])));
}
async function runSearch() {
  const q = $("search-query").value.trim();
  const data = await get("/api/search?q=" + encodeURIComponent(q) + "&type=" + state.searchType);
  fill("search-results", (data.items || []).map((r) => row(r.title, r.type)));
}
async function loadExplore() {
  const data = await get("/api/explore");
  fill("explore-grid", (data.items || []).map((item) => {
    const card = document.createElement("div"); card.className = "card";
    const h = document.createElement("h3"); h.textContent = item.name;
    const p = document.createElement("p"); p.textContent = item.kind + " — " + item.prompt.slice(0, 90);
    const b = document.createElement("button"); b.className = "primary"; b.textContent = "Start";
    b.addEventListener("click", async () => {
      const created = (await post("/api/explore/start", { name: item.name, prompt: item.prompt })).item;
      if (created) { $("draft").value = item.prompt; await screen("chat"); await loadChats(); await openChat(created.id); }
    });
    card.append(h, p, b); return card;
  }));
}
async function loadArtifacts() {
  const data = await get("/api/artifacts");
  fill("artifact-list", (data.items || []).map((a) => row(a.name, a.type,
    [["Preview", () => { state.artifact = a.id; $("artifact-preview").textContent = (a.versions || []).at(-1)?.content || ""; }]])));
}
async function loadPlugins() {
  const data = await get("/api/plugins");
  fill("plugin-list", (data.items || []).map((p) => {
    const card = document.createElement("div"); card.className = "card";
    const h = document.createElement("h3"); h.textContent = p.name;
    const desc = document.createElement("p"); desc.textContent = (p.description || "") + " Needs: " + (p.permissions || []).join(", ");
    const b = document.createElement("button"); b.className = "toggle"; b.textContent = p.enabled ? "Disable" : "Enable";
    b.addEventListener("click", async () => { await post("/api/plugins/toggle", { name: p.name, enabled: !p.enabled }); loadPlugins(); });
    card.append(h, desc, b); return card;
  }));
}
async function loadModels() {
  const [providers, profiles, usage] = await Promise.all([
    get("/api/models/providers"), get("/api/models/profiles"), get("/api/models/usage"),
  ]);
  fill("provider-list", (providers.items || []).map((p) => row(
    p.name, p.status + (p.model && p.model.length ? " / " + p.model.join(", ") : ""))));
  $("auto-router").textContent = "Auto router: " + (profiles.auto_router ? "on" : "off");
  $("auto-router").setAttribute("aria-pressed", String(!!profiles.auto_router));
  fill("profile-grid", (profiles.items || []).map((p) => {
    const card = document.createElement("div"); card.className = "card";
    const h = document.createElement("h3"); h.textContent = p.name + (p.id === profiles.active ? " (active)" : "");
    const desc = document.createElement("p");
    desc.textContent = p.base_model + " / " + p.tone + " / " + p.memory_scope + " / " + p.tools.join(", ");
    const b = document.createElement("button");
    b.className = p.id === profiles.active ? "primary" : "toggle";
    b.textContent = p.id === profiles.active ? "Selected" : "Select";
    b.addEventListener("click", async () => { await post("/api/models/profile", { id: p.id }); loadModels(); });
    card.append(h, desc, b); return card;
  }));
  fill("usage-list", Object.entries(usage.providers || {}).map(([name, value]) =>
    row(name, value.turns + " turns / " + value.characters + " characters")));
  note("models-note", usage.note + " Fine-tuning is planned, not built: FINE-TUNING-PLAN.md.");
}

async function loadVoice() {
  const [info, clips, report] = await Promise.all([
    get("/api/voice/info"), get("/api/voice/clips"), get("/api/voice/report"),
  ]);
  const voices = info.voices && info.voices.length ? info.voices : ["Samantha"];
  $("voice-select").replaceChildren(...voices.map((name) => {
    const option = document.createElement("option");
    option.value = name; option.textContent = name; option.selected = name === info.voice;
    return option;
  }));
  $("tone-select").value = info.tone_auto ? "auto" : (info.tone || "casual");
  fill("voice-clip-list", (clips.items || []).map((clip) => row(clip.name, clip.source)));
  $("voice-clip-select").replaceChildren(...(clips.items || []).map((clip) => {
    const option = document.createElement("option");
    option.value = clip.name; option.textContent = clip.name;
    return option;
  }));
  note("voice-report", (report.count || 0) + " ratings. Average " + report.average + ". " + report.claim);
}

async function loadComms() {
  const [contacts, log] = await Promise.all([get("/api/comms/contacts"), get("/api/comms/log")]);
  fill("comms-contacts", (contacts.items || []).map((item) => row(
    item.label + " — " + item.number,
    (item.verified ? "verified" : "unverified") + (item.own ? " / your number" : ""),
    [
      [item.verified ? "Verified" : "Verify", async () => {
        await post("/api/comms/contact/verify", { number: item.number }); loadComms();
      }],
      [item.standing ? "Standing on" : "Standing off", async () => {
        await post("/api/comms/contact/standing", { number: item.number, enabled: !item.standing }); loadComms();
      }],
    ])));
  $("comms-recipient").replaceChildren(...(contacts.items || []).map((item) => {
    const option = document.createElement("option");
    option.value = item.number; option.textContent = item.label + " " + item.number;
    return option;
  }));
  fill("comms-log", (log.items || []).map((entry) =>
    row(entry.event, (entry.status || "") + " / " + entry.number + (entry.approval ? " / " + entry.approval : ""))));
}

async function approvalFor(number) {
  const data = await get("/api/comms/contacts");
  const contact = (data.items || []).find((item) => item.number === number);
  if (contact && contact.verified && contact.own && contact.standing) return true;
  return confirm("Approve this outbound action to " + number + "? Jarvis contacts nobody by default.");
}

async function loadAgents() {
  const data = await get("/api/agents");
  fill("agent-list", (data.items || []).map((a) => row(
    a.id + " · " + a.role + " · " + a.risk, a.summary + " Allowed: " + a.allowed.join(", "), [])));
}

async function loadSettings() {
  const data = await get("/api/settings");
  $("tone-select").value = data.tone || "casual";
  $("privacy-local").checked = !!data.privacy?.local_memory;
  $("privacy-cloud").checked = !!data.privacy?.cloud_fallback;
  $("privacy-analytics").checked = !!data.privacy?.analytics;
  note("key-names", "Keys in Keychain: " + ((data.keys || []).join(", ") || "none"));
  await loadVoice();
  await loadComms();
  await loadAgents();
}

function applyTheme() {
  document.documentElement.dataset.theme = state.theme;
  $("theme").textContent = state.theme === "dark" ? "Light theme" : "Dark theme";
}
let companionRecorder = null;

async function loadCompanion() {
  const data = await get("/api/companion");
  const s = data.state || {};
  $("companion").hidden = !s.enabled;
  $("companion-toggle").setAttribute("aria-pressed", String(!!s.enabled));
  $("companion").classList.toggle("speaking", s.mode === "speaking");
  $("companion").classList.toggle("clicking", s.mode === "clicking");
  $("companion").style.right = Math.round((1 - (s.x ?? 0.86)) * 100) + "vw";
  $("companion").style.top = Math.round((s.y ?? 0.14) * 100) + "vh";
  note("companion-note", s.label || "");
  if (!data.mouse_ready) note("companion-note", "Mouse helper is not compiled; click is unavailable.");
}

async function companionListen() {
  if (companionRecorder && companionRecorder.state === "recording") {
    companionRecorder.stop();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    note("companion-note", "Microphone access is unavailable in this browser.");
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    companionRecorder = new MediaRecorder(stream);
    const chunks = [];
    companionRecorder.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
    companionRecorder.onstop = async () => {
      const bytes = new Uint8Array(await new Blob(chunks, { type: "audio/wav" }).arrayBuffer());
      let binary = "";
      for (const b of bytes) binary += String.fromCharCode(b);
      const result = await post("/api/transcribe", { audio: btoa(binary) });
      note("companion-note", result.text || result.error || "No speech detected.");
      if (result.text) $("draft").value = result.text;
      stream.getTracks().forEach((t) => t.stop());
    };
    companionRecorder.start();
    note("companion-note", "Listening… click again to stop.");
  } catch (error) {
    note("companion-note", "Microphone permission was denied.");
  }
}

function init() {
  applyTheme(); refresh();
  document.querySelectorAll(".nav-item").forEach((item) => item.addEventListener("click", () => screen(item.dataset.screen)));
  $("model-picker").addEventListener("change", (e) => post("/api/model", { model: e.target.value }));
  $("effort").addEventListener("change", (e) => post("/api/effort", { level: e.target.value }).then(refresh));
  $("work-mode").addEventListener("click", () => post("/api/work-mode", { enabled: !state.workMode }).then(refresh));
  $("stop").addEventListener("click", () => post("/api/stop").then(refresh));
  $("resume").addEventListener("click", () => post("/api/resume").then(refresh));
  $("toggle-details").addEventListener("click", () => {
    state.details = !state.details;
    $("details").hidden = !state.details;
    document.querySelector(".shell").classList.toggle("with-details", state.details);
    $("toggle-details").setAttribute("aria-pressed", String(state.details));
  });
  $("theme").addEventListener("click", () => {
    state.theme = state.theme === "dark" ? "light" : "dark";
    localStorage.setItem("jarvis-theme", state.theme); applyTheme();
  });
  $("new-chat").addEventListener("click", newChat);
  $("send").addEventListener("click", sendMessage);
  $("stop-reply").addEventListener("click", () => post("/api/stop").then(refresh));
  $("regenerate").addEventListener("click", regenerate);
  $("attach").addEventListener("click", () => $("file-input").click());
  $("file-input").addEventListener("change", (e) => attachFile(e.target.files[0]));
  $("voice").addEventListener("click", () => { const input = document.createElement("input"); input.type = "file"; input.accept = ".wav";
    input.addEventListener("change", () => voiceFile(input.files[0])); input.click(); });
  $("chat-model").addEventListener("change", (e) => post("/api/chats/" + encodeURIComponent(state.chatId) + "/model", { model: e.target.value }));
  $("new-task").addEventListener("click", async () => { const title = prompt("Task title"); if (title) { await post("/api/tasks", { title }); loadTasks(); } });
  $("new-project").addEventListener("click", async () => { const name = prompt("Project name"); if (name) { await post("/api/projects", { name }); loadProjects(); } });
  $("project-continue").addEventListener("click", async () => {
    if (!state.project) return;
    const data = await get("/api/projects/" + encodeURIComponent(state.project) + "/continue");
    if (data.item?.id) { await screen("chat"); await openChat(data.item.id); }
    else note("project-note", "No saved chat in this project yet.");
  });
  $("search-query").addEventListener("input", runSearch);
  document.querySelectorAll(".filter").forEach((b) => b.addEventListener("click", () => {
    state.searchType = b.dataset.type;
    document.querySelectorAll(".filter").forEach((x) => x.classList.toggle("is-active", x === b));
    runSearch();
  }));
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); screen("search"); $("search-query").focus(); }
  });
  $("new-artifact").addEventListener("click", async () => {
    const name = prompt("Artifact name"); if (!name) return;
    const content = prompt("Content") || "";
    const item = (await post("/api/artifacts", { name, type: "document", content })).item;
    if (item) { state.artifact = item.id; loadArtifacts(); $("artifact-preview").textContent = content; }
  });
  $("artifact-version").addEventListener("click", async () => {
    if (!state.artifact) return;
    const content = prompt("New version content") || "";
    const item = (await post("/api/artifacts/" + state.artifact + "/version", { content })).item;
    if (item) $("artifact-preview").textContent = (item.versions || []).at(-1)?.content || "";
  });
  $("artifact-export").addEventListener("click", () => { if (state.artifact) window.open("/api/artifacts/" + state.artifact + "/export"); });
  $("plugin-add").addEventListener("click", async () => {
    const path = $("plugin-path").value.trim(); if (!path) return;
    await post("/api/plugins/add", { path }); loadPlugins();
  });
  $("models-refresh").addEventListener("click", loadModels);
  $("auto-router").addEventListener("click", async () => {
    const data = await get("/api/models/profiles");
    await post("/api/models/auto-router", { enabled: !data.auto_router });
    loadModels();
  });
  $("voice-select").addEventListener("change", (e) => post("/api/settings", { voice: e.target.value }));
  $("tone-select").addEventListener("change", async (e) => { await post("/api/settings", { tone: e.target.value }); loadVoice(); });
  $("voice-preview").addEventListener("click", async () => {
    const result = await post("/api/voice/preview", {
      text: $("voice-preview-text").value, voice: $("voice-select").value, tone: $("tone-select").value,
    });
    note("voice-note", "Spoke " + (result.spoken || []).length + " sentence(s)" + (result.stopped ? " — stopped" : "") + ".");
  });
  $("voice-stop").addEventListener("click", () => post("/api/voice/stop").then(() => note("voice-note", "Speech stopped.")));
  $("voice-make-clips").addEventListener("click", async () => { await post("/api/voice/make-clips", {}); loadVoice(); });
  $("voice-refresh-clips").addEventListener("click", loadVoice);
  $("voice-rate").addEventListener("click", async () => {
    await post("/api/voice/rate", { name: $("voice-clip-select").value, score: Number($("voice-rating").value) });
    loadVoice();
  });
  $("privacy-local").addEventListener("change", (e) => post("/api/settings", { privacy: { local_memory: e.target.checked } }));
  $("privacy-cloud").addEventListener("change", (e) => post("/api/settings", { privacy: { cloud_fallback: e.target.checked } }));
  $("privacy-analytics").addEventListener("change", (e) => post("/api/settings", { privacy: { analytics: e.target.checked } }));
  $("key-save").addEventListener("click", async () => {
    const result = await post("/api/keychain", { name: $("key-name").value, value: $("key-value").value });
    $("key-value").value = "";
    if (result.error) note("key-names", result.error); else loadSettings();
  });
  $("comms-add").addEventListener("click", async () => {
    const result = await post("/api/comms/contact/add", {
      number: $("comms-number").value, label: $("comms-label").value, own: $("comms-own").checked,
    });
    note("comms-note", result.error || "Added " + result.number + ". Verify it before use.");
    $("comms-number").value = ""; loadComms();
  });
  $("comms-send").addEventListener("click", async () => {
    const number = $("comms-recipient").value;
    if (!number) return;
    const approved = await approvalFor(number);
    const result = await post("/api/comms/send", { number, text: $("comms-text").value, approved });
    note("comms-note", result.sent ? "Text sent." : (result.error || "Text blocked."));
    loadComms();
  });
  $("comms-call").addEventListener("click", async () => {
    const number = $("comms-recipient").value;
    if (!number) return;
    const approved = await approvalFor(number);
    const result = await post("/api/comms/call", { number, approved });
    note("comms-note", result.started ? "FaceTime opened; confirm in FaceTime." : (result.error || "Call blocked."));
    loadComms();
  });
  $("agent-plan").addEventListener("click", async () => {
    const result = await post("/api/agents/plan", { text: $("agent-task").value });
    fill("agent-plan-result", (result.steps || []).map((s) => row(
      s.agent + " → " + s.action, s.reason, [])));
  });
  $("agent-run").addEventListener("click", async () => {
    const approved = confirm("Approve consequential actions for this agent run?");
    const result = await post("/api/agents/run", { text: $("agent-task").value, approved });
    fill("agent-plan-result", (result.steps || []).map((s) => row(
      s.agent + " → " + s.action, s.reason, [])));
  });
  $("agent-execute").addEventListener("click", async () => {
    const approved = confirm("Approve consequential actions for this team run?");
    note("agent-plan-result", "Agents are working…");
    const result = await post("/api/agents/execute", { text: $("agent-task").value, approved });
    fill("agent-plan-result", (result.answers || []).map((a) => {
      const div = document.createElement("div");
      div.className = "row";
      const strong = document.createElement("strong");
      strong.textContent = a.agent + " · " + a.role;
      const body = document.createElement("p"); body.textContent = a.text;
      div.append(strong, body);
      return div;
    }));
  });
  $("comms-inbox").addEventListener("click", async () => {
    const number = $("comms-recipient").value;
    if (!number) return;
    const approved = confirm("Allow Jarvis to read recent messages from " + number + "?");
    const result = await post("/api/comms/inbox", { number, approved });
    if (result.error) note("comms-note", result.error);
    else note("comms-note", "Read " + (result.items || []).length + " recent messages.");
    fill("comms-log", (result.items || []).map((m) => row(m.sender, m.text, [])));
    loadComms();
  });
  $("export-data").addEventListener("click", () => window.open("/api/settings/export"));
  $("delete-data").addEventListener("click", async () => {
    if (confirm("Delete all local Jarvis UI data? This cannot be undone.")) {
      await post("/api/settings/delete", { confirm: true }); refresh();
    }
  });
  $("companion-toggle").addEventListener("click", async () => {
    const enabled = $("companion-toggle").getAttribute("aria-pressed") !== "true";
    await post("/api/companion/toggle", { enabled });
    loadCompanion();
  });
  $("companion-close").addEventListener("click", async () => {
    await post("/api/companion/toggle", { enabled: false });
    loadCompanion();
  });
  $("companion-orb").addEventListener("pointerdown", (e) => {
    const orb = e.currentTarget;
    orb.setPointerCapture(e.pointerId);
    const move = async (event) => {
      await post("/api/companion/move", {
        x: 1 - event.clientX / window.innerWidth, y: event.clientY / window.innerHeight,
      });
      loadCompanion();
    };
    orb.addEventListener("pointermove", move);
    orb.addEventListener("pointerup", () => orb.removeEventListener("pointermove", move), { once: true });
  });
  $("companion-talk").addEventListener("click", async () => {
    if (!state.lastReply) { note("companion-note", "No reply to speak yet."); return; }
    await post("/api/companion/talk", { text: state.lastReply, tone: state.effort === "high" ? "professional" : "casual" });
    loadCompanion();
  });
  $("companion-listen").addEventListener("click", companionListen);
  $("companion-click").addEventListener("click", async () => {
    const box = $("companion").getBoundingClientRect();
    const x = (box.left + box.width / 2) / window.innerWidth;
    const y = (box.top + box.height / 2) / window.innerHeight;
    const approved = confirm("Let the companion click at this screen position?");
    const result = await post("/api/companion/click", { x, y, approved });
    note("companion-note", result.click?.error || (result.click?.done ? "Clicked." : "Click blocked."));
    loadCompanion();
  });
  screen("chat");
  loadCompanion();
}
init();
