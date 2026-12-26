// Self-contained, strictly monochrome Switch Account shim injected ONLY on
// older frozen snapshots (< v3.7.1) when the encrypted HttpOnly vault holds >1 account.
(() => {
  if (document.getElementById("switch-account-btn") || document.getElementById("neuron-shim-switch-btn")) return;

  const esc = (s) =>
    String(s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const style = document.createElement("style");
  style.textContent = `
    .ns-btn { background: transparent; border: 1px solid rgba(255,255,255,0.2); color: #e5e5e5; border-radius: 8px; padding: 4px 7px; font-size: 13px; cursor: pointer; line-height: 1; }
    .ns-btn:hover { background: rgba(255,255,255,0.1); color: #fff; }
    .ns-float { position: fixed; left: 12px; bottom: 12px; z-index: 9990; background: #141414; border: 1px solid rgba(255,255,255,0.22); color: #f5f5f5; border-radius: 999px; padding: 7px 12px; font-size: 12px; cursor: pointer; }
    .ns-backdrop { position: fixed; inset: 0; z-index: 10000; background: rgba(0,0,0,0.72); display: flex; align-items: center; justify-content: center; padding: 16px; font-family: system-ui, -apple-system, sans-serif; }
    .ns-card { width: 100%; max-width: 380px; background: #111; color: #f2f2f2; border: 1px solid rgba(255,255,255,0.16); border-radius: 16px; padding: 18px; box-sizing: border-box; }
    .ns-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
    .ns-head h3 { margin: 0; font-size: 16px; font-weight: 600; }
    .ns-note { margin: 0 0 12px; font-size: 12px; color: #9e9e9e; line-height: 1.4; }
    .ns-list { display: flex; flex-direction: column; gap: 8px; }
    .ns-row { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.14); background: rgba(255,255,255,0.03); cursor: pointer; }
    .ns-row:hover { background: rgba(255,255,255,0.08); }
    .ns-row.active { border-color: #f2f2f2; background: rgba(255,255,255,0.07); }
    .ns-av { width: 32px; height: 32px; border-radius: 999px; background: #262626; color: #f2f2f2; display: inline-flex; align-items: center; justify-content: center; font-weight: 600; font-size: 13px; flex-shrink: 0; }
    .ns-meta { flex: 1; min-width: 0; }
    .ns-name { font-size: 13px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .ns-sub { font-size: 11px; color: #9e9e9e; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .ns-badge { font-size: 11px; color: #b5b5b5; border: 1px solid rgba(255,255,255,0.18); border-radius: 999px; padding: 2px 8px; white-space: nowrap; }
    .ns-pinbox { margin-top: 12px; padding: 12px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.22); background: rgba(255,255,255,0.04); }
    .ns-pinrow { display: flex; gap: 8px; margin-top: 6px; }
    .ns-input { flex: 1; background: #0a0a0a; border: 1px solid rgba(255,255,255,0.2); color: #f5f5f5; border-radius: 8px; padding: 8px 10px; font-size: 13px; }
    .ns-primary { background: #f2f2f2; color: #0a0a0a; border: none; border-radius: 8px; padding: 8px 14px; font-size: 13px; font-weight: 600; cursor: pointer; }
    .ns-primary:disabled { opacity: 0.5; cursor: not-allowed; }
    .ns-err { margin-top: 10px; font-size: 12px; color: #e5e5e5; background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.22); padding: 8px 10px; border-radius: 8px; }
  `;
  document.head.appendChild(style);

  function openModal() {
    document.getElementById("ns-modal-root")?.remove();
    const root = document.createElement("div");
    root.id = "ns-modal-root";
    root.className = "ns-backdrop";
    root.innerHTML = `
      <div class="ns-card" role="dialog" aria-modal="true">
        <div class="ns-head">
          <h3>⇄ Switch Account</h3>
          <button type="button" class="ns-btn" id="ns-close">✕</button>
        </div>
        <p class="ns-note">Switch between saved accounts on this device. Switching into an <strong>Admin</strong> account always requires your Admin PIN.</p>
        <div id="ns-list" class="ns-list"><div class="ns-note">Loading accounts…</div></div>
        <form id="ns-pinform" class="ns-pinbox" style="display:none;" autocomplete="off">
          <div id="ns-pinlabel" class="ns-note" style="margin:0;">Enter Admin Chat Lock PIN</div>
          <div class="ns-pinrow">
            <input id="ns-pininput" type="password" inputmode="numeric" maxlength="16" class="ns-input" placeholder="Admin PIN" autocomplete="off" />
            <button id="ns-pinsubmit" type="submit" class="ns-primary">Unlock</button>
          </div>
        </form>
        <div id="ns-err" class="ns-err" style="display:none;"></div>
      </div>
    `;
    root.addEventListener("click", (e) => {
      if (e.target === root) root.remove();
    });
    document.body.appendChild(root);

    const listEl = root.querySelector("#ns-list");
    const errEl = root.querySelector("#ns-err");
    const pinForm = root.querySelector("#ns-pinform");
    const pinLabel = root.querySelector("#ns-pinlabel");
    const pinInput = root.querySelector("#ns-pininput");
    const pinSubmit = root.querySelector("#ns-pinsubmit");
    root.querySelector("#ns-close").addEventListener("click", () => root.remove());

    let pendingUser = null;
    const setErr = (m) => {
      errEl.textContent = m || "";
      errEl.style.display = m ? "block" : "none";
    };

    async function doSwitch(username, pin = "") {
      setErr("");
      const res = await fetch("/api/auth/switch-account", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, pin }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Could not switch account.");
      window.location.reload();
    }

    pinForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!pendingUser) return;
      const pin = (pinInput.value || "").trim();
      if (!pin) return setErr("Please enter your Admin PIN.");
      pinSubmit.disabled = true;
      try {
        await doSwitch(pendingUser, pin);
      } catch (err) {
        setErr(err.message);
        pinInput.value = "";
        pinInput.focus();
      } finally {
        pinSubmit.disabled = false;
      }
    });

    fetch("/api/auth/accounts")
      .then((r) => r.json().then((d) => ({ ok: r.ok, d })))
      .then(({ ok, d }) => {
        if (!ok) throw new Error(d.detail || "Could not load accounts.");
        const accs = d.accounts || [];
        listEl.innerHTML = "";
        if (!accs.length) {
          listEl.innerHTML = `<div class="ns-note">No saved accounts found.</div>`;
          return;
        }
        for (const acc of accs) {
          const row = document.createElement("div");
          row.className = "ns-row" + (acc.is_active ? " active" : "");
          const ini = (acc.display_name || acc.username || "U").trim().charAt(0).toUpperCase();
          const role = acc.role === "admin" ? "👑 Admin" : acc.is_beta ? "🧪 Beta" : "User";
          const badge = acc.is_active ? "Active" : acc.requires_pin ? "🔒 PIN" : "Switch";
          row.innerHTML = `
            <span class="ns-av">${esc(ini)}</span>
            <div class="ns-meta">
              <div class="ns-name">${esc(acc.display_name || acc.username)}</div>
              <div class="ns-sub">${role} · ${esc(acc.username)}</div>
            </div>
            <span class="ns-badge">${badge}</span>
          `;
          row.addEventListener("click", async () => {
            if (acc.is_active) return root.remove();
            if (acc.requires_pin) {
              if (!acc.pin_set) {
                pinForm.style.display = "none";
                setErr("Admin account has no Switch PIN set. Log out and sign in with Google/Email.");
                return;
              }
              setErr("");
              pendingUser = acc.username;
              pinLabel.textContent = `Enter Admin Switch PIN to switch to ${acc.display_name}`;
              pinForm.style.display = "block";
              setTimeout(() => pinInput.focus(), 40);
              return;
            }
            try {
              await doSwitch(acc.username);
            } catch (err) {
              setErr(err.message);
            }
          });
          listEl.appendChild(row);
        }
      })
      .catch((err) => {
        listEl.innerHTML = "";
        setErr(err.message);
      });
  }

  function mountButton() {
    if (document.getElementById("neuron-shim-switch-btn")) return;
    const card = document.getElementById("user-card");
    const logoutBtn = document.getElementById("logout-btn");
    const btn = document.createElement("button");
    btn.id = "neuron-shim-switch-btn";
    btn.type = "button";
    btn.title = "Switch account";
    btn.textContent = "⇄";
    btn.addEventListener("click", openModal);
    if (card && logoutBtn) {
      btn.className = "ns-btn";
      btn.style.marginRight = "4px";
      card.insertBefore(btn, logoutBtn);
    } else {
      btn.className = "ns-float";
      btn.textContent = "⇄ Switch Account";
      document.body.appendChild(btn);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mountButton);
  } else {
    mountButton();
  }
})();
