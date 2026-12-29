<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>ORINA BOT — لوحة تحكم bot.py</title>
  <style>
    :root {
      --bg: #0b1020;
      --panel: #121a30;
      --panel-2: #18233f;
      --text: #eef2ff;
      --muted: #9aa7cc;
      --accent: #3b82f6;
      --accent-2: #10b981;
      --danger: #ef4444;
      --warn: #f59e0b;
      --border: rgba(255,255,255,0.09);
    }
    * { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", Tahoma, sans-serif; }
    body { margin: 0; background: var(--bg); color: var(--text); min-height: 100vh; }
    header {
      display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between;
      padding: 14px 18px; background: var(--panel); border-bottom: 1px solid var(--border);
      position: sticky; top: 0; z-index: 20;
    }
    .brand { display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 18px; }
    .pill {
      padding: 5px 10px; border-radius: 999px; font-size: 12px;
      background: rgba(59,130,246,0.15); border: 1px solid rgba(59,130,246,0.35); color: #bfdbfe;
    }
    .pill.ok { background: rgba(16,185,129,0.15); border-color: rgba(16,185,129,0.4); color: #a7f3d0; }
    .pill.err { background: rgba(239,68,68,0.15); border-color: rgba(239,68,68,0.4); color: #fecaca; }
    .row-actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
    button, select, input, textarea {
      background: var(--panel-2); color: var(--text); border: 1px solid var(--border);
      border-radius: 10px; padding: 9px 12px; font-size: 14px; outline: none;
    }
    button { cursor: pointer; font-weight: 700; transition: 0.15s ease; }
    button:hover { filter: brightness(1.08); }
    button.primary { background: var(--accent); border-color: transparent; }
    button.success { background: var(--accent-2); border-color: transparent; color: #052e16; }
    button.danger { background: var(--danger); border-color: transparent; }
    main { max-width: 1220px; margin: 18px auto; padding: 0 14px 48px; display: grid; gap: 14px; }
    .grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
    .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 14px; }
    .card {
      background: var(--panel); border: 1px solid var(--border); border-radius: 14px; padding: 14px;
      display: flex; flex-direction: column; gap: 10px;
    }
    .card h2, .card h3 { margin: 0; font-size: 15px; }
    .muted { color: var(--muted); font-size: 13px; }
    .stat-val { font-size: 24px; font-weight: 800; }
    .tabs { display: flex; flex-wrap: wrap; gap: 8px; }
    .tab.active { background: var(--accent); border-color: transparent; }
    label { display: flex; flex-direction: column; gap: 5px; font-size: 13px; color: var(--muted); }
    textarea { min-height: 92px; resize: vertical; }
    .checks { display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 8px; }
    .check {
      display: flex; align-items: center; gap: 8px; background: var(--panel-2);
      padding: 8px 10px; border-radius: 10px; border: 1px solid var(--border); font-size: 13px; cursor: pointer;
    }
    .check input { width: auto; margin: 0; }
    .toast {
      position: fixed; bottom: 16px; left: 16px; right: 16px; max-width: 520px; margin: 0 auto;
      background: #0f172a; border: 1px solid rgba(59,130,246,0.45); color: var(--text);
      padding: 12px 14px; border-radius: 12px; display: none; z-index: 50; font-size: 14px;
    }
    .toast.show { display: block; }
    pre {
      margin: 0; background: #070b16; border: 1px solid var(--border); border-radius: 12px;
      padding: 12px; overflow: auto; max-height: 300px; font-size: 12px; direction: ltr; text-align: left;
    }
    .cmds-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 8px; }
    .cmd-item { background: var(--panel-2); border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px; font-size: 13px; }
    .cmd-item b { color: #93c5fd; }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <span>𝐎𝐑𝐈𝐍𝐀 𝐁𝐎𝐓</span>
      <span id="healthPill" class="pill">جاري الفحص...</span>
      <span id="authPill" class="pill">غير مسجل</span>
    </div>
    <div class="row-actions">
      <select id="guildSelect" title="اختر السيرفر">
        <option value="">اختر السيرفر...</option>
      </select>
      <button id="refreshBtn" type="button">تحديث</button>
      <a id="loginBtn" href="/auth/discord/login"><button class="primary" type="button">دخول Discord</button></a>
      <button id="logoutBtn" class="danger" type="button" style="display:none;">خروج</button>
    </div>
  </header>

  <main>
    <section class="grid-3">
      <div class="card">
        <span class="muted">حالة bot.py</span>
        <div id="botReadyStat" class="stat-val">—</div>
      </div>
      <div class="card">
        <span class="muted">عدد السيرفرات</span>
        <div id="guildCountStat" class="stat-val">0</div>
      </div>
      <div class="card">
        <span class="muted">أوامر الطابور المعلقة</span>
        <div id="queueCountStat" class="stat-val">0</div>
      </div>
    </section>

    <nav class="tabs" id="tabsBar">
      <button class="tab active" data-tab="panels" type="button">البانلات والطابور</button>
      <button class="tab" data-tab="security" type="button">الحماية</button>
      <button class="tab" data-tab="bank" type="button">البنك والرواتب</button>
      <button class="tab" data-tab="announce" type="button">الإعلانات والرسائل</button>
      <button class="tab" data-tab="commands" type="button">دليل أوامر / في bot.py</button>
      <button class="tab" data-tab="raw" type="button">إعدادات السيرفر (JSON)</button>
    </nav>

    <!-- تبويب البانلات والطابور -->
    <section id="tab-panels" class="grid-2">
      <div class="card">
        <h3>إرسال أمر إلى طابور bot.py</h3>
        <label>
          النظام / الأمر
          <select id="cmdSelect">
            <option value="verify">01 — التفعيل الذاتي (verify)</option>
            <option value="auto_id">02 — الهوية التلقائية (auto_id)</option>
            <option value="welcome">03 — الترحيب (welcome)</option>
            <option value="optional_roles">04 — الرتب الاختيارية (optional_roles)</option>
            <option value="tickets">06 — بانل التذاكر (tickets)</option>
            <option value="bank">07 — بانل البنك (bank)</option>
            <option value="bank:send_bank_admin">08 — لوحة إدارة البنك (bank_admin)</option>
            <option value="interior">09 — رصد المخالفات (interior)</option>
            <option value="interior:send_payment">10 — لوحة السداد (payment)</option>
            <option value="phone">11 — لوحة الجوال (phone)</option>
            <option value="auto_reply">13 — إضافة رد تلقائي (auto_reply)</option>
            <option value="auto_reply:delete_auto_reply">14 — حذف رد تلقائي</option>
            <option value="broadcast">16 — لوحة الإعلانات (broadcast)</option>
          </select>
        </label>
        <div class="grid-2">
          <label>
            الروم المستهدف
            <select id="channelSelect"></select>
          </label>
          <label>
            الرتبة المستهدفة
            <select id="roleSelect"></select>
          </label>
        </div>
        <div class="grid-2">
          <label>
            روم لوق / قروض / مراجعة (اختياري)
            <select id="extraChannelSelect"></select>
          </label>
          <label>
            كاتيجوري التذاكر (اختياري)
            <select id="categorySelect"></select>
          </label>
        </div>
        <div class="grid-2">
          <label>
            بادئة الهوية / اختصار الرد
            <input id="triggerInput" type="text" placeholder="مثال: OR أو !منيو" />
          </label>
          <label>
            بداية الترقيم
            <input id="startNumInput" type="number" value="1000" />
          </label>
        </div>
        <label>
          النص / رسالة الترحيب أو الرد التلقائي
          <textarea id="msgInput" placeholder="اكتب الرسالة أو الترحيب أو الرد..."></textarea>
        </label>
        <button id="enqueueBtn" class="primary" type="button">إرسال للطابور (/api/guild/{id}/queue)</button>
      </div>

      <div class="card">
        <h3>الطابور المباشر (Pending Queue)</h3>
        <span class="muted">يتم سحب الأوامر تلقائياً عبر <code>dashboard_sync_loop</code> داخل <code>bot.py</code>.</span>
        <pre id="queueJson">[]</pre>
      </div>
    </section>

    <!-- تبويب الحماية -->
    <section id="tab-security" class="card" style="display:none;">
      <h3>أنظمة الحماية في bot.py</h3>
      <div id="securityChecks" class="checks"></div>
      <div class="row-actions">
        <button id="saveSecurityBtn" class="success" type="button">حفظ إعدادات الحماية</button>
        <button id="allSecOnBtn" type="button">تفعيل الكل</button>
        <button id="allSecOffBtn" type="button">تعطيل الكل</button>
      </div>
    </section>

    <!-- تبويب البنك والرواتب -->
    <section id="tab-bank" class="grid-2" style="display:none;">
      <div class="card">
        <h3>تعديل حساب بنكي</h3>
        <label>
          آيدي العضو (Discord User ID)
          <input id="bankUserId" type="text" placeholder="مثال: 123456789012345678" />
        </label>
        <label>
          الإجراء
          <select id="bankMode">
            <option value="add">إضافة رصيد (+)</option>
            <option value="sub">سحب رصيد (-)</option>
            <option value="freeze">إيقاف خدمات (تجميد)</option>
            <option value="unfreeze">إعفاء إيقاف خدمات</option>
          </select>
        </label>
        <label>
          المبلغ (SR)
          <input id="bankAmount" type="number" value="1000" min="0" />
        </label>
        <button id="bankAdjustBtn" class="primary" type="button">تنفيذ التعديل</button>
      </div>

      <div class="card">
        <h3>الرواتب التلقائية</h3>
        <p class="muted">توزيع الرواتب فوراً لجميع الرتب المسجلة في السيرفر عبر <code>distribute_salaries_for_guild</code>.</p>
        <button id="distributeSalariesBtn" class="success" type="button">توزيع الرواتب الآن</button>
        <pre id="bankResultJson">{}</pre>
      </div>
    </section>

    <!-- تبويب الإعلانات -->
    <section id="tab-announce" class="card" style="display:none;">
      <h3>إرسال إعلان مباشر عبر البوت</h3>
      <label>
        الروم
        <select id="announceChannelSelect"></select>
      </label>
      <label>
        الرسالة
        <textarea id="announceText" placeholder="اكتب الإعلان..."></textarea>
      </label>
      <label class="check">
        <input id="announceEmbed" type="checkbox" />
        <span>إرسال كـ Embed</span>
      </label>
      <button id="sendAnnounceBtn" class="primary" type="button">إرسال الإعلان</button>
    </section>

    <!-- تبويب دليل الأوامر -->
    <section id="tab-commands" class="card" style="display:none;">
      <h3>أوامر السلاش (/) المتوفرة في bot.py</h3>
      <div class="cmds-list" id="cmdsList"></div>
    </section>

    <!-- تبويب JSON -->
    <section id="tab-raw" class="card" style="display:none;">
      <h3>إعدادات السيرفر الحالية (JSON)</h3>
      <pre id="configJson">{}</pre>
    </section>
  </main>

  <div id="toast" class="toast"></div>

  <script>
    const API_BASE = window.location.origin;
    const SECURITY_KEYS = [
      ["spam", "منع السبام"],
      ["strong_spam", "سبام قوي"],
      ["antibot", "منع البوتات"],
      ["antilink", "منع الروابط"],
      ["antihack", "حماية الاختراق"],
      ["no_channel_delete", "منع حذف الرومات"],
      ["no_channel_rename", "منع تغيير أسماء الرومات"],
      ["no_role_delete", "منع حذف الرتب"],
      ["anti_webhook", "حماية الويب هوك"],
      ["profanity_filter", "حماية السب"]
    ];
    const SLASH_CMDS = [
      ["/00_say", "إرسال رسالة بالبوت"], ["/01_verify", "التفعيل الذاتي"], ["/02_identity", "الهوية التلقائية"],
      ["/03_welcome", "الترحيب"], ["/04_optional_roles", "الرتب الاختيارية"], ["/05_apply_panel", "بانل التقديم"],
      ["/06_ticket_panel", "بانل التذاكر"], ["/07_bank_panel", "خدمات البنك"], ["/08_bank_admin_panel", "إدارة البنك"],
      ["/09_violation", "رصد المخالفات"], ["/10_payment_panel", "السداد والاعتراض"], ["/11_phone_panel", "الجوال SMS"],
      ["/12_security_panel", "لوحة الحماية"], ["/13_add_autoreply", "إضافة رد تلقائي"], ["/14_remove_autoreply", "حذف رد تلقائي"],
      ["/15_giveaway", "إطلاق قيفأوي"], ["/16_announce_panel", "لوحة الإعلانات"], ["/17_clear", "حذف رسائل"],
      ["/18_payment_log", "لوق السداد"], ["/19_logs", "لوحة اللوق"]
    ];

    let guildsCache = [];
    let currentSecurity = {};

    function toast(msg, isErr = false) {
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.style.borderColor = isErr ? "rgba(239,68,68,0.7)" : "rgba(16,185,129,0.7)";
      el.classList.add("show");
      clearTimeout(window._toastTimer);
      window._toastTimer = setTimeout(() => el.classList.remove("show"), 3500);
    }

    async function api(path, opts = {}) {
      const res = await fetch(`${API_BASE}${path}`, {
        credentials: "include",
        headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
        ...opts
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      return data;
    }

    function renderCommandsGuide() {
      document.getElementById("cmdsList").innerHTML = SLASH_CMDS
        .map(([cmd, desc]) => `<div class="cmd-item"><b>${cmd}</b><div class="muted">${desc}</div></div>`)
        .join("");
    }

    function renderSecurityChecks(sec = {}) {
      currentSecurity = { ...sec };
      document.getElementById("securityChecks").innerHTML = SECURITY_KEYS.map(([k, lbl]) => `
        <label class="check">
          <input type="checkbox" data-sec="${k}" ${sec[k] ? "checked" : ""} />
          <span>${lbl}</span>
        </label>
      `).join("");
    }

    function populateGuildSelectors(guild) {
      const channels = (guild?.channels || []).filter(c => c.type !== "category");
      const categories = (guild?.channels || []).filter(c => c.type === "category");
      const roles = guild?.roles || [];

      const fill = (id, items, emptyLabel) => {
        const el = document.getElementById(id);
        el.innerHTML = `<option value="">${emptyLabel}</option>` + items.map(x => `<option value="${x.id}">${x.name}</option>`).join("");
      };
      fill("channelSelect", channels, "اختر الروم...");
      fill("extraChannelSelect", channels, "اختياري...");
      fill("announceChannelSelect", channels, "اختر الروم...");
      fill("categorySelect", categories, "اختياري...");
      fill("roleSelect", roles, "اختر الرتبة...");
    }

    async function loadHealthAndAuth() {
      const hPill = document.getElementById("healthPill");
      try {
        const h = await api("/health");
        hPill.textContent = h.bot_ready ? "البوت متصل" : "جاري التشغيل";
        hPill.className = "pill " + (h.bot_ready ? "ok" : "");
        document.getElementById("botReadyStat").textContent = h.bot_ready ? "متصل" : "غير جاهز";
        document.getElementById("guildCountStat").textContent = h.guilds ?? 0;
      } catch {
        hPill.textContent = "تعذر الاتصال";
        hPill.className = "pill err";
      }

      const aPill = document.getElementById("authPill");
      try {
        const me = await api("/auth/me");
        if (me.authenticated) {
          aPill.textContent = `${me.username || me.user_id} (تحكم كامل)`;
          aPill.className = "pill ok";
          document.getElementById("loginBtn").style.display = "none";
          document.getElementById("logoutBtn").style.display = "inline-block";
        } else {
          aPill.textContent = "غير مسجل";
          aPill.className = "pill";
        }
      } catch {
        aPill.textContent = "تحقق مطلوب";
      }
    }

    async function loadGuilds() {
      try {
        const data = await api("/api/guilds");
        guildsCache = data.guilds || [];
        const sel = document.getElementById("guildSelect");
        const prev = sel.value;
        sel.innerHTML = `<option value="">اختر السيرفر...</option>` + guildsCache.map(g => `<option value="${g.id}">${g.name} (${g.member_count})</option>`).join("");
        if (prev && guildsCache.some(g => g.id === prev)) sel.value = prev;
        else if (guildsCache[0]) sel.value = guildsCache[0].id;
        if (sel.value) await loadGuildData(sel.value);
      } catch (e) {
        toast(e.message, true);
      }
    }

    async function loadGuildData(guildId) {
      const g = guildsCache.find(x => x.id === String(guildId));
      populateGuildSelectors(g);
      try {
        const cfgRes = await api(`/api/guild/${guildId}/config`);
        const cfg = cfgRes.config || {};
        renderSecurityChecks(cfg.security || {});
        document.getElementById("configJson").textContent = JSON.stringify(cfg, null, 2);
      } catch (e) {
        toast(e.message, true);
      }
      try {
        const qRes = await api("/api/bot/queue");
        const items = qRes.items || [];
        document.getElementById("queueCountStat").textContent = items.length;
        document.getElementById("queueJson").textContent = JSON.stringify(items, null, 2);
      } catch {}
    }

    document.getElementById("tabsBar").addEventListener("click", (e) => {
      const btn = e.target.closest(".tab");
      if (!btn) return;
      document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      const target = btn.dataset.tab;
      document.querySelectorAll("main > section[id^='tab-']").forEach(sec => {
        sec.style.display = sec.id === `tab-${target}` ? "" : "none";
      });
    });

    document.getElementById("guildSelect").addEventListener("change", (e) => {
      if (e.target.value) loadGuildData(e.target.value);
    });
    document.getElementById("refreshBtn").addEventListener("click", async () => {
      await loadHealthAndAuth();
      await loadGuilds();
      toast("تم التحديث");
    });
    document.getElementById("logoutBtn").addEventListener("click", async () => {
      await fetch(`${API_BASE}/auth/logout`, { method: "POST", credentials: "include" });
      location.reload();
    });

    document.getElementById("enqueueBtn").addEventListener("click", async () => {
      const guildId = document.getElementById("guildSelect").value;
      if (!guildId) return toast("اختر السيرفر أولاً", true);
      const rawCmd = document.getElementById("cmdSelect").value;
      const [command_id, action = ""] = rawCmd.split(":");
      const ch = document.getElementById("channelSelect").value;
      const role = document.getElementById("roleSelect").value;
      const extraCh = document.getElementById("extraChannelSelect").value;
      const cat = document.getElementById("categorySelect").value;
      const trig = document.getElementById("triggerInput").value.trim();
      const startNum = Number(document.getElementById("startNumInput").value || 1000);
      const msg = document.getElementById("msgInput").value.trim();

      const config = {
        panel_channel: ch, verify_channel: ch, welcome_channel: ch, phone_channel: ch, fine_channel: ch, pay_channel: ch, admin_panel_channel: ch,
        auto_role: role, welcome_role: role, staff_role: role, role_id: role,
        loan_channel: extraCh, log_channel: extraCh, sms_log_channel: extraCh, violation_log_channel: extraCh, ads_channel: extraCh,
        ticket_category: cat,
        id_prefix: trig, trigger_text: trig, id_start: startNum,
        welcome_text: msg, welcome_msg: msg, reply_text: msg
      };

      try {
        await api(`/api/guild/${guildId}/queue`, {
          method: "POST",
          body: JSON.stringify({ command_id, action, target_channel_id: Number(ch || 0), config })
        });
        toast("تمت إضافة الأمر إلى الطابور");
        await loadGuildData(guildId);
      } catch (e) {
        toast(e.message, true);
      }
    });

    document.getElementById("saveSecurityBtn").addEventListener("click", async () => {
      const guildId = document.getElementById("guildSelect").value;
      if (!guildId) return toast("اختر السيرفر أولاً", true);
      const settings = {};
      document.querySelectorAll("#securityChecks input[type='checkbox']").forEach(cb => {
        settings[cb.dataset.sec] = cb.checked;
      });
      try {
        await api(`/api/guild/${guildId}/security`, { method: "POST", body: JSON.stringify({ settings }) });
        toast("تم حفظ إعدادات الحماية");
        await loadGuildData(guildId);
      } catch (e) {
        toast(e.message, true);
      }
    });

    document.getElementById("allSecOnBtn").addEventListener("click", () => {
      document.querySelectorAll("#securityChecks input[type='checkbox']").forEach(cb => cb.checked = true);
    });
    document.getElementById("allSecOffBtn").addEventListener("click", () => {
      document.querySelectorAll("#securityChecks input[type='checkbox']").forEach(cb => cb.checked = false);
    });

    document.getElementById("bankAdjustBtn").addEventListener("click", async () => {
      const guildId = document.getElementById("guildSelect").value;
      const user_id = Number(document.getElementById("bankUserId").value.trim());
      const mode = document.getElementById("bankMode").value;
      const amount = Number(document.getElementById("bankAmount").value || 0);
      if (!guildId || !user_id) return toast("أدخل السيرفر وآيدي العضو", true);
      try {
        const res = await api(`/api/guild/${guildId}/bank/adjust`, { method: "POST", body: JSON.stringify({ user_id, mode, amount }) });
        document.getElementById("bankResultJson").textContent = JSON.stringify(res, null, 2);
        toast("تم تحديث الحساب البنكي");
      } catch (e) {
        toast(e.message, true);
      }
    });

    document.getElementById("distributeSalariesBtn").addEventListener("click", async () => {
      const guildId = document.getElementById("guildSelect").value;
      if (!guildId) return toast("اختر السيرفر أولاً", true);
      try {
        const res = await api(`/api/guild/${guildId}/salaries/distribute`, { method: "POST" });
        document.getElementById("bankResultJson").textContent = JSON.stringify(res, null, 2);
        toast(`تم توزيع الرواتب لـ ${res.users_paid} عضو`);
      } catch (e) {
        toast(e.message, true);
      }
    });

    document.getElementById("sendAnnounceBtn").addEventListener("click", async () => {
      const guildId = document.getElementById("guildSelect").value;
      const channel_id = Number(document.getElementById("announceChannelSelect").value || 0);
      const message = document.getElementById("announceText").value.trim();
      const embed = document.getElementById("announceEmbed").checked;
      if (!guildId || !channel_id || !message) return toast("أكمل الحقول المطلوبة", true);
      try {
        await api(`/api/guild/${guildId}/announce`, { method: "POST", body: JSON.stringify({ channel_id, message, embed }) });
        toast("تم إرسال الإعلان");
      } catch (e) {
        toast(e.message, true);
      }
    });

    renderCommandsGuide();
    renderSecurityChecks({});
    loadHealthAndAuth().then(loadGuilds);
  </script>
</body>
</html>
