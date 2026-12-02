/* Stream Clipper console — vanilla JS, no dependencies. */

const state = {
  clips: [],
  rules: [],
  stats: null,
  config: null,
  statusFilter: "all",
  clipSearch: "",
  rulesSearch: "",
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const TITLES = {
  dashboard: ["Обзор", "Всё, что нужно для выпуска клипов — в одном месте"],
  clips: ["Клипы", "Смотрите, одобряйте и отклоняйте рендеры"],
  rules: ["Правила выплат", "19 программ: ставки, теги и контакты для сдачи"],
  queue: ["Очередь", "Как бот обрабатывает задания и что сейчас в работе"],
  settings: ["Настройки", "Состояние сервиса и быстрый запуск"],
};

const STATUS_LABELS = {
  pending: "На проверке",
  rendered: "Готов",
  approved: "Одобрен",
  rejected: "Брак",
};

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[ch]);
}

async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `${response.status} ${response.statusText}`);
  }
  const type = response.headers.get("content-type") || "";
  return type.includes("json") ? response.json() : response.text();
}

async function load() {
  try {
    const [clips, stats, rulesData, config] = await Promise.all([
      api("/api/clips"),
      api("/api/stats"),
      api("/api/rules"),
      api("/api/config"),
    ]);
    state.clips = clips;
    state.stats = stats;
    state.rules = rulesData.streamers;
    state.config = config;
    render();
    $("#footStatus").textContent = config.bot === "подключён" ? "бот подключён" : "бот не настроен";
  } catch (error) {
    toast(`Не удалось обновить: ${error.message}`, true);
  }
}

function render() {
  renderStats();
  renderClips();
  renderRules();
  renderQueue();
  renderSettings();
  $("#navClipCount").textContent = state.clips.length;
}

function renderStats() {
  const c = state.stats?.counts || {};
  const cards = [
    ["Всего клипов", state.stats?.total ?? 0, "на диске и в базе"],
    ["На проверке", c.pending ?? 0, "ждут решения"],
    ["Готовы", c.rendered ?? 0, "ждут аппрува"],
    ["Одобрены", c.approved ?? 0, "готовы к публикации"],
  ];
  $("#statCards").innerHTML = cards.map(([label, value, foot]) => `
    <div class="stat">
      <div class="stat-label">${esc(label)}</div>
      <div class="stat-value">${esc(value)}</div>
      <div class="stat-foot">${esc(foot)}</div>
    </div>`).join("");
}

function filteredClips() {
  const query = state.clipSearch.trim().toLowerCase();
  return state.clips.filter((clip) => {
    if (state.statusFilter !== "all" && clip.status !== state.statusFilter) return false;
    if (!query) return true;
    return [clip.title, clip.payout_name, clip.path, clip.id]
      .join(" ").toLowerCase().includes(query);
  });
}

function clipCard(clip) {
  const shortId = String(clip.id).replace(/^file-/, "").slice(0, 14);
  return `
    <article class="clip-card">
      <div class="thumb">
        <video src="${esc(clip.url)}#t=0.25" muted preload="auto" playsinline data-play="${esc(clip.id)}"></video>
        <div class="thumb-shade"></div>
        <span class="badge ${esc(clip.status)}">${esc(STATUS_LABELS[clip.status] || clip.status)}</span>
        <div class="thumb-meta"><span>${esc(clip.size_mb)} МБ</span><span>${esc(String(clip.created_at).slice(5, 16))}</span></div>
      </div>
      <div class="card-body">
        <div class="card-title" title="${esc(clip.title)}">${esc(clip.title)}</div>
        <div class="card-sub">${esc(clip.payout_name || "без привязки")} · #${esc(shortId)}</div>
        <div class="card-actions">
          <button class="btn btn-sm btn-ok" data-approve="${esc(clip.id)}">✓ Одобрить</button>
          <button class="btn btn-sm btn-bad" data-reject="${esc(clip.id)}">✕ Брак</button>
          <button class="btn btn-sm btn-ghost" data-play="${esc(clip.id)}" aria-label="Смотреть">▶</button>
          ${clip.has_description ? `<button class="btn btn-sm btn-ghost" data-desc="${esc(clip.description_url)}">Текст</button>` : ""}
        </div>
      </div>
    </article>`;
}

function primeThumbs() {
  // Chromium doesn't paint a frame with preload="metadata"; force a short seek.
  $$(".thumb video").forEach((video) => {
    if (video.dataset.primed) return;
    video.dataset.primed = "1";
    const seek = () => { try { video.currentTime = 0.4; } catch (_) { /* ignore */ } };
    video.addEventListener("loadedmetadata", seek, { once: true });
    if (video.readyState >= 1) seek();
  });
}

function renderClips() {
  const clips = filteredClips();
  $("#clipGrid").innerHTML = clips.map(clipCard).join("");
  $("#clipsEmpty").hidden = clips.length > 0;

  const recent = state.clips.slice(0, 4);
  $("#recentGrid").innerHTML = recent.map(clipCard).join("");
  $("#recentEmpty").hidden = recent.length > 0;
  primeThumbs();
}

function tierLabel(tier) {
  if (tier.place) return `${tier.place} место`;
  const views = tier.views || 0;
  if (views >= 1000000) return `${views / 1000000} млн`;
  if (views >= 1000) return `${Math.round(views / 1000)}к`;
  return String(views);
}

function tierText(entry) {
  const symbol = (currency) => (currency === "RUB" ? "₽" : "$");
  return (entry.tiers || []).map((tier) => {
    let label = tierLabel(tier);
    if (tier.platform === "shorts_reels") label += " Shorts/Reels";
    else if (tier.platform === "tiktok") label += " TikTok";
    else if (tier.platform === "other") label += " др. сети";
    return `${label} → ${tier.amount}${symbol(tier.currency)}`;
  }).join("; ") || "—";
}

function captionFor(entry) {
  if (entry.caption) return entry.caption;
  if (["active", "promo"].includes(entry.status) && entry.login) return `twitch: ${entry.login}`;
  return "";
}

function tierChips(entry) {
  const symbol = (currency) => (currency === "RUB" ? "₽" : "$");
  const tiers = (entry.tiers || []).map((tier) => {
    let label = tierLabel(tier);
    if (tier.platform === "shorts_reels") label += " Shorts";
    else if (tier.platform === "tiktok") label += " TikTok";
    else if (tier.platform === "other") label += " др.сети";
    return `<span class="tier-chip">${esc(label)} → ${tier.amount}${symbol(tier.currency)}</span>`;
  });
  return tiers.length ? `<div class="tier-list">${tiers.join("")}</div>` : "—";
}

function renderRules() {
  const query = state.rulesSearch.trim().toLowerCase();
  const rows = state.rules.filter((entry) => {
    if (!query) return true;
    return [entry.name, entry.login, entry.platform, entry.status, ...(entry.tags || []), entry.caption]
      .join(" ").toLowerCase().includes(query);
  });
  $("#rulesBody").innerHTML = rows.map((entry, index) => `
    <tr data-rule="${state.rules.indexOf(entry)}">
      <td><span class="cell-name">${esc(entry.name)}</span><span class="cell-sub">${esc(entry.platform || "?")} / ${esc(entry.login || "—")}</span></td>
      <td><span class="pill ${esc(entry.status)}">${esc({
        active: "активно", promo: "акция", inactive: "не активно", unknown: "нет данных",
      }[entry.status] || entry.status)}</span></td>
      <td>${tierChips(entry)}</td>
      <td><span class="cell-mono">${esc(captionFor(entry) || "—")}</span></td>
      <td>${esc(entry.submit || "—")}</td>
    </tr>`).join("") || `<tr><td colspan="5" style="color:var(--faint)">Ничего не найдено</td></tr>`;
}

function renderQueue() {
  const items = state.clips.slice(0, 12);
  $("#queueList").innerHTML = items.map((clip) => `
    <div class="queue-row">
      <span class="badge ${esc(clip.status)}">${esc(STATUS_LABELS[clip.status] || clip.status)}</span>
      <span class="qr-title">${esc(clip.title)}</span>
      <span class="qr-time">${esc(clip.created_at)}</span>
    </div>`).join("") || `<div class="empty">Задач пока нет</div>`;
}

function renderSettings() {
  const config = state.config || {};
  const items = [
    ["Telegram бот", config.bot || "—", config.token_masked || "—"],
    ["Пароль", config.password || "—", "PBKDF2-SHA256 · хэш в bot_security.json"],
    ["ffmpeg", config.ffmpeg || "—", "VERTICAL 1080×1920 · loudnorm −14 LUFS"],
    ["Распознавание", config.default_model || "small", "faster-whisper · int8 CPU"],
    ["Каталог вывода", config.out_dir || "—", "одобренные — in out/approved"],
  ];
  $("#settingsGrid").innerHTML = items.map(([label, value, note]) => `
    <div class="setting">
      <div class="setting-label">${esc(label)}</div>
      <div class="setting-value">${esc(value)}</div>
      <div class="setting-note">${esc(note)}</div>
    </div>`).join("");
}

/* ---------- Modal ---------- */
function openModal(html) {
  $("#modalBody").innerHTML = html;
  $("#modal").hidden = false;
  document.body.style.overflow = "hidden";
}

function closeModal() {
  $("#modal").hidden = true;
  $("#modalBody").innerHTML = "";
  document.body.style.overflow = "";
}

async function openClip(clip) {
  let description = "Описание не создано — одобрите клип, и бот положит готовый текст рядом с видео.";
  if (clip.has_description) {
    try { description = await api(clip.description_url); } catch (_) { /* keep fallback */ }
  }
  openModal(`
    <h2>${esc(clip.title)}</h2>
    <p>${esc(clip.payout_name || "Без привязки к стримеру")} · ${esc(clip.size_mb)} МБ · ${esc(clip.created_at)}</p>
    <video class="modal-video" src="${esc(clip.url)}" controls autoplay playsinline></video>
    <div class="modal-actions">
      <button class="btn btn-sm btn-ok" data-approve="${esc(clip.id)}">✓ Одобрить</button>
      <button class="btn btn-sm btn-bad" data-reject="${esc(clip.id)}">✕ Брак</button>
      <button class="btn btn-sm btn-ghost" data-copy-text="${esc(description).replace(/"/g, "&quot;")}">Копировать описание</button>
    </div>
    <h3>Описание для публикации</h3>
    <div class="copy-box">${esc(description)}</div>`);
}

function openRule(entry) {
  openModal(`
    <h2>${esc(entry.name)}</h2>
    <p><span class="pill ${esc(entry.status)}">${esc(entry.status)}</span> · ${esc(entry.platform || "?")}/${esc(entry.login || "—")}</p>
    <div class="detail-list">
      <div class="detail-row"><span>Выплаты</span><span>${esc(tierText(entry))}</span></div>
      <div class="detail-row"><span>Сдача</span><span>${esc(entry.submit || "—")}</span></div>
      <div class="detail-row"><span>Источник</span><span>${esc(entry.source || "—")}</span></div>
      ${entry.source_file ? `<div class="detail-row"><span>Файл правил</span><span>rules_sources/${esc(entry.source_file)}</span></div>` : ""}
    </div>
    <h3>Описание первой строкой</h3>
    <div class="copy-box" id="ruleCaption">${esc(captionFor(entry) || "—")}</div>
    <div class="modal-actions">
      <button class="btn btn-sm btn-primary" data-copy-node="ruleCaption">Скопировать описание</button>
    </div>
    <h3>Особенности</h3>
    <p>${esc(entry.notes || "—")}</p>`);
}

function showHelp() {
  openModal(`
    <h2>Как работать</h2>
    <p>Бот молчит до ввода пароля. После авторизации доступ сохраняется до команды <code>/logout</code>.</p>
    <div class="detail-list">
      <div class="detail-row"><span>1. Клип</span><span><code>/clip &lt;ссылка Twitch/Kick&gt;</code> — один ролик</span></div>
      <div class="detail-row"><span>2. Пачка</span><span><code>/batch twitch &lt;канал&gt; 3</code> — топ клипов канала</span></div>
      <div class="detail-row"><span>3. Моменты</span><span><code>python -m clipper.highlights --url ... --top 3</code></span></div>
      <div class="detail-row"><span>4. Аппрув</span><span>Кнопки в боте или здесь: ✓ Одобрить / ✕ Брак</span></div>
      <div class="detail-row"><span>5. Публикация</span><span>Заберите видео и <code>description.txt</code> из <code>out/approved</code></span></div>
    </div>
    <h3>Правила и теги</h3>
    <p>Раздел «Правила выплат» содержит ставки, обязательную первую строку описания и контакты для сдачи. Один ролик = одна выплата, накрутки запрещены.</p>`);
}

/* ---------- Events ---------- */
let toastTimer = null;
function toast(message, error = false) {
  const node = $("#toast");
  node.textContent = message;
  node.style.borderColor = error ? "rgba(251,113,133,0.45)" : "rgba(52,211,153,0.35)";
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { node.hidden = true; }, 3200);
}

function setView(name) {
  $$(".nav-item").forEach((item) => item.classList.toggle("is-active", item.dataset.view === name));
  $$("[data-panel]").forEach((panel) => panel.classList.toggle("is-active", panel.dataset.panel === name));
  const [title, sub] = TITLES[name] || ["", ""];
  $("#viewTitle").textContent = title;
  $("#viewSub").textContent = sub;
}

async function decide(clipId, action) {
  try {
    const result = await api(`/api/clip/${encodeURIComponent(clipId)}/${action}`, { method: "POST" });
    if (!result.ok) throw new Error(result.detail);
    toast(action === "approve" ? "Клип одобрен → out/approved" : "Клип отклонён → out/rejected");
    closeModal();
    await load();
  } catch (error) {
    toast(`Не удалось: ${error.message}`, true);
  }
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast("Скопировано в буфер");
  } catch (_) {
    const area = document.createElement("textarea");
    area.value = text;
    document.body.appendChild(area);
    area.select();
    document.execCommand("copy");
    area.remove();
    toast("Скопировано в буфер");
  }
}

document.addEventListener("click", (event) => {
  const target = event.target;

  const view = target.closest("[data-view]");
  if (view) { setView(view.dataset.view); return; }

  const go = target.closest("[data-go]");
  if (go) { setView(go.dataset.go); return; }

  if (target.closest("[data-close]")) { closeModal(); return; }

  const approve = target.closest("[data-approve]");
  if (approve) { decide(approve.dataset.approve, "approve"); return; }

  const reject = target.closest("[data-reject]");
  if (reject) { decide(reject.dataset.reject, "reject"); return; }

  const play = target.closest("[data-play]");
  if (play) {
    const clip = state.clips.find((c) => String(c.id) === String(play.dataset.play));
    if (clip) openClip(clip);
    return;
  }

  const desc = target.closest("[data-desc]");
  if (desc) { api(desc.dataset.desc).then(copyText).catch((e) => toast(e.message, true)); return; }

  const copyNode = target.closest("[data-copy-node]");
  if (copyNode) { copyText($("#" + copyNode.dataset.copyNode)?.textContent || ""); return; }

  const copyValue = target.closest("[data-copy-text]");
  if (copyValue) { copyText(copyValue.dataset.copyText); return; }

  const chip = target.closest("[data-status]");
  if (chip) {
    state.statusFilter = chip.dataset.status;
    $$("#statusChips .chip").forEach((c) => c.classList.toggle("is-active", c === chip));
    renderClips();
    return;
  }

  const rule = target.closest("[data-rule]");
  if (rule) {
    const entry = state.rules[Number(rule.dataset.rule)];
    if (entry) openRule(entry);
    return;
  }
});

$("#refreshBtn").addEventListener("click", () => load());
$("#helpBtn").addEventListener("click", showHelp);
$("#copyCmd").addEventListener("click", () => copyText($("#launchCmd").textContent.trim()));

$("#clipSearch").addEventListener("input", (event) => {
  state.clipSearch = event.target.value;
  renderClips();
});
$("#rulesSearch").addEventListener("input", (event) => {
  state.rulesSearch = event.target.value;
  renderRules();
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !$("#modal").hidden) closeModal();
});

setInterval(() => { if ($("#modal").hidden) load(); }, 20000);
load();
