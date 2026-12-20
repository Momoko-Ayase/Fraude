(function () {
  "use strict";

  const Core = window.FraudeCore;
  if (!Core) {
    console.error("Fraude: core script failed to load.");
    return;
  }

  const STORAGE_KEY = "fraude.web.conversations.v1";
  const SETTINGS_KEY = "fraude.web.settings.v1";
  const MOBILE_QUERY = "(max-width: 900px)";
  const TIME_SCALE = readTimeScale();

  const DEFAULT_SETTINGS = Object.freeze({
    modelId: "fraude-sorrynet-6",
    effort: "medium",
    thinking: true,
  });

  const els = {
    app: document.getElementById("app"),
    sidebar: document.getElementById("sidebar"),
    sidebarBackdrop: document.getElementById("sidebar-backdrop"),
    sidebarToggle: document.getElementById("sidebar-toggle"),
    sidebarClose: document.getElementById("sidebar-close"),
    newChat: document.getElementById("new-chat"),
    newChatTop: document.getElementById("new-chat-top"),
    recentList: document.getElementById("recent-list"),
    main: document.getElementById("main"),
    stage: document.getElementById("stage"),
    homeView: document.getElementById("home-view"),
    threadView: document.getElementById("thread-view"),
    greeting: document.getElementById("greeting"),
    suggestions: document.getElementById("suggestions"),
    modelSelect: document.getElementById("model-select"),
    effortControl: document.getElementById("effort-control"),
    effortSelect: document.getElementById("effort-select"),
    thinkingToggle: document.getElementById("thinking-toggle"),
    thinkingLabel: document.getElementById("thinking-label"),
    effortHint: document.getElementById("effort-hint"),
    composer: document.getElementById("composer"),
    input: document.getElementById("composer-input"),
    sendBtn: document.getElementById("send-btn"),
    toast: document.getElementById("toast"),
    toastMessage: document.getElementById("toast-message"),
    toastAction: document.getElementById("toast-action"),
    liveStatus: document.getElementById("live-status"),
  };

  const mobileMedia =
    typeof window.matchMedia === "function"
      ? window.matchMedia(MOBILE_QUERY)
      : null;

  const state = {
    conversations: loadConversations(),
    activeId: null,
    settings: loadSettings(),
  };

  /** @type {Map<string, AbortController>} */
  const activeGenerations = new Map();

  let sidebarReturnFocus = null;
  let lastDeleted = null;
  let toastTimer = 0;
  let toastActionCallback = null;
  let announceTimer = 0;
  let storageWarningShown = false;

  // ------------------------------------------------------------------ utils

  function isMobile() {
    return mobileMedia ? mobileMedia.matches : window.innerWidth <= 900;
  }

  function isFiniteNumber(value) {
    return typeof value === "number" && Number.isFinite(value);
  }

  function nonNegativeNumber(value, fallback) {
    return isFiniteNumber(value) && value >= 0 ? value : fallback;
  }

  function nonNegativeInteger(value) {
    if (!isFiniteNumber(value) || value < 0) return 0;
    return Math.floor(value);
  }

  function isValidId(value) {
    return (
      typeof value === "string" &&
      value.length <= 64 &&
      /^[a-z]+_[a-z0-9]+$/i.test(value)
    );
  }

  function makeId(prefix) {
    let hex = "";
    try {
      const bytes = new Uint8Array(8);
      window.crypto.getRandomValues(bytes);
      hex = Array.from(bytes, function (byte) {
        return byte.toString(16).padStart(2, "0");
      }).join("");
    } catch (error) {
      hex =
        Date.now().toString(16) +
        Math.random().toString(16).slice(2, 10).padEnd(8, "0");
    }
    return prefix + "_" + hex;
  }

  const HTML_ESCAPES = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  };

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, function (character) {
      return HTML_ESCAPES[character];
    });
  }

  function paragraphs(text) {
    return String(text)
      .split("\n\n")
      .map(function (part) {
        return "<p>" + escapeHtml(part) + "</p>";
      })
      .join("");
  }

  function makeTitle(text) {
    const clean = String(text).replace(/\s+/g, " ").trim();
    if (!clean) return "New chat";
    const characters = Array.from(clean);
    return characters.length > 42
      ? characters.slice(0, 41).join("") + "…"
      : clean;
  }

  function titleFromMessages(messages) {
    for (const message of messages) {
      if (message.role === "user" && message.text.trim()) {
        return makeTitle(message.text);
      }
    }
    return "New chat";
  }

  function formatDuration(seconds) {
    const value = nonNegativeNumber(seconds, 0);
    if (value < 9.95) return value.toFixed(1) + "s";
    const total = Math.round(value);
    if (total < 60) return total + "s";
    const minutes = Math.floor(total / 60);
    const remainder = total % 60;
    return remainder === 0 ? minutes + "m" : minutes + "m " + remainder + "s";
  }

  function formatExactDuration(seconds) {
    const value = nonNegativeNumber(seconds, 0);
    if (value < 59.995) return value.toFixed(2) + "s";
    return formatDuration(value) + " (" + value.toFixed(1) + "s)";
  }

  function readTimeScale() {
    try {
      const params = new URLSearchParams(window.location.search);
      let raw = params.get("time_scale");
      if (raw === null) raw = params.get("timeScale");
      if (raw === null || raw.trim() === "") return 1;
      const value = Number(raw);
      return Number.isFinite(value) && value >= 0 ? value : 1;
    } catch (error) {
      return 1;
    }
  }

  // ---------------------------------------------------------------- storage

  function loadConversations() {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) return [];
      const conversations = [];
      for (const item of parsed) {
        const normalized = normalizeConversation(item);
        if (normalized) conversations.push(normalized);
      }
      return conversations;
    } catch (error) {
      return [];
    }
  }

  function normalizeConversation(item) {
    if (!item || typeof item !== "object" || !isValidId(item.id)) return null;
    if (!Array.isArray(item.messages)) return null;
    const messages = [];
    for (const rawMessage of item.messages) {
      const normalized = normalizeMessage(rawMessage);
      if (normalized) messages.push(normalized);
    }
    if (!messages.length) return null;

    const createdAt = isFiniteNumber(item.createdAt)
      ? item.createdAt
      : Date.now();
    const updatedAt = isFiniteNumber(item.updatedAt)
      ? item.updatedAt
      : createdAt;
    let title = "New chat";
    if (typeof item.title === "string" && item.title.trim()) {
      title = makeTitle(item.title);
    } else {
      title = titleFromMessages(messages);
    }
    return {
      id: item.id,
      title: title,
      createdAt: createdAt,
      updatedAt: updatedAt,
      messages: messages,
    };
  }

  function normalizeMessage(raw) {
    if (!raw || typeof raw !== "object") return null;
    const createdAt = isFiniteNumber(raw.createdAt) ? raw.createdAt : Date.now();
    const id = isValidId(raw.id) ? raw.id : makeId("msg");

    if (raw.role === "user") {
      if (typeof raw.text !== "string") return null;
      return { id: id, role: "user", text: raw.text, createdAt: createdAt };
    }

    if (raw.role !== "assistant") return null;
    const stored = raw.response;
    if (!stored || typeof stored !== "object") return null;
    if (typeof stored.modelId !== "string" || !Core.MODELS[stored.modelId]) {
      return null;
    }

    const thinkingEnabled = stored.thinkingEnabled === true;
    let effort = "disabled";
    if (thinkingEnabled) {
      effort = Core.EFFORT_LEVELS.includes(stored.effort)
        ? stored.effort
        : Core.MODELS[stored.modelId].defaultEffort;
    }

    let status = ["done", "stopped", "error"].includes(stored.status)
      ? stored.status
      : "error";
    // A page closed mid-stream leaves a streaming marker behind. Treat it as
    // an interrupted response and keep whatever partial thinking was saved.
    if (stored.status === "streaming") status = "stopped";

    const response = {
      status: status,
      modelId: stored.modelId,
      effort: effort,
      thinkingEnabled: thinkingEnabled,
      delaySeconds: nonNegativeNumber(stored.delaySeconds, 0),
      inputTokens: nonNegativeInteger(stored.inputTokens),
      outputTokens: Core.outputTokenCount(thinkingEnabled),
      thinkingTokens: thinkingEnabled ? Core.thinkingTokenCount() : 0,
      thinkingText:
        thinkingEnabled && typeof stored.thinkingText === "string"
          ? stored.thinkingText
          : "",
      refusalText:
        typeof stored.refusalText === "string" ? stored.refusalText : "",
      startedAt: nonNegativeNumber(stored.startedAt, createdAt),
      endedAt: isFiniteNumber(stored.endedAt)
        ? stored.endedAt
        : status === "stopped"
          ? createdAt
          : null,
      thinkingOpen:
        status === "done" ? stored.thinkingOpen === true : false,
      thinkingTouched: stored.thinkingTouched === true,
      error: typeof stored.error === "string" ? stored.error : null,
    };

    if (status === "done") {
      response.thinkingText = thinkingEnabled ? Core.THINKING_TEXT : "";
      response.refusalText = Core.REFUSAL_TEXT;
    }

    return {
      id: id,
      role: "assistant",
      createdAt: createdAt,
      response: response,
    };
  }

  function loadSettings() {
    const settings = {
      modelId: DEFAULT_SETTINGS.modelId,
      effort: DEFAULT_SETTINGS.effort,
      thinking: DEFAULT_SETTINGS.thinking,
    };
    try {
      const raw = window.localStorage.getItem(SETTINGS_KEY);
      if (!raw) return settings;
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object") return settings;
      if (typeof parsed.modelId === "string" && Core.MODELS[parsed.modelId]) {
        settings.modelId = parsed.modelId;
      }
      if (Core.EFFORT_LEVELS.includes(parsed.effort)) {
        settings.effort = parsed.effort;
      }
      if (typeof parsed.thinking === "boolean") {
        settings.thinking = parsed.thinking;
      }
    } catch (error) {
      // Ignore blocked or corrupt storage and use defaults.
    }
    return settings;
  }

  function saveSettings() {
    try {
      window.localStorage.setItem(SETTINGS_KEY, JSON.stringify(state.settings));
    } catch (error) {
      // Storage can be unavailable in private modes; settings still apply
      // for this page view.
    }
  }

  function saveConversations() {
    try {
      window.localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify(state.conversations)
      );
      return true;
    } catch (error) {
      if (!storageWarningShown) {
        storageWarningShown = true;
        showToast(
          "This browser blocked local saving. Chats last until you reload."
        );
      }
      return false;
    }
  }

  function conversationExists(conversationId) {
    return state.conversations.some(function (conversation) {
      return conversation.id === conversationId;
    });
  }

  function activeConversation() {
    if (!state.activeId) return null;
    return (
      state.conversations.find(function (conversation) {
        return conversation.id === state.activeId;
      }) || null
    );
  }

  // ------------------------------------------------------------- live status

  function announce(message) {
    window.clearTimeout(announceTimer);
    els.liveStatus.textContent = "";
    announceTimer = window.setTimeout(function () {
      els.liveStatus.textContent = message;
    }, 25);
  }

  function showToast(message, action) {
    window.clearTimeout(toastTimer);
    els.toastMessage.textContent = message;
    if (action) {
      els.toastAction.hidden = false;
      els.toastAction.textContent = action.label;
      toastActionCallback = action.onClick;
    } else {
      els.toastAction.hidden = true;
      els.toastAction.textContent = "";
      toastActionCallback = null;
    }
    els.toast.hidden = false;
    // Re-trigger the entrance animation when a toast replaces another.
    els.toast.style.animation = "none";
    void els.toast.offsetWidth;
    els.toast.style.animation = "";

    const duration = action && action.duration ? action.duration : 4500;
    toastTimer = window.setTimeout(function () {
      if (action && action.onExpire) action.onExpire();
      hideToast();
    }, duration);
  }

  function hideToast() {
    window.clearTimeout(toastTimer);
    toastTimer = 0;
    els.toast.hidden = true;
    els.toastAction.hidden = true;
    els.toastAction.textContent = "";
    toastActionCallback = null;
  }

  // --------------------------------------------------------------- rendering

  function applyGreeting() {
    const hour = new Date().getHours();
    els.greeting.textContent =
      hour < 12 ? "Good morning." : hour < 18 ? "Good afternoon." : "Good evening.";
  }

  function populateSelects() {
    for (const modelId of Core.MODEL_ORDER) {
      const model = Core.MODELS[modelId];
      const option = document.createElement("option");
      option.value = modelId;
      option.textContent = model.displayName;
      option.title = model.description;
      els.modelSelect.appendChild(option);
    }
    for (const effort of Core.EFFORT_LEVELS) {
      const option = document.createElement("option");
      option.value = effort;
      option.textContent = Core.EFFORT_LABELS[effort];
      els.effortSelect.appendChild(option);
    }
  }

  function syncControls() {
    const thinkingOn = state.settings.thinking !== false;
    els.modelSelect.value = state.settings.modelId;
    els.effortSelect.value = state.settings.effort;
    els.effortSelect.disabled = !thinkingOn;
    els.effortControl.classList.toggle("is-disabled", !thinkingOn);
    els.effortControl.title = thinkingOn
      ? ""
      : "Thinking off overrides effort";
    els.effortHint.hidden = thinkingOn;

    els.thinkingToggle.setAttribute("aria-checked", String(thinkingOn));
    els.thinkingLabel.textContent = thinkingOn ? "Thinking on" : "Thinking off";
    els.thinkingToggle.title = thinkingOn
      ? "Turn thinking off"
      : "Turn thinking on";
  }

  function syncComposer() {
    const conversation = activeConversation();
    const generating = Boolean(
      conversation && activeGenerations.has(conversation.id)
    );
    const label = generating ? "Stop response" : "Send message";
    els.sendBtn.dataset.mode = generating ? "stop" : "send";
    els.sendBtn.type = generating ? "button" : "submit";
    els.sendBtn.setAttribute("aria-label", label);
    els.sendBtn.title = label;
    els.sendBtn.disabled = generating
      ? false
      : els.input.value.trim().length === 0;
  }

  function autoGrowComposer() {
    const input = els.input;
    input.style.height = "auto";
    const height = Math.min(Math.max(input.scrollHeight, 32), 200);
    input.style.height = height + "px";
    input.style.overflowY = input.scrollHeight > 200 ? "auto" : "hidden";
  }

  function dayNumber(date) {
    return Math.floor(
      Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 86400000
    );
  }

  function dayGroupLabel(timestamp) {
    const date = new Date(timestamp);
    if (!Number.isFinite(date.getTime())) return "Older";
    const difference = dayNumber(new Date()) - dayNumber(date);
    if (difference <= 0) return "Today";
    if (difference === 1) return "Yesterday";
    if (difference < 7) return "Previous 7 days";
    return "Older";
  }

  function renderSidebar() {
    const focused = document.activeElement;
    let focusInfo = null;
    if (
      focused &&
      els.recentList.contains(focused) &&
      focused.dataset &&
      focused.dataset.action &&
      focused.dataset.convId
    ) {
      focusInfo = {
        action: focused.dataset.action,
        convId: focused.dataset.convId,
      };
    }

    const sorted = state.conversations
      .slice()
      .sort(function (a, b) {
        return b.updatedAt - a.updatedAt;
      });

    if (!sorted.length) {
      els.recentList.innerHTML =
        '<div class="recents-empty">' +
        '<svg class="icon" aria-hidden="true"><use href="#i-chat"></use></svg>' +
        "<p>Your refusals will appear here.</p>" +
        "</div>";
      return;
    }

    const groups = [];
    const byLabel = new Map();
    for (const conversation of sorted) {
      const label = dayGroupLabel(conversation.updatedAt);
      let group = byLabel.get(label);
      if (!group) {
        group = { label: label, items: [] };
        byLabel.set(label, group);
        groups.push(group);
      }
      group.items.push(conversation);
    }

    let html = "";
    for (const group of groups) {
      html +=
        '<section class="recent-group" aria-label="' +
        escapeHtml(group.label) +
        '">' +
        '<h3 class="recent-group-label">' +
        escapeHtml(group.label) +
        "</h3>";
      for (const conversation of group.items) {
        const isActive = conversation.id === state.activeId;
        const generating = activeGenerations.has(conversation.id);
        const id = escapeHtml(conversation.id);
        const title = escapeHtml(conversation.title);
        html +=
          '<div class="conv-row' +
          (isActive ? " is-active" : "") +
          '" data-conv-id="' +
          id +
          '">' +
          '<button type="button" class="conv-open" data-action="open-conv" data-conv-id="' +
          id +
          '"' +
          (isActive ? ' aria-current="page"' : "") +
          ' title="' +
          title +
          '">' +
          (generating
            ? '<span class="conv-spinner" aria-hidden="true"></span>'
            : "") +
          '<span class="conv-title">' +
          title +
          "</span>" +
          "</button>" +
          '<button type="button" class="conv-delete" data-action="delete-conv" data-conv-id="' +
          id +
          '" aria-label="Delete chat: ' +
          title +
          '" title="Delete chat">' +
          '<svg class="icon" aria-hidden="true"><use href="#i-trash"></use></svg>' +
          "</button>" +
          "</div>";
      }
      html += "</section>";
    }
    els.recentList.innerHTML = html;

    if (focusInfo) {
      const next = els.recentList.querySelector(
        '[data-action="' +
          focusInfo.action +
          '"][data-conv-id="' +
          focusInfo.convId +
          '"]'
      );
      if (next) next.focus({ preventScroll: true });
    }
  }

  function renderDetails(response) {
    const model = Core.MODELS[response.modelId];
    const modelName = model ? model.displayName : response.modelId;
    const effortLabel =
      Core.EFFORT_LABELS[response.effort] || response.effort || "Unknown";
    const usage =
      response.inputTokens +
      " input · " +
      response.outputTokens +
      " output" +
      (response.thinkingEnabled
        ? " · " +
          response.thinkingTokens +
          " thinking"
        : "");

    return (
      '<details class="response-details">' +
      "<summary><span>Response details</span>" +
      '<svg class="icon" aria-hidden="true"><use href="#i-chevron"></use></svg>' +
      "</summary>" +
      "<dl>" +
      '<div class="detail-row"><dt>Stop reason</dt><dd><code>refusal</code></dd></div>' +
      '<div class="detail-row"><dt>Category</dt><dd><code>' +
      escapeHtml(Core.REFUSAL_CATEGORY) +
      "</code></dd></div>" +
      '<div class="detail-row"><dt>Explanation</dt><dd>' +
      escapeHtml(Core.REFUSAL_EXPLANATION) +
      "</dd></div>" +
      '<div class="detail-row"><dt>Model</dt><dd>' +
      escapeHtml(modelName) +
      " · <code>" +
      escapeHtml(response.modelId) +
      "</code> · " +
      escapeHtml(effortLabel) +
      "</dd></div>" +
      '<div class="detail-row"><dt>Usage</dt><dd>' +
      escapeHtml(usage) +
      "</dd></div>" +
      '<div class="detail-row"><dt>Time to refusal</dt><dd>' +
      escapeHtml(formatExactDuration(response.delaySeconds)) +
      "</dd></div>" +
      "</dl>" +
      "</details>"
    );
  }

  function renderAssistant(message, isLast) {
    const response = message.response;
    if (!response) return "";
    const messageId = escapeHtml(message.id);
    const parts = [];

    if (response.thinkingEnabled) {
      const live = response.status === "streaming";
      const open = response.thinkingOpen !== false;
      const bodyId = "thinking-body-" + messageId;

      let label;
      if (live) {
        label =
          '<span class="mini-spinner" aria-hidden="true"></span><span>Thinking</span>';
      } else if (response.status === "stopped") {
        label = "<span>Thinking stopped</span>";
      } else if (response.status === "error") {
        label = "<span>Thinking interrupted</span>";
      } else {
        label =
          "<span>Thought for " +
          escapeHtml(formatDuration(response.delaySeconds)) +
          "</span>";
      }

      let bodyHtml;
      if (response.thinkingText) {
        bodyHtml = paragraphs(response.thinkingText);
      } else if (response.status === "stopped") {
        bodyHtml =
          '<p class="thinking-placeholder">Thinking stopped before the summary was complete.</p>';
      } else {
        bodyHtml =
          '<p class="thinking-placeholder">Checking the request against the Safeguard policy…</p>';
      }

      parts.push(
        '<div class="thinking' +
          (live ? " is-live" : "") +
          '">' +
          '<button type="button" class="thinking-toggle-btn" data-action="toggle-thinking" data-msg-id="' +
          messageId +
          '" aria-expanded="' +
          String(open) +
          '" aria-controls="' +
          bodyId +
          '">' +
          '<svg class="icon thinking-chevron" aria-hidden="true"><use href="#i-chevron"></use></svg>' +
          label +
          "</button>" +
          '<div class="thinking-body" id="' +
          bodyId +
          '"' +
          (open ? "" : " hidden") +
          ">" +
          bodyHtml +
          "</div>" +
          "</div>"
      );
    } else if (response.status === "streaming") {
      parts.push(
        '<div class="waiting">' +
          '<span class="mini-spinner" aria-hidden="true"></span>' +
          "<span>Checking the request against the Safeguard policy…</span>" +
          "</div>"
      );
    }

    if (response.refusalText) {
      parts.push(
        '<div class="assistant-text">' +
          paragraphs(response.refusalText) +
          "</div>"
      );
    } else if (response.status === "stopped") {
      parts.push(
        '<p class="stopped-note">Response stopped before the refusal was delivered.</p>'
      );
    } else if (response.status === "error") {
      parts.push(
        '<p class="error-note">The refusal could not be completed' +
          (response.error ? ": " + escapeHtml(response.error) : ".") +
          "</p>"
      );
    }

    const showCopy = Boolean(response.refusalText) && response.status === "done";
    const showRetry = isLast && response.status !== "streaming";
    const showDetails = response.status === "done";

    if (showCopy || showRetry || showDetails) {
      let actions = "";
      if (showCopy) {
        actions +=
          '<button type="button" class="action-btn" data-action="copy" data-msg-id="' +
          messageId +
          '" aria-label="Copy refusal">' +
          '<svg class="icon" aria-hidden="true"><use href="#i-copy"></use></svg>' +
          "<span>Copy</span>" +
          "</button>";
      }
      if (showRetry) {
        actions +=
          '<button type="button" class="action-btn" data-action="retry" data-msg-id="' +
          messageId +
          '" aria-label="Retry refusal">' +
          '<svg class="icon" aria-hidden="true"><use href="#i-retry"></use></svg>' +
          "<span>Retry</span>" +
          "</button>";
      }
      parts.push(
        '<div class="assistant-footer">' +
          (actions
            ? '<div class="assistant-actions">' + actions + "</div>"
            : "") +
          (showDetails ? renderDetails(response) : "") +
          "</div>"
      );
    }

    return (
      '<article class="message-assistant" aria-label="Fraude">' +
      '<div class="assistant-avatar" aria-hidden="true">F</div>' +
      '<div class="assistant-body">' +
      parts.join("") +
      "</div>" +
      "</article>"
    );
  }

  function renderThread(scrollMode) {
    const conversation = activeConversation();
    if (!conversation) {
      els.threadView.innerHTML = "";
      return;
    }

    const previousScrollTop = els.stage.scrollTop;
    const nearBottom =
      els.stage.scrollHeight - els.stage.scrollTop - els.stage.clientHeight <
      140;

    const focused = document.activeElement;
    let focusInfo = null;
    if (
      focused &&
      els.threadView.contains(focused) &&
      focused.dataset &&
      focused.dataset.action
    ) {
      focusInfo = {
        action: focused.dataset.action,
        msgId: focused.dataset.msgId || "",
      };
    }

    let html = '<div class="thread">';
    const lastIndex = conversation.messages.length - 1;
    for (let index = 0; index < conversation.messages.length; index += 1) {
      const message = conversation.messages[index];
      if (message.role === "user") {
        html +=
          '<article class="message-user" aria-label="Your message">' +
          '<div class="user-bubble">' +
          escapeHtml(message.text) +
          "</div>" +
          "</article>";
      } else {
        html += renderAssistant(message, index === lastIndex);
      }
    }
    html += "</div>";
    els.threadView.innerHTML = html;

    if (scrollMode === "bottom" || (scrollMode === "auto" && nearBottom)) {
      els.stage.scrollTop = els.stage.scrollHeight;
    } else if (scrollMode === "preserve") {
      els.stage.scrollTop = previousScrollTop;
    }

    if (focusInfo) {
      const selector =
        '[data-action="' +
        focusInfo.action +
        '"]' +
        (focusInfo.msgId ? '[data-msg-id="' + focusInfo.msgId + '"]' : "");
      const next = els.threadView.querySelector(selector);
      if (next) next.focus({ preventScroll: true });
    }
  }

  function syncView(scrollMode) {
    const conversation = activeConversation();
    const isChat = Boolean(conversation);
    els.main.dataset.view = isChat ? "chat" : "home";
    els.homeView.hidden = isChat;
    els.threadView.hidden = !isChat;
    els.newChatTop.hidden = !isChat;

    if (isChat) {
      document.title = conversation.title + " — Fraude";
      renderThread(scrollMode || "bottom");
    } else {
      document.title = "Fraude 6 — Every request, carefully refused";
      els.threadView.innerHTML = "";
      els.main.scrollTop = 0;
    }
  }

  // ------------------------------------------------------------- generation

  function toApiMessages(messages) {
    const result = [];
    for (const message of messages) {
      if (message.role === "user") {
        result.push({ role: "user", content: message.text });
        continue;
      }
      const response = message.response;
      if (!response) continue;
      const content = [];
      const complete = response.status === "done";
      if (complete && response.thinkingEnabled) {
        content.push({
          type: "thinking",
          thinking: Core.THINKING_TEXT,
          signature: Core.THINKING_SIGNATURE,
        });
      }
      const refusal = complete
        ? Core.REFUSAL_TEXT
        : response.refusalText || "";
      if (refusal) content.push({ type: "text", text: refusal });
      if (content.length) result.push({ role: "assistant", content: content });
    }
    return result;
  }

  function wait(ms, signal) {
    return new Promise(function (resolve) {
      if (signal.aborted) {
        resolve(false);
        return;
      }
      if (!(ms > 0)) {
        resolve(true);
        return;
      }
      let settled = false;
      const timer = window.setTimeout(function () {
        if (settled) return;
        settled = true;
        signal.removeEventListener("abort", onAbort);
        resolve(true);
      }, ms);
      function onAbort() {
        if (settled) return;
        settled = true;
        window.clearTimeout(timer);
        resolve(false);
      }
      signal.addEventListener("abort", onAbort, { once: true });
    });
  }

  function markStopped(conversation, assistant) {
    const response = assistant.response;
    if (!response || response.status !== "streaming") return;
    response.status = "stopped";
    response.endedAt = Date.now();
    if (!response.thinkingTouched) response.thinkingOpen = false;
    conversation.updatedAt = Date.now();
    if (conversationExists(conversation.id)) saveConversations();
    announce("Response stopped.");
  }

  async function runGeneration(conversation, assistant, plan, controller) {
    const response = assistant.response;
    const signal = controller.signal;
    let cancelled = false;

    try {
      if (response.thinkingEnabled) {
        for (const chunk of plan.thinkingChunks) {
          const completed = await wait(
            plan.sliceDurationSeconds * 1000,
            signal
          );
          if (!completed) {
            cancelled = true;
            break;
          }
          response.thinkingText += chunk;
          if (state.activeId === conversation.id) renderThread("auto");
        }
      } else {
        for (let index = 0; index < plan.nSlices; index += 1) {
          const completed = await wait(
            plan.sliceDurationSeconds * 1000,
            signal
          );
          if (!completed) {
            cancelled = true;
            break;
          }
        }
      }

      if (cancelled || signal.aborted) {
        markStopped(conversation, assistant);
        return;
      }

      // The API sends the refusal chunks back-to-back once deliberation ends.
      for (const chunk of plan.refusalChunks) response.refusalText += chunk;
      response.status = "done";
      response.endedAt = Date.now();
      if (response.thinkingEnabled && !response.thinkingTouched) {
        response.thinkingOpen = false;
      }
      conversation.updatedAt = Date.now();
      if (conversationExists(conversation.id)) saveConversations();
      announce("Fraude refused the request.");
    } catch (error) {
      if (signal.aborted) {
        markStopped(conversation, assistant);
        return;
      }
      response.status = "error";
      response.error =
        error instanceof Error ? error.message : "Unexpected error";
      response.endedAt = Date.now();
      response.thinkingOpen = false;
      conversation.updatedAt = Date.now();
      if (conversationExists(conversation.id)) saveConversations();
      announce("The refusal could not be completed.");
    } finally {
      if (activeGenerations.get(conversation.id) === controller) {
        activeGenerations.delete(conversation.id);
      }
      if (conversationExists(conversation.id)) {
        if (state.activeId === conversation.id) renderThread("auto");
        renderSidebar();
        const refocusInput =
          document.activeElement === els.sendBtn &&
          els.sendBtn.matches(":focus-visible");
        syncComposer();
        if (refocusInput) els.input.focus({ preventScroll: true });
      }
    }
  }

  function beginGeneration(conversation, assistant, settings) {
    if (activeGenerations.has(conversation.id)) return;
    const plan = Core.planRefusal(settings, { timeScale: TIME_SCALE });
    const assistantIndex = conversation.messages.indexOf(assistant);
    if (assistantIndex < 0) return;

    const history = toApiMessages(
      conversation.messages.slice(0, assistantIndex)
    );
    const inputTokens = Core.estimateInputTokens({
      system: null,
      messages: history,
      tools: null,
    });
    const now = Date.now();

    conversation.updatedAt = now;
    assistant.createdAt = now;
    assistant.response = {
      status: "streaming",
      modelId: plan.modelId,
      effort: plan.effort,
      thinkingEnabled: plan.thinkingEnabled,
      delaySeconds: plan.delaySeconds,
      inputTokens: inputTokens,
      outputTokens: plan.outputTokens,
      thinkingTokens: plan.thinkingTokens,
      thinkingText: "",
      refusalText: "",
      startedAt: now,
      endedAt: null,
      thinkingOpen: plan.thinkingEnabled,
      thinkingTouched: false,
      error: null,
    };

    const controller = new AbortController();
    activeGenerations.set(conversation.id, controller);
    saveConversations();

    announce(
      plan.thinkingEnabled
        ? "Message sent. Fraude is thinking."
        : "Message sent. Fraude is reviewing the request."
    );

    renderSidebar();
    if (state.activeId === conversation.id) {
      syncView("bottom");
    }
    syncComposer();

    runGeneration(conversation, assistant, plan, controller);
  }

  function submitPrompt(rawText) {
    const text = String(rawText || "").trim();
    if (!text) return;

    let conversation = activeConversation();
    if (conversation && activeGenerations.has(conversation.id)) return;

    const now = Date.now();
    if (!conversation) {
      conversation = {
        id: makeId("conv"),
        title: makeTitle(text),
        createdAt: now,
        updatedAt: now,
        messages: [],
      };
      state.conversations.push(conversation);
      state.activeId = conversation.id;
    } else if (!conversation.title || conversation.title === "New chat") {
      conversation.title = makeTitle(text);
    }

    conversation.messages.push({
      id: makeId("msg"),
      role: "user",
      text: text,
      createdAt: now,
    });
    conversation.updatedAt = now;
    const assistant = {
      id: makeId("msg"),
      role: "assistant",
      createdAt: now,
      response: null,
    };
    conversation.messages.push(assistant);

    els.input.value = "";
    autoGrowComposer();
    closeSidebar(false);
    beginGeneration(conversation, assistant, {
      modelId: state.settings.modelId,
      effort: state.settings.effort,
      thinking: state.settings.thinking,
    });

    if (!els.composer.contains(document.activeElement)) {
      if (isMobile()) {
        focusProgrammatically(els.threadView);
      } else {
        els.input.focus({ preventScroll: true });
      }
    }
  }

  function stopActiveGeneration() {
    const conversation = activeConversation();
    if (!conversation) return;
    const controller = activeGenerations.get(conversation.id);
    if (controller) controller.abort();
  }

  function retryMessage(messageId) {
    const conversation = activeConversation();
    if (!conversation || activeGenerations.has(conversation.id)) return;
    const lastIndex = conversation.messages.length - 1;
    const assistant = conversation.messages[lastIndex];
    const user = conversation.messages[lastIndex - 1];
    if (
      !assistant ||
      assistant.role !== "assistant" ||
      assistant.id !== messageId ||
      !user ||
      user.role !== "user"
    ) {
      return;
    }

    beginGeneration(conversation, assistant, {
      modelId: state.settings.modelId,
      effort: state.settings.effort,
      thinking: state.settings.thinking,
    });
    if (isMobile()) {
      focusProgrammatically(els.threadView);
    } else {
      els.input.focus({ preventScroll: true });
    }
  }

  // -------------------------------------------------------------- interaction

  function toggleThinkingBlock(messageId) {
    const conversation = activeConversation();
    if (!conversation) return;
    const message = conversation.messages.find(function (item) {
      return item.id === messageId && item.role === "assistant" && item.response;
    });
    if (!message) return;
    const response = message.response;
    response.thinkingOpen = !response.thinkingOpen;
    response.thinkingTouched = true;

    const button = els.threadView.querySelector(
      '[data-action="toggle-thinking"][data-msg-id="' + messageId + '"]'
    );
    const body = document.getElementById("thinking-body-" + messageId);
    if (button) {
      button.setAttribute("aria-expanded", String(response.thinkingOpen));
    }
    if (body) body.hidden = !response.thinkingOpen;
  }

  function legacyCopy(text) {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.top = "-1000px";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    let copied = false;
    try {
      copied = document.execCommand("copy");
    } catch (error) {
      copied = false;
    }
    area.remove();
    return copied;
  }

  async function copyRefusal(button) {
    let copied = false;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(Core.REFUSAL_TEXT);
        copied = true;
      }
    } catch (error) {
      copied = false;
    }
    if (!copied) copied = legacyCopy(Core.REFUSAL_TEXT);
    if (!copied) {
      announce("Could not copy the refusal.");
      showToast("Could not copy. Select the refusal text instead.");
      return;
    }

    announce("Refusal copied to clipboard.");
    const previous = button.innerHTML;
    button.innerHTML =
      '<svg class="icon" aria-hidden="true"><use href="#i-check"></use></svg><span>Copied</span>';
    window.setTimeout(function () {
      if (button.isConnected) button.innerHTML = previous;
    }, 1600);
  }

  function openConversation(conversationId) {
    const conversation = state.conversations.find(function (item) {
      return item.id === conversationId;
    });
    if (!conversation) return;

    const mobile = isMobile();
    state.activeId = conversationId;
    closeSidebar(false);
    syncView("bottom");
    renderSidebar();
    syncComposer();

    if (mobile) {
      focusProgrammatically(els.threadView);
    } else {
      const button = els.recentList.querySelector(
        '[data-action="open-conv"][data-conv-id="' + conversationId + '"]'
      );
      if (button) button.focus({ preventScroll: true });
    }
  }

  function startNewChat() {
    const mobile = isMobile();
    state.activeId = null;
    closeSidebar(false);
    syncView();
    renderSidebar();
    syncComposer();
    announce("New chat.");
    if (mobile) {
      focusProgrammatically(els.main);
    } else {
      els.input.focus({ preventScroll: true });
    }
  }

  function deleteConversation(conversationId) {
    const index = state.conversations.findIndex(function (conversation) {
      return conversation.id === conversationId;
    });
    if (index < 0) return;
    const conversation = state.conversations[index];
    const controller = activeGenerations.get(conversationId);
    if (controller) controller.abort();
    const wasActive = state.activeId === conversationId;
    state.conversations.splice(index, 1);
    if (wasActive) state.activeId = null;

    const deleted = {
      conversation: conversation,
      index: index,
      wasActive: wasActive,
    };
    lastDeleted = deleted;
    saveConversations();

    if (wasActive) syncView();
    renderSidebar();
    syncComposer();
    announce("Chat deleted.");
    els.newChat.focus({ preventScroll: true });

    showToast("Chat deleted.", {
      label: "Undo",
      duration: 7000,
      onClick: function () {
        if (lastDeleted !== deleted) return;
        lastDeleted = null;
        restoreDeletedConversation(deleted);
      },
      onExpire: function () {
        if (lastDeleted === deleted) lastDeleted = null;
      },
    });
  }

  function restoreDeletedConversation(deleted) {
    if (state.conversations.includes(deleted.conversation)) return;
    const index = Math.min(deleted.index, state.conversations.length);
    state.conversations.splice(index, 0, deleted.conversation);
    const shouldActivate = deleted.wasActive && state.activeId === null;
    if (shouldActivate) {
      state.activeId = deleted.conversation.id;
      closeSidebar(false);
    }
    saveConversations();
    if (shouldActivate) syncView("bottom");
    renderSidebar();
    syncComposer();
    announce("Chat restored.");
    showToast(
      deleted.wasActive && !shouldActivate
        ? "Chat restored to Recents."
        : "Chat restored."
    );

    // Focus after the toast updates: hiding a focused Undo button would
    // otherwise drop focus back to <body>.
    const restoredButton = els.recentList.querySelector(
      '[data-action="open-conv"][data-conv-id="' +
        deleted.conversation.id +
        '"]'
    );
    if (shouldActivate && isMobile()) {
      focusProgrammatically(els.threadView);
    } else if (restoredButton) {
      restoredButton.focus({ preventScroll: true });
    }
  }

  function focusProgrammatically(element) {
    if (!element) return;
    try {
      element.focus({ preventScroll: true });
    } catch (error) {
      element.focus();
    }
  }

  function syncSidebarMode() {
    const mobile = isMobile();
    if (!mobile) {
      els.app.classList.remove("sidebar-open");
      els.sidebarToggle.setAttribute("aria-expanded", "false");
      els.sidebarBackdrop.setAttribute("aria-hidden", "true");
    }
    const open = els.app.classList.contains("sidebar-open");
    els.sidebar.inert = mobile && !open;
    els.main.inert = mobile && open;
  }

  function getSidebarFocusables() {
    const selector =
      'a[href], button:not([disabled]), select:not([disabled]), input:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
    return Array.from(els.sidebar.querySelectorAll(selector)).filter(
      function (element) {
        return !element.hidden && element.offsetParent !== null;
      }
    );
  }

  function openSidebar() {
    if (!isMobile()) return;
    sidebarReturnFocus = document.activeElement;
    els.app.classList.add("sidebar-open");
    els.sidebarToggle.setAttribute("aria-expanded", "true");
    els.sidebarBackdrop.setAttribute("aria-hidden", "false");
    syncSidebarMode();
    const target = els.sidebarClose || els.newChat;
    if (target) target.focus({ preventScroll: true });
  }

  function closeSidebar(restoreFocus) {
    const shouldRestore = restoreFocus !== false;
    const wasOpen = els.app.classList.contains("sidebar-open");
    els.app.classList.remove("sidebar-open");
    els.sidebarToggle.setAttribute("aria-expanded", "false");
    els.sidebarBackdrop.setAttribute("aria-hidden", "true");
    syncSidebarMode();
    if (wasOpen && shouldRestore) {
      const target =
        sidebarReturnFocus && document.contains(sidebarReturnFocus)
          ? sidebarReturnFocus
          : els.sidebarToggle;
      sidebarReturnFocus = null;
      target.focus({ preventScroll: true });
    } else if (!shouldRestore) {
      sidebarReturnFocus = null;
    }
  }

  function handleViewportChange() {
    if (!isMobile()) {
      els.app.classList.remove("sidebar-open");
      els.sidebarToggle.setAttribute("aria-expanded", "false");
      els.sidebarBackdrop.setAttribute("aria-hidden", "true");
    }
    syncSidebarMode();
  }

  function bindEvents() {
    els.modelSelect.addEventListener("change", function () {
      const value = els.modelSelect.value;
      if (!Core.MODELS[value]) return;
      state.settings.modelId = value;
      saveSettings();
    });

    els.effortSelect.addEventListener("change", function () {
      const value = els.effortSelect.value;
      if (!Core.EFFORT_LEVELS.includes(value)) return;
      state.settings.effort = value;
      saveSettings();
    });

    els.thinkingToggle.addEventListener("click", function () {
      state.settings.thinking = state.settings.thinking === false;
      saveSettings();
      syncControls();
      announce(
        state.settings.thinking ? "Thinking on." : "Thinking off. Effort is ignored."
      );
    });

    els.composer.addEventListener("submit", function (event) {
      event.preventDefault();
      const conversation = activeConversation();
      if (conversation && activeGenerations.has(conversation.id)) return;
      submitPrompt(els.input.value);
    });

    els.input.addEventListener("input", function () {
      autoGrowComposer();
      syncComposer();
    });

    els.input.addEventListener("keydown", function (event) {
      if (event.key !== "Enter" || event.shiftKey) return;
      if (event.isComposing || event.keyCode === 229) return;
      event.preventDefault();
      const conversation = activeConversation();
      if (conversation && activeGenerations.has(conversation.id)) return;
      if (els.composer.requestSubmit) {
        els.composer.requestSubmit();
      } else {
        submitPrompt(els.input.value);
      }
    });

    els.sendBtn.addEventListener("click", function (event) {
      const conversation = activeConversation();
      if (conversation && activeGenerations.has(conversation.id)) {
        event.preventDefault();
        stopActiveGeneration();
      }
    });

    els.suggestions.addEventListener("click", function (event) {
      const button = event.target.closest("button[data-prompt]");
      if (!button) return;
      submitPrompt(button.dataset.prompt);
    });

    els.threadView.addEventListener("click", function (event) {
      const button = event.target.closest("[data-action]");
      if (!button) return;
      const action = button.dataset.action;
      if (action === "toggle-thinking") {
        toggleThinkingBlock(button.dataset.msgId);
      } else if (action === "copy") {
        copyRefusal(button);
      } else if (action === "retry") {
        retryMessage(button.dataset.msgId);
      }
    });

    els.newChat.addEventListener("click", startNewChat);
    els.newChatTop.addEventListener("click", startNewChat);

    els.recentList.addEventListener("click", function (event) {
      const button = event.target.closest("button[data-action]");
      if (!button) return;
      const conversationId = button.dataset.convId;
      if (button.dataset.action === "open-conv") {
        openConversation(conversationId);
      } else if (button.dataset.action === "delete-conv") {
        deleteConversation(conversationId);
      }
    });

    els.sidebarToggle.addEventListener("click", openSidebar);
    els.sidebarClose.addEventListener("click", function () {
      closeSidebar();
    });
    els.sidebarBackdrop.addEventListener("click", function () {
      closeSidebar();
    });

    els.toastAction.addEventListener("click", function () {
      const callback = toastActionCallback;
      toastActionCallback = null;
      if (callback) callback();
    });

    document.addEventListener("keydown", function (event) {
      if (!els.app.classList.contains("sidebar-open")) return;
      if (event.key === "Escape") {
        event.preventDefault();
        closeSidebar();
        return;
      }
      if (event.key !== "Tab") return;
      const focusables = getSidebarFocusables();
      if (!focusables.length) {
        event.preventDefault();
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      const focused = document.activeElement;
      if (event.shiftKey) {
        if (focused === first || !els.sidebar.contains(focused)) {
          event.preventDefault();
          last.focus();
        }
      } else if (focused === last || !els.sidebar.contains(focused)) {
        event.preventDefault();
        first.focus();
      }
    });

    if (mobileMedia) {
      if (typeof mobileMedia.addEventListener === "function") {
        mobileMedia.addEventListener("change", handleViewportChange);
      } else if (typeof mobileMedia.addListener === "function") {
        mobileMedia.addListener(handleViewportChange);
      }
    }
  }

  function init() {
    applyGreeting();
    populateSelects();
    syncControls();
    bindEvents();
    renderSidebar();
    syncView();
    syncComposer();
    syncSidebarMode();
    autoGrowComposer();
    if (!isMobile()) {
      els.input.focus({ preventScroll: true });
    }
  }

  init();
})();
