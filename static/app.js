(() => {
  const OLD_STORAGE_KEY = "neuron_ai_chat_v1";
  const CHATS_KEY = "neuron_ai_chats_v2";
  const ACTIVE_CHAT_KEY = "neuron_ai_active_chat_v2";
  const THEME_KEY = "neuron_ai_theme_v1";
  const LANG_KEY = "neuron_ai_lang_v1";
  const VIBE_KEY = "neuron_ai_vibe_v1";
  const MODE_KEY = "neuron_ai_mode_v1";
  const AUTO_SPEAK_KEY = "neuron_ai_autospeak_v1";
  const APP_VERSION_KEY = "neuron_ai_version_v1";

  const SPEECH_LOCALES = {
    en: "en-IN",
    hinglish: "hi-IN",
    hi: "hi-IN",
    bn: "bn-IN",
    te: "te-IN",
    mr: "mr-IN",
    ta: "ta-IN",
    ur: "ur-IN",
    gu: "gu-IN",
    kn: "kn-IN",
    ml: "ml-IN",
    or: "or-IN",
    pa: "pa-IN",
    as: "as-IN",
    ne: "ne-NP",
    sa: "hi-IN",
  };

  const state = {
    user: null,
    authMode: "login",
    setupRequired: false,
    provider: "gemini",
    model: "auto",
    speedMode: "fast",
    webSearch: false,
    language: "en",
    personality: "friendly",
    customMode: "general",
    createKind: null,
    languages: [{ code: "en", label: "English" }],
    status: null,
    files: [],
    selectedFileIds: new Set(),
    dismissedChatFileIds: new Set(),
    localFilePreviews: {},
    pendingUploads: [],
    chats: [],
    activeChatId: null,
    messages: [],
    memory: { creator: "Karan Kumar", items: [] },
    busy: false,
    abortCtrl: null,
    recognition: null,
    isListening: false,
    speakingMsgIdx: null,
    audioEl: null,
    audioUrl: null,
    autoSpeak: false,
    signupOpen: true,
    chatFilter: "",
    activeFolder: "",
    pinSet: false,
    biometricSet: false,
    unlockedTokens: {},
    lockedFolderOpen: false,
    pinModalMode: "unlock",
    pinTargetChatId: null,
    pinPendingLockChatId: null,
    reminders: [],
    shownReminderIds: new Set(),
    inVoiceCall: false,
    voiceMuted: false,
    callRec: null,
  };

  const els = {
    providerSelect: document.getElementById("provider-select"),
    modelSelect: document.getElementById("model-select"),
    languageSelect: document.getElementById("language-select"),
    autoSpeakToggle: document.getElementById("auto-speak-toggle"),
    personalitySelect: document.getElementById("personality-select"),
    modeSelect: document.getElementById("mode-select"),
    webSearchToggle: document.getElementById("web-search-toggle"),
    webSearchLabel: document.getElementById("web-search-label"),
    refreshModelsBtn: document.getElementById("refresh-models-btn"),
    privacyBadge: document.getElementById("privacy-badge"),
    privacyText: document.getElementById("privacy-text"),
    activeBrainPill: document.getElementById("active-brain-pill"),
    attachedCountPill: document.getElementById("attached-count-pill"),
    setupBanner: document.getElementById("setup-banner"),
    bannerSettingsBtn: document.getElementById("banner-settings-btn"),
    chatHistoryList: document.getElementById("chat-history-list"),
    chatSearchInput: document.getElementById("chat-search-input"),
    chatsCount: document.getElementById("chats-count"),
    exportMdBtn: document.getElementById("export-md-btn"),
    exportPdfBtn: document.getElementById("export-pdf-btn"),
    lockChatBtn: document.getElementById("lock-chat-btn"),
    chatLockStatusText: document.getElementById("chat-lock-status-text"),
    chatLockPinBtn: document.getElementById("chat-lock-pin-btn"),
    pinModal: document.getElementById("pin-modal"),
    pinModalTitle: document.getElementById("pin-modal-title"),
    pinModalSub: document.getElementById("pin-modal-sub"),
    pinForm: document.getElementById("pin-form"),
    pinCurrentGroup: document.getElementById("pin-current-group"),
    pinCurrentInput: document.getElementById("pin-current-input"),
    pinMainLabel: document.getElementById("pin-main-label"),
    pinMainInput: document.getElementById("pin-main-input"),
    pinConfirmGroup: document.getElementById("pin-confirm-group"),
    pinConfirmInput: document.getElementById("pin-confirm-input"),
    pinError: document.getElementById("pin-error"),
    pinSubmitBtn: document.getElementById("pin-submit-btn"),
    appSplash: document.getElementById("app-splash"),
    updateBanner: document.getElementById("update-banner"),
    updateBannerTitle: document.getElementById("update-banner-title"),
    updateBannerNotes: document.getElementById("update-banner-notes"),
    updateApplyBtn: document.getElementById("update-apply-btn"),
    updateLaterBtn: document.getElementById("update-later-btn"),
    settingsUpdateNowBtn: document.getElementById("settings-update-now-btn"),
    whatsNewOpenBtn: document.getElementById("whats-new-open-btn"),
    whatsNewModal: document.getElementById("whats-new-modal"),
    whatsNewTitle: document.getElementById("whats-new-title"),
    whatsNewList: document.getElementById("whats-new-list"),
    whatsNewOkBtn: document.getElementById("whats-new-ok-btn"),
    settingsSearchInput: document.getElementById("settings-search-input"),
    settingsBackBtn: document.getElementById("settings-back-btn"),
    deleteChatModal: document.getElementById("delete-chat-modal"),
    deleteChatMsg: document.getElementById("delete-chat-msg"),
    deleteChatConfirmBtn: document.getElementById("delete-chat-confirm-btn"),
    appVersionLabel: document.getElementById("app-version-label"),
    appUpdateStatus: document.getElementById("app-update-status"),
    biometricEnableBtn: document.getElementById("biometric-enable-btn"),
    pinBiometricBtn: document.getElementById("pin-biometric-btn"),
    shareChatBtn: document.getElementById("share-chat-btn"),
    mShareChatBtn: document.getElementById("m-share-chat-btn"),
    folderPills: document.getElementById("folder-pills"),
    slashMenu: document.getElementById("slash-menu"),
    savedList: document.getElementById("saved-list"),
    announceBanner: document.getElementById("announce-banner"),
    announceBannerText: document.getElementById("announce-banner-text"),
    announceCloseBtn: document.getElementById("announce-close-btn"),
    adminAnnounceInput: document.getElementById("admin-announce-input"),
    adminAnnounceSaveBtn: document.getElementById("admin-announce-save-btn"),
    adminAnnounceClearBtn: document.getElementById("admin-announce-clear-btn"),
    installAppBtn: document.getElementById("install-app-btn"),
    checkUpdateBtn: document.getElementById("check-update-btn"),
    userGeminiKeyInput: document.getElementById("user-gemini-key-input"),
    userKeyPreview: document.getElementById("user-key-preview"),
    userKeySaveBtn: document.getElementById("user-key-save-btn"),
    userKeyClearBtn: document.getElementById("user-key-clear-btn"),
    userKeyFeedback: document.getElementById("user-key-feedback"),
    deleteAccountOpenBtn: document.getElementById("delete-account-open-btn"),
    deleteAccountModal: document.getElementById("delete-account-modal"),
    deleteAccountForm: document.getElementById("delete-account-form"),
    deleteAccountPassword: document.getElementById("delete-account-password"),
    deleteAccountError: document.getElementById("delete-account-error"),
    deleteAccountSubmitBtn: document.getElementById("delete-account-submit-btn"),
    reminderToast: document.getElementById("reminder-toast"),
    reminderToastText: document.getElementById("reminder-toast-text"),
    reminderToastClose: document.getElementById("reminder-toast-close"),
    remTextInput: document.getElementById("rem-text-input"),
    remTimeInput: document.getElementById("rem-time-input"),
    remAddBtn: document.getElementById("rem-add-btn"),
    remList: document.getElementById("rem-list"),
    voiceCallBtn: document.getElementById("voice-call-btn"),
    voiceCallOverlay: document.getElementById("voice-call-overlay"),
    voiceOrb: document.getElementById("voice-orb"),
    voiceCallStatus: document.getElementById("voice-call-status"),
    voiceCallTranscript: document.getElementById("voice-call-transcript"),
    voiceMuteBtn: document.getElementById("voice-mute-btn"),
    voiceEndBtn: document.getElementById("voice-end-btn"),
    adminSignupToggle: document.getElementById("admin-signup-toggle"),
    adminNewUser: document.getElementById("admin-new-user"),
    adminNewPass: document.getElementById("admin-new-pass"),
    adminNewName: document.getElementById("admin-new-name"),
    adminCreateUserBtn: document.getElementById("admin-create-user-btn"),
    fileList: document.getElementById("file-list"),
    sidebarUploadBtn: document.getElementById("sidebar-upload-btn"),
    attachBtn: document.getElementById("attach-btn"),
    micBtn: document.getElementById("mic-btn"),
    createMenuBtn: document.getElementById("create-menu-btn"),
    createMenu: document.getElementById("create-menu"),
    openFilesBtn: document.getElementById("open-files-btn"),
    fileInput: document.getElementById("file-input"),
    attachedChips: document.getElementById("attached-chips"),
    uploadStatus: document.getElementById("upload-status"),
    welcomeView: document.getElementById("welcome-view"),
    messagesList: document.getElementById("messages-list"),
    chatScroll: document.getElementById("chat-scroll"),
    chatInput: document.getElementById("chat-input"),
    sendBtn: document.getElementById("send-btn"),
    stopBtn: document.getElementById("stop-btn"),
    newChatBtn: document.getElementById("new-chat-btn"),
    mobileNewChatBtn: document.getElementById("mobile-new-chat-btn"),
    mobileMenuBtn: document.getElementById("mobile-menu-btn"),
    mobileDrawerClose: document.getElementById("mobile-drawer-close"),
    mobileBackdrop: document.getElementById("mobile-backdrop"),
    sidebar: document.getElementById("sidebar"),
    mOpenFilesBtn: document.getElementById("m-open-files-btn"),
    mExportMdBtn: document.getElementById("m-export-md-btn"),
    mExportPdfBtn: document.getElementById("m-export-pdf-btn"),
    mClearChatBtn: document.getElementById("m-clear-chat-btn"),
    mobileVoiceStarter: document.getElementById("mobile-voice-starter"),
    clearChatBtn: document.getElementById("clear-chat-btn"),
    themeBtn: document.getElementById("theme-btn"),
    memCreator: document.getElementById("mem-creator"),
    memNewInput: document.getElementById("mem-new-input"),
    memAddBtn: document.getElementById("mem-add-btn"),
    memList: document.getElementById("mem-list"),
    memFeedback: document.getElementById("mem-feedback"),
    saveMemoryBtn: document.getElementById("save-memory-btn"),
    settingsBtn: document.getElementById("settings-btn"),
    settingsModal: document.getElementById("settings-modal"),
    saveSettingsBtn: document.getElementById("save-settings-btn"),
    settingsFeedback: document.getElementById("settings-feedback"),
    cfgGeminiKey: document.getElementById("cfg-gemini-key"),
    cfgGeminiPreview: document.getElementById("cfg-gemini-preview"),
    cfgGeminiModel: document.getElementById("cfg-gemini-model"),
    cfgTavilyKey: document.getElementById("cfg-tavily-key"),
    cfgTavilyPreview: document.getElementById("cfg-tavily-preview"),
    cfgCfAccount: document.getElementById("cfg-cf-account"),
    cfgCfToken: document.getElementById("cfg-cf-token"),
    cfgCfPreview: document.getElementById("cfg-cf-preview"),
    cfgSarvamKey: document.getElementById("cfg-sarvam-key"),
    cfgSarvamSpeaker: document.getElementById("cfg-sarvam-speaker"),
    cfgSarvamPace: document.getElementById("cfg-sarvam-pace"),
    cfgSarvamPreview: document.getElementById("cfg-sarvam-preview"),
    cfgOllamaUrl: document.getElementById("cfg-ollama-url"),
    cfgOllamaModel: document.getElementById("cfg-ollama-model"),
    cfgCompatUrl: document.getElementById("cfg-compat-url"),
    cfgCompatKey: document.getElementById("cfg-compat-key"),
    cfgCompatPreview: document.getElementById("cfg-compat-preview"),
    cfgCompatModel: document.getElementById("cfg-compat-model"),
    previewModal: document.getElementById("preview-modal"),
    previewTitle: document.getElementById("preview-title"),
    previewBody: document.getElementById("preview-body"),
    dropOverlay: document.getElementById("drop-overlay"),
    authScreen: document.getElementById("auth-screen"),
    authCloseBtn: document.getElementById("auth-close-btn"),
    authTitle: document.getElementById("auth-title"),
    authSubtitle: document.getElementById("auth-subtitle"),
    authForm: document.getElementById("auth-form"),
    authEmail: document.getElementById("auth-email"),
    authCodeGroup: document.getElementById("auth-code-group"),
    authCode: document.getElementById("auth-code"),
    authInfo: document.getElementById("auth-info"),
    authError: document.getElementById("auth-error"),
    authSubmitBtn: document.getElementById("auth-submit-btn"),
    authCodeLinks: document.getElementById("auth-code-links"),
    authResendBtn: document.getElementById("auth-resend-btn"),
    authChangeEmailBtn: document.getElementById("auth-change-email-btn"),
    oauthSection: document.getElementById("oauth-section"),
    mainPanel: document.getElementById("main-panel"),
    topbarLoginBtn: document.getElementById("topbar-login-btn"),
    topbarSignupBtn: document.getElementById("topbar-signup-btn"),
    sidebarLoginBtn: document.getElementById("sidebar-login-btn"),
    guestNewChatBtn: document.getElementById("guest-new-chat-btn"),
    guestImagesBtn: document.getElementById("guest-images-btn"),
    guestSettingsBtn: document.getElementById("guest-settings-btn"),
    guestQuotaPill: document.getElementById("guest-quota-pill"),
    whatCanYouDoBtn: document.getElementById("what-can-you-do-btn"),
    nameOnboardModal: document.getElementById("name-onboard-modal"),
    nameOnboardForm: document.getElementById("name-onboard-form"),
    onboardNameInput: document.getElementById("onboard-name-input"),
    onboardError: document.getElementById("onboard-error"),
    onboardSubmitBtn: document.getElementById("onboard-submit-btn"),
    welcomeHeading: document.querySelector("#welcome-view h1"),
    userAvatar: document.getElementById("user-avatar"),
    userDisplayName: document.getElementById("user-display-name"),
    userRoleBadge: document.getElementById("user-role-badge"),
    logoutBtn: document.getElementById("logout-btn"),
    adminRefreshBtn: document.getElementById("admin-refresh-btn"),
    adminUsersList: document.getElementById("admin-users-list"),
    adminFeedback: document.getElementById("admin-feedback"),
    dbSizePill: document.getElementById("db-size-pill"),
    dbSecurityInfo: document.getElementById("db-security-info"),
    dbCountsGrid: document.getElementById("db-counts-grid"),
    adminAuditList: document.getElementById("admin-audit-list"),
  };

  function uid() {
    return "c_" + Date.now().toString(36) + "_" + Math.random().toString(36).slice(2, 7);
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function stripMarkdownForSpeech(md) {
    return String(md || "")
      .replace(/```[\s\S]*?```/g, " Code snippet omitted. ")
      .replace(/`([^`]+)`/g, "$1")
      .replace(/[#*_>`~]+/g, " ")
      .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .replace(/\s+/g, " ")
      .trim();
  }

  function formatMathFallback(tex) {
    let s = String(tex || "").trim();
    s = s.replace(/\\left\s*/g, "").replace(/\\right\s*/g, "");
    s = s.replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, "($1)/($2)");
    s = s.replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, "($1)/($2)");
    const map = {
      "\\partial": "∂", "\\implies": "⇒", "\\Rightarrow": "⇒", "\\rightarrow": "→", "\\to": "→",
      "\\cdot": "·", "\\times": "×", "\\div": "÷", "\\pm": "±", "\\le": "≤", "\\leq": "≤",
      "\\ge": "≥", "\\geq": "≥", "\\neq": "≠", "\\ne": "≠", "\\approx": "≈", "\\infty": "∞",
      "\\int": "∫", "\\sum": "∑", "\\prod": "∏", "\\sqrt": "√", "\\pi": "π", "\\theta": "θ",
      "\\alpha": "α", "\\beta": "β", "\\gamma": "γ", "\\delta": "δ", "\\lambda": "λ", "\\mu": "μ",
      "\\sigma": "σ", "\\phi": "φ", "\\omega": "ω", "\\Delta": "Δ", "\\Sigma": "Σ",
      "\\sin": "sin", "\\cos": "cos", "\\tan": "tan", "\\cot": "cot", "\\sec": "sec", "\\csc": "csc",
      "\\log": "log", "\\ln": "ln", "\\lim": "lim", "\\quad": "  ", "\\qquad": "    ", "\\,": " ",
    };
    for (const [k, v] of Object.entries(map)) s = s.split(k).join(v);
    s = s.replace(/\\text\{([^{}]+)\}/g, "$1").replace(/\\mathrm\{([^{}]+)\}/g, "$1");
    s = s.replace(/\^\{([^{}]+)\}/g, "^($1)").replace(/_\{([^{}]+)\}/g, "_($1)");
    return escapeHtml(s);
  }

  function renderMathExpr(tex, displayMode) {
    const clean = String(tex || "").trim();
    if (!clean) return "";
    if (window.katex && typeof window.katex.renderToString === "function") {
      try {
        return window.katex.renderToString(clean, {
          displayMode: Boolean(displayMode),
          throwOnError: false,
          strict: false,
        });
      } catch {}
    }
    const fb = formatMathFallback(clean);
    return displayMode
      ? `<span class="math-fallback math-fallback-block">${fb}</span>`
      : `<span class="math-fallback">${fb}</span>`;
  }

  function renderMarkdown(md) {
    if (!md) return "";
    const codeBlocks = [];
    const mathBlocks = [];
    let text = String(md).replace(/\r\n/g, "\n");

    text = text.replace(/```([a-zA-Z0-9_+-]*)\n?([\s\S]*?)```/g, (_, lang, code) => {
      const idx = codeBlocks.length;
      const cleanCode = code.replace(/\n$/, "");
      const safeCode = escapeHtml(cleanCode);
      const l = (lang || "").trim().toLowerCase();
      const label = lang ? `data-lang="${escapeHtml(lang)}"` : "";
      const isWebPreview =
        ["html", "htm", "css"].includes(l) ||
        /^\s*(<!doctype\s+html|<html[\s>])/i.test(cleanCode);
      const previewBtn = isWebPreview
        ? `<button class="preview-code-btn" type="button" title="Live Preview">▶ Preview</button>`
        : "";
      codeBlocks.push(
        `<pre><div class="code-actions">${previewBtn}<button class="copy-code-btn" type="button">Copy</button></div><code ${label}>${safeCode}</code></pre>`
      );
      return `@@CODEBLOCK_${idx}@@`;
    });

    // Extract LaTeX display math ($$...$$ and \[...\]) before HTML escaping / italic parsing
    const stashMath = (expr, displayMode) => {
      const idx = mathBlocks.length;
      mathBlocks.push(renderMathExpr(expr, displayMode));
      return displayMode ? `\n@@MATHBLOCK_${idx}@@\n` : `@@MATHINLINE_${idx}@@`;
    };
    text = text.replace(/\$\$([\s\S]+?)\$\$/g, (_, expr) => stashMath(expr, true));
    text = text.replace(/\\\[([\s\S]+?)\\\]/g, (_, expr) => stashMath(expr, true));
    text = text.replace(/\\\(([\s\S]+?)\\\)/g, (_, expr) => stashMath(expr, false));
    // Inline $...$ — carefully ignore currency prices like "$100" or "$50 and $60"
    text = text.replace(/(?<!\\)\$(?!\s)((?:\\\$|[^$\n])+?)(?<!\s)\$/g, (full, expr) => {
      const trimmed = expr.trim();
      if (!trimmed) return full;
      // Plain number / currency like "$100" or "$1,200.50" is NOT math
      if (/^\d[\d,.\s]*$/.test(trimmed)) return full;
      // If it doesn't contain any math cue (\, ^, _, =, +, -, *, /, letters) skip
      if (!/[\\^_=+\-*/a-zA-Z]/.test(trimmed)) return full;
      return stashMath(trimmed, false);
    });

    text = escapeHtml(text);

    const inline = (s) =>
      s
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/(^|[^*])\*([^*]+)\*/g, "$1<em>$2</em>");

    const lines = text.split("\n");
    const out = [];
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];

      if (/^@@CODEBLOCK_\d+@@$/.test(line.trim())) {
        const idx = Number(line.trim().match(/\d+/)[0]);
        out.push(codeBlocks[idx]);
        i++;
        continue;
      }

      if (/^@@MATHBLOCK_\d+@@$/.test(line.trim())) {
        const idx = Number(line.trim().match(/\d+/)[0]);
        out.push(mathBlocks[idx]);
        i++;
        continue;
      }

      if (!line.trim()) {
        i++;
        continue;
      }

      if (/^\s*(?:[-*_]\s*){3,}$/.test(line)) {
        out.push('<hr class="md-hr" />');
        i++;
        continue;
      }

      const hm = line.match(/^(#{1,6})\s+(.*)$/);
      if (hm) {
        const lvl = hm[1].length;
        out.push(`<h${lvl}>${inline(hm[2])}</h${lvl}>`);
        i++;
        continue;
      }

      if (line.startsWith("&gt; ")) {
        const q = [];
        while (i < lines.length && lines[i].startsWith("&gt; ")) {
          q.push(inline(lines[i].slice(5)));
          i++;
        }
        out.push(`<blockquote>${q.join("<br>")}</blockquote>`);
        continue;
      }

      if (
        line.includes("|") &&
        i + 1 < lines.length &&
        /^\s*\|?\s*[:\-]+\s*(\|\s*[:\-]+\s*)+\|?\s*$/.test(lines[i + 1])
      ) {
        const parseRow = (r) =>
          r
            .trim()
            .replace(/^\||\|$/g, "")
            .split("|")
            .map((c) => inline(c.trim()));
        const headers = parseRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes("|") && lines[i].trim() !== "") {
          rows.push(parseRow(lines[i]));
          i++;
        }
        out.push(
          "<table><thead><tr>" +
            headers.map((h) => `<th>${h}</th>`).join("") +
            "</tr></thead><tbody>" +
            rows.map((r) => "<tr>" + r.map((c) => `<td>${c}</td>`).join("") + "</tr>").join("") +
            "</tbody></table>"
        );
        continue;
      }

      if (/^\s*[-*]\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
          items.push(`<li>${inline(lines[i].replace(/^\s*[-*]\s+/, ""))}</li>`);
          i++;
        }
        out.push(`<ul>${items.join("")}</ul>`);
        continue;
      }

      if (/^\s*\d+\.\s+/.test(line)) {
        const startMatch = line.match(/^\s*(\d+)\.\s+/);
        const startNum = startMatch ? Number(startMatch[1]) : 1;
        const items = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          items.push(`<li>${inline(lines[i].replace(/^\s*\d+\.\s+/, ""))}</li>`);
          i++;
        }
        const startAttr = startNum > 1 ? ` start="${startNum}"` : "";
        out.push(`<ol${startAttr}>${items.join("")}</ol>`);
        continue;
      }

      const pLines = [];
      while (
        i < lines.length &&
        lines[i].trim() !== "" &&
        !/^(#{1,6})\s+/.test(lines[i]) &&
        !/^\s*(?:[-*_]\s*){3,}$/.test(lines[i]) &&
        !/^\s*[-*]\s+/.test(lines[i]) &&
        !/^\s*\d+\.\s+/.test(lines[i]) &&
        !lines[i].startsWith("&gt; ") &&
        !/^@@CODEBLOCK_\d+@@$/.test(lines[i].trim()) &&
        !/^@@MATHBLOCK_\d+@@$/.test(lines[i].trim())
      ) {
        pLines.push(inline(lines[i]));
        i++;
      }
      out.push(`<p>${pLines.join("<br>")}</p>`);
    }

    return out
      .join("\n")
      .replace(/@@MATH(?:BLOCK|INLINE)_(\d+)@@/g, (_, idx) => mathBlocks[Number(idx)] || "")
      .replace(/@@CODEBLOCK_(\d+)@@/g, (_, idx) => codeBlocks[Number(idx)] || "");
  }

  function getQuickReplySuggestions(msg) {
    const txt = String(msg.content || "");
    const hasMath = /\$\$|\\frac|\\partial|\\int|\\sum|\\sin|\\cos|\\tan/.test(txt);
    const hasCode = /```/.test(txt);
    const hasFiles = Array.isArray(msg.sources) && msg.sources.length > 0;
    if (hasMath) {
      return [
        { label: "Explain simpler", prompt: "Explain this step-by-step in simpler words." },
        { label: "Practice question", prompt: "Give me one similar practice question with solution." },
        { label: "Shorter", prompt: "Summarize the solution briefly." },
      ];
    }
    if (hasCode) {
      return [
        { label: "Explain code", prompt: "Explain how this code works line by line." },
        { label: "Find bugs", prompt: "Check this code for any edge cases or bugs." },
        { label: "Optimize", prompt: "Can you make this code cleaner or faster?" },
      ];
    }
    if (hasFiles) {
      return [
        { label: "Double-check", prompt: "Double-check your previous answer carefully against the attached file/photo." },
        { label: "Short notes", prompt: "Make concise bullet-point short notes from this." },
        { label: "Quiz me", prompt: "Create a 5-question multiple-choice quiz from this." },
      ];
    }
    return [
      { label: "Explain simpler", prompt: "Explain that in simpler words." },
      { label: "Give example", prompt: "Give me a clear practical example." },
      { label: "Shorter", prompt: "Make that shorter and more to the point." },
    ];
  }

  function extractJsonBlock(md, langTag) {
    const re = new RegExp("```" + langTag + "[ \\t]*\\r?\\n?([\\s\\S]*?)```", "i");
    const m = String(md || "").match(re);
    if (!m) return null;
    try {
      const cleaned = m[1].trim().replace(/,\s*([}\]])/g, "$1");
      const parsed = JSON.parse(cleaned);
      return Array.isArray(parsed) ? parsed : null;
    } catch {
      return null;
    }
  }

  function attachStudyWidgets(row, content) {
    if (!content) return;
    const bubbleText = row.querySelector(".bubble-text");
    if (!bubbleText) return;

    // 1. Interactive Flip-Card Flashcards (```flashcards JSON array of {q, a})
    const cards = extractJsonBlock(content, "flashcards");
    if (cards && cards.length) {
      const valid = cards.filter((c) => c && (c.q || c.front) && (c.a || c.back));
      if (valid.length) {
        const deck = document.createElement("div");
        deck.className = "study-deck";
        let cur = 0;
        let flipped = false;
        const renderCard = () => {
          const item = valid[cur];
          const q = item.q || item.front;
          const a = item.a || item.back;
          deck.innerHTML = `
            <div class="study-deck-head">
              <strong>🃏 Flashcards (${cur + 1} / ${valid.length})</strong>
              <span>Tap card to flip</span>
            </div>
            <div class="flashcard-stage${flipped ? " flipped" : ""}" role="button" tabindex="0">
              <div class="flashcard-side">${flipped ? "Answer" : "Question"}</div>
              <div class="flashcard-text">${renderMarkdown(String(flipped ? a : q))}</div>
            </div>
            <div class="flashcard-nav">
              <button type="button" class="btn btn-secondary btn-sm fc-prev" ${cur === 0 ? "disabled" : ""}>← Prev</button>
              <button type="button" class="btn btn-secondary btn-sm fc-flip">${flipped ? "Show Question" : "Flip Card"}</button>
              <button type="button" class="btn btn-secondary btn-sm fc-next" ${cur === valid.length - 1 ? "disabled" : ""}>Next →</button>
            </div>
          `;
          const flipFn = () => { flipped = !flipped; renderCard(); };
          deck.querySelector(".flashcard-stage").addEventListener("click", flipFn);
          deck.querySelector(".fc-flip").addEventListener("click", flipFn);
          deck.querySelector(".fc-prev")?.addEventListener("click", () => { if (cur > 0) { cur--; flipped = false; renderCard(); } });
          deck.querySelector(".fc-next")?.addEventListener("click", () => { if (cur < valid.length - 1) { cur++; flipped = false; renderCard(); } });
        };
        renderCard();
        bubbleText.appendChild(deck);
        // Hide the raw JSON code block (case-insensitive) so UI stays sleek
        bubbleText.querySelectorAll("pre code").forEach((el) => {
          if ((el.dataset.lang || "").toLowerCase() === "flashcards") el.closest("pre")?.remove();
        });
      }
    }

    // 2. Interactive Multiple-Choice Quiz (```quiz JSON array of {q, options, answer, explanation})
    const quiz = extractJsonBlock(content, "quiz");
    if (quiz && quiz.length) {
      const valid = quiz.filter((q) => q && q.q && Array.isArray(q.options) && q.options.length >= 2);
      if (valid.length) {
        const deck = document.createElement("div");
        deck.className = "study-deck";
        let score = 0;
        let answered = 0;
        const head = document.createElement("div");
        head.className = "study-deck-head";
        head.innerHTML = `<strong>🎓 Interactive Quiz (${valid.length} Qs)</strong><span class="quiz-score">Score: 0 / ${valid.length}</span>`;
        deck.appendChild(head);
        valid.forEach((item, qi) => {
          const card = document.createElement("div");
          card.className = "quiz-card";
          const correctIdx = typeof item.answer === "number" ? item.answer : Math.max(0, item.options.indexOf(item.answer));
          card.innerHTML = `
            <div class="quiz-q">${qi + 1}. ${escapeHtml(item.q)}</div>
            <div class="quiz-opts">${item.options.map((opt, oi) => `<button type="button" class="quiz-opt" data-oi="${oi}">${escapeHtml(String(opt))}</button>`).join("")}</div>
            <div class="quiz-exp hidden"></div>
          `;
          const opts = card.querySelectorAll(".quiz-opt");
          const expEl = card.querySelector(".quiz-exp");
          opts.forEach((btn) => {
            btn.addEventListener("click", () => {
              const chosen = Number(btn.dataset.oi);
              answered++;
              if (chosen === correctIdx) score++;
              opts.forEach((b, bi) => {
                b.disabled = true;
                if (bi === correctIdx) b.classList.add("correct");
                else if (bi === chosen && chosen !== correctIdx) b.classList.add("wrong");
              });
              if (item.explanation) {
                expEl.textContent = item.explanation;
                expEl.classList.remove("hidden");
              }
              head.querySelector(".quiz-score").textContent = `Score: ${score} / ${valid.length}`;
            });
          });
          deck.appendChild(card);
        });
        bubbleText.appendChild(deck);
        bubbleText.querySelectorAll("pre code").forEach((el) => {
          if ((el.dataset.lang || "").toLowerCase() === "quiz") el.closest("pre")?.remove();
        });
      }
    }
  }

  function fileIcon(kind) {
    if (kind === "image") return "🖼️";
    if (kind === "pdf") return "📕";
    if (kind === "docx") return "📘";
    if (kind === "spreadsheet") return "📊";
    return "📄";
  }

  function formatBytes(b) {
    if (b < 1024) return `${b} B`;
    if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`;
    return `${(b / (1024 * 1024)).toFixed(1)} MB`;
  }

  // ---------------------------------------------------------------------------
  // Multi-Chat History Persistence
  // ---------------------------------------------------------------------------
  function chatsKey() {
    return state.user ? `${CHATS_KEY}_${state.user.username}` : CHATS_KEY;
  }

  function activeChatKey() {
    return state.user ? `${ACTIVE_CHAT_KEY}_${state.user.username}` : ACTIVE_CHAT_KEY;
  }

  function saveChats() {
    try {
      // NEVER persist locked chat titles or messages in browser localStorage!
      const safe = state.chats.slice(0, 40).map((c) =>
        c.locked
          ? { id: c.id, title: "Locked Chat", customTitle: true, pinned: Boolean(c.pinned), locked: true, updatedAt: c.updatedAt, messages: [] }
          : c
      );
      localStorage.setItem(chatsKey(), JSON.stringify(safe));
      const activeObj = state.chats.find((c) => c.id === state.activeChatId);
      if (state.activeChatId && (!activeObj || !activeObj.locked)) {
        localStorage.setItem(activeChatKey(), state.activeChatId);
      }
    } catch {}
  }

  function updateChatLockUI() {
    if (els.chatLockStatusText && els.chatLockPinBtn) {
      els.chatLockStatusText.textContent = state.pinSet
        ? (state.biometricSet ? "PIN + Fingerprint Unlock active." : "PIN is active. Use 🔒 on any chat to hide it privately.")
        : "No PIN set yet. Lock any chat so others on this account can't read it.";
      els.chatLockPinBtn.textContent = state.pinSet ? "Change PIN" : "Set PIN";
    }
    if (els.biometricEnableBtn) {
      const supported = Boolean(window.PublicKeyCredential && navigator.credentials);
      els.biometricEnableBtn.classList.toggle("hidden", !state.pinSet || !supported);
      els.biometricEnableBtn.textContent = state.biometricSet ? "Fingerprint ✓" : "Enable Fingerprint";
    }
    if (els.lockChatBtn) {
      const active = state.chats.find((c) => c.id === state.activeChatId);
      if (!active || !state.messages.length) {
        els.lockChatBtn.classList.add("hidden");
      } else {
        els.lockChatBtn.classList.remove("hidden");
        els.lockChatBtn.textContent = active.locked ? "🔒 Re-lock" : "🔒 Lock";
      }
    }
  }

  function openPinModal(mode, chatId = null) {
    state.pinModalMode = mode;
    state.pinTargetChatId = chatId;
    els.pinError.classList.add("hidden");
    els.pinCurrentInput.value = "";
    els.pinMainInput.value = "";
    els.pinConfirmInput.value = "";
    els.pinCurrentGroup.classList.toggle("hidden", mode !== "change");
    els.pinConfirmGroup.classList.toggle("hidden", mode !== "set" && mode !== "change");
    els.pinBiometricBtn?.classList.toggle("hidden", !(mode === "unlock" && state.biometricSet && window.PublicKeyCredential));

    if (mode === "set") {
      els.pinModalTitle.textContent = "🔒 Set Chat Lock PIN";
      els.pinModalSub.textContent = "Create a private PIN (4–16 digits/chars). It locks selected chats from anyone else using this account.";
      els.pinMainLabel.textContent = "New PIN";
      els.pinSubmitBtn.textContent = "Save PIN & Lock";
    } else if (mode === "change") {
      els.pinModalTitle.textContent = "🔑 Change Chat Lock PIN";
      els.pinModalSub.textContent = "Enter your current PIN, then choose a new one.";
      els.pinMainLabel.textContent = "New PIN";
      els.pinSubmitBtn.textContent = "Update PIN";
    } else if (mode === "remove-lock") {
      els.pinModalTitle.textContent = "🗝 Remove Chat Lock";
      els.pinModalSub.textContent = "Enter your PIN to make this chat normal again.";
      els.pinMainLabel.textContent = "Chat Lock PIN";
      els.pinSubmitBtn.textContent = "Remove Lock";
    } else if (mode === "unlock-folder") {
      els.pinModalTitle.textContent = "🔒 Locked Chats";
      els.pinModalSub.textContent = "Enter your Chat Lock PIN once to view all your locked chats together.";
      els.pinMainLabel.textContent = "Chat Lock PIN";
      els.pinSubmitBtn.textContent = "Unlock All";
    } else {
      els.pinModalTitle.textContent = "🔒 Unlock Private Chat";
      els.pinModalSub.textContent = "Enter your Chat Lock PIN to view this private conversation.";
      els.pinMainLabel.textContent = "Chat Lock PIN";
      els.pinSubmitBtn.textContent = "Unlock";
    }
    els.pinModal.classList.remove("hidden");
    setTimeout(() => (mode === "change" ? els.pinCurrentInput : els.pinMainInput).focus(), 40);
  }

  async function lockChatById(chatId) {
    const chat = state.chats.find((c) => c.id === chatId);
    if (!chat) return;
    if (!state.pinSet) {
      state.pinPendingLockChatId = chatId;
      openPinModal("set", chatId);
      return;
    }
    await syncChatToServer(chat);
    const res = await fetch(`/api/chats/${encodeURIComponent(chatId)}/lock`, { method: "POST" });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      alert(data.detail || "Could not lock chat.");
      return;
    }
    delete state.unlockedTokens[chatId];
    chat.locked = true;
    chat.title = "Locked Chat";
    chat.customTitle = true;
    chat.messages = [];
    if (state.activeChatId === chatId) {
      state.activeChatId = null;
      state.messages = [];
      localStorage.removeItem(activeChatKey());
    }
    saveChats();
    renderChatHistory();
    renderMessages();
    updateChatLockUI();
  }

  function deriveChatTitle(msgs) {
    const firstUser = (msgs || []).find((m) => m.role === "user" && m.content);
    if (!firstUser) return "New Chat";
    const t = firstUser.content.replace(/\s+/g, " ").trim();
    return t.length > 36 ? t.slice(0, 36) + "…" : t;
  }

  async function syncChatToServer(chat) {
    if (!state.user || !chat || !chat.id) return;
    const tok = state.unlockedTokens[chat.id];
    if (chat.locked && !tok) return;
    const headers = { "Content-Type": "application/json" };
    if (tok) headers["X-Chat-Unlock-Token"] = tok;
    try {
      await fetch(`/api/chats/${encodeURIComponent(chat.id)}`, {
        method: "PUT",
        headers,
        body: JSON.stringify({
          title: chat.title || "New Chat",
          customTitle: Boolean(chat.customTitle),
          pinned: Boolean(chat.pinned),
          folder: String(chat.folder || ""),
          messages: (chat.messages || []).filter((m) => !m.streaming).slice(-80),
        }),
      });
    } catch {}
  }

  function syncActiveChat() {
    if (!state.user) return;
    if (!state.messages.length) return;
    let chat;
    if (!state.activeChatId) {
      state.activeChatId = uid();
      chat = {
        id: state.activeChatId,
        title: deriveChatTitle(state.messages),
        updatedAt: Date.now(),
        messages: state.messages.slice(-80),
      };
      state.chats.unshift(chat);
    } else {
      chat = state.chats.find((c) => c.id === state.activeChatId);
      if (!chat) {
        chat = {
          id: state.activeChatId,
          title: deriveChatTitle(state.messages),
          updatedAt: Date.now(),
          messages: [],
        };
        state.chats.unshift(chat);
      }
      if (!chat.customTitle) chat.title = deriveChatTitle(state.messages);
      chat.messages = state.messages.slice(-80);
      chat.updatedAt = Date.now();
      state.chats = [chat, ...state.chats.filter((c) => c.id !== chat.id)];
    }
    saveChats();
    renderChatHistory();
    updateChatLockUI();
    syncChatToServer(chat);
  }

  async function loadChatsFromServer() {
    state.chats = [];
    state.activeChatId = null;
    state.messages = [];
    state.unlockedTokens = {};
    if (!state.user) return;
    try {
      const res = await fetch("/api/chats");
      if (res.ok) {
        const data = await res.json();
        state.chats = data.chats || [];
        state.pinSet = Boolean(data.pin_set);
        state.biometricSet = Boolean(data.biometric_set);
      }
    } catch {}

    // One-time migration from browser localStorage into encrypted SQLite DB
    if (!state.chats.length) {
      let legacy = [];
      try {
        legacy = JSON.parse(localStorage.getItem(chatsKey()) || "[]") || [];
        if (!legacy.length && state.user.role === "admin") {
          legacy = JSON.parse(localStorage.getItem(CHATS_KEY) || "[]") || [];
        }
        if (!legacy.length && state.user.role === "admin") {
          const oldMsgs = JSON.parse(localStorage.getItem(OLD_STORAGE_KEY) || "[]") || [];
          if (oldMsgs.length) {
            legacy = [{ id: uid(), title: deriveChatTitle(oldMsgs), updatedAt: Date.now(), messages: oldMsgs }];
          }
        }
      } catch {}
      if (legacy.length) {
        state.chats = legacy;
        for (const ch of legacy.slice(0, 20)) {
          await syncChatToServer(ch);
        }
      }
    }

    // Always open on a fresh New Chat screen on app launch/reopen (all past chats remain in the sidebar)
    state.activeChatId = null;
    state.messages = [];
    localStorage.removeItem(activeChatKey());
    updateChatLockUI();
    saveChats();
  }

  function renderChatHistory() {
    const q = (state.chatFilter || "").trim().toLowerCase();
    const fKey = (state.activeFolder || "").trim().toLowerCase();
    const sorted = [...state.chats].sort((a, b) => (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0) || (b.updatedAt || 0) - (a.updatedAt || 0));
    const allLocked = sorted.filter((c) => Boolean(c.locked));
    const allNormal = sorted.filter((c) => !c.locked);

    els.chatsCount.textContent = String(state.chats.length);
    els.chatHistoryList.innerHTML = "";

    // If inside the unified Locked Chats folder view, show ALL locked chats together!
    if (state.lockedFolderOpen && allLocked.length) {
      const hdr = document.createElement("div");
      hdr.className = "locked-folder-header";
      hdr.innerHTML = `
        <button type="button" class="lf-back">← Back</button>
        <span>🔒 Locked (${allLocked.length})</span>
        <button type="button" class="lf-relock">Lock</button>
      `;
      hdr.querySelector(".lf-back").addEventListener("click", () => {
        state.lockedFolderOpen = false;
        renderChatHistory();
      });
      hdr.querySelector(".lf-relock").addEventListener("click", () => {
        state.lockedFolderOpen = false;
        state.unlockedTokens = {};
        for (const lc of allLocked) {
          lc.title = "Locked Chat";
          lc.messages = [];
          if (state.activeChatId === lc.id) {
            state.activeChatId = null;
            state.messages = [];
          }
        }
        saveChats();
        renderChatHistory();
        renderMessages();
        updateChatLockUI();
      });
      els.chatHistoryList.appendChild(hdr);
    }

    let listToRender;
    if (state.lockedFolderOpen && allLocked.length) {
      listToRender = allLocked.filter((c) =>
        !q || (c.title || "").toLowerCase().includes(q) || (c.messages || []).some((m) => (m.content || "").toLowerCase().includes(q))
      );
    } else {
      // Single WhatsApp-style "Locked Chats (N)" row at the top — no duplicate "Locked Chat" clutter!
      if (allLocked.length > 0 && !q && !fKey) {
        const folderRow = document.createElement("div");
        folderRow.className = "locked-folder-row";
        folderRow.innerHTML = `<span>🔒 Locked Chats</span><span class="locked-folder-count">${allLocked.length}</span>`;
        folderRow.addEventListener("click", () => {
          const hasAllTokens = allLocked.every((c) => Boolean(state.unlockedTokens[c.id]));
          if (hasAllTokens) {
            state.lockedFolderOpen = true;
            renderChatHistory();
          } else {
            openPinModal("unlock-folder", null);
          }
        });
        els.chatHistoryList.appendChild(folderRow);
      }
      const byFolder = fKey
        ? allNormal.filter((c) => String(c.folder || "").toLowerCase() === fKey)
        : allNormal;
      listToRender = q
        ? byFolder.filter(
            (c) =>
              (c.title || "").toLowerCase().includes(q) ||
              (c.messages || []).some((m) => (m.content || "").toLowerCase().includes(q))
          )
        : byFolder;
    }

    if (!listToRender.length) {
      if (!(allLocked.length > 0 && !q && !fKey && !state.lockedFolderOpen)) {
        const empty = document.createElement("div");
        empty.className = "empty-history";
        empty.textContent = q || fKey ? "No matching chats" : state.lockedFolderOpen ? "No locked chats" : "No chats yet";
        els.chatHistoryList.appendChild(empty);
      }
      return;
    }

    for (const chat of listToRender) {
      const item = document.createElement("div");
      item.className = `chat-item ${chat.id === state.activeChatId ? "active" : ""}`;

      const icon = chat.locked ? "🔓 " : chat.pinned ? "📌 " : "💬 ";
      const folderTag = chat.folder ? ` <span style="color:var(--text-muted);font-size:0.66rem;">[${escapeHtml(chat.folder)}]</span>` : "";
      item.innerHTML = `
        <span class="chat-item-title" title="${escapeHtml(chat.title)}">${icon}${escapeHtml(chat.title)}${folderTag}</span>
        <div class="chat-item-actions">
          <button class="folder" type="button" title="Move to folder (${escapeHtml(chat.folder || "None")})">📁</button>
          <button class="lock" type="button" title="${chat.locked ? "Re-lock chat" : "Lock private chat"}">🔒</button>
          ${chat.locked ? '<button class="removelock" type="button" title="Remove lock permanently">🗝</button>' : ""}
          <button class="pin" type="button" title="${chat.pinned ? "Unpin" : "Pin"}">${chat.pinned ? "📍" : "📌"}</button>
          <button class="ren" type="button" title="Rename">✎</button>
          <button class="del" type="button" title="Delete">🗑</button>
        </div>
      `;
      item.addEventListener("click", (e) => {
        if (e.target.closest(".chat-item-actions")) return;
        stopSpeaking();
        closeMobileDrawer();
        state.activeChatId = chat.id;
        state.messages = [...(chat.messages || [])];
        state.selectedFileIds.clear();
        state.dismissedChatFileIds.clear();
        saveChats();
        renderChatHistory();
        renderFiles();
        renderAttachedChips();
        renderMessages();
        updateChatLockUI();
      });
      item.querySelector(".folder").addEventListener("click", () => {
        const order = ["", "study", "coding", "personal", "work"];
        const cur = order.indexOf(String(chat.folder || "").toLowerCase());
        chat.folder = order[(cur + 1) % order.length];
        saveChats();
        renderChatHistory();
        syncChatToServer(chat);
      });
      item.querySelector(".lock").addEventListener("click", () => lockChatById(chat.id));
      const rmLockBtn = item.querySelector(".removelock");
      if (rmLockBtn) {
        rmLockBtn.addEventListener("click", () => openPinModal("remove-lock", chat.id));
      }
      item.querySelector(".pin").addEventListener("click", () => {
        chat.pinned = !chat.pinned;
        saveChats();
        renderChatHistory();
        syncChatToServer(chat);
      });
      item.querySelector(".ren").addEventListener("click", () => {
        const next = prompt("Rename chat:", chat.title);
        if (next && next.trim()) {
          chat.title = next.trim().slice(0, 60);
          chat.customTitle = true;
          saveChats();
          renderChatHistory();
          syncChatToServer(chat);
        }
      });
      item.querySelector(".del").addEventListener("click", () => {
        confirmDeleteChat(chat.id, chat.title || "this chat");
      });
      els.chatHistoryList.appendChild(item);
    }
  }

  function closeMobileDrawer() {
    els.sidebar?.classList.remove("open");
    els.mobileBackdrop?.classList.add("hidden");
  }

  function openMobileDrawer() {
    els.sidebar?.classList.add("open");
    els.mobileBackdrop?.classList.remove("hidden");
  }

  function startNewChat() {
    stopSpeaking();
    closeMobileDrawer();
    if (state.busy && state.abortCtrl) state.abortCtrl.abort();
    state.activeChatId = null;
    state.messages = [];
    state.selectedFileIds.clear();
    state.dismissedChatFileIds.clear();
    localStorage.removeItem(activeChatKey());
    renderChatHistory();
    renderFiles();
    renderAttachedChips();
    renderMessages();
    updateWelcomeGreeting();
    updateChatLockUI();
    els.chatInput.focus();
  }

  // ---------------------------------------------------------------------------
  // Memory & Creator Modal
  // ---------------------------------------------------------------------------
  async function loadMemory() {
    try {
      const res = await fetch("/api/memory");
      if (res.ok) state.memory = await res.json();
    } catch {}
    renderMemoryModal();
  }

  function renderMemoryModal() {
    const isAdmin = state.user?.role === "admin";
    els.memCreator.value = state.memory.creator || "Karan Kumar";
    els.memCreator.disabled = !isAdmin;
    const items = state.memory.items || [];
    if (!items.length) {
      els.memList.innerHTML = '<div class="empty-history">No saved memories yet. Add a fact above so NEURON remembers it in every chat!</div>';
      return;
    }
    els.memList.innerHTML = "";
    items.forEach((txt, idx) => {
      const row = document.createElement("div");
      row.className = "mem-item";
      row.innerHTML = `<span>${escapeHtml(txt)}</span><button type="button" title="Remove">✕</button>`;
      row.querySelector("button").addEventListener("click", () => {
        state.memory.items.splice(idx, 1);
        renderMemoryModal();
      });
      els.memList.appendChild(row);
    });
  }

  async function saveMemory() {
    els.saveMemoryBtn.disabled = true;
    try {
      const res = await fetch("/api/memory", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          creator: els.memCreator.value.trim() || "Karan Kumar",
          items: state.memory.items || [],
        }),
      });
      if (!res.ok) throw new Error("Failed to save memory");
      state.memory = await res.json();
      els.memFeedback.textContent = "Saved! NEURON will remember this across every chat. 😊";
      els.memFeedback.className = "settings-feedback ok";
    } catch (err) {
      els.memFeedback.textContent = err.message;
      els.memFeedback.className = "settings-feedback err";
    } finally {
      els.saveMemoryBtn.disabled = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Voice Input (Mic) & Read Aloud (TTS)
  // ---------------------------------------------------------------------------
  function toggleMic() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      alert("Voice input isn't supported in this browser. Try Chrome, Edge, or Brave!");
      return;
    }
    if (state.isListening && state.recognition) {
      state.recognition.stop();
      return;
    }
    const rec = new SpeechRec();
    rec.lang = SPEECH_LOCALES[state.language] || "en-IN";
    rec.interimResults = true;
    rec.continuous = false;
    const baseText = els.chatInput.value ? els.chatInput.value.trim() + " " : "";

    rec.onstart = () => {
      state.isListening = true;
      els.micBtn.classList.add("listening");
      els.micBtn.title = "Listening… click to stop";
    };
    rec.onresult = (e) => {
      let transcript = "";
      for (let i = 0; i < e.results.length; i++) {
        transcript += e.results[i][0].transcript;
      }
      els.chatInput.value = baseText + transcript;
      els.chatInput.style.height = "auto";
      els.chatInput.style.height = `${Math.min(els.chatInput.scrollHeight, 180)}px`;
    };
    rec.onerror = () => {
      state.isListening = false;
      els.micBtn.classList.remove("listening");
    };
    rec.onend = () => {
      state.isListening = false;
      els.micBtn.classList.remove("listening");
      els.micBtn.title = "Voice input (speak your question)";
    };
    state.recognition = rec;
    rec.start();
  }

  function stopSpeaking() {
    state._ttsRunId = (state._ttsRunId || 0) + 1;
    if (state.audioEl) {
      try {
        state.audioEl.pause();
        state.audioEl.currentTime = 0;
      } catch {}
      state.audioEl = null;
    }
    if (state.audioUrl) {
      URL.revokeObjectURL(state.audioUrl);
      state.audioUrl = null;
    }
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    state.speakingMsgIdx = null;
  }

  function splitSpeechChunks(raw) {
    const clean = stripMarkdownForSpeech(raw).slice(0, 3200);
    if (!clean) return [];
    const sentences = clean.match(/[^.!?।]+[.!?।]*/g) || [clean];
    const chunks = [];
    let cur = "";
    for (const s of sentences) {
      const piece = s.trim();
      if (!piece) continue;
      // Keep the FIRST chunk short (~140 chars) so voice starts speaking almost instantly!
      const limit = chunks.length === 0 ? 150 : 380;
      if (cur && (cur + " " + piece).length > limit) {
        chunks.push(cur);
        cur = piece;
      } else {
        cur = cur ? cur + " " + piece : piece;
      }
    }
    if (cur) chunks.push(cur);
    return chunks;
  }

  async function fetchTtsBlob(chunkText) {
    const res = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: chunkText,
        language: state.language || "en",
      }),
    });
    if (!res.ok) throw new Error("Neural TTS failed");
    const blob = await res.blob();
    if (!blob || blob.size < 200) throw new Error("Empty audio");
    return blob;
  }

  function createLiveSpeechQueue(msgIdx, onAudioStart) {
    const runId = (state._ttsRunId || 0) + 1;
    state._ttsRunId = runId;
    state.speakingMsgIdx = msgIdx;
    let pending = "";
    const queue = []; // array of Promise<Blob>
    let playing = false;
    let ended = false;
    let startedOnce = false;

    const enqueueChunk = (rawChunk) => {
      const clean = stripMarkdownForSpeech(rawChunk).trim();
      if (!clean) return;
      queue.push({ promise: fetchTtsBlob(clean), text: clean });
      pump();
    };

    const pump = async () => {
      if (playing) return;
      playing = true;
      try {
        while (queue.length && state._ttsRunId === runId) {
          const item = queue.shift();
          let blob;
          try {
            blob = await item.promise;
          } catch {
            if (!startedOnce && onAudioStart) {
              startedOnce = true;
              onAudioStart();
            }
            continue;
          }
          if (state._ttsRunId !== runId) return;
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          state.audioUrl = url;
          state.audioEl = audio;
          await new Promise((resolve) => {
            audio.onplaying = () => {
              if (!startedOnce && onAudioStart) {
                startedOnce = true;
                onAudioStart();
              }
            };
            audio.onended = resolve;
            audio.onerror = () => {
              if (!startedOnce && onAudioStart) {
                startedOnce = true;
                onAudioStart();
              }
              resolve();
            };
            audio.play().catch(() => {
              if (!startedOnce && onAudioStart) {
                startedOnce = true;
                onAudioStart();
              }
              resolve();
            });
          });
          URL.revokeObjectURL(url);
          if (state.audioUrl === url) state.audioUrl = null;
          if (state.audioEl === audio) state.audioEl = null;
        }
      } finally {
        playing = false;
        if (ended && !queue.length && state._ttsRunId === runId) {
          stopSpeaking();
          renderMessages();
        }
      }
    };

    const q = {
      msgIdx,
      pushText(delta) {
        if (state._ttsRunId !== runId) return;
        pending += delta;
        // Fire FIRST chunk quickly (even on comma or ~42 chars) so voice starts right away!
        const firstMode = !startedOnce && queue.length === 0;
        const m = firstMode
          ? pending.match(/^([\s\S]{14,}?[,;.!?।\n]+)\s+([\s\S]*)$/)
          : pending.match(/^([\s\S]{28,}?[.!?।\n]+)\s+([\s\S]*)$/);
        if (m) {
          enqueueChunk(m[1]);
          pending = m[2];
        } else if (pending.length > (firstMode ? 52 : 160)) {
          const maxCut = firstMode ? 48 : 148;
          const cut = pending.lastIndexOf(" ", maxCut);
          if (cut > 16) {
            enqueueChunk(pending.slice(0, cut));
            pending = pending.slice(cut + 1);
          }
        }
      },
      flush() {
        ended = true;
        if (pending.trim()) {
          enqueueChunk(pending);
          pending = "";
        } else if (!playing && !queue.length && state._ttsRunId === runId) {
          if (!startedOnce && onAudioStart) {
            startedOnce = true;
            onAudioStart();
          }
          stopSpeaking();
          renderMessages();
        }
        if (state._liveSpeechQueue === q) state._liveSpeechQueue = null;
      },
    };
    state._liveSpeechQueue = q;
    return q;
  }

  async function toggleSpeak(text, idx) {
    if (state.speakingMsgIdx === idx) {
      stopSpeaking();
      renderMessages();
      return;
    }
    stopSpeaking();
    const runId = (state._ttsRunId || 0) + 1;
    state._ttsRunId = runId;
    state.speakingMsgIdx = idx;
    renderMessages();

    const chunks = splitSpeechChunks(text);
    if (!chunks.length) {
      stopSpeaking();
      renderMessages();
      return;
    }

    try {
      // Prefetch chunk 1 immediately, then pipeline chunk i+1 while chunk i plays!
      let nextPromise = fetchTtsBlob(chunks[0]);
      for (let i = 0; i < chunks.length; i++) {
        const blob = await nextPromise;
        if (state._ttsRunId !== runId || state.speakingMsgIdx !== idx) return;

        // Start fetching the next sentence in parallel while current sentence plays
        if (i + 1 < chunks.length) {
          nextPromise = fetchTtsBlob(chunks[i + 1]);
        }

        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        state.audioUrl = url;
        state.audioEl = audio;
        await new Promise((resolve, reject) => {
          audio.onended = resolve;
          audio.onerror = reject;
          audio.play().catch(reject);
        });
        URL.revokeObjectURL(url);
        if (state.audioUrl === url) state.audioUrl = null;
        if (state.audioEl === audio) state.audioEl = null;
        if (state._ttsRunId !== runId || state.speakingMsgIdx !== idx) return;
      }
      stopSpeaking();
      renderMessages();
    } catch (err) {
      if (state._ttsRunId !== runId) return;
      console.warn("Indian neural TTS fallback:", err);
      stopSpeaking();
      renderMessages();
      alert("Could not play Indian female neural voice. Check your internet connection and try again!");
    }
  }

  // ---------------------------------------------------------------------------
  // UI Status / Providers / Files
  // ---------------------------------------------------------------------------
  function updateBrainUI() {
    const p = state.provider;
    const isOffline = p === "ollama";
    els.privacyBadge.className = `privacy-badge ${isOffline ? "offline" : "cloud"}`;
    els.privacyText.textContent = isOffline
      ? "100% Offline Local · Data stays on laptop"
      : p === "gemini"
        ? "Cloud API · Free tier may log prompts"
        : "Cloud API · Check provider privacy policy";

    const langObj = state.languages.find((l) => l.code === state.language);
    const shortLang = langObj ? langObj.label.split(" (")[0] : "";
    const parts = ["NEURON"];
    if (state.personality === "romantic") parts.push("💕 Romantic");
    if (state.language !== "en" && shortLang) parts.push(shortLang);
    if (state.customMode !== "general") parts.push(state.customMode);
    if (p === "ollama") parts.push("Offline");
    els.activeBrainPill.textContent = parts.join(" · ");

    const needsKey =
      state.user?.role === "admin" &&
      ((p === "gemini" && state.status && !state.status.providers.gemini.configured) ||
        (p === "openai_compat" && state.status && !state.status.providers.openai_compat.configured));
    els.setupBanner.classList.toggle("hidden", !needsKey);
  }

  async function loadLanguages() {
    try {
      const res = await fetch("/api/languages");
      const data = await res.json();
      state.languages = data.languages || [{ code: "en", label: "English" }];
    } catch {
      state.languages = [{ code: "en", label: "English" }];
    }
    els.languageSelect.innerHTML = "";
    for (const l of state.languages) {
      const opt = document.createElement("option");
      opt.value = l.code;
      opt.textContent = l.label;
      els.languageSelect.appendChild(opt);
    }
    const saved = localStorage.getItem(LANG_KEY);
    state.language = saved && state.languages.some((l) => l.code === saved) ? saved : "en";
    els.languageSelect.value = state.language;
    updateBrainUI();
  }

  async function fetchStatus() {
    const res = await fetch("/api/status");
    state.status = await res.json();
    const g = state.status.providers.gemini;
    const o = state.status.providers.ollama;
    const c = state.status.providers.openai_compat;
    const ws = state.status.web_search || { configured: false, key_preview: "" };
    const ig = state.status.image_gen || { cloudflare_configured: false, cf_account_id: "", cf_token_preview: "" };
    const tts = state.status.tts || { sarvam_configured: false, sarvam_preview: "", sarvam_speaker: "simran_hi_latenight", sarvam_pace: "0.85" };

    els.cfgGeminiPreview.textContent = g.configured ? `(Saved: ${g.key_preview})` : "(Not set)";
    els.cfgGeminiModel.value = g.model || "auto";
    els.cfgTavilyPreview.textContent = ws.configured ? `(Saved: ${ws.key_preview})` : "(Not set)";
    els.cfgCfAccount.value = ig.cf_account_id || "";
    els.cfgCfPreview.textContent = ig.cloudflare_configured ? `(Saved: ${ig.cf_token_preview})` : "(Not set)";
    els.cfgSarvamPreview.textContent = tts.sarvam_configured ? `(Active: ${tts.sarvam_preview})` : "(Not set · using free edge-tts)";
    els.cfgSarvamSpeaker.value = tts.sarvam_speaker || "simran_hi_latenight";
    els.cfgSarvamPace.value = tts.sarvam_pace || "0.85";
    els.cfgOllamaUrl.value = o.base_url || "http://localhost:11434";
    els.cfgOllamaModel.value = o.model || "";
    els.cfgCompatUrl.value = c.base_url || "https://integrate.api.nvidia.com/v1";
    els.cfgCompatPreview.textContent = c.configured ? `(Saved: ${c.key_preview})` : "(Not set)";
    els.cfgCompatModel.value = c.model || "";

    const ex = state.status.extras;
    if (ex) {
      const setText = (id, txt) => { const el = document.getElementById(id); if (el) el.textContent = txt; };
      const setVal = (id, val) => { const el = document.getElementById(id); if (el) el.value = val || ""; };
      setText("cfg-groq-preview", ex.groq_configured ? `(Saved: ${ex.groq_preview})` : "(Not set)");
      setVal("cfg-admin-email", ex.admin_email);
      setVal("cfg-google-id", ex.google_client_id);
      setText("cfg-google-preview", ex.google_secret_preview ? `(Secret saved: ${ex.google_secret_preview})` : "(Not set)");
      setVal("cfg-github-id", ex.github_client_id);
      setText("cfg-github-preview", ex.github_secret_preview ? `(Secret saved: ${ex.github_secret_preview})` : "(Not set)");
      setVal("cfg-facebook-id", ex.facebook_app_id);
      setText("cfg-facebook-preview", ex.facebook_secret_preview ? `(Secret saved: ${ex.facebook_secret_preview})` : "(Not set)");
      setVal("cfg-twitter-id", ex.twitter_client_id);
      setText("cfg-twitter-preview", ex.twitter_secret_preview ? `(Secret saved: ${ex.twitter_secret_preview})` : "(Not set)");
      setText("cfg-resend-preview", ex.resend_configured ? `(Saved: ${ex.resend_preview})` : "(Not set)");
      setVal("cfg-email-from", ex.email_from);
      setVal("cfg-smtp-user", ex.smtp_user);
      setText("cfg-smtp-preview", ex.smtp_pass_configured ? `(Pass saved: ${ex.smtp_pass_preview})` : "(Not set)");
    }

    if (ws.configured) {
      els.webSearchLabel.textContent = "🌐 Live Web Search (Tavily + News · Active)";
    } else {
      els.webSearchLabel.textContent = "🌐 Live Web Search (Free News + Web · Active)";
    }
    if (!state._webSearchInitDone) {
      state.webSearch = true;
      els.webSearchToggle.checked = true;
      state._webSearchInitDone = true;
    }

    updateBrainUI();
  }

  async function loadModels() {
    // Preserve the user's selected model when changing/refreshing models, and keep attached files intact!
    const prevModel = state.model;
    const p = state.provider;
    els.modelSelect.innerHTML = "";
    const addOpt = (val, label) => {
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = label;
      els.modelSelect.appendChild(opt);
    };
    if (p === "gemini") addOpt("auto", "Auto (Best available Flash)");

    try {
      const res = await fetch(`/api/models?provider=${encodeURIComponent(p)}`);
      if (!res.ok) throw new Error((await res.json()).detail || "Failed");
      const data = await res.json();
      const modelList = data.models || [];
      if (p !== "gemini" && !modelList.length) {
        addOpt("", "No models found");
      } else {
        for (const m of modelList) {
          addOpt(m, m === data.recommended ? `${m} ★` : m);
        }
        if (prevModel && (prevModel === "auto" || modelList.includes(prevModel))) {
          els.modelSelect.value = prevModel;
        } else if (p === "gemini") {
          els.modelSelect.value = state.status?.providers?.gemini?.model || "auto";
        } else if (data.recommended) {
          els.modelSelect.value = data.recommended;
        }
      }
      state.model = els.modelSelect.value || "auto";
    } catch {
      if (p !== "gemini") {
        addOpt("", p === "ollama" ? "Start Ollama locally" : "Add API key in Settings");
      }
      state.model = els.modelSelect.value || "auto";
    }
    updateBrainUI();
    renderAttachedChips();
  }

  async function fetchFiles() {
    const res = await fetch("/api/files");
    const data = await res.json();
    state.files = data.files || [];
    const validIds = new Set(state.files.map((f) => f.id));
    for (const id of [...state.selectedFileIds]) {
      if (!validIds.has(id)) state.selectedFileIds.delete(id);
    }
    renderFiles();
    renderAttachedChips();
  }

  function renderFiles() {
    if (!state.files.length) {
      els.fileList.innerHTML =
        '<div class="empty-files">No files uploaded yet.<br/>Drag &amp; drop PDF, Excel, Word, Images, or Text anywhere.</div>';
      return;
    }
    els.fileList.innerHTML = "";
    for (const f of state.files) {
      const checked = state.selectedFileIds.has(f.id);
      const item = document.createElement("div");
      item.className = `file-item ${checked ? "selected" : ""}`;
      item.innerHTML = `
        <input type="checkbox" ${checked ? "checked" : ""} aria-label="Attach ${escapeHtml(f.original_name)}" />
        <div class="file-meta">
          <div class="file-name" title="${escapeHtml(f.original_name)}">${fileIcon(f.kind)} ${escapeHtml(f.original_name)}</div>
          <div class="file-sub">${escapeHtml(f.summary)} · ${formatBytes(f.size_bytes)}</div>
        </div>
        <div class="file-actions">
          <button class="prev" title="Preview">👁</button>
          <button class="del" title="Delete">🗑</button>
        </div>
      `;
      const cb = item.querySelector('input[type="checkbox"]');
      cb.addEventListener("change", () => {
        if (cb.checked) state.selectedFileIds.add(f.id);
        else state.selectedFileIds.delete(f.id);
        item.classList.toggle("selected", cb.checked);
        renderAttachedChips();
      });
      item.querySelector(".prev").addEventListener("click", () => openPreview(f));
      item.querySelector(".del").addEventListener("click", () => deleteFile(f.id));
      els.fileList.appendChild(item);
    }
  }

  function getChatContextFiles() {
    if (!state.files.length || !state.messages.length) return [];
    const byId = new Map(state.files.map((f) => [f.id, f]));
    const byName = new Map();
    for (const f of state.files) {
      if (f.original_name && !byName.has(f.original_name)) byName.set(f.original_name, f);
    }
    const found = [];
    const seen = new Set();
    for (let i = state.messages.length - 1; i >= 0 && found.length < 3; i--) {
      const m = state.messages[i];
      if (!m || m.role !== "user") continue;
      const candidates = [];
      if (Array.isArray(m.fileIds) && m.fileIds.length) {
        for (const fid of m.fileIds) {
          const f = byId.get(fid);
          if (f) candidates.push(f);
        }
      } else if (Array.isArray(m.fileNames) && m.fileNames.length) {
        for (const nm of m.fileNames) {
          const f = byName.get(nm);
          if (f) candidates.push(f);
        }
      }
      for (const f of candidates) {
        if (found.length >= 3) break;
        if (seen.has(f.id) || state.selectedFileIds.has(f.id) || state.dismissedChatFileIds.has(f.id)) continue;
        seen.add(f.id);
        found.push(f);
      }
    }
    return found;
  }

  function isImageName(name) {
    return /\.(png|jpe?g|webp|gif|bmp)$/i.test(String(name || ""));
  }

  function fileThumbSrc(fileId) {
    return state.localFilePreviews[fileId] || `/api/files/${encodeURIComponent(fileId)}/raw`;
  }

  function renderAttachedChips() {
    const selected = state.files.filter((f) => state.selectedFileIds.has(f.id));
    const pendingInComposer = state.pendingUploads.filter((p) => !p.sentInMsg && !p.cancelled);
    const totalCount = selected.length + pendingInComposer.length;
    els.attachedCountPill.classList.toggle("hidden", totalCount === 0);
    els.attachedCountPill.textContent = pendingInComposer.length
      ? `Uploading ${pendingInComposer.length}…`
      : `${totalCount} file${totalCount === 1 ? "" : "s"} attached`;
    if (!totalCount) {
      els.attachedChips.classList.add("hidden");
      els.attachedChips.innerHTML = "";
      return;
    }
    els.attachedChips.classList.remove("hidden");
    els.attachedChips.innerHTML = "";
    for (const f of selected) {
      const isImg = f.kind === "image" || isImageName(f.original_name);
      if (isImg) {
        const wrap = document.createElement("div");
        wrap.className = "chip-img-wrap";
        wrap.title = f.original_name;
        const img = document.createElement("img");
        img.src = fileThumbSrc(f.id);
        img.alt = f.original_name;
        const rm = document.createElement("button");
        rm.type = "button";
        rm.className = "chip-img-remove";
        rm.title = "Remove photo";
        rm.textContent = "×";
        rm.addEventListener("click", () => {
          state.selectedFileIds.delete(f.id);
          renderFiles();
          renderAttachedChips();
        });
        wrap.appendChild(img);
        wrap.appendChild(rm);
        els.attachedChips.appendChild(wrap);
      } else {
        const chip = document.createElement("span");
        chip.className = "chip";
        chip.innerHTML = `${fileIcon(f.kind)} ${escapeHtml(f.original_name)} <button type="button" title="Detach">×</button>`;
        chip.querySelector("button").addEventListener("click", () => {
          state.selectedFileIds.delete(f.id);
          renderFiles();
          renderAttachedChips();
        });
        els.attachedChips.appendChild(chip);
      }
    }
    for (const p of pendingInComposer) {
      if (p.isImage) {
        const wrap = document.createElement("div");
        wrap.className = "chip-img-wrap";
        wrap.title = p.status === "error" ? p.errorMsg || "Upload failed" : `Uploading ${p.name}…`;
        const img = document.createElement("img");
        if (p.previewUrl) img.src = p.previewUrl;
        img.alt = p.name;
        const ov = document.createElement("div");
        ov.className = `upload-overlay${p.status === "error" ? " error" : ""}`;
        ov.innerHTML =
          p.status === "error"
            ? '<span class="upload-error-badge">!</span>'
            : '<span class="upload-spinner"></span>';
        const rm = document.createElement("button");
        rm.type = "button";
        rm.className = "chip-img-remove";
        rm.title = "Remove";
        rm.textContent = "×";
        rm.addEventListener("click", () => {
          p.cancelled = true;
          state.pendingUploads = state.pendingUploads.filter((x) => x.tempId !== p.tempId);
          renderAttachedChips();
        });
        wrap.appendChild(img);
        wrap.appendChild(ov);
        wrap.appendChild(rm);
        els.attachedChips.appendChild(wrap);
      } else {
        const chip = document.createElement("span");
        chip.className = "chip";
        const icon = p.status === "error" ? "!" : '<span class="upload-spinner sm"></span>';
        chip.innerHTML = `${icon} ${escapeHtml(p.name)} <button type="button" title="Remove">×</button>`;
        chip.querySelector("button").addEventListener("click", () => {
          p.cancelled = true;
          state.pendingUploads = state.pendingUploads.filter((x) => x.tempId !== p.tempId);
          renderAttachedChips();
        });
        els.attachedChips.appendChild(chip);
      }
    }
  }

  function setUploadToast(msg) {
    if (!msg) {
      els.uploadStatus.textContent = "";
      els.uploadStatus.classList.add("hidden");
    } else {
      els.uploadStatus.textContent = msg;
      els.uploadStatus.classList.remove("hidden");
    }
  }

  async function uploadFiles(fileList) {
    if (!state.user) {
      openAuthModal("login");
      return;
    }
    const files = Array.from(fileList || []);
    if (!files.length) return;
    // Show ALL thumbnails instantly with uploading spinner overlay (0 ms)!
    const entries = files.map((file) => {
      const isImg = (file.type && file.type.startsWith("image/")) || isImageName(file.name);
      const tempId = `tmp_${uid()}`;
      let previewUrl = "";
      if (isImg) {
        try {
          previewUrl = URL.createObjectURL(file);
          state.localFilePreviews[tempId] = previewUrl;
        } catch {}
      }
      const entry = {
        tempId,
        file,
        name: file.name,
        isImage: isImg,
        previewUrl,
        status: "uploading",
        errorMsg: "",
        serverFile: null,
        sentInMsg: false,
        cancelled: false,
        promise: null,
      };
      state.pendingUploads.push(entry);
      return entry;
    });
    renderAttachedChips();

    const uploadPromises = entries.map((entry) => {
      entry.promise = (async () => {
        const fd = new FormData();
        fd.append("file", entry.file);
        try {
          const res = await fetch("/api/upload", { method: "POST", body: fd });
          const data = await res.json();
          if (!res.ok) throw new Error(data.detail || "Upload failed");
          entry.serverFile = data.file;
          entry.status = "done";
          if (entry.previewUrl) state.localFilePreviews[data.file.id] = entry.previewUrl;
          // Ensure file appears immediately in state.files even before fetchFiles finishes
          if (!state.files.some((f) => f.id === data.file.id)) state.files.unshift(data.file);
          state.pendingUploads = state.pendingUploads.filter((x) => x.tempId !== entry.tempId);
          if (!entry.cancelled && !entry.sentInMsg) {
            state.selectedFileIds.add(data.file.id);
          }
          renderFiles();
          renderAttachedChips();
          return data.file;
        } catch (err) {
          entry.status = "error";
          entry.errorMsg = err.message || "Upload failed";
          if (!entry.sentInMsg) setUploadToast(`Error: ${entry.errorMsg}`);
          renderAttachedChips();
          return null;
        }
      })();
      return entry.promise;
    });

    await Promise.all(uploadPromises);
    await fetchFiles();
    renderAttachedChips();
    setTimeout(() => {
      if (els.uploadStatus.textContent.startsWith("Added")) setUploadToast("");
    }, 3000);
  }

  async function deleteFile(id) {
    await fetch(`/api/files/${encodeURIComponent(id)}`, { method: "DELETE" });
    state.selectedFileIds.delete(id);
    await fetchFiles();
  }

  async function openPreview(file) {
    els.previewTitle.textContent = file.original_name;
    els.previewBody.innerHTML = "Loading preview…";
    els.previewModal.classList.remove("hidden");
    if (file.kind === "image") {
      els.previewBody.innerHTML = `<img src="/api/files/${encodeURIComponent(file.id)}/raw" alt="${escapeHtml(file.original_name)}" />`;
      return;
    }
    const res = await fetch(`/api/files/${encodeURIComponent(file.id)}/preview`);
    const data = await res.json();
    els.previewBody.innerHTML = `<div class="file-sub">${escapeHtml(file.summary)}</div><pre>${escapeHtml(data.preview || "(No preview)")}</pre>`;
  }

  function renderGeneratedCard(gen) {
    if (!gen || !gen.download_url) return "";
    if (gen.kind === "image" && gen.view_url) {
      return `
        <div class="gen-image-wrap">
          <img src="${escapeHtml(gen.view_url)}" alt="${escapeHtml(gen.title || "Generated image")}" />
          <div class="gen-image-bar">
            <span>${escapeHtml(gen.filename)} · ${formatBytes(gen.size_bytes || 0)}</span>
            <a class="gen-download-btn" href="${escapeHtml(gen.download_url)}" download="${escapeHtml(gen.filename)}">⬇ Download PNG</a>
          </div>
        </div>
      `;
    }
    const icons = { pdf: "📕", docx: "📘", xlsx: "📊", pptx: "📽️" };
    return `
      <div class="gen-card">
        <div class="gen-card-info">
          <span class="gen-card-icon">${icons[gen.kind] || "📄"}</span>
          <div style="min-width:0;">
            <div class="gen-card-title">${escapeHtml(gen.filename || gen.title)}</div>
            <div class="gen-card-sub">${escapeHtml(gen.label || gen.kind)} · ${formatBytes(gen.size_bytes || 0)}</div>
          </div>
        </div>
        <a class="gen-download-btn" href="${escapeHtml(gen.download_url)}" download="${escapeHtml(gen.filename)}">⬇ Download</a>
      </div>
    `;
  }

  function updateStreamingBubble(idx, msg) {
    const row = els.messagesList.querySelector(`.msg-row[data-msg-idx="${idx}"]`);
    if (!row) {
      renderMessages();
      return;
    }
    const textEl = row.querySelector(".bubble-text");
    if (!textEl) {
      renderMessages();
      return;
    }
    const displayContent = /```(?:quiz|flashcards)\b/i.test(msg.content || "")
      ? (msg.content || "").replace(/```(?:quiz|flashcards)[\s\S]*$/i, "\n\n*Preparing interactive cards…*")
      : msg.content;
    textEl.innerHTML =
      !msg.content && !msg.generatedFile
        ? '<div class="typing-dots"><span></span><span></span><span></span></div>'
        : renderMarkdown(displayContent);
    const distFromBottom = els.chatScroll.scrollHeight - els.chatScroll.scrollTop - els.chatScroll.clientHeight;
    if (distFromBottom < 180) {
      els.chatScroll.scrollTop = els.chatScroll.scrollHeight;
    }
  }

  function renderMessages() {
    const hasMsgs = state.messages.length > 0;
    els.welcomeView.classList.toggle("hidden", hasMsgs);
    els.messagesList.classList.toggle("hidden", !hasMsgs);
    els.mainPanel?.classList.toggle("home-empty", !hasMsgs);
    els.messagesList.innerHTML = "";

    state.messages.forEach((msg, idx) => {
      const row = document.createElement("div");
      row.className = `msg-row ${msg.role}${msg.isError ? " error" : ""}${msg.streaming ? " streaming" : ""}`;
      row.dataset.msgIdx = String(idx);

      if (msg.role === "user") {
        const names = Array.isArray(msg.fileNames) ? msg.fileNames : [];
        const ids = Array.isArray(msg.fileIds) ? msg.fileIds : [];
        const kinds = Array.isArray(msg.fileKinds) ? msg.fileKinds : [];
        const uploadingSet = new Set(Array.isArray(msg.uploadingFileIds) ? msg.uploadingFileIds : []);
        const failedSet = new Set(Array.isArray(msg.failedFileIds) ? msg.failedFileIds : []);
        const byNameId = new Map();
        for (const f of state.files) {
          if (f.original_name && !byNameId.has(f.original_name)) byNameId.set(f.original_name, f.id);
        }
        const imgItems = [];
        const otherItems = [];
        names.forEach((n, i) => {
          const fid = ids[i] || byNameId.get(n) || "";
          const isImg = kinds[i] === "image" || isImageName(n);
          if (isImg && fid) {
            imgItems.push({
              id: fid,
              name: n,
              uploading: uploadingSet.has(fid),
              failed: failedSet.has(fid),
            });
          } else {
            otherItems.push({ id: fid, name: n, uploading: uploadingSet.has(fid), failed: failedSet.has(fid) });
          }
        });
        const imagesHtml = imgItems.length
          ? `<div class="msg-images-grid">${imgItems
              .map((it) => {
                const ov = it.uploading
                  ? '<div class="upload-overlay"><span class="upload-spinner"></span><span class="upload-overlay-label">Uploading…</span></div>'
                  : it.failed
                    ? '<div class="upload-overlay error"><span class="upload-error-badge">!</span><span class="upload-overlay-label">Failed</span></div>'
                    : "";
                return `<div class="msg-image-wrap"><img class="msg-image-thumb" src="${escapeHtml(fileThumbSrc(it.id))}" alt="${escapeHtml(it.name)}" data-fid="${escapeHtml(it.id)}" data-fname="${escapeHtml(it.name)}" loading="lazy" />${ov}</div>`;
              })
              .join("")}</div>`
          : "";
        const filesHtml = otherItems.length
          ? `<div class="msg-files-tags">${otherItems
              .map((it) => {
                const prefix = it.uploading ? '<span class="upload-spinner sm"></span> ' : it.failed ? "⚠️ " : "📎 ";
                return `<span class="msg-file-tag">${prefix}${escapeHtml(it.name)}</span>`;
              })
              .join("")}</div>`
          : "";
        const hasText = Boolean((msg.content || "").trim());
        const bubbleHtml =
          hasText || filesHtml
            ? `<div class="bubble" dir="auto">${filesHtml}${hasText ? escapeHtml(msg.content).replace(/\n/g, "<br>") : ""}</div>`
            : "";
        row.innerHTML = `
          <div class="msg-wrap">
            ${imagesHtml}
            ${bubbleHtml}
            <div class="msg-actions">
              <button type="button" class="msg-action-btn edit-btn" title="Edit and resend">✏️ Edit</button>
              ${hasText ? '<button type="button" class="msg-action-btn copy-btn" title="Copy message">📋 Copy</button>' : ""}
            </div>
          </div>
        `;
        row.querySelectorAll(".msg-image-thumb").forEach((imgEl) => {
          imgEl.addEventListener("error", () => {
            const fallback = document.createElement("span");
            fallback.className = "msg-file-tag";
            fallback.textContent = `📎 ${imgEl.dataset.fname || "Image"}`;
            imgEl.replaceWith(fallback);
          });
          imgEl.addEventListener("click", () => {
            const fObj = state.files.find((f) => f.id === imgEl.dataset.fid);
            if (fObj) openPreview(fObj);
            else {
              els.previewTitle.textContent = imgEl.dataset.fname || "Image";
              els.previewBody.innerHTML = `<img src="${escapeHtml(imgEl.src)}" alt="" style="max-width:100%;border-radius:12px;" />`;
              els.previewModal.classList.remove("hidden");
            }
          });
        });
        const uCopyBtn = row.querySelector(".copy-btn");
        if (uCopyBtn) {
          uCopyBtn.addEventListener("click", async (e) => {
            await navigator.clipboard.writeText(msg.content);
            e.currentTarget.textContent = "✅ Copied";
            setTimeout(() => (e.currentTarget.textContent = "📋 Copy"), 1200);
          });
        }
        row.querySelector(".edit-btn").addEventListener("click", () => {
          if (state.busy) return;
          els.chatInput.value = msg.content;
          // Restore any attached photos/files from the edited message right back into the composer!
          if (Array.isArray(msg.fileIds) && msg.fileIds.length) {
            for (const fid of msg.fileIds) {
              if (state.files.some((f) => f.id === fid)) state.selectedFileIds.add(fid);
            }
          } else if (Array.isArray(msg.fileNames) && msg.fileNames.length) {
            for (const nm of msg.fileNames) {
              const found = state.files.find((f) => f.original_name === nm);
              if (found) state.selectedFileIds.add(found.id);
            }
          }
          renderFiles();
          renderAttachedChips();
          els.chatInput.focus();
          els.chatInput.style.height = "auto";
          els.chatInput.style.height = `${Math.min(els.chatInput.scrollHeight, 180)}px`;
          state.messages = state.messages.slice(0, idx);
          syncActiveChat();
          renderMessages();
        });
      } else {
        const sourcesHtml =
          msg.sources && msg.sources.length
            ? msg.sources.slice(0, 6).map((s) => `<span class="cite-pill">${escapeHtml(s)}</span>`).join("")
            : "";
        const webSourcesHtml =
          msg.webSources && msg.webSources.length
            ? msg.webSources
                .slice(0, 5)
                .filter((w) => w && w.url && /^https?:\/\//i.test(w.url))
                .map(
                  (w) =>
                    `<a class="cite-pill cite-link" href="${escapeHtml(w.url)}" target="_blank" rel="noreferrer">🌐 ${escapeHtml(
                      w.title || "Source"
                    )}</a>`
                )
                .join("")
            : "";
        const metaRight = msg.model
          ? `<span>${escapeHtml(msg.provider || "")} · ${escapeHtml(msg.model)}${
              msg.ttft_ms ? ` · first word ${(msg.ttft_ms / 1000).toFixed(1)}s` : ""
            }${msg.elapsed_ms ? ` · total ${(msg.elapsed_ms / 1000).toFixed(1)}s` : ""}</span>`
          : "";
        const metaHtml =
          sourcesHtml || webSourcesHtml || metaRight
            ? `<div class="msg-meta">${metaRight}${sourcesHtml}${webSourcesHtml}</div>`
            : "";

        const bodyHtml =
          msg.streaming && !msg.content && !msg.generatedFile
            ? '<div class="typing-dots"><span></span><span></span><span></span></div>'
            : renderMarkdown(msg.content);
        const genHtml = msg.generatedFile ? renderGeneratedCard(msg.generatedFile) : "";

        const actionsHtml = !msg.streaming && msg.content
          ? `<div class="msg-actions">
              <button type="button" class="msg-action-btn copy-btn">📋 Copy</button>
              <button type="button" class="msg-action-btn save-msg-btn">★ Save</button>
              <button type="button" class="msg-action-btn speak-btn">${state.speakingMsgIdx === idx ? "⏹ Stop" : "🔊 Speak"}</button>
              <button type="button" class="msg-action-btn mp3-btn" title="Download voice as MP3">⬇ MP3</button>
              <button type="button" class="msg-action-btn regen-btn">🔄 Regenerate</button>
            </div>`
          : "";

        const isLatestAssistant = !msg.streaming && !msg.isError && msg.content && idx === state.messages.length - 1;
        const quickChips = isLatestAssistant ? getQuickReplySuggestions(msg) : [];
        const quickChipsHtml = quickChips.length
          ? `<div class="quick-replies">${quickChips
              .map((q) => `<button type="button" class="quick-reply-chip" data-prompt="${escapeHtml(q.prompt)}">${escapeHtml(q.label)}</button>`)
              .join("")}</div>`
          : "";

        row.innerHTML = `
          <div class="avatar">N</div>
          <div class="bubble" dir="auto"><div class="bubble-text">${bodyHtml}</div>${genHtml}${metaHtml}${actionsHtml}${quickChipsHtml}</div>
        `;
        row.querySelectorAll(".quick-reply-chip").forEach((chip) => {
          chip.addEventListener("click", () => {
            if (state.busy) return;
            sendMessage(chip.dataset.prompt || chip.textContent);
          });
        });
        attachStudyWidgets(row, msg.content);
        row.querySelectorAll(".copy-code-btn").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const code = btn.closest("pre")?.querySelector("code")?.textContent || "";
            await navigator.clipboard.writeText(code);
            btn.textContent = "Copied!";
            setTimeout(() => (btn.textContent = "Copy"), 1500);
          });
        });
        row.querySelectorAll(".preview-code-btn").forEach((btn) => {
          btn.addEventListener("click", () => {
            const codeEl = btn.closest("pre")?.querySelector("code");
            openCodeCanvas(codeEl?.textContent || "", codeEl?.dataset?.lang || "html");
          });
        });
        const copyBtn = row.querySelector(".copy-btn");
        if (copyBtn) {
          copyBtn.addEventListener("click", async () => {
            await navigator.clipboard.writeText(msg.content);
            copyBtn.textContent = "✅ Copied";
            setTimeout(() => (copyBtn.textContent = "📋 Copy"), 1200);
          });
        }
        const saveMsgBtn = row.querySelector(".save-msg-btn");
        if (saveMsgBtn) {
          saveMsgBtn.addEventListener("click", async () => {
            if (!state.user) {
              openAuthModal("login", "Log in or sign up to save messages.");
              return;
            }
            const res = await fetch("/api/saved", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ content: msg.content, note: "" }),
            });
            if (res.ok) {
              saveMsgBtn.textContent = "★ Saved";
              setTimeout(() => (saveMsgBtn.textContent = "★ Save"), 1400);
            }
          });
        }
        const speakBtn = row.querySelector(".speak-btn");
        if (speakBtn) {
          speakBtn.addEventListener("click", () => {
            if (!state.user) {
              openAuthModal("login", "Log in or sign up to use voice playback.");
              return;
            }
            toggleSpeak(msg.content, idx);
          });
        }
        const mp3Btn = row.querySelector(".mp3-btn");
        if (mp3Btn) {
          mp3Btn.addEventListener("click", async () => {
            if (!state.user) {
              openAuthModal("login", "Log in or sign up to download voice MP3.");
              return;
            }
            mp3Btn.textContent = "…";
            try {
              const blob = await fetchTtsBlob(stripMarkdownForSpeech(msg.content).slice(0, 1200));
              const url = URL.createObjectURL(blob);
              const a = document.createElement("a");
              a.href = url;
              a.download = `neuron_voice_${Date.now()}.mp3`;
              document.body.appendChild(a);
              a.click();
              a.remove();
              setTimeout(() => URL.revokeObjectURL(url), 1500);
            } catch {
              alert("Could not download MP3 right now.");
            } finally {
              mp3Btn.textContent = "⬇ MP3";
            }
          });
        }
        const regenBtn = row.querySelector(".regen-btn");
        if (regenBtn) {
          regenBtn.addEventListener("click", () => {
            if (state.busy) return;
            // Find the preceding user message and re-run
            let userIdx = idx - 1;
            while (userIdx >= 0 && state.messages[userIdx].role !== "user") userIdx--;
            if (userIdx >= 0) {
              const prompt = state.messages[userIdx].content;
              state.messages = state.messages.slice(0, userIdx);
              sendMessage(prompt);
            }
          });
        }
      }
      els.messagesList.appendChild(row);
    });

    if (state.busy && !state.messages.some((m) => m.streaming)) {
      const typing = document.createElement("div");
      typing.className = "msg-row assistant";
      typing.innerHTML = `
        <div class="avatar">N</div>
        <div class="bubble"><div class="typing-dots"><span></span><span></span><span></span></div></div>
      `;
      els.messagesList.appendChild(typing);
    }

    els.chatScroll.scrollTop = els.chatScroll.scrollHeight;
  }

  function setBusyUI(isBusy) {
    state.busy = isBusy;
    els.sendBtn.classList.toggle("hidden", isBusy);
    els.stopBtn.classList.toggle("hidden", !isBusy);
  }

  async function sendMessage(overrideText) {
    if (!state.user && typeof state.guestRemaining === "number" && state.guestRemaining <= 0) {
      openAuthModal("login", "You've used your 4 free messages. Log in or sign up to keep chatting — it's free!");
      return;
    }
    if (state.busy) return;
    stopSpeaking();
    const text = (overrideText !== undefined ? overrideText : els.chatInput.value).trim();
    const selectedFiles = state.files.filter((f) => state.selectedFileIds.has(f.id));
    const pendingToSend = state.pendingUploads.filter((p) => !p.sentInMsg && !p.cancelled && p.status !== "error");
    if (!text && !selectedFiles.length && !pendingToSend.length) return;

    const totalAttachments = selectedFiles.length + pendingToSend.length;
    const allImages =
      totalAttachments > 0 &&
      selectedFiles.every((f) => f.kind === "image" || isImageName(f.original_name)) &&
      pendingToSend.every((p) => p.isImage);
    const apiMessage =
      text ||
      (allImages
        ? "Examine the attached image(s) carefully and describe what is inside, extracting any important text or numbers accurately."
        : "Please read and summarize the attached file(s).");

    const contextFiles = getChatContextFiles();
    const historyForApi = state.messages
      .filter((m) => !m.isError)
      .slice(-12)
      .map((m) => ({
        role: m.role,
        content: m.content || (m.fileNames && m.fileNames.length ? `[Attached: ${m.fileNames.join(", ")}]` : ""),
      }))
      .filter((m) => m.content);

    const userMsg = {
      role: "user",
      content: text,
      fileNames: [...selectedFiles.map((f) => f.original_name), ...pendingToSend.map((p) => p.name)],
      fileIds: [...selectedFiles.map((f) => f.id), ...pendingToSend.map((p) => p.tempId)],
      fileKinds: [
        ...selectedFiles.map((f) => (f.kind === "image" || isImageName(f.original_name) ? "image" : f.kind || "file")),
        ...pendingToSend.map((p) => (p.isImage ? "image" : "file")),
      ],
      uploadingFileIds: pendingToSend.map((p) => p.tempId),
      failedFileIds: [],
    };
    state.messages.push(userMsg);
    // Immediately clear composer attachments after sending — still-uploading photos move straight into the chat with spinner!
    for (const f of selectedFiles) state.dismissedChatFileIds.delete(f.id);
    for (const p of pendingToSend) p.sentInMsg = true;
    state.selectedFileIds.clear();
    renderFiles();
    renderAttachedChips();

    const activeCreateKind = state.createKind;
    state.createKind = null;
    document.querySelectorAll(".create-pill").forEach((b) => b.classList.remove("active"));
    els.chatInput.placeholder = "Message NEURON...";

    els.chatInput.value = "";
    els.chatInput.style.height = "auto";
    state.abortCtrl = new AbortController();
    setBusyUI(true);
    renderMessages();

    // If user hit Send while photos were still uploading, wait for uploads to finish while showing spinner on the chat photo!
    let resolvedFiles = [...selectedFiles];
    if (pendingToSend.length) {
      const results = await Promise.all(pendingToSend.map((p) => p.promise));
      const newIds = [...userMsg.fileIds];
      const newFailed = [];
      pendingToSend.forEach((p, idx) => {
        const uploaded = results[idx];
        const pos = newIds.indexOf(p.tempId);
        if (uploaded) {
          if (pos !== -1) newIds[pos] = uploaded.id;
          resolvedFiles.push(uploaded);
          state.dismissedChatFileIds.delete(uploaded.id);
        } else {
          newFailed.push(p.tempId);
        }
      });
      userMsg.fileIds = newIds;
      userMsg.uploadingFileIds = [];
      userMsg.failedFileIds = newFailed;
      renderMessages();
      if (!text && !resolvedFiles.length) {
        state.messages.push({
          role: "assistant",
          content: "**Upload failed:** Could not upload the photo(s). Please re-attach and try again.",
          isError: true,
        });
        state.abortCtrl = null;
        setBusyUI(false);
        syncActiveChat();
        renderMessages();
        return;
      }
    }

    const assistantMsg = {
      role: "assistant",
      content: "",
      provider: state.provider,
      model: "",
      sources: [],
      streaming: true,
    };

    let typeTimer = null;
    let audioReleaseFallback = null;
    let onVisChange = null;
    try {
      const res = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: state.abortCtrl.signal,
        body: JSON.stringify({
          message: apiMessage,
          provider: state.provider,
          model: els.modelSelect.value || "auto",
          speed_mode: state.speedMode,
          web_search: state.webSearch,
          language: state.language,
          personality: state.personality,
          custom_mode: state.customMode,
          create_kind: activeCreateKind,
          file_ids: resolvedFiles.map((f) => f.id),
          context_file_ids: contextFiles.map((f) => f.id),
          voice_call: Boolean(state.inVoiceCall),
          history: historyForApi,
        }),
      });
      if (!res.ok) {
        let detail = "Request failed";
        try {
          detail = (await res.json()).detail || detail;
        } catch {}
        if (res.status === 401 && !state.user) {
          state.guestRemaining = 0;
          updateGuestQuotaUI();
          state.messages.pop();
          renderMessages();
          els.chatInput.value = text;
          setBusyUI(false);
          state.abortCtrl = null;
          openAuthModal("login", detail);
          return;
        }
        throw new Error(detail);
      }

      state.messages.push(assistantMsg);
      const assistantIdx = state.messages.length - 1;
      renderMessages();
      const wordQueue = [];
      let typewriterDone = false;
      let streamFinished = false;
      let fullStreamText = "";
      const useInlineAutoSpeak = state.autoSpeak && !state.inVoiceCall;
      let audioStarted = !useInlineAutoSpeak; // During Voice Call, playTtsAndWait speaks cleanly (no double-audio!)

      // Safety fallback: never wait more than 1.8s before starting word reveal even if audio is slow
      audioReleaseFallback = useInlineAutoSpeak
        ? setTimeout(() => {
            audioStarted = true;
            kickTypewriter();
          }, 1800)
        : null;

      const flushQueuedWords = () => {
        if (typeTimer) {
          clearTimeout(typeTimer);
          typeTimer = null;
        }
        if (wordQueue.length) {
          assistantMsg.content += wordQueue.splice(0, wordQueue.length).join("");
          updateStreamingBubble(assistantIdx, assistantMsg);
        }
        if (streamFinished) {
          typewriterDone = true;
          delete assistantMsg.streaming;
        }
      };

      onVisChange = () => {
        // When user switches to YouTube or another tab, browsers throttle setTimeout — flush immediately so generation NEVER pauses!
        if (document.hidden) {
          audioStarted = true;
          flushQueuedWords();
        }
      };
      document.addEventListener("visibilitychange", onVisChange);

      const kickTypewriter = () => {
        if (document.hidden) {
          audioStarted = true;
          flushQueuedWords();
          return;
        }
        if (typeTimer || !audioStarted) return;
        const step = () => {
          typeTimer = null;
          if (document.hidden) {
            flushQueuedWords();
            return;
          }
          if (!wordQueue.length) {
            if (streamFinished) {
              typewriterDone = true;
              delete assistantMsg.streaming;
            }
            return;
          }
          // Reveal 1 word at a time — update ONLY the active bubble so nothing flickers!
          const nextWord = wordQueue.shift();
          assistantMsg.content += nextWord;
          updateStreamingBubble(assistantIdx, assistantMsg);
          let delay = 22;
          if (state.autoSpeak) {
            delay = wordQueue.length > 40 ? 95 : 135;
          } else {
            delay = wordQueue.length > 50 ? 12 : wordQueue.length > 20 ? 18 : 26;
          }
          typeTimer = setTimeout(step, delay);
        };
        step();
      };

      const liveSpeech = useInlineAutoSpeak
        ? createLiveSpeechQueue(state.messages.indexOf(assistantMsg), () => {
            if (audioReleaseFallback) clearTimeout(audioReleaseFallback);
            audioStarted = true;
            kickTypewriter();
          })
        : null;

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let streamError = null;
      let renderScheduled = false;

      const scheduleRender = () => {
        if (renderScheduled) return;
        renderScheduled = true;
        requestAnimationFrame(() => {
          renderScheduled = false;
          renderMessages();
        });
      };

      const processLine = (rawLine) => {
        const trimmed = rawLine.trim();
        if (!trimmed) return;
        let evt;
        try {
          evt = JSON.parse(trimmed);
        } catch {
          return;
        }
        if (evt.type === "chunk") {
          const delta = evt.text || "";
          if (delta) {
            fullStreamText += delta;
            if (liveSpeech) liveSpeech.pushText(delta);
            const tokens = delta.match(/\S+\s*|\s+/g) || [delta];
            for (const tok of tokens) wordQueue.push(tok);
            kickTypewriter();
          }
        } else if (evt.type === "generated") {
          assistantMsg.generatedFile = evt.file;
          scheduleRender();
        } else if (evt.type === "auto_memory") {
          assistantMsg.sources = [...(assistantMsg.sources || []), `🧠 Saved: ${evt.fact.slice(0, 36)}`];
          scheduleRender();
        } else if (evt.type === "reminder") {
          loadReminders();
        } else if (evt.type === "done") {
          assistantMsg.provider = evt.provider || state.provider;
          assistantMsg.model = evt.model || "";
          assistantMsg.sources = evt.sources || [];
          assistantMsg.webSources = evt.web_sources || [];
          assistantMsg.ttft_ms = evt.ttft_ms;
          assistantMsg.elapsed_ms = evt.elapsed_ms;
          if (typeof evt.guest_remaining === "number") {
            state.guestRemaining = evt.guest_remaining;
            updateGuestQuotaUI();
          }
        } else if (evt.type === "error") {
          streamError = evt.detail || "Stream failed";
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        for (const line of lines) processLine(line);
      }
      if (buffer.trim()) processLine(buffer);

      if (!streamError && !fullStreamText && !assistantMsg.generatedFile) {
        streamError = "No reply received from the server (connection closed early). Please retry — if you attached a photo, re-attach it and resend.";
      }

      if (streamError) {
        if (!fullStreamText) {
          assistantMsg.content = `**Could not generate a reply:** ${streamError}`;
          assistantMsg.isError = true;
        } else {
          wordQueue.push(`\n\n> ⚠️ ${streamError}`);
        }
      }
      streamFinished = true;
      if (liveSpeech) liveSpeech.flush();
      if (document.hidden) {
        flushQueuedWords();
      } else if (!audioStarted) {
        // Wait at most 1.8s fallback timer; kick typewriter when ready
        kickTypewriter();
      } else if (!wordQueue.length && !typeTimer) {
        typewriterDone = true;
      } else {
        kickTypewriter();
      }
      // Wait for word-by-word animation to finish before releasing busy flag cleanly (skips immediately if tab is hidden!)
      if (!typewriterDone && !assistantMsg.isError && !document.hidden) {
        await new Promise((resolve) => {
          const check = () => {
            if (typewriterDone || !state.abortCtrl || document.hidden) {
              if (document.hidden) flushQueuedWords();
              resolve();
            } else {
              setTimeout(check, 60);
            }
          };
          check();
        });
      }
      document.removeEventListener("visibilitychange", onVisChange);
      if (audioReleaseFallback) clearTimeout(audioReleaseFallback);
      if (typeTimer) clearTimeout(typeTimer);
      delete assistantMsg.streaming;
    } catch (err) {
      delete assistantMsg.streaming;
      if (err.name === "AbortError") {
        if (!state.messages.includes(assistantMsg)) {
          state.messages.push({ role: "assistant", content: "*(Stopped generating.)*" });
        } else {
          assistantMsg.content += "\n\n*(Stopped.)*";
        }
      } else {
        state.messages.push({
          role: "assistant",
          content: `**Could not generate a reply:** ${err.message}`,
          isError: true,
        });
      }
    } finally {
      if (typeof onVisChange === "function") document.removeEventListener("visibilitychange", onVisChange);
      if (audioReleaseFallback) clearTimeout(audioReleaseFallback);
      if (typeTimer) clearTimeout(typeTimer);
      state.abortCtrl = null;
      setBusyUI(false);
      syncActiveChat();
      renderMessages();
    }
  }

  function switchDataSubtab(subId) {
    document.querySelectorAll(".subtab-btn").forEach((b) => b.classList.toggle("active", b.dataset.subtab === subId));
    document.querySelectorAll(".subtab-pane").forEach((p) => p.classList.toggle("active", p.id === subId));
    if (subId === "sub-saved") loadSavedMessages();
    if (subId === "sub-files") fetchFiles();
    if (subId === "sub-memory") loadMemory();
    if (subId === "sub-reminders") loadReminders();
  }

  function switchSettingsTab(tabId) {
    // Map legacy tab names cleanly to new 3-tab structure
    const subMap = { "tab-saved": "sub-saved", "tab-files": "sub-files", "tab-memory": "sub-memory", "tab-reminders": "sub-reminders" };
    if (subMap[tabId]) {
      const targetSub = subMap[tabId];
      tabId = "tab-data";
      switchDataSubtab(targetSub);
    }
    if ((tabId === "tab-keys" || tabId === "tab-admin") && state.user?.role !== "admin") {
      tabId = "tab-prefs";
    }
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabId));
    document.querySelectorAll(".tab-pane").forEach((p) => p.classList.toggle("active", p.id === tabId));
    if (tabId === "tab-data") {
      const activeSub = document.querySelector(".subtab-btn.active")?.dataset?.subtab || "sub-saved";
      switchDataSubtab(activeSub);
    }
    if (tabId === "tab-admin") {
      loadAdminUsers();
      loadAnnouncement(true);
    }
  }

  // ---------------------------------------------------------------------------
  // Reminders (stored encrypted in data/neuron.db!)
  // ---------------------------------------------------------------------------
  async function loadReminders() {
    if (!state.user) return;
    try {
      const res = await fetch("/api/reminders");
      if (!res.ok) return;
      const data = await res.json();
      state.reminders = data.reminders || [];
      renderReminders();
      checkDueReminders();
    } catch {}
  }

  function renderReminders() {
    if (!els.remList) return;
    if (!state.reminders.length) {
      els.remList.innerHTML = '<div class="empty-history">No reminders yet. Add one above or ask NEURON in chat!</div>';
      return;
    }
    els.remList.innerHTML = "";
    for (const r of state.reminders) {
      const row = document.createElement("div");
      row.className = "mem-item";
      const dueStr = new Date(r.due_at * 1000).toLocaleString();
      row.innerHTML = `
        <span style="${r.done ? "text-decoration:line-through;opacity:0.6;" : ""}">
          ⏰ <strong>${escapeHtml(r.text)}</strong> <span style="color:var(--text-muted);font-size:0.74rem;">· ${escapeHtml(dueStr)}</span>
        </span>
        <div style="display:flex;gap:6px;">
          <button type="button" class="done-rem" title="${r.done ? "Undo" : "Mark done"}">${r.done ? "↩" : "✓"}</button>
          <button type="button" class="del-rem" title="Delete">✕</button>
        </div>
      `;
      row.querySelector(".done-rem").addEventListener("click", async () => {
        await fetch(`/api/reminders/${r.id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ done: !r.done }),
        });
        loadReminders();
      });
      row.querySelector(".del-rem").addEventListener("click", async () => {
        await fetch(`/api/reminders/${r.id}`, { method: "DELETE" });
        loadReminders();
      });
      els.remList.appendChild(row);
    }
  }

  function checkDueReminders() {
    const nowSec = Math.floor(Date.now() / 1000);
    for (const r of state.reminders) {
      if (!r.done && r.due_at <= nowSec && !state.shownReminderIds.has(r.id)) {
        state.shownReminderIds.add(r.id);
        els.reminderToastText.textContent = `⏰ Reminder: ${r.text}`;
        els.reminderToast.classList.remove("hidden");
        els.reminderToastClose.onclick = async () => {
          els.reminderToast.classList.add("hidden");
          await fetch(`/api/reminders/${r.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ done: true }),
          });
          loadReminders();
        };
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Hands-Free Live Phone Call Mode (v3.9.1)
  // ---------------------------------------------------------------------------
  let _callTimerId = null;
  let _callStartedAt = 0;
  let _callBusy = false; // true while thinking or speaking (prevents duplicate rec.start)
  let _callSpeaking = false;
  let _callAudio = null; // unlocked inside user's Call tap so mobile Chrome never blocks playback!
  let _callAudioCtx = null;

  function formatCallTime(sec) {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function startCallTimer() {
    stopCallTimer();
    _callStartedAt = Date.now();
    const timerEl = document.getElementById("voice-call-timer");
    if (timerEl) timerEl.textContent = "00:00";
    _callTimerId = setInterval(() => {
      if (!state.inVoiceCall) return stopCallTimer();
      const el = document.getElementById("voice-call-timer");
      if (el) el.textContent = formatCallTime(Math.floor((Date.now() - _callStartedAt) / 1000));
    }, 1000);
  }

  function stopCallTimer() {
    if (_callTimerId) {
      clearInterval(_callTimerId);
      _callTimerId = null;
    }
  }

  function unlockCallAudio() {
    try {
      if (!_callAudio) _callAudio = new Audio();
      _callAudio.muted = false;
      _callAudio.volume = 1.0;
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC && !_callAudioCtx) _callAudioCtx = new AC();
      if (_callAudioCtx && _callAudioCtx.state === "suspended") {
        _callAudioCtx.resume().catch(() => {});
      }
    } catch {}
  }

  function playSoftRingTone() {
    return new Promise((resolve) => {
      try {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return setTimeout(resolve, 450);
        const ctx = _callAudioCtx || new AC();
        _callAudioCtx = ctx;
        const now = ctx.currentTime;
        const gain = ctx.createGain();
        gain.gain.setValueAtTime(0.0001, now);
        gain.gain.exponentialRampToValueAtTime(0.06, now + 0.06);
        gain.gain.setValueAtTime(0.06, now + 0.52);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.62);
        gain.connect(ctx.destination);
        for (const freq of [440, 480]) {
          const osc = ctx.createOscillator();
          osc.type = "sine";
          osc.frequency.setValueAtTime(freq, now);
          osc.connect(gain);
          osc.start(now);
          osc.stop(now + 0.65);
        }
        setTimeout(resolve, 700);
      } catch {
        setTimeout(resolve, 450);
      }
    });
  }

  function setOrbState(mode, statusText) {
    els.voiceOrb.className = `voice-orb ${mode}`;
    els.voiceCallStatus.textContent = statusText;
  }

  function stopCallPlayback() {
    _callSpeaking = false;
    stopSpeaking();
    if (_callAudio) {
      try {
        _callAudio.pause();
        _callAudio.currentTime = 0;
        if (_callAudio.dataset.blobUrl) {
          URL.revokeObjectURL(_callAudio.dataset.blobUrl);
          delete _callAudio.dataset.blobUrl;
        }
      } catch {}
    }
    try { window.speechSynthesis?.cancel(); } catch {}
  }

  function speakWithBrowserFallback(text) {
    return new Promise((resolve) => {
      if (!window.speechSynthesis || !state.inVoiceCall) return resolve();
      try {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(String(text || "").slice(0, 900));
        utter.lang = SPEECH_LOCALES[state.language] || "en-IN";
        utter.rate = 1.02;
        const voices = window.speechSynthesis.getVoices() || [];
        const preferred =
          voices.find((v) => v.lang.toLowerCase().startsWith(utter.lang.toLowerCase().slice(0, 2)) && /female|heera|swara|aria|zira|samantha|neerja/i.test(v.name)) ||
          voices.find((v) => v.lang.toLowerCase().startsWith(utter.lang.toLowerCase().slice(0, 2)));
        if (preferred) utter.voice = preferred;
        utter.onend = () => resolve();
        utter.onerror = () => resolve();
        window.speechSynthesis.speak(utter);
      } catch {
        resolve();
      }
    });
  }

  function interruptCallAndListen() {
    if (!state.inVoiceCall) return;
    if (_callSpeaking) {
      stopCallPlayback();
      _callBusy = false;
      state.voiceMuted = false;
      els.voiceMuteBtn.textContent = "🎤 Mute";
      startVoiceCallLoop();
      return;
    }
    if (!_callBusy && !state.callRec) {
      startVoiceCallLoop();
    }
  }

  function startVoiceCallLoop() {
    if (!state.inVoiceCall || state.voiceMuted || _callBusy) return;
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      alert("Voice call mode needs Chrome, Edge, or Brave!");
      endVoiceCall();
      return;
    }
    if (state.callRec) {
      try { state.callRec.abort(); } catch {}
      state.callRec = null;
    }
    const rec = new SpeechRec();
    rec.lang = SPEECH_LOCALES[state.language] || "en-IN";
    rec.interimResults = true;
    rec.continuous = false;
    let finalText = "";
    let lastInterim = "";

    setOrbState("listening", "Listening to you…");
    rec.onresult = (e) => {
      let interim = "";
      for (let i = 0; i < e.results.length; i++) {
        if (e.results[i].isFinal) finalText += e.results[i][0].transcript + " ";
        else interim += e.results[i][0].transcript;
      }
      lastInterim = interim;
      els.voiceCallTranscript.textContent = (finalText + interim).trim();
    };
    rec.onerror = (e) => {
      state.callRec = null;
      if (!state.inVoiceCall || state.voiceMuted || _callBusy) return;
      if (e?.error === "not-allowed" || e?.error === "service-not-allowed") {
        setOrbState("idle", "Microphone blocked — allow mic permission");
        els.voiceCallTranscript.textContent = "Enable microphone access in browser settings and tap the orb.";
        return;
      }
      setTimeout(startVoiceCallLoop, e?.error === "no-speech" ? 250 : 650);
    };
    rec.onend = async () => {
      state.callRec = null;
      if (!state.inVoiceCall || state.voiceMuted || _callBusy) return;
      const spoken = (finalText.trim() || lastInterim.trim());
      if (!spoken) {
        setTimeout(startVoiceCallLoop, 250);
        return;
      }
      // Quick voice hang-up / sleep commands
      const low = spoken.toLowerCase().replace(/[.!?]+$/, "").trim();
      if (["end call", "bye neuron", "cut the call", "hang up", "call band karo", "go to sleep", "sleep neuron", "so jao"].includes(low)) {
        const msg = state.language === "en"
          ? (_jarvisEnabled ? "Going to standby. Just say Hey NEURON anytime!" : "Bye! Talk to you soon.")
          : (_jarvisEnabled ? "Standby par ja rahi hoon. Jab chaho Hey NEURON bol dena!" : "Bye! Phir baat karte hain.");
        setOrbState("speaking", msg);
        await playTtsAndWait(msg);
        endVoiceCall();
        return;
      }
      _callBusy = true;
      setOrbState("thinking", "Thinking…");
      els.voiceCallTranscript.textContent = spoken;
      await sendMessage(spoken);
      if (!state.inVoiceCall) {
        _callBusy = false;
        return;
      }
      const lastMsg = [...state.messages].reverse().find((m) => m.role === "assistant" && !m.isError);
      if (!lastMsg || !lastMsg.content) {
        _callBusy = false;
        if (state.inVoiceCall && !state.voiceMuted) startVoiceCallLoop();
        return;
      }
      const cleanSpoken = stripMarkdownForSpeech(lastMsg.content).replace(/\s+/g, " ").trim();
      setOrbState("speaking", "Speaking…");
      els.voiceCallTranscript.textContent = cleanSpoken.slice(0, 260);
      await playTtsAndWait(cleanSpoken);
      _callBusy = false;
      if (state.inVoiceCall && !state.voiceMuted) startVoiceCallLoop();
    };
    state.callRec = rec;
    try {
      rec.start();
    } catch {
      state.callRec = null;
      if (state.inVoiceCall && !state.voiceMuted && !_callBusy) {
        setTimeout(startVoiceCallLoop, 450);
      }
    }
  }

  async function playTtsAndWait(text) {
    const clean = stripMarkdownForSpeech(String(text || "")).replace(/\s+/g, " ").trim().slice(0, 1800);
    if (!clean || !state.inVoiceCall) return;
    stopCallPlayback();
    _callSpeaking = true;

    // Signed-in users get crisp server Edge/Sarvam voice; fallback to browser speech if unavailable or guest
    if (state.user) {
      try {
        const res = await fetch("/api/tts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: clean, language: state.language || "en" }),
        });
        if (res.ok && state.inVoiceCall && _callSpeaking) {
          const blob = await res.blob();
          if (state.inVoiceCall && _callSpeaking && blob.size > 0) {
            const url = URL.createObjectURL(blob);
            if (!_callAudio) _callAudio = new Audio();
            _callAudio.src = url;
            _callAudio.dataset.blobUrl = url;
            const played = await new Promise((resolve) => {
              let done = false;
              const finish = (ok) => {
                if (done) return;
                done = true;
                resolve(ok);
              };
              _callAudio.onended = () => finish(true);
              _callAudio.onerror = () => finish(false);
              _callAudio.play().then(() => {}).catch(() => finish(false));
            });
            stopCallPlayback();
            if (played) return;
          }
        }
      } catch {}
    }

    if (state.inVoiceCall && _callSpeaking) {
      await speakWithBrowserFallback(clean);
    }
    _callSpeaking = false;
  }

  // ---------------------------------------------------------------------------
  // Hands-Free "Hey NEURON" Wake-Word (JARVIS) Mode (v3.9.2)
  // ---------------------------------------------------------------------------
  const JARVIS_MODE_KEY = "neuron_jarvis_mode_v1";
  const WAKE_RE = /\b(?:(?:hey|hi|hello|ok|okay|suno|yo|oye)\s+)?(?:neuron|nuron|nyuron|new\s*ron)\b[\s,.:!?-]*(.*)/i;
  let _jarvisEnabled = false;
  let _jarvisRec = null;
  let _jarvisRestartTimer = null;
  let _wakeLock = null;

  function updateJarvisUI() {
    const pill = document.getElementById("jarvis-mode-btn");
    const chk = document.getElementById("jarvis-mode-toggle");
    if (pill) {
      pill.classList.toggle("active", _jarvisEnabled);
      pill.title = _jarvisEnabled
        ? "JARVIS Mode ON — say 'Hey NEURON' anytime (click to turn off)"
        : "Toggle hands-free 'Hey NEURON' wake word";
    }
    if (chk) chk.checked = _jarvisEnabled;
  }

  async function acquireWakeLock() {
    try {
      if ("wakeLock" in navigator && !_wakeLock && _jarvisEnabled) {
        _wakeLock = await navigator.wakeLock.request("screen");
        _wakeLock.addEventListener("release", () => {
          _wakeLock = null;
        });
      }
    } catch {}
  }

  function releaseWakeLock() {
    if (_wakeLock) {
      try { _wakeLock.release(); } catch {}
      _wakeLock = null;
    }
  }

  function playWakeChime() {
    return new Promise((resolve) => {
      try {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return setTimeout(resolve, 180);
        const ctx = _callAudioCtx || new AC();
        _callAudioCtx = ctx;
        const now = ctx.currentTime;
        const notes = [
          { f: 523.25, t: 0.0, d: 0.11 },
          { f: 783.99, t: 0.09, d: 0.18 },
        ];
        for (const n of notes) {
          const osc = ctx.createOscillator();
          const gain = ctx.createGain();
          osc.type = "sine";
          osc.frequency.setValueAtTime(n.f, now + n.t);
          gain.gain.setValueAtTime(0.0001, now + n.t);
          gain.gain.exponentialRampToValueAtTime(0.08, now + n.t + 0.02);
          gain.gain.exponentialRampToValueAtTime(0.0001, now + n.t + n.d);
          osc.connect(gain);
          gain.connect(ctx.destination);
          osc.start(now + n.t);
          osc.stop(now + n.t + n.d + 0.02);
        }
        setTimeout(resolve, 260);
      } catch {
        setTimeout(resolve, 180);
      }
    });
  }

  function stopJarvisStandby() {
    if (_jarvisRestartTimer) {
      clearTimeout(_jarvisRestartTimer);
      _jarvisRestartTimer = null;
    }
    if (_jarvisRec) {
      try { _jarvisRec.abort(); } catch {}
      _jarvisRec = null;
    }
  }

  function startJarvisStandby() {
    if (!_jarvisEnabled || state.inVoiceCall || state.isListening) return;
    if (document.visibilityState === "hidden") return;
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) return;
    stopJarvisStandby();
    const rec = new SpeechRec();
    rec.lang = SPEECH_LOCALES[state.language] || "en-IN";
    rec.continuous = true;
    rec.interimResults = true;
    let triggered = false;

    rec.onresult = (e) => {
      if (triggered || !_jarvisEnabled || state.inVoiceCall) return;
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        const chunk = (res[0]?.transcript || "").trim();
        const m = WAKE_RE.exec(chunk);
        if (!m) continue;
        // Wait for final chunk if there may be a trailing command in the same breath,
        // unless the user already finished speaking or paused on "Hey NEURON"
        const trailing = (m[1] || "").trim();
        if (!res.isFinal && trailing.length > 0) continue;
        triggered = true;
        stopJarvisStandby();
        startVoiceCall(trailing, true);
        return;
      }
    };

    rec.onerror = (e) => {
      _jarvisRec = null;
      if (e?.error === "not-allowed" || e?.error === "service-not-allowed") {
        _jarvisEnabled = false;
        localStorage.setItem(JARVIS_MODE_KEY, "0");
        releaseWakeLock();
        updateJarvisUI();
        alert("Microphone permission is required for 'Hey NEURON' mode. Please allow microphone access.");
        return;
      }
      if (_jarvisEnabled && !state.inVoiceCall && !triggered) {
        _jarvisRestartTimer = setTimeout(startJarvisStandby, 700);
      }
    };

    rec.onend = () => {
      _jarvisRec = null;
      if (_jarvisEnabled && !state.inVoiceCall && !state.isListening && !triggered) {
        _jarvisRestartTimer = setTimeout(startJarvisStandby, 350);
      }
    };

    _jarvisRec = rec;
    try {
      rec.start();
    } catch {
      _jarvisRec = null;
      if (_jarvisEnabled && !state.inVoiceCall) {
        _jarvisRestartTimer = setTimeout(startJarvisStandby, 900);
      }
    }
  }

  function setJarvisMode(enabled) {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (enabled && !SpeechRec) {
      alert("'Hey NEURON' hands-free mode requires Chrome, Edge, or Brave.");
      return;
    }
    _jarvisEnabled = Boolean(enabled);
    localStorage.setItem(JARVIS_MODE_KEY, _jarvisEnabled ? "1" : "0");
    updateJarvisUI();
    if (_jarvisEnabled) {
      unlockCallAudio();
      acquireWakeLock();
      playWakeChime();
      startJarvisStandby();
    } else {
      stopJarvisStandby();
      releaseWakeLock();
    }
  }

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && _jarvisEnabled) {
      acquireWakeLock();
      if (!state.inVoiceCall && !state.isListening) startJarvisStandby();
    } else if (document.visibilityState === "hidden") {
      stopJarvisStandby();
    }
  });

  async function startVoiceCall(initialCommand = "", fromWakeWord = false) {
    if (state.inVoiceCall) return;
    stopJarvisStandby();
    stopSpeaking();
    unlockCallAudio();
    state.inVoiceCall = true;
    state.voiceMuted = false;
    _callBusy = true;
    els.voiceMuteBtn.textContent = "🎤 Mute";
    els.voiceCallTranscript.textContent = "";
    const timerEl = document.getElementById("voice-call-timer");
    if (timerEl) timerEl.textContent = fromWakeWord ? "Listening…" : "Calling…";
    els.voiceCallOverlay.classList.remove("hidden");
    setOrbState("ringing", fromWakeWord ? "At your service…" : "Calling NEURON…");

    if (fromWakeWord) await playWakeChime();
    else await playSoftRingTone();
    if (!state.inVoiceCall) {
      _callBusy = false;
      return;
    }
    startCallTimer();

    const oneShot = String(initialCommand || "").trim();
    if (oneShot.length >= 2) {
      setOrbState("thinking", "Thinking…");
      els.voiceCallTranscript.textContent = oneShot;
      await sendMessage(oneShot);
      if (!state.inVoiceCall) {
        _callBusy = false;
        return;
      }
      const lastMsg = [...state.messages].reverse().find((m) => m.role === "assistant" && !m.isError);
      if (lastMsg && lastMsg.content) {
        const cleanSpoken = stripMarkdownForSpeech(lastMsg.content).replace(/\s+/g, " ").trim();
        setOrbState("speaking", "Speaking…");
        els.voiceCallTranscript.textContent = cleanSpoken.slice(0, 260);
        await playTtsAndWait(cleanSpoken);
      }
      _callBusy = false;
      if (state.inVoiceCall && !state.voiceMuted) startVoiceCallLoop();
      return;
    }

    const first = state.user ? getFirstName(state.user) : "";
    const lang = state.language || "en";
    const greet = fromWakeWord
      ? (lang === "en"
          ? first ? `Yes ${first}, I'm listening.` : "Yes, I'm listening."
          : first ? `Haan ${first}, bolo!` : "Haan bolo!")
      : (lang === "en"
          ? first ? `Hey ${first}, I'm here! What's on your mind?` : "Hey! I'm here and listening."
          : first ? `Haan ${first}, bolo! Main sun rahi hoon.` : "Haan bolo! Main sun rahi hoon.");
    setOrbState("speaking", "Connected");
    els.voiceCallTranscript.textContent = greet;
    await playTtsAndWait(greet);
    _callBusy = false;
    if (state.inVoiceCall && !state.voiceMuted) {
      startVoiceCallLoop();
    }
  }

  function endVoiceCall() {
    state.inVoiceCall = false;
    _callBusy = false;
    stopCallTimer();
    stopCallPlayback();
    if (state.callRec) {
      try { state.callRec.abort(); } catch {}
      state.callRec = null;
    }
    els.voiceCallOverlay.classList.add("hidden");
    // Quietly return to passive "Hey NEURON" standby if JARVIS Mode is ON!
    if (_jarvisEnabled) {
      setTimeout(startJarvisStandby, 500);
    }
  }

  function getFirstName(user) {
    const raw = (user?.display_name || "").trim();
    if (!raw || ["user", "google user", "github user", "facebook user", "x user"].includes(raw.toLowerCase())) {
      return "";
    }
    return raw.split(/\s+/)[0];
  }

  function updateWelcomeGreeting() {
    if (!els.welcomeHeading) return;
    const first = state.user ? getFirstName(state.user) : "";
    const hr = new Date().getHours();
    const timeLine =
      hr < 5
        ? (first ? `Still up, ${first}?` : "Late-night ideas?")
        : hr < 12
        ? (first ? `Good morning, ${first}` : "Good morning — where should we begin?")
        : hr < 17
        ? (first ? `Good afternoon, ${first}` : "Good afternoon — what's next?")
        : hr < 22
        ? (first ? `Good evening, ${first}` : "Good evening — ready to start?")
        : (first ? `Quiet night, ${first} — what's on your mind?` : "Quiet night — where should we begin?");

    const pool = first
      ? [
          timeLine,
          `Hey ${first}, where should we begin?`,
          `What's on your mind, ${first}?`,
          `Ready to build something cool, ${first}?`,
          `Ask away, ${first}.`,
          `What are we exploring today, ${first}?`,
          `Back at it, ${first} — let's go.`,
          `Got a question, ${first}?`,
          `Let's think this through, ${first}.`,
          `How can I help right now, ${first}?`,
          `Tell me what you need, ${first}.`,
          `Spark an idea, ${first}.`,
          `Curious about something, ${first}?`,
          `Good to see you, ${first}.`,
          `What should we create, ${first}?`,
          `Need a hand with something, ${first}?`,
          `Fresh chat, fresh ideas — go ahead, ${first}.`,
          `Anything I can make easier today, ${first}?`,
          `Let's solve something interesting, ${first}.`,
          `Say the word, ${first}.`,
          `Your space is ready, ${first}.`,
          `What's the plan, ${first}?`,
        ]
      : [
          "Where should we begin?",
          "What's on your mind?",
          "Ask anything to get started.",
          "Ready to explore an idea?",
          "Curious about something?",
          "Let's think it through.",
        ];

    const key = "neuron_last_greet_idx";
    const lastRaw = localStorage.getItem(key);
    const lastIdx = lastRaw !== null ? parseInt(lastRaw, 10) : -1;
    let idx = Math.floor(Math.random() * pool.length);
    if (pool.length > 1 && idx === lastIdx) {
      idx = (idx + 1 + Math.floor(Math.random() * (pool.length - 1))) % pool.length;
    }
    localStorage.setItem(key, String(idx));
    els.welcomeHeading.textContent = pool[idx];
  }

  function maybeOpenNameOnboard() {
    if (!state.user || state.user.onboarded || !els.nameOnboardModal) return;
    const raw = (state.user.display_name || "").trim();
    const isGeneric =
      !raw ||
      ["user", "google user", "github user", "facebook user", "x user"].includes(raw.toLowerCase()) ||
      /^(go|gi|fa|tw|em)_/i.test(raw);
    els.onboardError?.classList.add("hidden");
    if (els.onboardNameInput) els.onboardNameInput.value = isGeneric ? "" : raw;
    els.nameOnboardModal.classList.remove("hidden");
    setTimeout(() => els.onboardNameInput?.focus(), 60);
  }

  function versionGte(verA, verB) {
    const a = String(verA || "0.0.0").split(".").map((n) => parseInt(n, 10) || 0);
    const b = String(verB || "0.0.0").split(".").map((n) => parseInt(n, 10) || 0);
    for (let i = 0; i < 3; i++) {
      if ((a[i] || 0) > (b[i] || 0)) return true;
      if ((a[i] || 0) < (b[i] || 0)) return false;
    }
    return true;
  }

  function applyUserRoleUI() {
    const u = state.user;
    if (!u) return;
    const isAdmin = u.role === "admin";
    const isBeta = !isAdmin && Boolean(u.is_beta);
    const userVer = u.accepted_version || localStorage.getItem(APP_VERSION_KEY) || "0.0.0";
    els.userDisplayName.textContent = u.display_name || u.username;
    els.userRoleBadge.textContent = isAdmin ? "👑 Admin" : isBeta ? "🧪 Beta" : "👤 User";
    els.userAvatar.textContent = (u.display_name || u.username || "U").charAt(0).toUpperCase();
    document.querySelectorAll(".admin-only").forEach((el) => {
      el.classList.toggle("hidden", !isAdmin);
    });
    // Per-account update gate: don't expose v3.0+ features (Personal Space) until user explicitly accepts update!
    const psBtn = document.getElementById("open-personal-space-btn");
    if (psBtn) {
      psBtn.classList.toggle("hidden", !versionGte(userVer, "3.0.0"));
    }
  }

  function updateGuestQuotaUI() {
    if (!els.guestQuotaPill) return;
    const rem = Math.max(0, typeof state.guestRemaining === "number" ? state.guestRemaining : 4);
    const lim = state.guestLimit || 4;
    if (rem === 0) {
      els.guestQuotaPill.textContent = `0/${lim} free messages left · Log in to continue`;
    } else if (rem === 1) {
      els.guestQuotaPill.textContent = "1 free message left";
    } else {
      els.guestQuotaPill.textContent = `${rem} free messages left`;
    }
  }

  function updateGuestUI() {
    const isGuest = !state.user;
    document.querySelectorAll(".guest-only").forEach((el) => el.classList.toggle("hidden", !isGuest));
    document.querySelectorAll(".authed-only").forEach((el) => el.classList.toggle("hidden", isGuest));
    if (isGuest) {
      updateGuestQuotaUI();
      updateWelcomeGreeting();
      if (!state.messages.length) {
        els.mainPanel?.classList.add("home-empty");
        els.welcomeView?.classList.remove("hidden");
        els.messagesList?.classList.add("hidden");
      }
      els.setupBanner?.classList.add("hidden");
      els.lockChatBtn?.classList.add("hidden");
    }
  }

  function resetEmailAuthStep() {
    state.emailOtpSent = false;
    els.authCodeGroup?.classList.add("hidden");
    els.authCodeLinks?.classList.add("hidden");
    els.authInfo?.classList.add("hidden");
    els.authError?.classList.add("hidden");
    if (els.authCode) els.authCode.value = "";
    if (els.authEmail) els.authEmail.disabled = false;
    if (els.authSubmitBtn) els.authSubmitBtn.textContent = "Continue";
  }

  function openAuthModal(mode = "login", customSubtitle = "") {
    closeMobileDrawer();
    setAuthMode(state.setupRequired ? "signup" : mode);
    if (customSubtitle && els.authSubtitle) {
      els.authSubtitle.textContent = customSubtitle;
    }
    els.authScreen.classList.remove("hidden");
  }

  function closeAuthModal() {
    els.authScreen.classList.add("hidden");
  }

  function setAuthMode(mode) {
    state.authMode = mode;
    resetEmailAuthStep();
    if (els.authTitle) els.authTitle.textContent = "Log in or sign up";
    if (els.authSubtitle) {
      els.authSubtitle.textContent = "You'll get smarter responses and can upload files, images, and more.";
    }
  }

  async function loadAdminUsers() {
    if (state.user?.role !== "admin") return;
    els.adminFeedback.classList.add("hidden");
    try {
      const rolloutRes = await fetch("/api/admin/rollout");
      if (rolloutRes.ok) {
        const ro = await rolloutRes.json();
        const badgeEl = document.getElementById("admin-rollout-badge");
        const statusEl = document.getElementById("admin-rollout-status");
        const betaEl = document.getElementById("admin-beta-testers-input");
        const pubBtn = document.getElementById("admin-publish-all-btn");
        if (badgeEl) badgeEl.textContent = ro.is_live_for_all ? `Live for All (v${ro.public_version})` : `Beta Only (v${ro.latest_version})`;
        if (statusEl) {
          statusEl.textContent = ro.is_live_for_all
            ? `All users are currently on v${ro.public_version}. When a new update is deployed, only Admin & beta testers see it first.`
            : `Latest deployed: v${ro.latest_version} · Public live: v${ro.public_version}. Test on your beta account, then click 'Publish to All Users'!`;
        }
        if (betaEl) betaEl.value = ro.beta_testers || "";
        if (pubBtn) {
          pubBtn.textContent = ro.is_live_for_all ? `v${ro.latest_version} Already Live` : `🚀 Publish v${ro.latest_version} to All`;
          pubBtn.disabled = Boolean(ro.is_live_for_all);
        }
      }

      const spRes = await fetch("/api/admin/switch-pin");
      if (spRes.ok) {
        const sp = await spRes.json();
        const badgeEl = document.getElementById("admin-switch-pin-badge");
        const statusEl = document.getElementById("admin-switch-pin-status");
        const curGrp = document.getElementById("admin-switch-pin-cur-group");
        const saveBtn = document.getElementById("admin-save-switch-pin-btn");
        if (badgeEl) {
          badgeEl.textContent =
            sp.effective_mode === "custom"
              ? "Custom PIN Active"
              : sp.effective_mode === "chat_lock"
              ? "Using Chat Lock PIN"
              : "Not Set";
        }
        if (statusEl) {
          statusEl.textContent =
            sp.effective_mode === "custom"
              ? "Your dedicated Admin Switch PIN is active. Enter your current PIN below to change it."
              : sp.effective_mode === "chat_lock"
              ? "Currently falling back to your Chat Lock PIN. Set a separate Admin Switch PIN below (optional)."
              : "No PIN is set yet! Set one below so you can securely switch between Admin and User accounts.";
        }
        if (curGrp) curGrp.classList.toggle("hidden", !sp.custom_pin_set);
        if (saveBtn) saveBtn.textContent = sp.custom_pin_set ? "Change Admin Switch PIN" : "Save Admin Switch PIN";
      }

      const analyticsRes = await fetch("/api/admin/analytics");
      if (analyticsRes.ok) {
        const an = await analyticsRes.json();
        const kpiEl = document.getElementById("admin-kpi-grid");
        if (kpiEl) {
          kpiEl.innerHTML = [
            [an.messages_today || 0, "Msgs Today"],
            [an.active_users_today || 0, "Active Today"],
            [an.total_users || 0, "Total Users"],
            [an.persisted_blobs || 0, "Saved Files"],
          ]
            .map(([v, lbl]) => `<div class="db-stat"><strong>${v}</strong><span>${lbl}</span></div>`)
            .join("");
        }
        const chartEl = document.getElementById("admin-usage-chart");
        if (chartEl && Array.isArray(an.days)) {
          const maxC = Math.max(1, ...an.days.map((d) => d.count || 0));
          chartEl.innerHTML = an.days
            .map((d) => {
              const pct = Math.max(4, Math.round(((d.count || 0) / maxC) * 100));
              return `<div class="auc-col" title="${escapeHtml(d.day)}: ${d.count || 0} messages">
                <span class="auc-count">${d.count || 0}</span>
                <div class="auc-bar-track"><div class="auc-bar" style="height:${pct}%"></div></div>
                <span class="auc-label">${escapeHtml(d.label)}</span>
              </div>`;
            })
            .join("");
        }
      }

      const dbRes = await fetch("/api/admin/db-stats");
      if (dbRes.ok) {
        const db = await dbRes.json();
        els.dbSizePill.textContent = `${db.db_file} · ${formatBytes(db.size_bytes || 0)}`;
        els.dbSecurityInfo.textContent = `${db.encryption_algo} · Passwords: ${db.password_hash}`;
        els.adminSignupToggle.checked = db.signup_open !== false;
        const labels = [
          ["users", "Users"],
          ["chats", "Chats"],
          ["messages", "Messages"],
          ["memories", "Memories"],
          ["files", "Files"],
          ["generated_files", "Created"],
          ["reminders", "Reminders"],
          ["audit_logs", "Logs"],
        ];
        els.dbCountsGrid.innerHTML = labels
          .map(([k, lbl]) => `<div class="db-stat"><strong>${(db.counts && db.counts[k]) || 0}</strong><span>${lbl}</span></div>`)
          .join("");
        const logs = db.recent_logs || [];
        els.adminAuditList.innerHTML = logs.length
          ? logs
              .map(
                (l) =>
                  `<div class="audit-row"><span><strong>${escapeHtml(l.actor)}</strong> · ${escapeHtml(l.action)} ${escapeHtml(
                    l.detail || ""
                  )}</span><span>${new Date((l.created_at || 0) * 1000).toLocaleTimeString()}</span></div>`
              )
              .join("")
          : '<div class="empty-history">No events logged yet</div>';
      }

      const res = await fetch("/api/admin/users");
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to load users");
      const users = data.users || [];
      els.adminUsersList.innerHTML = "";
      for (const u of users) {
        const isSelf = u.username === state.user.username;
        const row = document.createElement("div");
        row.className = "admin-user-row";
        const icon = u.role === "admin" ? "👑" : u.is_beta ? "🧪" : "👤";
        const betaPill = u.is_beta ? ' <span class="cite-pill">Beta</span>' : "";
        row.innerHTML = `
          <div class="admin-user-info">
            <div class="admin-user-title">${icon} ${escapeHtml(u.display_name)} <span style="color:var(--text-muted);font-weight:500;">(@${escapeHtml(u.username)})</span>${betaPill}</div>
            <div class="admin-user-sub">Role: <strong>${escapeHtml(u.role)}${u.is_beta ? " · Beta" : ""}</strong> · Today: ${u.usage_today || 0}${u.daily_limit ? `/${u.daily_limit}` : " (unlimited)"} · ${u.disabled ? "<span style='color:var(--danger)'>Disabled</span>" : "<span style='color:var(--success)'>Active</span>"}</div>
          </div>
          <div class="admin-user-actions">
            ${
              isSelf
                ? '<span class="cite-pill">You (Admin)</span>'
                : `
              <input type="number" min="0" max="10000" class="quota-input" value="${u.daily_limit || 0}" title="Daily message limit (0=unlimited)" />
              <button type="button" class="btn btn-secondary btn-sm quota-btn">Set</button>
              <button type="button" class="btn btn-secondary btn-sm reset-lim-btn" title="Reset today's usage count">↻ Reset</button>
              <button type="button" class="btn btn-secondary btn-sm role-btn">${u.role === "admin" ? "Make User" : "Make Admin"}</button>
              <button type="button" class="btn btn-secondary btn-sm toggle-btn">${u.disabled ? "Enable" : "Disable"}</button>
              <button type="button" class="btn btn-secondary btn-sm del-btn" style="color:var(--danger);">Delete</button>
            `
            }
          </div>
        `;
        if (!isSelf) {
          row.querySelector(".quota-btn").addEventListener("click", () => {
            const val = parseInt(row.querySelector(".quota-input").value || "0", 10);
            updateAdminUser(u.username, { daily_limit: isNaN(val) ? 0 : val });
          });
          row.querySelector(".reset-lim-btn").addEventListener("click", async () => {
            const rr = await fetch("/api/admin/reset-limits", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ username: u.username }),
            });
            if (rr.ok) {
              els.adminFeedback.textContent = `Today's limit reset for @${u.username}.`;
              els.adminFeedback.className = "settings-feedback ok";
              loadAdminUsers();
            }
          });
          row.querySelector(".role-btn").addEventListener("click", () =>
            updateAdminUser(u.username, { role: u.role === "admin" ? "user" : "admin" })
          );
          row.querySelector(".toggle-btn").addEventListener("click", () =>
            updateAdminUser(u.username, { disabled: !u.disabled })
          );
          row.querySelector(".del-btn").addEventListener("click", async () => {
            if (!confirm(`Delete user @${u.username}?`)) return;
            const dr = await fetch(`/api/admin/users/${encodeURIComponent(u.username)}`, { method: "DELETE" });
            if (dr.ok) loadAdminUsers();
          });
        }
        els.adminUsersList.appendChild(row);
      }
    } catch (err) {
      els.adminFeedback.textContent = err.message;
      els.adminFeedback.className = "settings-feedback err";
    }
  }

  async function updateAdminUser(username, payload) {
    const res = await fetch(`/api/admin/users/${encodeURIComponent(username)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      els.adminFeedback.textContent = data.detail || "Update failed";
      els.adminFeedback.className = "settings-feedback err";
      return;
    }
    loadAdminUsers();
  }

  async function bootWorkspace() {
    applyUserRoleUI();
    updateGuestUI();
    updateWelcomeGreeting();
    els.authScreen.classList.add("hidden");
    maybeOpenNameOnboard();
    await loadChatsFromServer();
    renderChatHistory();
    renderMessages();
    await loadLanguages();
    await fetchStatus();
    await fetchFiles();
    await loadModels();
    await loadReminders();
    await loadAnnouncement(false);
    checkForAppUpdate(false);
    if (!state._reminderTimer) {
      state._reminderTimer = setInterval(checkDueReminders, 20000);
    }
  }

  function openSettings(tabId = "tab-prefs", drillIn = false) {
    closeMobileDrawer();
    els.settingsFeedback.classList.add("hidden");
    els.userKeyFeedback?.classList.add("hidden");
    loadUserApiKeyStatus();
    els.memFeedback.classList.add("hidden");
    els.cfgGeminiKey.value = "";
    els.cfgTavilyKey.value = "";
    els.cfgCfToken.value = "";
    els.cfgSarvamKey.value = "";
    els.cfgCompatKey.value = "";
    if (els.settingsSearchInput) els.settingsSearchInput.value = "";
    document.querySelectorAll(".settings-group").forEach((g) => g.classList.remove("hidden"));
    switchSettingsTab(tabId);
    const shouldDrill = window.innerWidth > 820 || drillIn || tabId !== "tab-prefs";
    els.settingsModal.classList.toggle("mobile-section-open", shouldDrill);
    els.settingsModal.classList.remove("hidden");
  }

  async function saveSettings() {
    const payload = {
      GEMINI_MODEL: els.cfgGeminiModel.value.trim() || "auto",
      SARVAM_SPEAKER: els.cfgSarvamSpeaker.value || "simran_hi_latenight",
      SARVAM_PACE: els.cfgSarvamPace.value || "0.85",
      OLLAMA_BASE_URL: els.cfgOllamaUrl.value.trim() || "http://localhost:11434",
      OLLAMA_MODEL: els.cfgOllamaModel.value.trim(),
      OPENAI_COMPAT_BASE_URL: els.cfgCompatUrl.value.trim(),
      OPENAI_COMPAT_MODEL: els.cfgCompatModel.value.trim(),
    };
    if (els.cfgGeminiKey.value.trim()) payload.GEMINI_API_KEY = els.cfgGeminiKey.value.trim();
    if (els.cfgTavilyKey.value.trim()) payload.TAVILY_API_KEY = els.cfgTavilyKey.value.trim();
    if (els.cfgCfAccount.value.trim()) payload.CF_ACCOUNT_ID = els.cfgCfAccount.value.trim();
    if (els.cfgCfToken.value.trim()) payload.CF_API_TOKEN = els.cfgCfToken.value.trim();
    if (els.cfgSarvamKey.value.trim()) payload.SARVAM_API_KEY = els.cfgSarvamKey.value.trim();
    if (els.cfgCompatKey.value.trim()) payload.OPENAI_COMPAT_API_KEY = els.cfgCompatKey.value.trim();

    const getVal = (id) => (document.getElementById(id)?.value || "").trim();
    const optMap = {
      "cfg-groq-key": "GROQ_API_KEY",
      "cfg-admin-email": "ADMIN_EMAIL",
      "cfg-google-id": "GOOGLE_CLIENT_ID",
      "cfg-google-secret": "GOOGLE_CLIENT_SECRET",
      "cfg-github-id": "GITHUB_CLIENT_ID",
      "cfg-github-secret": "GITHUB_CLIENT_SECRET",
      "cfg-facebook-id": "FACEBOOK_APP_ID",
      "cfg-facebook-secret": "FACEBOOK_APP_SECRET",
      "cfg-twitter-id": "TWITTER_CLIENT_ID",
      "cfg-twitter-secret": "TWITTER_CLIENT_SECRET",
      "cfg-resend-key": "RESEND_API_KEY",
      "cfg-email-from": "EMAIL_FROM",
      "cfg-smtp-user": "SMTP_USER",
      "cfg-smtp-pass": "SMTP_PASS",
    };
    const secretIds = ["cfg-groq-key", "cfg-google-secret", "cfg-github-secret", "cfg-facebook-secret", "cfg-twitter-secret", "cfg-resend-key", "cfg-smtp-pass"];
    for (const [id, key] of Object.entries(optMap)) {
      const v = getVal(id);
      if (v) payload[key] = v;
    }

    els.saveSettingsBtn.disabled = true;
    try {
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error("Failed to save settings");
      state._webSearchInitDone = false;
      // Keep attached files & selected model across settings save (never clear user attachments!)
      const savedProv = localStorage.getItem("neuron_provider_v1");
      if (savedProv && els.providerSelect.value !== savedProv) {
        els.providerSelect.value = savedProv;
      }
      await fetchStatus();
      await loadModels();
      renderAttachedChips();
      els.cfgGeminiKey.value = "";
      els.cfgTavilyKey.value = "";
      els.cfgCfToken.value = "";
      els.cfgSarvamKey.value = "";
      els.cfgCompatKey.value = "";
      for (const sid of secretIds) {
        const el = document.getElementById(sid);
        if (el) el.value = "";
      }
      els.settingsFeedback.textContent = "Saved! (For Render persistence across redeploys, mirror keys in Render → Environment.)";
      els.settingsFeedback.className = "settings-feedback ok";
    } catch (err) {
      els.settingsFeedback.textContent = err.message;
      els.settingsFeedback.className = "settings-feedback err";
    } finally {
      els.saveSettingsBtn.disabled = false;
    }
  }

  // Events — changing provider/model never clears or detaches your attached photo/files!
  els.providerSelect.addEventListener("change", () => {
    state.provider = els.providerSelect.value;
    localStorage.setItem("neuron_provider_v1", state.provider);
    updateBrainUI();
    loadModels();
    renderAttachedChips();
  });

  els.modelSelect.addEventListener("change", () => {
    state.model = els.modelSelect.value;
    localStorage.setItem("neuron_model_v1", state.model);
    updateBrainUI();
    renderAttachedChips();
  });

  document.querySelectorAll(".speed-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.speedMode = btn.dataset.speed || "fast";
      document.querySelectorAll(".speed-btn").forEach((b) => b.classList.toggle("active", b === btn));
    });
  });

  els.webSearchToggle.addEventListener("change", () => {
    state.webSearch = els.webSearchToggle.checked;
  });

  els.languageSelect.addEventListener("change", () => {
    state.language = els.languageSelect.value || "en";
    localStorage.setItem(LANG_KEY, state.language);
    updateBrainUI();
  });

  els.autoSpeakToggle.addEventListener("change", () => {
    state.autoSpeak = els.autoSpeakToggle.checked;
    localStorage.setItem(AUTO_SPEAK_KEY, state.autoSpeak ? "1" : "0");
    if (!state.autoSpeak) stopSpeaking();
  });

  els.personalitySelect.addEventListener("change", () => {
    state.personality = els.personalitySelect.value || "friendly";
    localStorage.setItem(VIBE_KEY, state.personality);
    updateBrainUI();
  });

  els.modeSelect.addEventListener("change", () => {
    state.customMode = els.modeSelect.value || "general";
    localStorage.setItem(MODE_KEY, state.customMode);
    updateBrainUI();
  });

  const createPlaceholders = {
    image: "Describe the image you want NEURON to create…",
    chart: "Describe the bar/line/pie chart (use attached Excel/CSV or give data)…",
    pdf: "Describe the PDF document you want to create (e.g. Resume, Study Notes, Project Report)…",
    xlsx: "Describe the Excel sheet (e.g. Monthly Budget with formulas, Marksheet, Sales Tracker)…",
    pptx: "Describe the PowerPoint presentation (e.g. Solar Energy 7 slides, AI Basics)…",
    docx: "Describe the Word document you want to create (e.g. Leave Application, Essay, Report)…",
  };
  document.querySelectorAll(".create-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      const kind = pill.dataset.create;
      els.createMenu.classList.add("hidden");
      if (state.createKind === kind) {
        state.createKind = null;
        pill.classList.remove("active");
        els.chatInput.placeholder = "Message NEURON...";
      } else {
        state.createKind = kind;
        document.querySelectorAll(".create-pill").forEach((b) => b.classList.toggle("active", b === pill));
        els.chatInput.placeholder = createPlaceholders[kind] || "Describe what to create…";
        els.chatInput.focus();
      }
    });
  });

  els.createMenuBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (!state.user) {
      openAuthModal("login");
      return;
    }
    els.createMenu.classList.toggle("hidden");
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest("#create-menu") && !e.target.closest("#create-menu-btn")) {
      els.createMenu.classList.add("hidden");
    }
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchSettingsTab(btn.dataset.tab);
      if (window.innerWidth <= 820) {
        els.settingsModal.classList.add("mobile-section-open");
      }
    });
  });

  document.querySelectorAll(".subtab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchDataSubtab(btn.dataset.subtab));
  });

  els.settingsSearchInput?.addEventListener("input", () => {
    const q = (els.settingsSearchInput.value || "").trim().toLowerCase();
    document.querySelectorAll(".settings-group").forEach((grp) => {
      if (!q) {
        grp.classList.remove("hidden");
        return;
      }
      const hay = (grp.dataset.search || "") + " " + (grp.textContent || "");
      grp.classList.toggle("hidden", !hay.toLowerCase().includes(q));
    });
    if (q) {
      // Do NOT auto-switch to new features until user clicks Update!
      const inPrefs = [...document.querySelectorAll("#tab-prefs .settings-group")].some((g) => !g.classList.contains("hidden"));
      const inAccount = [...document.querySelectorAll("#tab-account .settings-group")].some((g) => !g.classList.contains("hidden") && (!g.classList.contains("admin-only") || state.user?.role === "admin"));
      if (!inPrefs && inAccount) {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === "tab-account"));
        document.querySelectorAll(".tab-pane").forEach((p) => p.classList.toggle("active", p.id === "tab-account"));
        els.settingsModal.classList.add("mobile-section-open");
      } else if (inPrefs) {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === "tab-prefs"));
        document.querySelectorAll(".tab-pane").forEach((p) => p.classList.toggle("active", p.id === "tab-prefs"));
        els.settingsModal.classList.add("mobile-section-open");
      }
    }
  });

  els.refreshModelsBtn.addEventListener("click", loadModels);
  els.attachBtn.addEventListener("click", () => {
    if (!state.user) {
      openAuthModal("login");
      return;
    }
    els.fileInput.click();
  });
  els.sidebarUploadBtn.addEventListener("click", () => els.fileInput.click());
  els.micBtn.addEventListener("click", () => {
    if (!state.user) {
      openAuthModal("login");
      return;
    }
    toggleMic();
  });
  els.fileInput.addEventListener("change", () => {
    uploadFiles(els.fileInput.files);
    els.fileInput.value = "";
  });

  els.sendBtn.addEventListener("click", () => sendMessage());
  els.stopBtn.addEventListener("click", () => {
    if (state.abortCtrl) state.abortCtrl.abort();
  });

  els.chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });
  els.chatInput.addEventListener("input", () => {
    els.chatInput.style.height = "auto";
    els.chatInput.style.height = `${Math.min(els.chatInput.scrollHeight, 180)}px`;
  });

  // Ctrl+V Screenshot Paste directly into chat!
  els.chatInput.addEventListener("paste", (e) => {
    const items = e.clipboardData?.items || [];
    const pastedImages = [];
    for (const item of items) {
      if (item.type && item.type.startsWith("image/")) {
        const f = item.getAsFile();
        if (f) {
          const ext = item.type.split("/")[1] || "png";
          const named = new File([f], `screenshot_${Date.now()}.${ext}`, { type: item.type });
          pastedImages.push(named);
        }
      }
    }
    if (pastedImages.length) {
      e.preventDefault();
      uploadFiles(pastedImages);
    }
  });

  els.newChatBtn.addEventListener("click", startNewChat);
  els.mobileNewChatBtn?.addEventListener("click", startNewChat);
  els.mobileMenuBtn?.addEventListener("click", openMobileDrawer);
  els.mobileDrawerClose?.addEventListener("click", closeMobileDrawer);
  els.mobileBackdrop?.addEventListener("click", closeMobileDrawer);
  els.mOpenFilesBtn?.addEventListener("click", () => openSettings("tab-files"));
  els.mExportMdBtn?.addEventListener("click", () => { closeMobileDrawer(); els.exportMdBtn.click(); });
  els.mExportPdfBtn?.addEventListener("click", () => { closeMobileDrawer(); els.exportPdfBtn.click(); });
  els.mClearChatBtn?.addEventListener("click", () => { closeMobileDrawer(); els.clearChatBtn.click(); });
  let pendingDeleteChatId = null;

  function confirmDeleteChat(chatId, label = "this chat") {
    pendingDeleteChatId = chatId;
    if (els.deleteChatMsg) {
      els.deleteChatMsg.textContent = `Are you sure you want to permanently delete "${label}"? This cannot be undone.`;
    }
    els.deleteChatModal?.classList.remove("hidden");
  }

  els.deleteChatConfirmBtn?.addEventListener("click", async () => {
    const cid = pendingDeleteChatId;
    pendingDeleteChatId = null;
    els.deleteChatModal?.classList.add("hidden");
    if (!cid) {
      stopSpeaking();
      state.messages = [];
      renderMessages();
      updateChatLockUI();
      return;
    }
    const tok = state.unlockedTokens[cid];
    const delHeaders = tok ? { "X-Chat-Unlock-Token": tok } : {};
    const dr = await fetch(`/api/chats/${encodeURIComponent(cid)}`, { method: "DELETE", headers: delHeaders });
    if (!dr.ok && dr.status !== 404) {
      const data = await dr.json().catch(() => ({}));
      alert(data.detail || "Could not delete chat.");
      return;
    }
    delete state.unlockedTokens[cid];
    state.chats = state.chats.filter((c) => c.id !== cid);
    if (state.activeChatId === cid) {
      const fallback = state.chats.find((c) => !c.locked);
      state.activeChatId = fallback ? fallback.id : null;
      state.messages = fallback ? [...(fallback.messages || [])] : [];
      localStorage.removeItem(activeChatKey());
    }
    saveChats();
    renderChatHistory();
    renderMessages();
    updateChatLockUI();
  });

  els.settingsBackBtn?.addEventListener("click", () => {
    const isMobile = window.innerWidth <= 820;
    if (isMobile && els.settingsModal.classList.contains("mobile-section-open")) {
      els.settingsModal.classList.remove("mobile-section-open");
      return;
    }
    els.settingsModal.classList.add("hidden");
  });

  els.clearChatBtn.addEventListener("click", () => {
    if (!state.activeChatId && !state.messages.length) return;
    const ch = state.chats.find((c) => c.id === state.activeChatId);
    confirmDeleteChat(state.activeChatId, ch?.title || "this chat");
  });

  document.querySelectorAll(".starter-card").forEach((card) => {
    card.addEventListener("click", () => {
      if (card.id === "mobile-voice-starter") {
        startVoiceCall();
        return;
      }
      if (card.dataset.prompt) sendMessage(card.dataset.prompt);
    });
  });

  els.openFilesBtn.addEventListener("click", () => openSettings("tab-files"));
  els.memAddBtn.addEventListener("click", () => {
    const v = els.memNewInput.value.trim();
    if (!v) return;
    state.memory.items = state.memory.items || [];
    state.memory.items.push(v);
    els.memNewInput.value = "";
    renderMemoryModal();
  });
  els.memNewInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      els.memAddBtn.click();
    }
  });
  els.saveMemoryBtn.addEventListener("click", saveMemory);

  els.settingsBtn.addEventListener("click", () => openSettings("tab-prefs"));
  els.bannerSettingsBtn.addEventListener("click", () => openSettings("tab-keys"));
  els.saveSettingsBtn.addEventListener("click", saveSettings);

  document.querySelectorAll("[data-close]").forEach((el) => {
    el.addEventListener("click", () => {
      document.getElementById(el.dataset.close)?.classList.add("hidden");
    });
  });

  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      els.cfgCompatUrl.value = btn.dataset.url;
    });
  });

  els.themeBtn.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem(THEME_KEY, next);
  });

  // Global drag & drop
  let dragDepth = 0;
  window.addEventListener("dragenter", (e) => {
    e.preventDefault();
    dragDepth++;
    els.dropOverlay.classList.remove("hidden");
  });
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("dragleave", (e) => {
    e.preventDefault();
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) els.dropOverlay.classList.add("hidden");
  });
  window.addEventListener("drop", (e) => {
    e.preventDefault();
    dragDepth = 0;
    els.dropOverlay.classList.add("hidden");
    if (e.dataTransfer?.files?.length) uploadFiles(e.dataTransfer.files);
  });

  // Auth events
  els.authCloseBtn?.addEventListener("click", closeAuthModal);
  els.authChangeEmailBtn?.addEventListener("click", () => {
    resetEmailAuthStep();
    setTimeout(() => els.authEmail?.focus(), 40);
  });
  els.authResendBtn?.addEventListener("click", async () => {
    const email = (els.authEmail?.value || "").trim();
    if (!email) return;
    els.authError.classList.add("hidden");
    els.authInfo.classList.add("hidden");
    els.authResendBtn.disabled = true;
    try {
      const res = await fetch("/api/auth/email/send-code", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not resend code.");
      els.authInfo.textContent = `A new code was sent to ${data.email}.`;
      els.authInfo.classList.remove("hidden");
    } catch (err) {
      els.authError.textContent = err.message;
      els.authError.classList.remove("hidden");
    } finally {
      els.authResendBtn.disabled = false;
    }
  });
  els.authScreen?.addEventListener("click", (e) => {
    if (e.target === els.authScreen) closeAuthModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && els.authScreen && !els.authScreen.classList.contains("hidden")) {
      closeAuthModal();
    }
  });
  els.topbarLoginBtn?.addEventListener("click", () => openAuthModal("login"));
  els.topbarSignupBtn?.addEventListener("click", () => openAuthModal("signup"));
  els.sidebarLoginBtn?.addEventListener("click", () => openAuthModal("login"));
  els.guestNewChatBtn?.addEventListener("click", () => {
    closeMobileDrawer();
    state.messages = [];
    renderMessages();
    els.chatInput?.focus();
  });
  els.guestImagesBtn?.addEventListener("click", () => openAuthModal("login", "Log in or sign up to create images and documents."));
  els.guestSettingsBtn?.addEventListener("click", () => openAuthModal("login"));
  els.whatCanYouDoBtn?.addEventListener("click", () => {
    sendMessage("What can you do? Show me your key capabilities briefly.");
  });

  document.querySelectorAll(".oauth-pill-btn, .oauth-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const provider = btn.dataset.oauth;
      if (!provider) return;
      window.location.href = `/api/auth/oauth/${encodeURIComponent(provider)}/start`;
    });
  });
  els.authForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.authError.classList.add("hidden");
    els.authInfo.classList.add("hidden");
    const email = (els.authEmail?.value || "").trim();
    if (!email) {
      els.authError.textContent = "Please enter your email address.";
      els.authError.classList.remove("hidden");
      return;
    }

    els.authSubmitBtn.disabled = true;
    try {
      if (!state.emailOtpSent) {
        const res = await fetch("/api/auth/email/send-code", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Could not send verification code.");
        state.emailOtpSent = true;
        els.authEmail.disabled = true;
        els.authCodeGroup.classList.remove("hidden");
        els.authCodeLinks.classList.remove("hidden");
        els.authSubmitBtn.textContent = "Verify & Continue";
        els.authInfo.textContent = `We sent a 6-digit code to ${data.email}.`;
        els.authInfo.classList.remove("hidden");
        setTimeout(() => els.authCode?.focus(), 40);
      } else {
        const code = (els.authCode?.value || "").trim();
        const res = await fetch("/api/auth/email/verify-code", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, code }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Invalid verification code.");
        state.user = data.user;
        state.setupRequired = false;
        resetEmailAuthStep();
        await bootWorkspace();
      }
    } catch (err) {
      els.authError.textContent = err.message;
      els.authError.classList.remove("hidden");
    } finally {
      els.authSubmitBtn.disabled = false;
    }
  });

  els.nameOnboardForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = (els.onboardNameInput?.value || "").trim();
    els.onboardError.classList.add("hidden");
    if (!name) {
      els.onboardError.textContent = "Please enter your name.";
      els.onboardError.classList.remove("hidden");
      return;
    }
    els.onboardSubmitBtn.disabled = true;
    try {
      const res = await fetch("/api/auth/profile", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ display_name: name }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not save your name.");
      state.user = data.user;
      applyUserRoleUI();
      updateWelcomeGreeting();
      els.nameOnboardModal.classList.add("hidden");
      els.chatInput?.focus();
    } catch (err) {
      els.onboardError.textContent = err.message;
      els.onboardError.classList.remove("hidden");
    } finally {
      els.onboardSubmitBtn.disabled = false;
    }
  });

  els.logoutBtn.addEventListener("click", async () => {
    stopSpeaking();
    await fetch("/api/auth/logout", { method: "POST" });
    state.user = null;
    state.messages = [];
    state.chats = [];
    state.unlockedTokens = {};
    state.lockedFolderOpen = false;
    state.pinSet = false;
    state.files = [];
    state.selectedFileIds.clear();
    els.settingsModal.classList.add("hidden");
    if (state.psToken) {
      fetch("/api/personal/lock", { method: "POST", headers: { "X-Personal-Token": state.psToken } }).catch(() => {});
    }
    state.psToken = "";
    els.personalSpacePanel?.classList.add("hidden");
    els.mainPanel?.classList.remove("hidden");
    state.psActiveChar = null;
    state.psChars = [];
    updateGuestUI();
    closeAuthModal();
  });

  els.adminRefreshBtn.addEventListener("click", loadAdminUsers);

  els.adminSignupToggle.addEventListener("change", async () => {
    await fetch("/api/admin/signup-mode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ signup_open: els.adminSignupToggle.checked }),
    });
    state.signupOpen = els.adminSignupToggle.checked;
  });

  els.adminCreateUserBtn.addEventListener("click", async () => {
    const username = els.adminNewUser.value.trim();
    const password = els.adminNewPass.value;
    const display_name = els.adminNewName.value.trim();
    if (!username || !password) return;
    const res = await fetch("/api/admin/users", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password, display_name }),
    });
    const data = await res.json();
    if (!res.ok) {
      els.adminFeedback.textContent = data.detail || "Could not create user";
      els.adminFeedback.className = "settings-feedback err";
      return;
    }
    els.adminNewUser.value = "";
    els.adminNewPass.value = "";
    els.adminNewName.value = "";
    els.adminFeedback.textContent = `Created user @${data.user.username}!`;
    els.adminFeedback.className = "settings-feedback ok";
    loadAdminUsers();
  });

  els.chatSearchInput.addEventListener("input", () => {
    state.chatFilter = els.chatSearchInput.value || "";
    renderChatHistory();
  });

  document.getElementById("admin-save-beta-btn")?.addEventListener("click", async () => {
    const betaVal = (document.getElementById("admin-beta-testers-input")?.value || "").trim();
    const res = await fetch("/api/admin/rollout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ beta_testers: betaVal }),
    });
    if (res.ok) {
      els.adminFeedback.textContent = `Beta testers saved: ${betaVal || "(none — Admin only)"}`;
      els.adminFeedback.className = "settings-feedback ok";
      loadAdminUsers();
    }
  });

  document.getElementById("admin-publish-all-btn")?.addEventListener("click", async () => {
    if (!confirm("Publish the latest update to ALL regular users now?")) return;
    const res = await fetch("/api/admin/rollout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ publish_public: true }),
    });
    if (res.ok) {
      const d = await res.json();
      els.adminFeedback.textContent = `v${d.public_version} is now live for ALL users!`;
      els.adminFeedback.className = "settings-feedback ok";
      loadAdminUsers();
    }
  });

  document.getElementById("admin-save-switch-pin-btn")?.addEventListener("click", async () => {
    const curEl = document.getElementById("admin-switch-pin-cur");
    const newEl = document.getElementById("admin-switch-pin-new");
    const confEl = document.getElementById("admin-switch-pin-confirm");
    const curPin = (curEl?.value || "").trim();
    const newPin = (newEl?.value || "").trim();
    const confPin = (confEl?.value || "").trim();
    if (newPin.length < 4 || newPin.length > 16) {
      els.adminFeedback.textContent = "Admin Switch PIN must be 4–16 digits or characters.";
      els.adminFeedback.className = "settings-feedback err";
      return;
    }
    if (newPin !== confPin) {
      els.adminFeedback.textContent = "New PIN and Confirm PIN do not match.";
      els.adminFeedback.className = "settings-feedback err";
      return;
    }
    const res = await fetch("/api/admin/switch-pin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ current_pin: curPin || null, new_pin: newPin }),
    });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) {
      els.adminFeedback.textContent = d.detail || "Could not update Admin Switch PIN.";
      els.adminFeedback.className = "settings-feedback err";
      return;
    }
    if (curEl) curEl.value = "";
    if (newEl) newEl.value = "";
    if (confEl) confEl.value = "";
    els.adminFeedback.textContent = "Admin Switch PIN updated!";
    els.adminFeedback.className = "settings-feedback ok";
    loadAdminUsers();
  });

  document.getElementById("admin-reset-all-limits-btn")?.addEventListener("click", async () => {
    if (!confirm("Reset today's message counts for ALL users?")) return;
    const res = await fetch("/api/admin/reset-limits", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ all: true }),
    });
    if (res.ok) {
      els.adminFeedback.textContent = "All users' limits reset for today!";
      els.adminFeedback.className = "settings-feedback ok";
      loadAdminUsers();
    }
  });

  document.querySelectorAll(".study-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      els.createMenu?.classList.add("hidden");
      const mode = btn.dataset.study;
      const prompts = {
        quiz: 'Create a 5-question multiple-choice quiz based on this chat or attached file/photo. Return ONLY a brief title followed by a fenced ```quiz JSON array where each item has {"q","options","answer","explanation"} (answer is 0-based index).',
        flashcards: 'Create 6 concise study flashcards from this chat or attached file/photo. Return ONLY a brief title followed by a fenced ```flashcards JSON array where each item has {"q","a"}.',
        notes: "Create clean, exam-ready short notes with headings, bullet points, and key formulas from this chat or attached file/photo.",
      };
      const prompt = prompts[mode];
      if (prompt) {
        els.chatInput.value = prompt;
        els.chatInput.focus();
        els.chatInput.style.height = "auto";
        els.chatInput.style.height = `${Math.min(els.chatInput.scrollHeight, 180)}px`;
      }
    });
  });

  const exportMathPdf = () => {
    if (!state.messages.length) {
      alert("Start a chat first to export it!");
      return;
    }
    const chatTitle = state.chats.find((c) => c.id === state.activeChatId)?.title || "NEURON Chat";
    const bodyHtml = state.messages
      .filter((m) => !m.isError)
      .map((m) => {
        const who = m.role === "user" ? "You" : "NEURON";
        const contentHtml = m.role === "user"
          ? `<p>${escapeHtml(m.content || "").replace(/\n/g, "<br>")}</p>`
          : renderMarkdown(m.content || "");
        return `<section class="msg ${m.role}"><div class="who">${who}</div><div class="body">${contentHtml}</div></section>`;
      })
      .join("");
    const win = window.open("", "_blank");
    if (!win) {
      exportActive("pdf");
      return;
    }
    win.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>${escapeHtml(chatTitle)}</title>
      <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css" crossorigin="anonymous">
      <style>
        body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;max-width:780px;margin:28px auto;padding:0 20px;color:#111;line-height:1.55;}
        h1.doc-title{font-size:20px;border-bottom:1.5px solid #222;padding-bottom:8px;margin-bottom:20px;}
        .msg{margin-bottom:18px;padding:12px 14px;border:1px solid #e0e0e0;border-radius:10px;page-break-inside:avoid;}
        .msg.user{background:#f5f5f5;}
        .who{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:#555;margin-bottom:6px;}
        .katex-display{overflow-x:auto;padding:8px;background:#f8f8f8;border-radius:6px;}
        pre{background:#f4f4f4;padding:10px;border-radius:6px;overflow-x:auto;font-size:12px;}
        table{border-collapse:collapse;width:100%;margin:8px 0;}th,td{border:1px solid #ccc;padding:6px 8px;text-align:left;}
        hr{border:none;border-top:1px solid #ddd;margin:12px 0;}
        @media print{body{margin:0;padding:12px;}.msg{border-color:#ccc;}}
      </style></head><body>
      <h1 class="doc-title">${escapeHtml(chatTitle)} — NEURON</h1>
      ${bodyHtml}
      <script>setTimeout(()=>window.print(), 350);<\/script>
      </body></html>`);
    win.document.close();
  };

  const exportActive = (fmt) => {
    if (!state.activeChatId) {
      alert("Start a chat first to export it!");
      return;
    }
    const tok = state.unlockedTokens[state.activeChatId];
    const extra = tok ? `&unlock=${encodeURIComponent(tok)}` : "";
    const url = `/api/chats/${encodeURIComponent(state.activeChatId)}/export?fmt=${fmt}${extra}`;
    const a = document.createElement("a");
    a.href = url;
    a.download = "";
    document.body.appendChild(a);
    a.click();
    a.remove();
  };
  els.exportMdBtn.addEventListener("click", () => exportActive("md"));
  els.exportPdfBtn.addEventListener("click", exportMathPdf);

  els.lockChatBtn?.addEventListener("click", () => {
    if (state.activeChatId) lockChatById(state.activeChatId);
  });

  els.chatLockPinBtn?.addEventListener("click", () => {
    els.settingsModal.classList.add("hidden");
    openPinModal(state.pinSet ? "change" : "set", null);
  });

  els.pinForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.pinError.classList.add("hidden");
    const mode = state.pinModalMode;
    const pin = els.pinMainInput.value.trim();
    if (!pin) return;

    els.pinSubmitBtn.disabled = true;
    try {
      if (mode === "set" || mode === "change") {
        const confirmPin = els.pinConfirmInput.value.trim();
        if (pin.length < 4 || pin.length > 16) throw new Error("PIN must be 4–16 digits or characters.");
        if (pin !== confirmPin) throw new Error("PINs do not match.");
        const body = { new_pin: pin };
        if (mode === "change") body.current_pin = els.pinCurrentInput.value.trim();
        const res = await fetch("/api/chat-lock/pin", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Could not save PIN.");
        state.pinSet = true;
        els.pinModal.classList.add("hidden");
        updateChatLockUI();
        if (mode === "set" && state.pinPendingLockChatId) {
          const cid = state.pinPendingLockChatId;
          state.pinPendingLockChatId = null;
          await lockChatById(cid);
        }
        return;
      }

      if (mode === "unlock-folder") {
        const res = await fetch("/api/chats/unlock-all", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pin }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Incorrect PIN.");
        const unlockedChats = data.chats || [];
        const toks = data.unlock_tokens || {};
        for (const uc of unlockedChats) {
          if (toks[uc.id]) state.unlockedTokens[uc.id] = toks[uc.id];
          const idx = state.chats.findIndex((c) => c.id === uc.id);
          if (idx !== -1) state.chats[idx] = { ...state.chats[idx], ...uc };
          else state.chats.push(uc);
        }
        state.lockedFolderOpen = true;
        els.pinModal.classList.add("hidden");
        renderChatHistory();
        updateChatLockUI();
        return;
      }

      if (mode === "remove-lock" && state.pinTargetChatId) {
        const cid = state.pinTargetChatId;
        const res = await fetch(`/api/chats/${encodeURIComponent(cid)}/remove-lock`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pin }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Incorrect PIN.");
        const ch = state.chats.find((c) => c.id === cid);
        if (ch) ch.locked = false;
        delete state.unlockedTokens[cid];
        els.pinModal.classList.add("hidden");
        saveChats();
        renderChatHistory();
        updateChatLockUI();
        return;
      }

      if (mode === "unlock" && state.pinTargetChatId) {
        const cid = state.pinTargetChatId;
        const res = await fetch(`/api/chats/${encodeURIComponent(cid)}/unlock`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pin }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Incorrect PIN.");
        state.unlockedTokens[cid] = data.unlock_token;
        const idx = state.chats.findIndex((c) => c.id === cid);
        if (idx >= 0) state.chats[idx] = { ...data.chat, locked: true };
        else state.chats.unshift({ ...data.chat, locked: true });
        state.activeChatId = cid;
        state.messages = [...((data.chat && data.chat.messages) || [])];
        els.pinModal.classList.add("hidden");
        renderChatHistory();
        renderMessages();
        updateChatLockUI();
      }
    } catch (err) {
      els.pinError.textContent = err.message;
      els.pinError.classList.remove("hidden");
    } finally {
      els.pinSubmitBtn.disabled = false;
    }
  });

  document.getElementById("jarvis-mode-btn")?.addEventListener("click", () => setJarvisMode(!_jarvisEnabled));
  document.getElementById("jarvis-mode-toggle")?.addEventListener("change", (e) => setJarvisMode(Boolean(e.target.checked)));
  els.voiceCallBtn.addEventListener("click", () => startVoiceCall());
  document.getElementById("topbar-call-btn")?.addEventListener("click", () => startVoiceCall());
  els.voiceOrb?.addEventListener("click", () => interruptCallAndListen());
  els.voiceOrb?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      interruptCallAndListen();
    }
  });
  els.voiceEndBtn.addEventListener("click", endVoiceCall);
  els.voiceMuteBtn.addEventListener("click", () => {
    state.voiceMuted = !state.voiceMuted;
    els.voiceMuteBtn.textContent = state.voiceMuted ? "🔇 Unmute" : "🎤 Mute";
    if (state.voiceMuted) {
      if (state.callRec) {
        try { state.callRec.abort(); } catch {}
        state.callRec = null;
      }
      if (!_callBusy) setOrbState("idle", "Muted");
    } else if (state.inVoiceCall && !_callBusy) {
      startVoiceCallLoop();
    }
  });

  els.remAddBtn.addEventListener("click", async () => {
    const text = els.remTextInput.value.trim();
    const dtVal = els.remTimeInput.value;
    if (!text) return;
    const dueAt = dtVal ? Math.floor(new Date(dtVal).getTime() / 1000) : Math.floor(Date.now() / 1000) + 600;
    const res = await fetch("/api/reminders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, due_at: dueAt }),
    });
    if (res.ok) {
      els.remTextInput.value = "";
      els.remTimeInput.value = "";
      loadReminders();
    }
  });

  // ---------------------------------------------------------------------------
  // Native App Install Prompt & Live Auto-Update System
  // ---------------------------------------------------------------------------
  let deferredInstallPrompt = null;
  let pendingSwWorker = null;
  let latestServerVersion = null;

  const isStandaloneApp = () =>
    window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredInstallPrompt = e;
    if (els.installAppBtn && !isStandaloneApp()) {
      els.installAppBtn.classList.remove("hidden");
    }
  });

  window.addEventListener("appinstalled", () => {
    deferredInstallPrompt = null;
    els.installAppBtn?.classList.add("hidden");
  });

  els.installAppBtn?.addEventListener("click", async () => {
    if (!deferredInstallPrompt) return;
    deferredInstallPrompt.prompt();
    await deferredInstallPrompt.userChoice.catch(() => {});
    deferredInstallPrompt = null;
    els.installAppBtn.classList.add("hidden");
  });

  function showUpdateBanner(version, notes, force = false) {
    // Always keep Settings -> Preferences "Update Now" visible whenever a newer version exists!
    if (els.settingsUpdateNowBtn) {
      els.settingsUpdateNowBtn.classList.remove("hidden");
      els.settingsUpdateNowBtn.textContent = version ? `Update v${version}` : "Update Now";
    }
    const dismissed = sessionStorage.getItem("neuron_dismissed_ver");
    if (!force && version && dismissed === version) return;
    if (els.updateBannerTitle) {
      els.updateBannerTitle.textContent = version ? `Update v${version} available` : "Update available";
    }
    if (els.updateBannerNotes) {
      els.updateBannerNotes.textContent = notes || "Optional update — click Update anytime or Later to skip.";
    }
    els.updateBanner?.classList.remove("hidden");
  }

  els.settingsUpdateNowBtn?.addEventListener("click", applyAppUpdate);

  els.updateLaterBtn?.addEventListener("click", () => {
    if (latestServerVersion) {
      sessionStorage.setItem("neuron_dismissed_ver", latestServerVersion);
    }
    els.updateBanner?.classList.add("hidden");
    // Ensure Settings shows the Update Now button clearly after clicking Later!
    if (els.settingsUpdateNowBtn) {
      els.settingsUpdateNowBtn.classList.remove("hidden");
    }
    if (els.appUpdateStatus && latestServerVersion) {
      els.appUpdateStatus.textContent = `Update v${latestServerVersion} skipped — tap Update Now whenever ready.`;
    }
  });

  async function applyAppUpdate() {
    els.updateApplyBtn.disabled = true;
    els.updateApplyBtn.textContent = "Updating…";
    try {
      if (state.user) {
        const ar = await fetch("/api/user/accept-update", { method: "POST" });
        if (ar.ok) {
          const ad = await ar.json();
          if (ad.user) state.user = ad.user;
          if (ad.version) localStorage.setItem(APP_VERSION_KEY, ad.version);
        }
      } else if (latestServerVersion) {
        localStorage.setItem(APP_VERSION_KEY, latestServerVersion);
      }
      sessionStorage.removeItem("neuron_dismissed_ver");
      if ("caches" in window) {
        const keys = await caches.keys();
        await Promise.all(keys.map((k) => caches.delete(k)));
      }
      if (pendingSwWorker) {
        pendingSwWorker.postMessage({ type: "SKIP_WAITING" });
        pendingSwWorker.postMessage({ type: "CLEAR_OLD_CACHES" });
        await new Promise((resolve) => setTimeout(resolve, 350));
      }
    } catch {}
    // Session cookie (neuron_session) stays intact so user stays logged in!
    window.location.reload();
  }

  els.updateApplyBtn?.addEventListener("click", applyAppUpdate);

  let latestChangelog = [];
  const SEEN_WHATS_NEW_KEY = "neuron_seen_whats_new_v1";

  function openWhatsNewModal(version, items) {
    if (!els.whatsNewModal || !els.whatsNewList) return;
    const list = Array.isArray(items) && items.length ? items : latestChangelog;
    els.whatsNewTitle.textContent = version ? `✨ What's New in v${version}` : "✨ What's New";
    els.whatsNewList.innerHTML = (list && list.length
      ? list
      : ["Performance improvements, bug fixes, and smoother chat experience."]
    ).map((t) => `<li>${escapeHtml(t)}</li>`).join("");
    els.whatsNewModal.classList.remove("hidden");
  }

  els.whatsNewOpenBtn?.addEventListener("click", () => {
    els.settingsModal.classList.add("hidden");
    openWhatsNewModal(latestServerVersion, latestChangelog);
  });

  els.whatsNewOkBtn?.addEventListener("click", () => {
    if (latestServerVersion) localStorage.setItem(SEEN_WHATS_NEW_KEY, latestServerVersion);
    els.whatsNewModal.classList.add("hidden");
  });

  async function checkForAppUpdate(manual = false) {
    try {
      const res = await fetch("/api/version", { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      const serverVer = String(data.version || "").trim();
      const notes = String(data.notes || "").trim();
      latestChangelog = Array.isArray(data.changelog) ? data.changelog : (notes ? [notes] : []);
      if (!serverVer) return;
      latestServerVersion = serverVer;
      // Source of truth for logged-in accounts is DB accepted_version (never auto-jumps on reload/new device!)
      const localVer = (state.user && state.user.accepted_version)
        ? state.user.accepted_version
        : localStorage.getItem(APP_VERSION_KEY);
      const seenVer = localStorage.getItem(SEEN_WHATS_NEW_KEY);

      if (els.appVersionLabel) els.appVersionLabel.textContent = `NEURON v${localVer || serverVer}`;

      if (!localVer) {
        if (!state.user) {
          localStorage.setItem(APP_VERSION_KEY, serverVer);
          localStorage.setItem(SEEN_WHATS_NEW_KEY, serverVer);
        }
        if (els.appUpdateStatus) els.appUpdateStatus.textContent = "You're on the latest version.";
        return;
      }
      if (localVer !== serverVer) {
        // Stay pinned on old accepted_version until the user EXPLICITLY clicks Update!
        const tag = data.is_beta_preview ? "Beta Update" : "Update";
        if (els.appUpdateStatus) els.appUpdateStatus.textContent = `${tag} v${serverVer} available (staying on v${localVer}).`;
        showUpdateBanner(data.is_beta_preview ? `${serverVer} (BETA)` : serverVer, notes);
      } else {
        // User explicitly accepted the latest version: sync localStorage & show What's New once!
        localStorage.setItem(APP_VERSION_KEY, serverVer);
        if (state.user && seenVer !== serverVer) {
          openWhatsNewModal(serverVer, latestChangelog);
        }
        if (manual && els.appUpdateStatus) {
          els.appUpdateStatus.textContent = `Up to date (v${serverVer}) · Checked just now.`;
        }
      }
    } catch {
      if (manual && els.appUpdateStatus) {
        els.appUpdateStatus.textContent = "Offline — couldn't check for updates.";
      }
    }
  }

  els.checkUpdateBtn?.addEventListener("click", () => checkForAppUpdate(true));
  document.getElementById("jarvis-link-btn")?.addEventListener("click", async () => {
    const statusEl = document.getElementById("jarvis-link-status");
    const btn = document.getElementById("jarvis-link-btn");
    if (!state.user) {
      openAuthModal("login");
      return;
    }
    if (btn) btn.disabled = true;
    try {
      const res = await fetch("/api/auth/device-code", { method: "POST" });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Could not create link code.");
      if (statusEl) {
        statusEl.innerHTML = `Your one-time code: <strong style="letter-spacing:0.18em;font-size:1.05rem;color:var(--text);">${escapeHtml(data.code)}</strong> (valid for 2 min — paste in Desktop JARVIS)`;
      }
      try { await navigator.clipboard.writeText(data.code); } catch {}
    } catch (err) {
      if (statusEl) statusEl.textContent = err.message;
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  // ---------------------------------------------------------------------------
  // Personal Gemini API Key (BYOK) & Delete My Account (Play Store Policy)
  // ---------------------------------------------------------------------------
  async function loadUserApiKeyStatus() {
    if (!state.user || state.user.role !== "admin" || !els.userKeyPreview) return;
    try {
      const res = await fetch("/api/user/api-key");
      if (!res.ok) return;
      const data = await res.json();
      els.userKeyPreview.textContent = data.configured ? `(${data.preview})` : "";
      els.userKeyClearBtn?.classList.toggle("hidden", !data.configured);
    } catch {}
  }

  els.userKeySaveBtn?.addEventListener("click", async () => {
    const val = (els.userGeminiKeyInput?.value || "").trim();
    if (!val) return;
    els.userKeyFeedback.classList.add("hidden");
    els.userKeySaveBtn.disabled = true;
    try {
      const res = await fetch("/api/user/api-key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ gemini_api_key: val }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not save API key.");
      els.userGeminiKeyInput.value = "";
      els.userKeyPreview.textContent = `(${data.preview})`;
      els.userKeyClearBtn?.classList.remove("hidden");
      els.userKeyFeedback.textContent = "Saved! Your chats now use your personal Gemini key.";
      els.userKeyFeedback.className = "settings-feedback ok";
    } catch (err) {
      els.userKeyFeedback.textContent = err.message;
      els.userKeyFeedback.className = "settings-feedback err";
    } finally {
      els.userKeySaveBtn.disabled = false;
    }
  });

  els.userKeyClearBtn?.addEventListener("click", async () => {
    els.userKeyClearBtn.disabled = true;
    try {
      const res = await fetch("/api/user/api-key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ gemini_api_key: "__CLEAR__" }),
      });
      if (res.ok) {
        els.userKeyPreview.textContent = "";
        els.userKeyClearBtn.classList.add("hidden");
        els.userKeyFeedback.textContent = "Removed. Using default server key now.";
        els.userKeyFeedback.className = "settings-feedback ok";
      }
    } finally {
      els.userKeyClearBtn.disabled = false;
    }
  });

  els.deleteAccountOpenBtn?.addEventListener("click", () => {
    els.settingsModal.classList.add("hidden");
    els.deleteAccountPassword.value = "";
    els.deleteAccountError.classList.add("hidden");
    els.deleteAccountModal.classList.remove("hidden");
    setTimeout(() => els.deleteAccountPassword.focus(), 40);
  });

  els.deleteAccountForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const password = els.deleteAccountPassword.value;
    if (!password) return;
    els.deleteAccountError.classList.add("hidden");
    els.deleteAccountSubmitBtn.disabled = true;
    try {
      const res = await fetch("/api/auth/delete-account", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not delete account.");
      localStorage.removeItem(chatsKey());
      localStorage.removeItem(activeChatKey());
      state.user = null;
      state.messages = [];
      state.chats = [];
      state.unlockedTokens = {};
      state.lockedFolderOpen = false;
      state.pinSet = false;
      state.files = [];
      state.selectedFileIds.clear();
      els.deleteAccountModal.classList.add("hidden");
      setAuthMode("login");
      els.authScreen.classList.remove("hidden");
    } catch (err) {
      els.deleteAccountError.textContent = err.message;
      els.deleteAccountError.classList.remove("hidden");
    } finally {
      els.deleteAccountSubmitBtn.disabled = false;
    }
  });

  // ---------------------------------------------------------------------------
  // v2.3.0: Folders, Saved Messages, Share Link, Slash Commands, Announcements & Biometric Lock
  // ---------------------------------------------------------------------------
  els.folderPills?.querySelectorAll(".folder-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      state.activeFolder = pill.dataset.folder || "";
      els.folderPills.querySelectorAll(".folder-pill").forEach((p) => p.classList.toggle("active", p === pill));
      renderChatHistory();
    });
  });

  async function loadSavedMessages() {
    if (!els.savedList) return;
    try {
      const res = await fetch("/api/saved");
      if (!res.ok) return;
      const data = await res.json();
      const items = data.items || [];
      if (!items.length) {
        els.savedList.innerHTML = '<div class="empty-history">No saved messages yet. Tap ★ Save on any reply!</div>';
        return;
      }
      els.savedList.innerHTML = "";
      for (const it of items) {
        const card = document.createElement("div");
        card.className = "saved-card";
        card.innerHTML = `
          <div class="saved-card-text">${escapeHtml(it.content)}</div>
          <div class="saved-card-foot">
            <span>${new Date((it.created_at || 0) * 1000).toLocaleString()}</span>
            <div style="display:flex;gap:6px;">
              <button type="button" class="btn btn-secondary btn-sm copy-saved">Copy</button>
              <button type="button" class="btn btn-secondary btn-sm del-saved">Delete</button>
            </div>
          </div>
        `;
        card.querySelector(".copy-saved").addEventListener("click", async (e) => {
          await navigator.clipboard.writeText(it.content);
          e.currentTarget.textContent = "Copied!";
          setTimeout(() => (e.currentTarget.textContent = "Copy"), 1200);
        });
        card.querySelector(".del-saved").addEventListener("click", async () => {
          await fetch(`/api/saved/${it.id}`, { method: "DELETE" });
          loadSavedMessages();
        });
        els.savedList.appendChild(card);
      }
    } catch {}
  }

  async function shareActiveChat() {
    if (!state.activeChatId) {
      alert("Start a chat first to share it!");
      return;
    }
    const tok = state.unlockedTokens[state.activeChatId];
    const headers = tok ? { "X-Chat-Unlock-Token": tok } : {};
    const res = await fetch(`/api/chats/${encodeURIComponent(state.activeChatId)}/share`, { method: "POST", headers });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      alert(data.detail || "Could not create share link.");
      return;
    }
    const fullUrl = `${window.location.origin}${data.url}`;
    try { await navigator.clipboard.writeText(fullUrl); } catch {}
    prompt("Read-only share link copied! Share this link:", fullUrl);
  }
  els.shareChatBtn?.addEventListener("click", shareActiveChat);
  els.mShareChatBtn?.addEventListener("click", () => { closeMobileDrawer(); shareActiveChat(); });

  async function loadAnnouncement(fillAdmin = false) {
    try {
      const res = await fetch("/api/announcement", { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      const txt = String(data.text || "").trim();
      if (fillAdmin && els.adminAnnounceInput) els.adminAnnounceInput.value = txt;
      const seenKey = `neuron_ann_dismissed_${data.updated_at || 0}`;
      if (txt && sessionStorage.getItem(seenKey) !== "1") {
        els.announceBannerText.textContent = txt;
        els.announceBanner.classList.remove("hidden");
        els.announceCloseBtn.onclick = () => {
          sessionStorage.setItem(seenKey, "1");
          els.announceBanner.classList.add("hidden");
        };
      } else if (!txt) {
        els.announceBanner?.classList.add("hidden");
      }
    } catch {}
  }

  els.adminAnnounceSaveBtn?.addEventListener("click", async () => {
    const text = (els.adminAnnounceInput?.value || "").trim();
    const res = await fetch("/api/admin/announcement", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    if (res.ok) {
      loadAnnouncement(false);
      els.adminFeedback.textContent = text ? "Announcement published to all users!" : "Announcement cleared.";
      els.adminFeedback.className = "settings-feedback ok";
    }
  });
  els.adminAnnounceClearBtn?.addEventListener("click", async () => {
    els.adminAnnounceInput.value = "";
    await fetch("/api/admin/announcement", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: "" }),
    });
    els.announceBanner?.classList.add("hidden");
  });

  // Slash Commands Palette (/)
  const SLASH_COMMANDS = [
    { cmd: "/pdf", desc: "Create a PDF document", fill: "Create a clean PDF about " },
    { cmd: "/xlsx", desc: "Create an Excel sheet", fill: "Create an Excel spreadsheet for " },
    { cmd: "/ppt", desc: "Create a PowerPoint deck", fill: "Create a PowerPoint presentation on " },
    { cmd: "/docx", desc: "Create a Word document", fill: "Create a Word document for " },
    { cmd: "/image", desc: "Generate an AI image", fill: "Create an image of " },
    { cmd: "/chart", desc: "Build a bar/line/pie chart", fill: "Create a chart showing " },
    { cmd: "/ocr", desc: "Extract handwritten notes to text", fill: "Read the attached image/photo accurately and convert all handwritten or printed text into clean structured notes." },
    { cmd: "/code", desc: "Write clean commented code", fill: "Write clean, working code with explanation for: " },
    { cmd: "/summarize", desc: "Summarize text or file", fill: "Summarize the following clearly in bullet points: " },
    { cmd: "/hinglish", desc: "Reply in casual Hinglish", fill: "Mujhe simple Hinglish mein samjhao: " },
    { cmd: "/translate", desc: "Translate accurately", fill: "Translate this naturally: " },
  ];

  function updateSlashMenu() {
    if (!els.slashMenu) return;
    const val = els.chatInput.value || "";
    if (!val.startsWith("/") || val.includes("\n") || val.length > 18) {
      els.slashMenu.classList.add("hidden");
      return;
    }
    const q = val.toLowerCase();
    const matches = SLASH_COMMANDS.filter((c) => c.cmd.startsWith(q));
    if (!matches.length) {
      els.slashMenu.classList.add("hidden");
      return;
    }
    els.slashMenu.innerHTML = "";
    for (const m of matches) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "slash-item";
      btn.innerHTML = `<strong>${escapeHtml(m.cmd)}</strong><span>${escapeHtml(m.desc)}</span>`;
      btn.addEventListener("click", () => {
        els.chatInput.value = m.fill;
        els.slashMenu.classList.add("hidden");
        els.chatInput.focus();
      });
      els.slashMenu.appendChild(btn);
    }
    els.slashMenu.classList.remove("hidden");
  }
  els.chatInput.addEventListener("input", updateSlashMenu);

  // Biometric / Fingerprint Unlock (WebAuthn Platform Authenticator)
  const bufToB64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const b64ToBuf = (b64) => Uint8Array.from(atob(b64.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));

  els.biometricEnableBtn?.addEventListener("click", async () => {
    try {
      const challenge = crypto.getRandomValues(new Uint8Array(32));
      const userId = new TextEncoder().encode(state.user?.username || "neuron-user");
      const cred = await navigator.credentials.create({
        publicKey: {
          challenge,
          rp: { name: "NEURON" },
          user: { id: userId, name: state.user?.username || "user", displayName: state.user?.display_name || "User" },
          pubKeyCredParams: [{ alg: -7, type: "public-key" }, { alg: -257, type: "public-key" }],
          authenticatorSelection: { authenticatorAttachment: "platform", userVerification: "required" },
          timeout: 60000,
        },
      });
      const credId = bufToB64(cred.rawId);
      const res = await fetch("/api/chat-lock/biometric", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cred_id: credId }),
      });
      if (res.ok) {
        state.biometricSet = true;
        localStorage.setItem(`neuron_bio_${state.user?.username}`, credId);
        updateChatLockUI();
        alert("Fingerprint / Device Unlock enabled for Private Chats!");
      }
    } catch (err) {
      alert("Fingerprint setup was cancelled or isn't supported on this device.");
    }
  });

  els.pinBiometricBtn?.addEventListener("click", async () => {
    const cid = state.pinTargetChatId;
    if (!cid) return;
    try {
      const savedId = localStorage.getItem(`neuron_bio_${state.user?.username}`);
      if (!savedId) throw new Error("Fingerprint not registered on this device yet.");
      const challenge = crypto.getRandomValues(new Uint8Array(32));
      const assertion = await navigator.credentials.get({
        publicKey: {
          challenge,
          allowCredentials: [{ id: b64ToBuf(savedId), type: "public-key" }],
          userVerification: "required",
          timeout: 60000,
        },
      });
      const credId = bufToB64(assertion.rawId);
      const res = await fetch(`/api/chats/${encodeURIComponent(cid)}/unlock-biometric`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cred_id: credId }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Fingerprint unlock failed.");
      state.unlockedTokens[cid] = data.unlock_token;
      const idx = state.chats.findIndex((c) => c.id === cid);
      if (idx >= 0) state.chats[idx] = { ...data.chat, locked: true };
      else state.chats.unshift({ ...data.chat, locked: true });
      state.activeChatId = cid;
      state.messages = [...((data.chat && data.chat.messages) || [])];
      els.pinModal.classList.add("hidden");
      renderChatHistory();
      renderMessages();
      updateChatLockUI();
    } catch (err) {
      els.pinError.textContent = err.message || "Fingerprint failed — use your PIN instead.";
      els.pinError.classList.remove("hidden");
    }
  });

  // ---------------------------------------------------------------------------
  // Personal Space (Password-Protected Full Window · Own Left Sidebar · Text-Only)
  // ---------------------------------------------------------------------------
  const psEls = {
    openBtn: document.getElementById("open-personal-space-btn"),
    guestOpenBtn: document.getElementById("guest-personal-space-btn"),
    panel: document.getElementById("personal-space-panel"),
    sidebar: document.getElementById("ps-sidebar"),
    backdrop: document.getElementById("ps-mobile-backdrop"),
    drawerClose: document.getElementById("ps-drawer-close"),
    mobileMenuBtn: document.getElementById("ps-mobile-menu-btn"),
    newCharBtn: document.getElementById("ps-new-char-btn"),
    chatsCount: document.getElementById("ps-chats-count"),
    chatSearch: document.getElementById("ps-chat-search"),
    sidebarList: document.getElementById("ps-sidebar-list"),
    backBtn: document.getElementById("ps-back-chat-btn"),
    lockExitBtn: document.getElementById("ps-lock-exit-btn"),
    switchBtn: document.getElementById("ps-switch-char-btn"),
    clearBtn: document.getElementById("ps-clear-btn"),
    activeTitle: document.getElementById("ps-active-title"),
    pickerView: document.getElementById("ps-picker-view"),
    charGrid: document.getElementById("ps-char-grid"),
    chatView: document.getElementById("ps-chat-view"),
    msgsScroll: document.getElementById("ps-messages-scroll"),
    msgsList: document.getElementById("ps-messages-list"),
    typingRow: document.getElementById("ps-typing-row"),
    form: document.getElementById("ps-composer-form"),
    input: document.getElementById("ps-chat-input"),
    sendBtn: document.getElementById("ps-send-btn"),
    pwModal: document.getElementById("ps-password-modal"),
    pwCloseBtn: document.getElementById("ps-pw-close-btn"),
    pwTitle: document.getElementById("ps-pw-title"),
    pwSub: document.getElementById("ps-pw-sub"),
    pwForm: document.getElementById("ps-pw-form"),
    pwInput: document.getElementById("ps-pw-input"),
    pwError: document.getElementById("ps-pw-error"),
    pwSubmitBtn: document.getElementById("ps-pw-submit-btn"),
    createModal: document.getElementById("create-char-modal"),
    createForm: document.getElementById("create-char-form"),
    charName: document.getElementById("ps-char-name"),
    charGender: document.getElementById("ps-char-gender"),
    charLang: document.getElementById("ps-char-lang"),
    charRelation: document.getElementById("ps-char-relation"),
    charTone: document.getElementById("ps-char-tone"),
    charBackstory: document.getElementById("ps-char-backstory"),
    charError: document.getElementById("ps-char-error"),
    charSaveBtn: document.getElementById("ps-char-save-btn"),
  };
  els.personalSpacePanel = psEls.panel;
  state.psChars = [];
  state.psActiveChar = null;
  state.psBusy = false;
  state.psToken = "";

  function psHeaders(extra = {}) {
    return { ...extra, "X-Personal-Token": state.psToken || "" };
  }

  function openPsDrawer() {
    psEls.sidebar?.classList.add("open");
    psEls.backdrop?.classList.remove("hidden");
  }
  function closePsDrawer() {
    psEls.sidebar?.classList.remove("open");
    psEls.backdrop?.classList.add("hidden");
  }

  function openCreateCharModal() {
    closePsDrawer();
    psEls.charError?.classList.add("hidden");
    psEls.createForm?.reset();
    psEls.createModal?.classList.remove("hidden");
    setTimeout(() => psEls.charName?.focus(), 50);
  }

  function showPersonalSpacePicker() {
    closePsDrawer();
    state.psActiveChar = null;
    psEls.pickerView?.classList.remove("hidden");
    psEls.chatView?.classList.add("hidden");
    psEls.switchBtn?.classList.add("hidden");
    psEls.clearBtn?.classList.add("hidden");
    if (psEls.activeTitle) psEls.activeTitle.textContent = "Personal Space";
    renderPersonalSidebar();
    renderPersonalChars();
  }

  function closePersonalSpace(lockNow = false) {
    closePsDrawer();
    psEls.panel?.classList.add("hidden");
    psEls.openBtn?.classList.remove("active");
    if (lockNow && state.psToken) {
      fetch("/api/personal/lock", { method: "POST", headers: psHeaders() }).catch(() => {});
      state.psToken = "";
      state.psActiveChar = null;
      state.psChars = [];
    }
  }

  async function enterPersonalSpaceWindow() {
    psEls.pwModal?.classList.add("hidden");
    psEls.panel?.classList.remove("hidden");
    psEls.openBtn?.classList.add("active");
    showPersonalSpacePicker();
    try {
      const res = await fetch("/api/personal/characters", { headers: psHeaders() });
      if (res.status === 403) {
        state.psToken = "";
        closePersonalSpace(false);
        openPersonalSpace();
        return;
      }
      const data = await res.json();
      state.psChars = data.characters || [];
      renderPersonalSidebar();
      renderPersonalChars();
    } catch {}
  }

  async function openPersonalSpace() {
    closeMobileDrawer();
    if (!state.user) {
      openAuthModal("login", "Log in or sign up to enter your Personal Space.");
      return;
    }
    if (state.psToken) {
      enterPersonalSpaceWindow();
      return;
    }
    // Check if user already has a password/PIN set
    psEls.pwError?.classList.add("hidden");
    if (psEls.pwInput) psEls.pwInput.value = "";
    let pinSet = true;
    try {
      const sr = await fetch("/api/chat-lock/status");
      if (sr.ok) pinSet = Boolean((await sr.json()).pin_set);
    } catch {}
    if (pinSet) {
      if (psEls.pwTitle) psEls.pwTitle.textContent = "Enter Personal Space Password";
      if (psEls.pwSub) psEls.pwSub.textContent = "Your roleplay chats stay private behind your password.";
      if (psEls.pwSubmitBtn) psEls.pwSubmitBtn.textContent = "Unlock";
    } else {
      if (psEls.pwTitle) psEls.pwTitle.textContent = "Set Personal Space Password";
      if (psEls.pwSub) psEls.pwSub.textContent = "Create a 4–16 character password to lock your Personal Space.";
      if (psEls.pwSubmitBtn) psEls.pwSubmitBtn.textContent = "Set Password & Enter";
    }
    psEls.pwModal?.classList.remove("hidden");
    setTimeout(() => psEls.pwInput?.focus(), 60);
  }

  function renderPersonalSidebar() {
    if (!psEls.sidebarList) return;
    const q = (psEls.chatSearch?.value || "").trim().toLowerCase();
    const list = state.psChars.filter((c) => {
      if (!q) return true;
      return `${c.name} ${c.relation} ${c.last_message || ""}`.toLowerCase().includes(q);
    });
    if (psEls.chatsCount) psEls.chatsCount.textContent = String(state.psChars.length);
    psEls.sidebarList.innerHTML = "";
    if (!list.length) {
      psEls.sidebarList.innerHTML = '<div class="empty-history">No roleplay chats found</div>';
      return;
    }
    for (const c of list) {
      const item = document.createElement("div");
      item.className = `ps-side-item${state.psActiveChar?.id === c.id ? " active" : ""}`;
      const preview = c.last_message ? c.last_message : `${c.relation || "Companion"} · Say hi`;
      item.innerHTML = `
        <span class="ps-side-avatar">${escapeHtml((c.name || "C").charAt(0).toUpperCase())}</span>
        <div class="ps-side-meta">
          <div class="ps-side-name">${escapeHtml(c.name)}</div>
          <div class="ps-side-preview">${escapeHtml(preview)}</div>
        </div>
        ${!c.is_preset ? '<button type="button" class="ps-side-del" title="Delete character">✕</button>' : ""}
      `;
      item.addEventListener("click", (e) => {
        if (e.target.closest(".ps-side-del")) return;
        selectPersonalChar(c);
      });
      const delBtn = item.querySelector(".ps-side-del");
      if (delBtn) {
        delBtn.addEventListener("click", async (e) => {
          e.stopPropagation();
          if (!confirm(`Delete ${c.name} and their chat?`)) return;
          const dr = await fetch(`/api/personal/characters/${encodeURIComponent(c.id)}`, {
            method: "DELETE",
            headers: psHeaders(),
          });
          if (dr.ok) {
            state.psChars = state.psChars.filter((x) => x.id !== c.id);
            if (state.psActiveChar?.id === c.id) showPersonalSpacePicker();
            else {
              renderPersonalSidebar();
              renderPersonalChars();
            }
          }
        });
      }
      psEls.sidebarList.appendChild(item);
    }
  }

  function renderPersonalChars() {
    if (!psEls.charGrid) return;
    psEls.charGrid.innerHTML = "";
    for (const c of state.psChars) {
      const card = document.createElement("div");
      card.className = "ps-char-card";
      card.innerHTML = `
        ${!c.is_preset ? '<button type="button" class="ps-char-del" title="Delete character">✕</button>' : ""}
        <div class="ps-char-card-head">
          <span class="ps-char-avatar">${escapeHtml((c.name || "C").charAt(0).toUpperCase())}</span>
          <div>
            <div class="ps-char-name">${escapeHtml(c.name)}</div>
            <div class="ps-char-rel">${escapeHtml(c.relation || "Friend")}</div>
          </div>
        </div>
        <div class="ps-char-tone">${escapeHtml(c.tone || "Warm, caring, supportive listener")}</div>
      `;
      card.addEventListener("click", (e) => {
        if (e.target.closest(".ps-char-del")) return;
        selectPersonalChar(c);
      });
      const delBtn = card.querySelector(".ps-char-del");
      if (delBtn) {
        delBtn.addEventListener("click", async (e) => {
          e.stopPropagation();
          if (!confirm(`Delete ${c.name} and their chat?`)) return;
          const dr = await fetch(`/api/personal/characters/${encodeURIComponent(c.id)}`, {
            method: "DELETE",
            headers: psHeaders(),
          });
          if (dr.ok) {
            state.psChars = state.psChars.filter((x) => x.id !== c.id);
            renderPersonalSidebar();
            renderPersonalChars();
          }
        });
      }
      psEls.charGrid.appendChild(card);
    }
    const createCard = document.createElement("button");
    createCard.type = "button";
    createCard.className = "ps-char-card ps-char-create";
    createCard.innerHTML = "<strong>＋ Create Your Own Character</strong><span>Custom name, vibe, role &amp; language</span>";
    createCard.addEventListener("click", openCreateCharModal);
    psEls.charGrid.appendChild(createCard);
  }

  function appendPersonalBubbleGroup(role, bubbles) {
    if (!psEls.msgsList) return null;
    const grp = document.createElement("div");
    grp.className = `ps-msg-group ${role}`;
    for (const text of bubbles) {
      const b = document.createElement("div");
      b.className = "ps-bubble";
      b.textContent = text;
      grp.appendChild(b);
    }
    psEls.msgsList.appendChild(grp);
    if (psEls.msgsScroll) psEls.msgsScroll.scrollTop = psEls.msgsScroll.scrollHeight;
    return grp;
  }

  async function selectPersonalChar(c) {
    closePsDrawer();
    state.psActiveChar = c;
    psEls.pickerView?.classList.add("hidden");
    psEls.chatView?.classList.remove("hidden");
    psEls.switchBtn?.classList.remove("hidden");
    psEls.clearBtn?.classList.remove("hidden");
    if (psEls.activeTitle) psEls.activeTitle.textContent = `${c.name} · ${c.relation || "Friend"}`;
    if (psEls.input) psEls.input.placeholder = `Message ${c.name}...`;
    if (psEls.msgsList) psEls.msgsList.innerHTML = "";
    psEls.typingRow?.classList.add("hidden");
    renderPersonalSidebar();
    try {
      const res = await fetch(`/api/personal/messages/${encodeURIComponent(c.id)}`, { headers: psHeaders() });
      if (res.status === 403) {
        state.psToken = "";
        closePersonalSpace(false);
        openPersonalSpace();
        return;
      }
      const data = await res.json();
      const msgs = data.messages || [];
      if (!msgs.length && psEls.msgsList) {
        const empty = document.createElement("div");
        empty.className = "ps-empty-chat";
        empty.textContent = `Say hi to ${c.name} — share how your day went or anything on your mind.`;
        psEls.msgsList.appendChild(empty);
      } else {
        for (const m of msgs) appendPersonalBubbleGroup(m.role, m.bubbles || []);
      }
    } catch {}
    setTimeout(() => psEls.input?.focus(), 60);
  }

  psEls.openBtn?.addEventListener("click", openPersonalSpace);
  psEls.guestOpenBtn?.addEventListener("click", openPersonalSpace);
  psEls.mobileMenuBtn?.addEventListener("click", openPsDrawer);
  psEls.drawerClose?.addEventListener("click", closePsDrawer);
  psEls.backdrop?.addEventListener("click", closePsDrawer);
  psEls.newCharBtn?.addEventListener("click", openCreateCharModal);
  psEls.chatSearch?.addEventListener("input", renderPersonalSidebar);
  psEls.backBtn?.addEventListener("click", () => closePersonalSpace(false));
  psEls.lockExitBtn?.addEventListener("click", () => closePersonalSpace(true));
  psEls.switchBtn?.addEventListener("click", showPersonalSpacePicker);
  psEls.pwCloseBtn?.addEventListener("click", () => psEls.pwModal?.classList.add("hidden"));
  psEls.pwModal?.addEventListener("click", (e) => {
    if (e.target === psEls.pwModal) psEls.pwModal.classList.add("hidden");
  });

  psEls.pwForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const pin = (psEls.pwInput?.value || "").trim();
    psEls.pwError?.classList.add("hidden");
    if (pin.length < 4) {
      psEls.pwError.textContent = "Password must be at least 4 characters.";
      psEls.pwError.classList.remove("hidden");
      return;
    }
    psEls.pwSubmitBtn.disabled = true;
    try {
      const res = await fetch("/api/personal/unlock", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Incorrect password.");
      state.psToken = data.token;
      if (psEls.pwInput) psEls.pwInput.value = "";
      await enterPersonalSpaceWindow();
    } catch (err) {
      psEls.pwError.textContent = err.message;
      psEls.pwError.classList.remove("hidden");
    } finally {
      psEls.pwSubmitBtn.disabled = false;
    }
  });

  psEls.clearBtn?.addEventListener("click", async () => {
    const c = state.psActiveChar;
    if (!c) return;
    if (!confirm(`Clear your chat with ${c.name}?`)) return;
    const res = await fetch(`/api/personal/messages/${encodeURIComponent(c.id)}`, {
      method: "DELETE",
      headers: psHeaders(),
    });
    if (res.ok && psEls.msgsList) {
      c.last_message = "";
      c.message_count = 0;
      renderPersonalSidebar();
      psEls.msgsList.innerHTML = "";
      const empty = document.createElement("div");
      empty.className = "ps-empty-chat";
      empty.textContent = `Fresh start with ${c.name} 🙂 Say hi whenever you're ready.`;
      psEls.msgsList.appendChild(empty);
    }
  });

  psEls.createForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    psEls.charError?.classList.add("hidden");
    psEls.charSaveBtn.disabled = true;
    try {
      const res = await fetch("/api/personal/characters", {
        method: "POST",
        headers: psHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({
          name: psEls.charName.value.trim(),
          gender: psEls.charGender.value,
          language: psEls.charLang.value,
          relation: psEls.charRelation.value.trim(),
          tone: psEls.charTone.value.trim(),
          backstory: psEls.charBackstory.value.trim(),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not create character.");
      state.psChars.unshift(data.character);
      psEls.createModal.classList.add("hidden");
      selectPersonalChar(data.character);
    } catch (err) {
      psEls.charError.textContent = err.message;
      psEls.charError.classList.remove("hidden");
    } finally {
      psEls.charSaveBtn.disabled = false;
    }
  });

  psEls.form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const c = state.psActiveChar;
    const text = (psEls.input?.value || "").trim();
    if (!c || !text || state.psBusy) return;
    state.psBusy = true;
    psEls.sendBtn.disabled = true;
    psEls.input.value = "";
    psEls.msgsList?.querySelector(".ps-empty-chat")?.remove();
    appendPersonalBubbleGroup("user", [text]);
    psEls.typingRow?.classList.remove("hidden");
    if (psEls.msgsScroll) psEls.msgsScroll.scrollTop = psEls.msgsScroll.scrollHeight;

    try {
      const res = await fetch("/api/personal/chat", {
        method: "POST",
        headers: psHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ character_id: c.id, message: text }),
      });
      const data = await res.json();
      if (res.status === 403) {
        state.psToken = "";
        closePersonalSpace(false);
        openPersonalSpace();
        return;
      }
      if (!res.ok) throw new Error(data.detail || "Could not send message.");
      const bubbles = (data.assistant_message && data.assistant_message.bubbles) || ["hmm 🙂"];
      // Move this chat to the top of the left sidebar with its latest preview
      c.last_message = bubbles[bubbles.length - 1] || text;
      c.last_message_at = Math.floor(Date.now() / 1000);
      c.message_count = (c.message_count || 0) + 2;
      state.psChars = [c, ...state.psChars.filter((x) => x.id !== c.id)];
      renderPersonalSidebar();

      const grp = document.createElement("div");
      grp.className = "ps-msg-group assistant";
      psEls.msgsList?.appendChild(grp);
      for (let i = 0; i < bubbles.length; i++) {
        if (i > 0) {
          psEls.typingRow?.classList.remove("hidden");
          if (psEls.msgsScroll) psEls.msgsScroll.scrollTop = psEls.msgsScroll.scrollHeight;
          await new Promise((r) => setTimeout(r, 380));
        }
        psEls.typingRow?.classList.add("hidden");
        const b = document.createElement("div");
        b.className = "ps-bubble";
        b.textContent = bubbles[i];
        grp.appendChild(b);
        if (psEls.msgsScroll) psEls.msgsScroll.scrollTop = psEls.msgsScroll.scrollHeight;
      }
    } catch (err) {
      psEls.typingRow?.classList.add("hidden");
      appendPersonalBubbleGroup("assistant", [err.message || "Oops, ek second baad phir try karna 🙂"]);
    } finally {
      psEls.typingRow?.classList.add("hidden");
      state.psBusy = false;
      psEls.sendBtn.disabled = false;
      psEls.input?.focus();
    }
  });

  // Return to main chat when clicking New Chat while inside Personal Space
  els.newChatBtn?.addEventListener("click", () => closePersonalSpace(false));

  // ---------------------------------------------------------------------------
  // Universal Code Canvas Preview & Isolated Runner (All Languages)
  // ---------------------------------------------------------------------------
  let activeCanvasCode = "";
  let activeCanvasLang = "html";
  let activeCanvasMode = "web"; // "web" | "term"
  const cvEls = {
    modal: document.getElementById("code-canvas-modal"),
    title: document.getElementById("canvas-title"),
    iframe: document.getElementById("canvas-iframe"),
    frameWrap: document.getElementById("canvas-frame-wrap"),
    termWrap: document.getElementById("canvas-terminal-wrap"),
    langSelect: document.getElementById("canvas-lang-select"),
    exitBadge: document.getElementById("canvas-exit-badge"),
    runBtn: document.getElementById("canvas-run-btn"),
    stdin: document.getElementById("canvas-stdin"),
    output: document.getElementById("canvas-output"),
    codeView: document.getElementById("canvas-code-view"),
    codeText: document.getElementById("canvas-code-text"),
    tabPreview: document.getElementById("canvas-tab-preview"),
    tabCode: document.getElementById("canvas-tab-code"),
    sizeToggle: document.getElementById("canvas-size-toggle"),
    sizeDesktop: document.getElementById("canvas-size-desktop"),
    sizeMobile: document.getElementById("canvas-size-mobile"),
    refreshBtn: document.getElementById("canvas-refresh-btn"),
    copyBtn: document.getElementById("canvas-copy-btn"),
  };

  let _pyodidePromise = null;
  async function loadPyodideEngine() {
    if (window._neuronPyodide) return window._neuronPyodide;
    if (!_pyodidePromise) {
      _pyodidePromise = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js";
        script.onload = async () => {
          try {
            const py = await window.loadPyodide({ indexURL: "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/" });
            window._neuronPyodide = py;
            resolve(py);
          } catch (e) {
            _pyodidePromise = null;
            reject(e);
          }
        };
        script.onerror = () => {
          _pyodidePromise = null;
          reject(new Error("Could not load in-browser Python engine (check internet connection)."));
        };
        document.head.appendChild(script);
      });
    }
    return _pyodidePromise;
  }

  async function runPythonInBrowser(code, stdinText) {
    const t0 = performance.now();
    const py = await loadPyodideEngine();
    const lines = String(stdinText || "").trim() ? String(stdinText).split(/\r?\n/) : [];
    let lineIdx = 0;
    const out = [];
    const err = [];
    py.setStdout({ batched: (s) => out.push(s) });
    py.setStderr({ batched: (s) => err.push(s) });
    py.setStdin({
      stdin: () => (lineIdx < lines.length ? lines[lineIdx++] : undefined),
    });
    let exitCode = "0";
    try {
      await py.runPythonAsync(code);
    } catch (e) {
      exitCode = "1";
      err.push(String(e && e.message ? e.message : e));
    }
    return {
      ok: exitCode === "0",
      exit_code: exitCode,
      compiler: "pyodide (in-browser Python)",
      stdout: out.join("\n"),
      stderr: err.join("\n"),
      elapsed_ms: Math.round(performance.now() - t0),
    };
  }

  function runJsInSandbox(code, stdinText) {
    return new Promise((resolve) => {
      const t0 = performance.now();
      const frame = document.createElement("iframe");
      frame.sandbox = "allow-scripts";
      frame.style.display = "none";
      const runId = `js_${Date.now()}_${Math.random().toString(36).slice(2)}`;
      const safeStdin = JSON.stringify(String(stdinText || "").split(/\r?\n/));
      const safeCode = JSON.stringify(String(code || ""));

      const timer = setTimeout(() => {
        window.removeEventListener("message", onMsg);
        frame.remove();
        resolve({ ok: false, exit_code: "timeout", compiler: "browser-js", stdout: "", stderr: "Timed out after 5s.", elapsed_ms: 5000 });
      }, 5000);

      function onMsg(ev) {
        if (!ev.data || ev.data.runId !== runId) return;
        clearTimeout(timer);
        window.removeEventListener("message", onMsg);
        frame.remove();
        resolve({
          ok: ev.data.ok,
          exit_code: ev.data.ok ? "0" : "1",
          compiler: "browser-js",
          stdout: ev.data.stdout || "",
          stderr: ev.data.stderr || "",
          elapsed_ms: Math.round(performance.now() - t0),
        });
      }
      window.addEventListener("message", onMsg);

      frame.srcdoc = `<!doctype html><html><body><script>
        (async () => {
          const out = [], err = [];
          const fmt = (a) => { try { return typeof a === "string" ? a : JSON.stringify(a); } catch { return String(a); } };
          console.log = (...x) => out.push(x.map(fmt).join(" "));
          console.info = console.log;
          console.warn = (...x) => err.push(x.map(fmt).join(" "));
          console.error = (...x) => err.push(x.map(fmt).join(" "));
          const inputs = ${safeStdin}; let idx = 0;
          window.prompt = () => (idx < inputs.length ? inputs[idx++] : "");
          let ok = true;
          try {
            const AsyncFn = Object.getPrototypeOf(async function(){}).constructor;
            const res = await (new AsyncFn(${safeCode}))();
            if (res !== undefined) out.push(fmt(res));
          } catch (e) {
            ok = false;
            err.push(e && e.stack ? e.stack.split("\\n").slice(0, 4).join("\\n") : String(e));
          }
          parent.postMessage({ runId: ${JSON.stringify(runId)}, ok, stdout: out.join("\\n"), stderr: err.join("\\n") }, "*");
        })();
      <\/script></body></html>`;
      document.body.appendChild(frame);
    });
  }

  const CANVAS_LANG_ALIAS = {
    py: "python", python: "python", python3: "python",
    js: "javascript", javascript: "javascript", node: "javascript",
    ts: "typescript", typescript: "typescript",
    c: "c", cpp: "cpp", "c++": "cpp", cc: "cpp", cxx: "cpp",
    java: "java", go: "go", golang: "go", rust: "rust", rs: "rust",
    cs: "csharp", csharp: "csharp", "c#": "csharp",
    php: "php", rb: "ruby", ruby: "ruby",
    sh: "bash", bash: "bash", shell: "bash",
    sql: "sql", sqlite: "sql", swift: "swift", r: "r",
    lua: "lua", pl: "perl", perl: "perl", scala: "scala",
    hs: "haskell", haskell: "haskell", zig: "zig",
  };

  function wrapCanvasSrcdoc(rawCode, lang) {
    const trimmed = String(rawCode || "").trim();
    const l = (lang || "").toLowerCase();
    if (l === "svg" || /^<svg[\s>]/i.test(trimmed)) {
      return `<!doctype html><html><body style="margin:0;display:flex;align-items:center;justify-content:center;min-height:100vh;background:#0a0a0a;">${trimmed}</body></html>`;
    }
    if (l === "css") {
      return `<!doctype html><html><head><meta charset="utf-8"><style>${trimmed}</style></head><body style="font-family:system-ui,sans-serif;padding:24px;"><h2>CSS Preview</h2><p>Sample paragraph text.</p><button>Sample Button</button></body></html>`;
    }
    if (l === "md" || l === "markdown") {
      return `<!doctype html><html><head><meta charset="utf-8"><style>body{background:#0a0a0a;color:#e5e5e5;font-family:system-ui,sans-serif;padding:24px;line-height:1.6;max-width:720px;margin:0 auto;}pre{background:#161616;padding:12px;border-radius:8px;overflow:auto;}</style></head><body>${renderMarkdown(trimmed)}</body></html>`;
    }
    if (/<!doctype\s+html|<html[\s>]/i.test(trimmed)) return trimmed;
    return `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="margin:16px;font-family:system-ui,sans-serif;">${trimmed}</body></html>`;
  }

  function showCanvasTab(tab) {
    const isCode = tab === "code";
    cvEls.tabPreview?.classList.toggle("active", !isCode);
    cvEls.tabCode?.classList.toggle("active", isCode);
    cvEls.codeView?.classList.toggle("hidden", !isCode);
    cvEls.frameWrap?.classList.toggle("hidden", isCode || activeCanvasMode !== "web");
    cvEls.termWrap?.classList.toggle("hidden", isCode || activeCanvasMode !== "term");
    cvEls.sizeToggle?.classList.toggle("hidden", isCode || activeCanvasMode !== "web");
  }

  async function runCanvasCode() {
    if (!cvEls.output || !cvEls.runBtn) return;
    const lang = cvEls.langSelect?.value || activeCanvasLang || "python";
    const stdinText = cvEls.stdin?.value || "";
    cvEls.runBtn.disabled = true;
    cvEls.runBtn.textContent = "Running…";
    if (cvEls.exitBadge) cvEls.exitBadge.classList.add("hidden");

    try {
      let data;
      if (lang === "python") {
        cvEls.output.textContent = window._neuronPyodide
          ? "Running Python in your browser…"
          : "Loading Python engine (first run only, ~3–5s)…";
        data = await runPythonInBrowser(activeCanvasCode, stdinText);
      } else if (lang === "javascript") {
        cvEls.output.textContent = "Running JavaScript in browser sandbox…";
        data = await runJsInSandbox(activeCanvasCode, stdinText);
      } else {
        if (!state.user) {
          cvEls.modal?.classList.add("hidden");
          openAuthModal("login", "Log in or sign up to run compiled languages.");
          return;
        }
        cvEls.output.textContent = `Running ${lang} in remote sandbox…`;
        const res = await fetch("/api/code/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ language: lang, code: activeCanvasCode, stdin: stdinText }),
        });
        data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Execution failed.");
      }

      const parts = [];
      if (data.compiler_error) parts.push(`[Compiler Error]\n${data.compiler_error.trim()}`);
      if (data.compiler_message && !data.stdout && !data.compiler_error) parts.push(`[Status]\n${data.compiler_message.trim()}`);
      if (data.stdout) parts.push(data.stdout);
      if (data.stderr) parts.push(`[Stderr]\n${data.stderr.trim()}`);
      cvEls.output.textContent = parts.join("\n\n") || "(Program finished with no output)";
      if (cvEls.exitBadge) {
        cvEls.exitBadge.textContent = `Exit ${data.exit_code || "0"} · ${data.elapsed_ms || 0}ms`;
        cvEls.exitBadge.classList.remove("hidden");
      }
    } catch (err) {
      cvEls.output.textContent = `Error: ${err.message}`;
    } finally {
      cvEls.runBtn.disabled = false;
      cvEls.runBtn.textContent = "▶ Run Code";
    }
  }

  function openCodeCanvas(code, lang = "html") {
    activeCanvasCode = String(code || "");
    const rawLang = (lang || "").trim().toLowerCase();
    activeCanvasLang = rawLang || "text";
    if (!cvEls.modal) return;
    if (cvEls.codeText) cvEls.codeText.textContent = activeCanvasCode;

    const isWeb =
      ["html", "htm", "svg", "css", "md", "markdown"].includes(rawLang) ||
      /^\s*(<!doctype\s+html|<html[\s>]|<svg[\s>])/i.test(activeCanvasCode);
    const isJson = rawLang === "json";

    if (isWeb && cvEls.iframe) {
      activeCanvasMode = "web";
      if (cvEls.title) cvEls.title.textContent = `${(rawLang || "HTML").toUpperCase()} Live Preview`;
      if (cvEls.tabPreview) cvEls.tabPreview.textContent = "Preview";
      cvEls.iframe.srcdoc = wrapCanvasSrcdoc(activeCanvasCode, rawLang);
      showCanvasTab("preview");
      cvEls.modal.classList.remove("hidden");
      return;
    }

    activeCanvasMode = "term";
    if (cvEls.tabPreview) cvEls.tabPreview.textContent = isJson ? "Formatted" : "Output";
    if (cvEls.title) cvEls.title.textContent = `${(rawLang || "Code").toUpperCase()} Runner`;
    if (cvEls.stdin) cvEls.stdin.value = "";
    if (cvEls.exitBadge) cvEls.exitBadge.classList.add("hidden");

    if (isJson && cvEls.output) {
      try {
        cvEls.output.textContent = JSON.stringify(JSON.parse(activeCanvasCode), null, 2);
      } catch (e) {
        cvEls.output.textContent = `Invalid JSON: ${e.message}\n\n${activeCanvasCode}`;
      }
      showCanvasTab("preview");
      cvEls.modal.classList.remove("hidden");
      return;
    }

    const mapped = CANVAS_LANG_ALIAS[rawLang];
    if (mapped && cvEls.langSelect) {
      cvEls.langSelect.value = mapped;
    }
    if (cvEls.output) {
      cvEls.output.textContent = mapped
        ? `Ready to run ${mapped}. Starting…`
        : "Pick a language from the dropdown above and click '▶ Run Code'.";
    }
    showCanvasTab("preview");
    cvEls.modal.classList.remove("hidden");
    if (mapped && (state.user || mapped === "python" || mapped === "javascript")) {
      runCanvasCode();
    } else if (mapped && !state.user && cvEls.output) {
      cvEls.output.textContent = "Log in or sign up to run compiled languages.";
    }
  }

  cvEls.tabPreview?.addEventListener("click", () => showCanvasTab("preview"));
  cvEls.tabCode?.addEventListener("click", () => showCanvasTab("code"));
  cvEls.runBtn?.addEventListener("click", runCanvasCode);
  cvEls.sizeDesktop?.addEventListener("click", () => {
    cvEls.iframe?.classList.remove("mobile-width");
    cvEls.sizeDesktop?.classList.add("active");
    cvEls.sizeMobile?.classList.remove("active");
  });
  cvEls.sizeMobile?.addEventListener("click", () => {
    cvEls.iframe?.classList.add("mobile-width");
    cvEls.sizeMobile?.classList.add("active");
    cvEls.sizeDesktop?.classList.remove("active");
  });
  cvEls.refreshBtn?.addEventListener("click", () => {
    if (activeCanvasMode === "web" && cvEls.iframe) {
      cvEls.iframe.srcdoc = wrapCanvasSrcdoc(activeCanvasCode, activeCanvasLang);
    } else {
      runCanvasCode();
    }
  });
  cvEls.copyBtn?.addEventListener("click", async () => {
    await navigator.clipboard.writeText(activeCanvasCode);
    cvEls.copyBtn.textContent = "Copied!";
    setTimeout(() => (cvEls.copyBtn.textContent = "Copy Code"), 1400);
  });

  function initStarfield(canvas, isVisibleFn) {
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let width = 0;
    let height = 0;
    let stars = [];

    const makeStars = () => {
      const rect = canvas.getBoundingClientRect();
      width = Math.max(1, Math.floor(rect.width || window.innerWidth));
      height = Math.max(1, Math.floor(rect.height || window.innerHeight));
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const count = width < 768 ? 95 : 165;
      stars = Array.from({ length: count }, () => {
        const bright = Math.random() > 0.78;
        return {
          x: Math.random() * width,
          y: Math.random() * height,
          r: bright ? 1.0 + Math.random() * 0.55 : 0.45 + Math.random() * 0.5,
          vx: (Math.random() - 0.5) * 0.09,
          vy: -(0.045 + Math.random() * 0.12),
          baseA: bright ? 0.40 + Math.random() * 0.28 : 0.18 + Math.random() * 0.22,
          twinkleSpeed: 0.008 + Math.random() * 0.018,
          phase: Math.random() * Math.PI * 2,
        };
      });
    };

    const drawFrame = (animate) => {
      const isLight = document.documentElement.getAttribute("data-theme") === "light";
      const visible = !document.hidden && !isLight && (!isVisibleFn || isVisibleFn());
      if (visible) {
        ctx.clearRect(0, 0, width, height);
        for (const s of stars) {
          if (animate) {
            s.x += s.vx;
            s.y += s.vy;
            s.phase += s.twinkleSpeed;
            if (s.y < -4) {
              s.y = height + 4;
              s.x = Math.random() * width;
            }
            if (s.x < -4) s.x = width + 4;
            if (s.x > width + 4) s.x = -4;
          }
          const alpha = Math.max(0.08, Math.min(0.78, s.baseA + Math.sin(s.phase) * 0.14));
          ctx.fillStyle = `rgba(255, 255, 255, ${alpha.toFixed(3)})`;
          ctx.beginPath();
          ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      if (animate) requestAnimationFrame(() => drawFrame(true));
    };

    makeStars();
    window.addEventListener("resize", makeStars, { passive: true });
    drawFrame(!reduced);
  }

  initStarfield(document.getElementById("starfield-canvas"));
  initStarfield(
    document.getElementById("ps-starfield-canvas"),
    () => !els.personalSpacePanel?.classList.contains("hidden")
  );

  // Register PWA service worker + live update listener
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/static/sw.js").then((reg) => {
      reg.addEventListener("updatefound", () => {
        const sw = reg.installing;
        if (!sw) return;
        sw.addEventListener("statechange", () => {
          if (sw.state === "installed" && navigator.serviceWorker.controller) {
            pendingSwWorker = sw;
            showUpdateBanner(latestServerVersion, "Fresh app update downloaded. Tap to apply.");
          }
        });
      });
      setInterval(() => reg.update().catch(() => {}), 15 * 60 * 1000);
    }).catch(() => {});
  }

  function hideSplashScreen() {
    if (!els.appSplash) return;
    setTimeout(() => els.appSplash.classList.add("done"), 260);
  }

  // Boot
  (async function init() {
    checkForAppUpdate(false);
    setInterval(() => checkForAppUpdate(false), 15 * 60 * 1000);
    const savedTheme = localStorage.getItem(THEME_KEY);
    if (savedTheme) document.documentElement.dataset.theme = savedTheme;
    const savedVibe = localStorage.getItem(VIBE_KEY);
    if (savedVibe && ["friendly", "romantic", "professional", "concise"].includes(savedVibe)) {
      state.personality = savedVibe;
      els.personalitySelect.value = savedVibe;
    }
    const savedMode = localStorage.getItem(MODE_KEY);
    if (savedMode && ["general", "coder", "study", "writer", "translator", "interview"].includes(savedMode)) {
      state.customMode = savedMode;
      els.modeSelect.value = savedMode;
    }
    const savedAutoSpeak = localStorage.getItem(AUTO_SPEAK_KEY) === "1";
    state.autoSpeak = savedAutoSpeak;
    els.autoSpeakToggle.checked = savedAutoSpeak;

    try {
      const res = await fetch("/api/auth/me");
      const data = await res.json();
      state.setupRequired = Boolean(data.setup_required);
      state.signupOpen = data.signup_open !== false;
      state.guestLimit = typeof data.guest_limit === "number" ? data.guest_limit : 4;
      state.guestRemaining = typeof data.guest_remaining === "number" ? data.guest_remaining : state.guestLimit;
      if (data.authenticated && data.user) {
        state.user = data.user;
        await bootWorkspace();
        // Handle Android/iOS home-screen shortcut actions
        const action = new URLSearchParams(window.location.search).get("action");
        if (action === "new") startNewChat();
        else if (action === "voice") startVoiceCall();
      } else {
        updateGuestUI();
        const authErr = new URLSearchParams(window.location.search).get("auth_error");
        if (authErr && els.authError) {
          openAuthModal(state.setupRequired ? "signup" : "login");
          els.authError.textContent = authErr;
          els.authError.classList.remove("hidden");
          window.history.replaceState({}, "", window.location.pathname);
        }
      }
    } catch {
      updateGuestUI();
    } finally {
      hideSplashScreen();
    }
  })();

  // ── PIN-Protected Multi-Account Switcher (v3.7.1) ───────────────────────
  (function initAccountSwitcher() {
    const switchBtn = document.getElementById("switch-account-btn");
    const modal = document.getElementById("accounts-modal");
    const listEl = document.getElementById("accounts-list");
    const pinForm = document.getElementById("accounts-pin-form");
    const pinLabel = document.getElementById("accounts-pin-label");
    const pinInput = document.getElementById("accounts-pin-input");
    const pinSubmit = document.getElementById("accounts-pin-submit");
    const pinCancel = document.getElementById("accounts-pin-cancel");
    const errEl = document.getElementById("accounts-error");
    const addBtn = document.getElementById("accounts-add-btn");
    if (!switchBtn || !modal || !listEl) return;

    let pendingAction = null; // { type: "switch" | "remove", username, display_name }
    let cachedAccounts = [];

    function showErr(msg) {
      if (!errEl) return;
      errEl.textContent = msg || "";
      errEl.classList.toggle("hidden", !msg);
    }

    function hidePinPanel() {
      pendingAction = null;
      pinForm?.classList.add("hidden");
      if (pinInput) pinInput.value = "";
    }

    function openPinPanel(type, acc) {
      showErr("");
      if (!acc.pin_set) {
        hidePinPanel();
        showErr("Admin account has no Switch PIN yet. Log in with Google/Email directly, then set one in Settings → Admin.");
        return;
      }
      pendingAction = { type, username: acc.username, display_name: acc.display_name };
      if (pinLabel) {
        pinLabel.textContent =
          type === "remove"
            ? `Enter Admin Switch PIN to remove ${acc.display_name}`
            : `Enter Admin Switch PIN to switch to ${acc.display_name}`;
      }
      if (pinSubmit) pinSubmit.textContent = type === "remove" ? "Remove" : "Unlock";
      pinForm?.classList.remove("hidden");
      setTimeout(() => pinInput?.focus(), 40);
    }

    async function doSwitch(username, pin = "") {
      showErr("");
      const res = await fetch("/api/auth/switch-account", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, pin }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Could not switch account.");
      window.location.reload();
    }

    async function doRemove(username, pin = "") {
      showErr("");
      const res = await fetch("/api/auth/accounts/remove", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, pin }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Could not remove account.");
      if (data.logged_out_active) {
        window.location.reload();
        return;
      }
      hidePinPanel();
      await loadAccounts();
    }

    function renderAccounts(accounts) {
      cachedAccounts = accounts || [];
      listEl.innerHTML = "";
      if (!cachedAccounts.length) {
        listEl.innerHTML = `<div class="empty-history">No saved accounts yet.</div>`;
        return;
      }
      for (const acc of cachedAccounts) {
        const row = document.createElement("div");
        row.className = `account-switch-row${acc.is_active ? " active" : ""}`;
        const initial = (acc.display_name || acc.username || "U").trim().charAt(0).toUpperCase();
        const roleLabel = acc.role === "admin" ? "👑 Admin" : acc.is_beta ? "🧪 Beta" : "User";
        const badgeText = acc.is_active ? "Active" : acc.requires_pin ? "🔒 PIN" : "Switch";
        row.innerHTML = `
          <span class="user-avatar">${escapeHtml(initial)}</span>
          <div class="account-switch-meta">
            <div class="account-switch-name">${escapeHtml(acc.display_name || acc.username)}</div>
            <div class="account-switch-sub">${roleLabel} · ${escapeHtml(acc.username)}</div>
          </div>
          <span class="account-switch-badge">${badgeText}</span>
          ${acc.is_active ? "" : '<button type="button" class="account-switch-remove" title="Remove from this device">✕</button>'}
        `;
        row.addEventListener("click", async (e) => {
          if (e.target.closest(".account-switch-remove")) return;
          if (acc.is_active) {
            modal.classList.add("hidden");
            return;
          }
          if (acc.requires_pin) {
            openPinPanel("switch", acc);
            return;
          }
          try {
            await doSwitch(acc.username);
          } catch (err) {
            showErr(err.message);
          }
        });
        row.querySelector(".account-switch-remove")?.addEventListener("click", async (e) => {
          e.stopPropagation();
          if (acc.requires_pin) {
            openPinPanel("remove", acc);
            return;
          }
          if (!confirm(`Remove ${acc.display_name || acc.username} from this device?`)) return;
          try {
            await doRemove(acc.username);
          } catch (err) {
            showErr(err.message);
          }
        });
        listEl.appendChild(row);
      }
    }

    async function loadAccounts() {
      showErr("");
      hidePinPanel();
      listEl.innerHTML = `<div class="empty-history">Loading accounts…</div>`;
      try {
        const res = await fetch("/api/auth/accounts");
        if (!res.ok) throw new Error("Could not load saved accounts.");
        const data = await res.json();
        renderAccounts(data.accounts || []);
      } catch (err) {
        listEl.innerHTML = "";
        showErr(err.message);
      }
    }

    switchBtn.addEventListener("click", () => {
      closeMobileDrawer();
      modal.classList.remove("hidden");
      loadAccounts();
    });

    pinCancel?.addEventListener("click", () => {
      hidePinPanel();
      showErr("");
    });

    pinForm?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!pendingAction) return;
      const pin = (pinInput?.value || "").trim();
      if (!pin) {
        showErr("Please enter your Admin PIN.");
        return;
      }
      if (pinSubmit) pinSubmit.disabled = true;
      try {
        if (pendingAction.type === "remove") {
          await doRemove(pendingAction.username, pin);
        } else {
          await doSwitch(pendingAction.username, pin);
        }
      } catch (err) {
        showErr(err.message);
        if (pinInput) pinInput.value = "";
        pinInput?.focus();
      } finally {
        if (pinSubmit) pinSubmit.disabled = false;
      }
    });

    addBtn?.addEventListener("click", () => {
      const activeAdmin = cachedAccounts.find((a) => a.is_active && a.role === "admin");
      if (activeAdmin && !activeAdmin.pin_set) {
        const ok = confirm(
          "Your Admin account doesn't have a Chat Lock PIN yet. Set one in Settings → Chat Lock first so you can switch back to Admin with a PIN (and keep others locked out). Add another account anyway?"
        );
        if (!ok) return;
      }
      modal.classList.add("hidden");
      openAuthModal("login");
    });
  })();
})();
