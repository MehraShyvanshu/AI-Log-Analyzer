// =========================
// GLOBAL STATE
// =========================
let isRunning = false;
let isPaused = false;
let bufferedLogs = [];

let allLogs = [];
let filteredLogs = [];
let selectedLogIndex = null;
let ws = null;
let currentFilter = '';
let lastAnalysisResult = null;

const IS_HTTPS = window.location.protocol === 'https:';
const WS_SCHEME = IS_HTTPS ? 'wss://' : 'ws://';
const HOST = window.location.host; // e.g. 127.0.0.1:8000

const API_URL = `${window.location.protocol}//${HOST}/api`;
const WS_URL = `${WS_SCHEME}${HOST}/ws/logs`;
const MAX_DISPLAY_LOGS = 500;

// Render throttle
let renderPending = false;

// =========================
// INIT
// =========================
document.addEventListener('DOMContentLoaded', async () => {
    await checkStatus();
    setupWebSocket();
    // Set default active nav
    document.querySelectorAll(".menu-item[data-view]").forEach(el => {
        el.classList.toggle("active", el.dataset.view === "logs");
    });
});

// =========================
// STATUS
// =========================
async function checkStatus() {
    try {
        const response = await fetch(`${API_URL}/health`);
        const data = await response.json();
        updateStatus(data.status === "ok");
    } catch {
        updateStatus(false);
    }
}

function updateStatus(running) {
    isRunning = running;
    const statusDot = document.getElementById('statusDot');
    const statusText = document.getElementById('statusText');

    statusDot.className = 'status-dot ' + (running ? 'running' : 'stopped');
    statusText.textContent = running ? 'Running' : 'Stopped';
}

// =========================
// START / STOP
// =========================
async function startLogs() {
    await fetch(`${API_URL}/start-logs`, { method: 'POST' });
    updateStatus(true);
    showToast("Logs started");
}

async function stopLogs() {
    await fetch(`${API_URL}/stop-logs`, { method: 'POST' });
    updateStatus(false);
    showToast("Logs stopped");
}

// =========================
// PAUSE / RESUME
// =========================
function togglePause() {
    isPaused = !isPaused;
    const btn = document.getElementById("pauseBtn");

    if (isPaused) {
        btn.textContent = "▶ Resume";
        showToast("Logs paused (buffering in background)");
    } else {
        btn.textContent = "⏸ Pause";

        // Flush buffered logs in one batch
        if (bufferedLogs.length > 0) {
            allLogs.push(...bufferedLogs);
            bufferedLogs = [];
            applyFilter();
            fullRender();
            updateStats();
        }

        showToast("Logs resumed");
    }
}

// =========================
// WEBSOCKET
// =========================
function setupWebSocket() {
    ws = new WebSocket(WS_URL);

    ws.onopen = () => {
        console.log("✅ WS connected");
    };

    ws.onmessage = (event) => {
        try {
            let data = JSON.parse(event.data);

            let parsedLog = null;

            // Backend sends { log: "stringified JSON" }
            if (data.log) {
                parsedLog = JSON.parse(data.log);
            } else {
                parsedLog = data;
            }

            if (isPaused) {
                bufferedLogs.push(parsedLog);
            } else {
                addLog(parsedLog);
            }

        } catch (e) {
            console.error("❌ WS parse error:", e, event.data);
        }
    };

    ws.onclose = () => {
        console.log("❌ WS closed. Reconnecting...");
        setTimeout(() => {
            setupWebSocket();
        }, 2000);
    };

    ws.onerror = () => {
        ws.close();
    };
}

// =========================
// LOG HANDLING
// =========================
function addLog(log) {
    allLogs.push(log);

    // Check if log passes current filter
    if (!currentFilter || log.level === currentFilter) {
        filteredLogs.push(log);
        appendLogToDOM(log, allLogs.length - 1);
        trimDisplayedLogs();
    }

    // Throttle stats update
    scheduleStatsUpdate();
}

// Append a single log element to the DOM (no full re-render)
function appendLogToDOM(log, index) {
    const el = document.getElementById('logsList');

    // Remove "No logs yet" placeholder if present
    const placeholder = el.querySelector('[data-placeholder]');
    if (placeholder) placeholder.remove();

    const div = document.createElement('div');
    div.className = `log-entry ${log.level?.toLowerCase() || 'info'}`;
    div.onclick = () => selectLog(index);

    div.innerHTML = `
        <div class="log-time">
            ${log.timestamp ? new Date(log.timestamp).toLocaleTimeString() : ''}
        </div>
        <span class="log-level ${log.level}">
            ${log.level || 'INFO'}
        </span>
        <div>${escapeHtml(log.message || '')}</div>
    `;

    el.appendChild(div);
    autoScroll();
}

// Keep displayed logs capped for performance
function trimDisplayedLogs() {
    const el = document.getElementById('logsList');
    while (el.children.length > MAX_DISPLAY_LOGS) {
        el.removeChild(el.firstChild);
    }
}

// Throttled stats update
let statsTimeout = null;
function scheduleStatsUpdate() {
    if (statsTimeout) return;
    statsTimeout = setTimeout(() => {
        updateStats();
        statsTimeout = null;
    }, 250);
}

// =========================
// FILTER
// =========================
function filterLogs() {
    const filter = document.getElementById('levelFilter')?.value || '';
    currentFilter = filter;
    applyFilter();
    fullRender();
}

function applyFilter() {
    filteredLogs = currentFilter
        ? allLogs.filter(l => l.level === currentFilter)
        : [...allLogs];
}

// Full re-render (only on filter change or resume)
function fullRender() {
    const el = document.getElementById('logsList');

    if (!filteredLogs.length) {
        el.innerHTML = `<div data-placeholder style="padding:20px;color:#888">No logs yet...</div>`;
        return;
    }

    // Only show the last MAX_DISPLAY_LOGS entries
    const logsToShow = filteredLogs.slice(-MAX_DISPLAY_LOGS);

    // Build all DOM elements in a document fragment (single reflow)
    const fragment = document.createDocumentFragment();

    logsToShow.forEach(log => {
        const index = allLogs.indexOf(log);
        const div = document.createElement('div');
        div.className = `log-entry ${log.level?.toLowerCase() || 'info'}`;
        div.onclick = () => selectLog(index);

        div.innerHTML = `
            <div class="log-time">
                ${log.timestamp ? new Date(log.timestamp).toLocaleTimeString() : ''}
            </div>
            <span class="log-level ${log.level}">
                ${log.level || 'INFO'}
            </span>
            <div>${escapeHtml(log.message || '')}</div>
        `;

        fragment.appendChild(div);
    });

    el.innerHTML = '';
    el.appendChild(fragment);
    autoScroll();
    updateStats();
}

// =========================
// DETAILS PANEL
// =========================
function selectLog(index) {
    selectedLogIndex = index;
    const log = allLogs[index];

    // Store values for copy buttons (avoids inline JS quoting issues)
    const msgKey  = "cp_" + (++_copyIdx); _copyStore[msgKey]  = log.message      || "";
    const codeKey = "cp_" + (++_copyIdx); _copyStore[codeKey] = log.code_snippet || "";

    const codeSnippetHtml = log.code_snippet
        ? `
        <div class="detail-section">
            <div class="detail-label">Code at Error Line</div>
            <div class="copy-wrap">
                <div class="detail-value" style="background:#0f172a;color:#22c55e;font-family:monospace;">${escapeHtml(log.code_snippet)}</div>
                <button class="copy-btn" onclick="copyStored('${codeKey}',this)">&#128203; Copy</button>
            </div>
        </div>
        `
        : '';

    document.getElementById('detailsContent').innerHTML = `
        <div class="detail-section">
            <div class="detail-label">Message</div>
            <div class="copy-wrap">
                <div class="detail-value">${escapeHtml(log.message)}</div>
                <button class="copy-btn" onclick="copyStored('${msgKey}',this)">&#128203; Copy</button>
            </div>
        </div>

        <div class="detail-section">
            <div class="detail-label">File</div>
            <div class="detail-value">${log.file || "Unknown"}</div>
        </div>

        <div class="detail-section">
            <div class="detail-label">Line</div>
            <div class="detail-value">${log.line || "N/A"}</div>
        </div>

        ${codeSnippetHtml}

        <div class="analyse-section">
            <button class="btn-analyse" onclick="analyzeLog(${index})">
                🤖 Analyze & Fix
            </button>
            <div id="analysisResult"></div>
        </div>
    `;
}

// =========================
// AI ANALYSIS
// =========================
async function analyzeLog(index) {
    const log = allLogs[index];
    const el = document.getElementById("analysisResult");

    el.innerHTML = "🔄 Analyzing...";

    try {
        const res = await fetch(`${API_URL}/analyze`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                log_message: log.message,
                log_level: log.level,
                file_info: {
                    file: log.file,
                    file_path: log.file_path || log.file,
                    line: log.line,
                    code_snippet: log.code_snippet
                }
            })
        });

        const data = await res.json();
        const tokenUsage = data.token_usage || null;

        // The backend returns { analysis: "<json string>" }
        let analysisText = data.analysis || "";
        let parsed;

        // Try parsing as JSON (backend returns JSON string)
        try {
            parsed = typeof analysisText === 'string' ? JSON.parse(analysisText) : analysisText;
        } catch {
            // Fallback: treat as plain text
            parsed = {
                root_cause: analysisText || "Not available",
                fix: "Not available",
                code_block: ""
            };
        }

        const rootCause = parsed.root_cause || "Not available";
        const fix = parsed.fix || "Not available";
        const codeBlock = parsed.code_block || parsed.fixed_code || "";
        const originalCode = parsed.code_snippet || log.code_snippet || "";

        // Store for applyFix to reference safely
        lastAnalysisResult = { parsed, log };

        // Store code values for copy buttons
        const fixedKey = "cp_" + (++_copyIdx); _copyStore[fixedKey] = codeBlock;

        // ── Healthy log (INFO/WARNING) ──────────────────────────────────────
        if (parsed.status === "healthy") {
            const summary     = escapeHtml(parsed.summary || "No issues observed.");
            const suggestions = (parsed.suggestions || []).map(s =>
                `<li style="margin-bottom:6px">${escapeHtml(s)}</li>`
            ).join("");
            const improvedCode = codeBlock && codeBlock !== "# fix not generated"
                ? `<b style="color:#60a5fa">💡 Suggested Improvement:</b>
                   <pre style="background:#0f172a;padding:12px;border-radius:6px;overflow:auto;border-left:3px solid #60a5fa;margin-top:6px">${escapeHtml(codeBlock)}</pre>`
                : "";

            el.innerHTML = `
                <div class="analysis-result" style="border-left:4px solid #10b981">
                    <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px">
                        <span style="font-size:18px">✅</span>
                        <b style="color:#10b981">No Issues Detected</b>
                    </div>
                    <div style="color:#d1fae5;margin-bottom:12px">${summary}</div>
                    ${suggestions ? `
                    <b style="color:#9ca3af;font-size:11px;text-transform:uppercase;letter-spacing:.5px">💡 Suggestions to improve this code:</b>
                    <ul style="margin-top:8px;padding-left:18px;color:#e5e7eb;font-size:13px">${suggestions}</ul>
                    ` : ""}
                    ${improvedCode}
                </div>`;
            return;
        }

        // ── Error log ───────────────────────────────────────────────────────
        el.innerHTML = `
            <div class="analysis-result">

                ${originalCode ? `
                <b>Original Code (Line ${log.line}):</b>
                <pre style="background:#1f2937;padding:12px;border-radius:6px;overflow:auto;border-left:3px solid #ef4444;">
${escapeHtml(originalCode)}
                </pre>
                ` : ''}

                <b>Root Cause:</b><br>
                ${escapeHtml(rootCause)}<br><br>

                <b>Fix:</b><br>
                ${escapeHtml(fix)}<br><br>

                <b>Fixed Code:</b>
                <div class="copy-wrap">
                <pre style="background:#0f172a;padding:12px;border-radius:6px;overflow:auto;border-left:3px solid #22c55e;">
${escapeHtml(codeBlock)}
                </pre>
                <button class="copy-btn" onclick="copyStored('${fixedKey}',this)">&#128203; Copy</button>
                </div>

                <button onclick="applyFix()">
                    ⚡ Apply Fix
                </button>
                ${tokenBadgeHtml(tokenUsage)}
            </div>
        `;

    } catch (err) {
        el.innerHTML = `<div style="color:red;">❌ Failed: ${err.message}</div>`;
    }
}

// =========================
// DIFF HIGHLIGHT
// =========================
function highlightDiff(diff) {
    if (!diff) return "No diff available";

    return diff.split('\n').map(line => {
        if (line.startsWith('+')) {
            return `<span style="color:#22c55e;">${escapeHtml(line)}</span>`;
        }
        if (line.startsWith('-')) {
            return `<span style="color:#ef4444;">${escapeHtml(line)}</span>`;
        }
        return `<span>${escapeHtml(line)}</span>`;
    }).join('\n');
}

// =========================
// PARSE AI OUTPUT
// =========================
function parseAI(text) {
    return {
        root: extract(text, "ROOT_CAUSE"),
        fix: extract(text, "FIX"),
        diff: extract(text, "CODE_DIFF")
    };
}

function extract(text, key) {
    const regex = new RegExp(`${key}:([\\s\\S]*?)(?=\\n[A-Z_]+:|$)`);
    const match = text.match(regex);
    return match ? match[1].trim() : "Not available";
}

// =========================
// APPLY FIX (REAL BACKEND CALL)
// =========================
async function applyFix() {
    if (!lastAnalysisResult) {
        showToast("❌ No analysis result available");
        return;
    }

    const { parsed, log } = lastAnalysisResult;
    const changes = parsed.changes || [];
    const file_path = parsed.file_path || log.file_path || '';
    const line = parsed.line || log.line;

    if (!changes.length) {
        showToast("❌ No changes to apply");
        return;
    }

    if (!file_path) {
        showToast("❌ No file path available");
        return;
    }

    try {
        const res = await fetch(`${API_URL}/apply-fix`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ changes, file_path, line })
        });

        const data = await res.json();
        if (data.status === "success") {
            showToast("✅ " + data.message);
        } else {
            showToast("❌ Failed: " + data.message);
        }
    } catch (e) {
        showToast("❌ Failed to apply fix: " + e.message);
    }
}

// =========================
// UTILS
// =========================
function updateStats() {
    const total = allLogs.length;
    const info = allLogs.filter(l => l.level === 'INFO').length;
    const warn = allLogs.filter(l => l.level === 'WARNING').length;
    const error = allLogs.filter(l => l.level === 'ERROR').length;

    document.getElementById('totalLogs').textContent = total;
    document.getElementById('infoLogs').textContent = info;
    document.getElementById('warningLogs').textContent = warn;
    document.getElementById('errorLogs').textContent = error;
}

function autoScroll() {
    const checkbox = document.getElementById('autoScroll');
    if (!checkbox || !checkbox.checked) return;

    const el = document.getElementById('logsList');
    requestAnimationFrame(() => {
        el.scrollTop = el.scrollHeight;
    });
}

function showToast(msg) {
    const t = document.createElement("div");
    t.className = "toast";
    t.innerText = msg;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 3000);
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

async function clearLogs() {
    try {
        await fetch(`${API_URL}/logs`, { method: 'DELETE' });

        allLogs = [];
        filteredLogs = [];
        selectedLogIndex = null;

        document.getElementById('logsList').innerHTML = '';
        document.getElementById('detailsContent').innerHTML = 'Logs cleared';

        updateStats();

        showToast("Logs cleared");
    } catch (e) {
        showToast("Failed to clear logs");
    }
}

// =========================
// TOKEN USAGE
// =========================
async function loadTokenUsage() {
    try {
        const res  = await fetch(`${API_URL}/token-usage`);
        const data = await res.json();
        renderTokenUsage(data);
        updateTokenWidget(data);
    } catch (e) {
        showToast("❌ Failed to load token usage");
    }
}

function updateTokenWidget(data) {
    const el = (id) => document.getElementById(id);
    if (el("twCalls"))  el("twCalls").textContent  = data.total_calls  || 0;
    if (el("twTokens")) el("twTokens").textContent = (data.total_tokens || 0).toLocaleString();
    if (el("twCost"))   el("twCost").textContent   = "$" + (data.total_cost_usd || 0).toFixed(6);
}

function renderTokenUsage(data) {
    const el = (id) => document.getElementById(id);
    if (!el("tvCalls")) return;

    el("tvCalls").textContent  = data.total_calls || 0;
    el("tvTokens").textContent = (data.total_tokens || 0).toLocaleString();
    el("tvPrompt").textContent = (data.total_prompt_tokens || 0).toLocaleString();
    el("tvCost").textContent   = "$" + (data.total_cost_usd || 0).toFixed(6);

    // Source breakdown cards
    const grid = el("tvSourceGrid");
    if (grid) {
        grid.innerHTML = Object.entries(data.by_source || {}).map(([src, s]) => `
            <div class="token-source-card">
                <h3>${src === "analyze" ? "🔍 Analyze & Fix" : "🤖 Chat Assistant"}</h3>
                <div class="token-source-row"><span>API Calls</span><span>${s.calls}</span></div>
                <div class="token-source-row"><span>Prompt Tokens</span><span>${s.prompt_tokens.toLocaleString()}</span></div>
                <div class="token-source-row"><span>Completion Tokens</span><span>${s.completion_tokens.toLocaleString()}</span></div>
                <div class="token-source-row"><span>Total Tokens</span><span>${s.total_tokens.toLocaleString()}</span></div>
                <div class="token-source-row"><span>Cost</span><span style="color:#10b981">$${s.cost_usd.toFixed(6)}</span></div>
            </div>`
        ).join("");
    }

    // Recent calls table
    const tbody = el("tvRecentBody");
    if (tbody) {
        const recent = (data.recent || []).slice().reverse();
        tbody.innerHTML = recent.map(r => `
            <tr>
                <td style="color:#6b7280">${new Date(r.timestamp).toLocaleTimeString()}</td>
                <td><span class="source-pill ${r.source}">${r.source}</span></td>
                <td>${r.prompt_tokens.toLocaleString()}</td>
                <td>${r.completion_tokens.toLocaleString()}</td>
                <td style="color:#a78bfa">${r.total_tokens.toLocaleString()}</td>
                <td style="color:#10b981">$${r.cost_usd.toFixed(6)}</td>
            </tr>`
        ).join("");
    }
}

async function resetTokenUsage() {
    await fetch(`${API_URL}/token-usage`, { method: "DELETE" });
    loadTokenUsage();
    showToast("🗑 Token usage reset");
}

function tokenBadgeHtml(usage) {
    if (!usage || !usage.total_tokens) return "";
    return `<div class="token-badge">
        📊 <span class="tb-tokens">${usage.total_tokens.toLocaleString()} tokens</span>
        &nbsp;·&nbsp;
        <span class="tb-cost">$${usage.cost_usd.toFixed(6)}</span>
    </div>`;
}

// Poll sidebar widget every 10s
setInterval(async () => {
    try {
        const res  = await fetch(`${API_URL}/token-usage`);
        const data = await res.json();
        updateTokenWidget(data);
    } catch {}
}, 10000);

// Load on startup
document.addEventListener("DOMContentLoaded", () => {
    loadTokenUsage();
});

// =========================
// ANALYTICS
// =========================
let analyticsCharts = {};

// =========================
// CHAT STATE
// =========================
let chatHistory = [];
let chatTyping  = false;

function showView(view) {
    const logsPanel     = document.querySelector(".logs-panel");
    const detailsPanel  = document.querySelector(".details-panel");
    const analyticsView = document.getElementById("analyticsView");
    const chatView      = document.getElementById("chatView");
    const tokensView    = document.getElementById("tokensView");
    const statsBar      = document.querySelector(".stats");
    const header        = document.querySelector(".header h2");
    const headerControls = document.getElementById("headerControls");

    // reset all
    logsPanel.style.display     = "flex";
    detailsPanel.style.display  = "block";
    analyticsView.style.display = "none";
    chatView.style.display      = "none";
    tokensView.style.display    = "none";
    statsBar.style.display      = "grid";
    if (headerControls) headerControls.style.display = "flex";

    // Active nav highlight
    document.querySelectorAll(".menu-item[data-view]").forEach(el => {
        el.classList.toggle("active", el.dataset.view === view);
    });

    if (view === "logs") {
        header.textContent = "Real-time Logs";
    }

    if (view === "analytics") {
        logsPanel.style.display     = "none";
        detailsPanel.style.display  = "none";
        analyticsView.style.display = "block";
        statsBar.style.display      = "none";
        if (headerControls) headerControls.style.display = "none";
        header.textContent          = "Analytics";
        loadAnalytics();
    }

    if (view === "chat") {
        logsPanel.style.display    = "none";
        detailsPanel.style.display = "none";
        chatView.style.display     = "flex";
        statsBar.style.display     = "none";
        if (headerControls) headerControls.style.display = "none";
        header.textContent         = "";
        if (chatHistory.length === 0) showWelcomeMessage();
    }

    if (view === "tokens") {
        logsPanel.style.display    = "none";
        detailsPanel.style.display = "none";
        tokensView.style.display   = "block";
        statsBar.style.display     = "none";
        if (headerControls) headerControls.style.display = "none";
        header.textContent         = "Token Usage & Cost";
        loadTokenUsage();
    }
}

// =========================
// CHAT
// =========================
function showWelcomeMessage() {
    appendBotBubble(
        "👋 Hi! I'm your **Log Assistant**. I have full access to your live logs and indexed codebase.\n\n" +
        "Try asking me:\n" +
        "- *Summarize errors from the last 12 hours*\n" +
        "- *Analyze and fix the latest payment error*\n" +
        "- *What does error 400 mean in our code?*\n" +
        "- *Fix the ZeroDivisionError in product report*"
    );
}

function useSuggestion(el) {
    const input = document.getElementById("chatInput");
    input.value = el.textContent.trim();
    document.getElementById("chatSuggestions").style.display = "none";
    sendChat();
}

async function sendChat() {
    const input = document.getElementById("chatInput");
    const msg   = input.value.trim();
    if (!msg || chatTyping) return;

    input.value = "";
    input.style.height = "auto";
    document.getElementById("chatSuggestions").style.display = "none";

    appendUserBubble(msg);
    chatHistory.push({ role: "user", content: msg });

    showTyping();
    chatTyping = true;
    document.getElementById("chatSendBtn").disabled = true;

    try {
        const res  = await fetch(`${API_URL}/chat`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ message: msg, history: chatHistory.slice(-10) })
        });
        const data      = await res.json();
        const reply     = data.reply         || "Sorry, I couldn't get a response.";
        const fixList   = data.fix_data_list || (data.fix_data ? [data.fix_data] : []);
        const chatTokenUsage = data.token_usage || null;

        removeTyping();
        appendBotBubble(reply, fixList, chatTokenUsage);
        chatHistory.push({ role: "assistant", content: reply });
        updateTokenWidget(await (await fetch(`${API_URL}/token-usage`)).json());
    } catch (e) {
        removeTyping();
        appendBotBubble("❌ Failed to reach the assistant. Please try again.");
    } finally {
        chatTyping = false;
        document.getElementById("chatSendBtn").disabled = false;
    }
}

function appendUserBubble(text) {
    const wrap = document.createElement("div");
    wrap.className = "chat-bubble-wrap user";
    wrap.innerHTML = `
        <div>
            <div class="bubble user">${escapeHtml(text)}</div>
            <div class="bubble-time" style="text-align:right">${timeNow()}</div>
        </div>
        <div class="bubble-avatar user">👤</div>`;
    chatContainer().appendChild(wrap);
    scrollChat();
}

function appendBotBubble(text, fixList, tokenUsage) {
    const wrap = document.createElement("div");
    wrap.className = "chat-bubble-wrap";

    const validFixes = (fixList || []).filter(f =>
        f && f.status !== "fallback" && f.status !== "skipped" &&
        (f.root_cause || f.changes?.length)
    );
    const fixCardsHtml = validFixes.map(f => renderFixCard(f)).join("");
    const badge        = tokenUsage ? tokenBadgeHtml(tokenUsage) : "";

    wrap.innerHTML = `
        <div class="bubble-avatar bot">💬</div>
        <div style="flex:1;min-width:0;">
            <div class="bubble bot">${renderMarkdown(text)}${fixCardsHtml}</div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <div class="bubble-time">${timeNow()}</div>
                ${badge}
            </div>
        </div>`;

    validFixes.forEach((fix, i) => {
        const btns = wrap.querySelectorAll(".btn-apply-fix");
        if (btns[i]) {
            btns[i].addEventListener("click", () => applyChatFix(fix, btns[i]));
        }
    });

    chatContainer().appendChild(wrap);
    scrollChat();
}

function renderFixCard(fix) {
    const file        = escapeHtml(fix.file        || "Unknown");
    const filePath    = escapeHtml(fix.file_path   || "");
    const line        = escapeHtml(String(fix.line || "?"));
    const rootCause   = escapeHtml(fix.root_cause  || "Not available");
    const fixSteps    = escapeHtml(fix.fix         || "Not available");
    const buggyCode   = escapeHtml(fix.code_snippet || (fix.changes?.[0]?.original) || "");
    const fixedCode   = escapeHtml(fix.code_block  || (fix.changes?.[0]?.fixed)    || "");

    return `
    <div class="chat-fix-card">
        <div class="fix-card-header">
            <span>🔧 Code Fix Analysis</span>
            <span class="fix-card-badge">AUTO-FIX READY</span>
        </div>
        <div class="fix-card-body">
            <div class="fix-card-row">
                <span class="fix-card-label">File</span>
                <span class="fix-card-value" style="font-family:monospace;color:#60a5fa">${file}</span>
            </div>
            <div class="fix-card-row">
                <span class="fix-card-label">Line</span>
                <span class="fix-card-line">${line}</span>
            </div>
            <div class="fix-card-row">
                <span class="fix-card-label">Root Cause</span>
                <span class="fix-card-value">${rootCause}</span>
            </div>
            <div class="fix-card-row">
                <span class="fix-card-label">Fix</span>
                <span class="fix-card-value">${fixSteps}</span>
            </div>
            ${buggyCode ? `
            <div class="fix-card-label" style="margin-bottom:4px">Buggy Code</div>
            <div class="copy-wrap"><div class="fix-code-block buggy">${buggyCode}</div><button class="copy-btn" onclick="copyPlain(this,${JSON.stringify(fix.code_snippet || fix.changes?.[0]?.original || '')})">Copy</button></div>
            ` : ""}
            ${fixedCode ? `
            <div class="fix-card-label" style="margin-bottom:4px">Fixed Code</div>
            <div class="copy-wrap"><div class="fix-code-block fixed">${fixedCode}</div><button class="copy-btn" onclick="copyPlain(this,${JSON.stringify(fix.code_block || fix.changes?.[0]?.fixed || '')})">Copy</button></div>
            ` : ""}
        </div>
        <div class="fix-card-footer">
            <button class="btn-apply-fix">⚡ Apply Fix to ${file}</button>
            <span class="fix-status-msg" id="fixStatus_${line}"></span>
        </div>
    </div>`;
}

async function applyChatFix(fix, btn) {
    const changes   = fix.changes   || [];
    const file_path = fix.file_path || "";
    const line      = fix.line      || null;
    const statusEl  = btn.parentElement.querySelector(".fix-status-msg");

    if (!changes.length) {
        if (statusEl) statusEl.textContent = "❌ No changes to apply";
        return;
    }
    if (!file_path) {
        if (statusEl) statusEl.textContent = "❌ No file path available";
        return;
    }

    btn.disabled = true;
    if (statusEl) statusEl.textContent = "Applying...";

    try {
        const res  = await fetch(`${API_URL}/apply-fix`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ changes, file_path, line })
        });
        const data = await res.json();
        if (data.status === "success") {
            btn.textContent = "✅ Fix Applied";
            btn.style.background = "#374151";
            if (statusEl) statusEl.textContent = data.message;
            showToast("✅ " + data.message);
        } else {
            btn.disabled = false;
            if (statusEl) statusEl.textContent = "❌ " + data.message;
            showToast("❌ " + data.message);
        }
    } catch (e) {
        btn.disabled = false;
        if (statusEl) statusEl.textContent = "❌ Network error";
        showToast("❌ Failed to apply fix: " + e.message);
    }
}

function showTyping() {
    const wrap = document.createElement("div");
    wrap.className = "chat-bubble-wrap";
    wrap.id = "typingIndicator";
    wrap.innerHTML = `
        <div class="bubble-avatar bot">🤖</div>
        <div class="bubble bot">
            <div class="typing-indicator"><span></span><span></span><span></span></div>
        </div>`;
    chatContainer().appendChild(wrap);
    scrollChat();
}

function removeTyping() {
    const el = document.getElementById("typingIndicator");
    if (el) el.remove();
}

function clearChat() {
    chatHistory = [];
    chatContainer().innerHTML = "";
    document.getElementById("chatSuggestions").style.display = "flex";
    showWelcomeMessage();
}

function chatContainer() { return document.getElementById("chatMessages"); }

function scrollChat() {
    const el = chatContainer();
    requestAnimationFrame(() => { el.scrollTop = el.scrollHeight; });
}

function timeNow() {
    return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

// Store for copy button content (avoids btoa encoding issues)
const _copyStore = {};
let _copyIdx = 0;

function renderMarkdown(text) {
    let h = escapeHtml(text);
    // code blocks — wrap with always-visible copy button
    h = h.replace(/```([\s\S]*?)```/g, (_, c) => {
        const code = c.trim();
        const key  = "cp_" + (++_copyIdx);
        _copyStore[key] = code;
        return `<div class="copy-wrap"><pre><code>${escapeHtml(code)}</code></pre><button class="copy-btn" onclick="copyStored('${key}',this)">📋 Copy</button></div>`;
    });
    h = h.replace(/`([^`]+)`/g, (_, c) => `<code>${c}</code>`);
    h = h.replace(/\*\*([^*]+)\*\*/g, (_, c) => `<strong>${c}</strong>`);
    h = h.replace(/\*([^*\n]+)\*/g, (_, c) => `<em>${c}</em>`);
    h = h.replace(/^- (.+)$/gm, (_, c) => `<li>${c}</li>`);
    h = h.replace(/(<li>[\s\S]*?<\/li>)/g, s => `<ul>${s}</ul>`);
    h = h.replace(/\n/g, "<br>");
    return h;
}

function copyStored(key, btn) {
    const text = _copyStore[key] || "";
    navigator.clipboard.writeText(text).then(() => {
        btn.textContent = "✓ Copied!";
        btn.classList.add("copied");
        setTimeout(() => { btn.innerHTML = "📋 Copy"; btn.classList.remove("copied"); }, 2000);
    }).catch(() => showToast("❌ Copy failed"));
}

function copyText(btn, b64) {
    try {
        const text = decodeURIComponent(escape(atob(b64)));
        navigator.clipboard.writeText(text).then(() => {
            btn.textContent = "✓ Copied!";
            btn.classList.add("copied");
            setTimeout(() => { btn.innerHTML = "📋 Copy"; btn.classList.remove("copied"); }, 2000);
        });
    } catch {
        showToast("❌ Copy failed");
    }
}

function copyPlain(btn, text) {
    navigator.clipboard.writeText(text || "").then(() => {
        btn.textContent = "✓ Copied!";
        btn.classList.add("copied");
        setTimeout(() => { btn.innerHTML = "📋 Copy"; btn.classList.remove("copied"); }, 2000);
    }).catch(() => showToast("❌ Copy failed"));
}

document.addEventListener("DOMContentLoaded", () => {
    const input = document.getElementById("chatInput");
    if (!input) return;
    input.addEventListener("input", () => {
        input.style.height = "auto";
        input.style.height = Math.min(input.scrollHeight, 120) + "px";
    });
    input.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); }
    });
});

async function loadAnalytics() {
    try {
        const res  = await fetch(`${API_URL}/analytics`);
        const data = await res.json();
        renderAnalytics(data);
    } catch (e) {
        showToast("❌ Failed to load analytics");
    }
}

function renderAnalytics(data) {
    const { labels, error_pct, throughput, log_count, error_count,
            warning_count, info_count, level_distribution, top_errors, total_logs } = data;

    // Summary cards
    const totalErrors = error_count.reduce((a, b) => a + b, 0);
    const totalWarns  = warning_count.reduce((a, b) => a + b, 0);
    const avgErrPct   = error_pct.length
        ? (error_pct.reduce((a, b) => a + b, 0) / error_pct.length).toFixed(1)
        : 0;

    document.getElementById("aTotalLogs").textContent  = total_logs;
    document.getElementById("aErrorCount").textContent = totalErrors;
    document.getElementById("aWarnCount").textContent  = totalWarns;
    document.getElementById("aErrorPct").textContent   = avgErrPct + "%";

    // Chart defaults
    const gridColor  = "rgba(255,255,255,0.06)";
    const tickColor  = "#6b7280";
    const baseScales = {
        x: { ticks: { color: tickColor, maxTicksLimit: 8 }, grid: { color: gridColor } },
        y: { ticks: { color: tickColor }, grid: { color: gridColor } }
    };

    function makeChart(id, type, datasets, extraOptions = {}) {
        if (analyticsCharts[id]) analyticsCharts[id].destroy();
        const ctx = document.getElementById(id).getContext("2d");
        analyticsCharts[id] = new Chart(ctx, {
            type,
            data: { labels, datasets },
            options: {
                responsive: true,
                plugins: { legend: { labels: { color: "#9ca3af", boxWidth: 12 } } },
                scales: type !== "doughnut" ? baseScales : undefined,
                ...extraOptions
            }
        });
    }

    // 1. Error % over time
    makeChart("chartErrorPct", "line", [{
        label: "Error %",
        data: error_pct,
        borderColor: "#ef4444",
        backgroundColor: "rgba(239,68,68,0.15)",
        fill: true, tension: 0.4, pointRadius: 3
    }]);

    // 2. Throughput (logs/min)
    makeChart("chartThroughput", "bar", [{
        label: "Logs/min",
        data: throughput,
        backgroundColor: "rgba(59,130,246,0.7)",
        borderColor: "#3b82f6",
        borderWidth: 1
    }]);

    // 3. Log count over time (stacked)
    makeChart("chartLogCount", "line", [
        { label: "INFO",    data: info_count,    borderColor: "#60a5fa", backgroundColor: "rgba(96,165,250,0.1)",  fill: true, tension: 0.4, pointRadius: 2 },
        { label: "WARNING", data: warning_count, borderColor: "#f59e0b", backgroundColor: "rgba(245,158,11,0.1)", fill: true, tension: 0.4, pointRadius: 2 },
        { label: "ERROR",   data: error_count,   borderColor: "#ef4444", backgroundColor: "rgba(239,68,68,0.1)",  fill: true, tension: 0.4, pointRadius: 2 }
    ]);

    // 4. Error count over time
    makeChart("chartErrorCount", "bar", [{
        label: "Errors",
        data: error_count,
        backgroundColor: "rgba(239,68,68,0.7)",
        borderColor: "#ef4444",
        borderWidth: 1
    }]);

    // 5. Level distribution doughnut
    if (analyticsCharts["chartLevelDist"]) analyticsCharts["chartLevelDist"].destroy();
    const ctxDist = document.getElementById("chartLevelDist").getContext("2d");
    analyticsCharts["chartLevelDist"] = new Chart(ctxDist, {
        type: "doughnut",
        data: {
            labels: ["INFO", "WARNING", "ERROR"],
            datasets: [{
                data: [level_distribution.INFO, level_distribution.WARNING, level_distribution.ERROR],
                backgroundColor: ["#3b82f6", "#f59e0b", "#ef4444"],
                borderWidth: 0
            }]
        },
        options: {
            responsive: true,
            plugins: {
                legend: { position: "bottom", labels: { color: "#9ca3af", boxWidth: 12 } }
            }
        }
    });

    // 6. Top errors list
    const ul = document.getElementById("topErrorsList");
    if (!top_errors.length) {
        ul.innerHTML = `<li><span style="color:#6b7280">No errors recorded</span></li>`;
    } else {
        ul.innerHTML = top_errors.map(e =>
            `<li><span>${escapeHtml(e.message)}</span><span>${e.count}x</span></li>`
        ).join("");
    }
}

// expose to HTML
window.showView = showView;

// =========================
// EXPORTS
// =========================
window.startLogs = startLogs;
window.stopLogs = stopLogs;
window.togglePause = togglePause;
window.selectLog = selectLog;
window.analyzeLog = analyzeLog;
window.applyFix = applyFix;
window.filterLogs = filterLogs;
window.clearLogs = clearLogs;
window.loadAnalytics = loadAnalytics;
window.sendChat = sendChat;
window.clearChat = clearChat;
window.useSuggestion = useSuggestion;
window.applyChatFix = applyChatFix;
window.loadTokenUsage = loadTokenUsage;
window.resetTokenUsage = resetTokenUsage;
window.copyText = copyText;
window.copyPlain = copyPlain;
window.copyStored = copyStored;