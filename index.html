<!doctype html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>ORINA BOT — Dashboard</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Cairo:wght@500;600;700;800;900&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg: #030916;
      --card: #08142b;
      --card-2: #0d2042;
      --line: rgba(56, 189, 248, 0.24);
      --text: #f3f8ff;
      --muted: #93b0d8;
      --blue: #1d4ed8;
      --blue-2: #38bdf8;
      --gold: #f59e0b;
      --ok: #10b981;
      --err: #ef4444;
    }
    * { box-sizing: border-box; }
    html, body { margin: 0; padding: 0; overflow-x: hidden; }
    body {
      font-family: "Cairo", system-ui, -apple-system, "Segoe UI", Tahoma, sans-serif;
      background:
        radial-gradient(circle at 50% -10%, rgba(29, 78, 216, 0.45) 0%, rgba(8, 20, 43, 0.92) 42%, var(--bg) 78%),
        var(--bg);
      color: var(--text);
      min-height: 100dvh;
    }

    @keyframes floatEmoji {
      0%, 100% { transform: translateY(0px) rotate(0deg) scale(1); }
      50% { transform: translateY(-6px) rotate(4deg) scale(1.06); }
    }
    @keyframes pulseGlow {
      0%, 100% { box-shadow: 0 0 0 0 rgba(56, 189, 248, 0.22), 0 14px 34px rgba(2, 10, 28, 0.65); }
      50% { box-shadow: 0 0 26px 2px rgba(56, 189, 248, 0.24), 0 16px 38px rgba(2, 10, 28, 0.78); }
    }
    @keyframes shimmerSweep {
      0% { transform: translateX(140%) skewX(-18deg); }
      100% { transform: translateX(-220%) skewX(-18deg); }
    }

    .anim-emoji { display: inline-block; animation: floatEmoji 2.8s ease-in-out infinite; }
    .anim-emoji-delay { display: inline-block; animation: floatEmoji 3.2s ease-in-out 0.6s infinite; }

    .app { width: 100%; max-width: 540px; margin: 0 auto; padding: 12px 12px 48px; }
    .topbar {
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      background: linear-gradient(180deg, rgba(13, 32, 66, 0.92), rgba(6, 16, 36, 0.94));
      border: 1px solid var(--line); border-radius: 18px;
      padding: 12px 14px; position: sticky; top: 8px; z-index: 20; backdrop-filter: blur(12px);
      box-shadow: 0 10px 28px rgba(1, 7, 20, 0.65);
    }
    .brand-mini { font-weight: 900; font-size: 16px; letter-spacing: 0.3px; color: #e0f2fe; }
    .sub-mini { font-size: 12px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 240px; }
    .icon-btn {
      background: var(--card-2); color: var(--text); border: 1px solid var(--line);
      border-radius: 12px; padding: 8px 12px; font-family: inherit; font-weight: 700; cursor: pointer; flex-shrink: 0;
      transition: transform 0.16s ease, border-color 0.16s ease, background 0.16s ease;
    }
    .icon-btn:hover { transform: translateY(-1px); border-color: var(--blue-2); }

    .card {
      margin-top: 12px;
      background: linear-gradient(165deg, rgba(13, 33, 69, 0.94), rgba(6, 15, 34, 0.96));
      border: 1px solid var(--line); border-radius: 22px; padding: 16px;
      box-shadow: 0 14px 36px rgba(2, 10, 28, 0.62);
    }
    .hero {
      text-align: center; padding: 24px 16px; position: relative; overflow: hidden;
      animation: pulseGlow 4.5s ease-in-out infinite;
    }
    .hero::before {
      content: ""; position: absolute; inset: 0; pointer-events: none;
      background: radial-gradient(circle at 50% 0%, rgba(56, 189, 248, 0.18), transparent 65%);
    }
    .version-badge {
      display: inline-flex; align-items: center; gap: 6px;
      background: rgba(29, 78, 216, 0.28); border: 1px solid rgba(56, 189, 248, 0.45);
      color: #bae6fd; font-size: 12px; font-weight: 800; padding: 5px 14px; border-radius: 999px;
      margin-bottom: 6px; position: relative;
    }
    .hero h1 { margin: 8px 0 6px; font-size: 31px; font-weight: 900; letter-spacing: 0.5px; color: #ffffff; position: relative; }
    .hero p { margin: 0 0 16px; color: var(--muted); font-size: 14px; position: relative; }

    .owners-grid {
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px;
      margin-bottom: 16px; position: relative;
    }
    .owner-box {
      background: linear-gradient(180deg, rgba(6, 17, 39, 0.95), rgba(4, 11, 26, 0.98));
      border: 1px solid rgba(56, 189, 248, 0.35);
      border-radius: 16px; padding: 13px 10px;
    }
    .owner-box .lbl { color: #7dd3fc; font-size: 12px; font-weight: 800; margin-bottom: 5px; }
    .owner-box .val { font-size: 15px; font-weight: 900; line-height: 1.45; color: #f8fafc; }

    .stack { display: flex; flex-direction: column; gap: 10px; position: relative; }
    .btn {
      width: 100%; border: none; border-radius: 14px; padding: 13px 14px;
      font-family: inherit; font-weight: 800; cursor: pointer; text-decoration: none;
      display: inline-flex; justify-content: center; align-items: center; gap: 8px;
      position: relative; overflow: hidden; transition: transform 0.16s ease, filter 0.16s ease;
    }
    .btn:hover { transform: translateY(-1px); filter: brightness(1.06); }
    .btn-blue {
      background: linear-gradient(135deg, #0284c7 0%, #1d4ed8 55%, #1e3a8a 100%);
      color: #fff; box-shadow: 0 8px 22px rgba(29, 78, 216, 0.45);
    }
    .btn-blue::after {
      content: ""; position: absolute; top: 0; bottom: 0; width: 45%;
      background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.25), transparent);
      animation: shimmerSweep 3.8s ease-in-out infinite;
    }
    .btn-dark { background: var(--card-2); color: var(--text); border: 1px solid var(--line); }
    .btn-red { background: rgba(239,68,68,.18); color: #fecaca; border: 1px solid rgba(239,68,68,.45); }

    .section-title { text-align: center; font-size: 19px; font-weight: 900; margin: 0 0 12px; color: #e0f2fe; }
    .feat {
      background: linear-gradient(180deg, rgba(7, 19, 44, 0.95), rgba(4, 11, 26, 0.98));
      border: 1px solid rgba(56, 189, 248, 0.26); border-radius: 16px;
      padding: 14px; text-align: center; margin-bottom: 10px;
    }
    .feat .k { color: #38bdf8; font-size: 22px; font-weight: 900; }
    .feat .t { font-weight: 800; margin-top: 3px; color: #f8fafc; }
    .feat .d { color: var(--muted); font-size: 13px; margin-top: 2px; }

    .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    .tile {
      background: #080f1d; border: 1px solid var(--line); border-radius: 14px;
      padding: 14px 10px; color: var(--text); font-family: inherit; font-weight: 800;
      cursor: pointer; display: flex; flex-direction: column; align-items: center; gap: 6px;
      text-align: center; min-width: 0;
    }
    .tile:hover { border-color: var(--blue-2); background: var(--card-2); }
    .tile .ico { font-size: 20px; }
    .tile .lbl { font-size: 13px; }

    .drawer-backdrop { position: fixed; inset: 0; background: rgba(1, 6, 18, 0.72); backdrop-filter: blur(4px); z-index: 40; display: none; }
    .drawer {
      position: fixed; top: 0; right: 0; width: min(340px, 88vw); height: 100dvh;
      background: linear-gradient(180deg, #091836 0%, #040c1d 100%);
      border-left: 1px solid var(--line); z-index: 50;
      padding: 14px; overflow-y: auto; transform: translateX(100%); transition: transform .22s ease;
    }
    .drawer.open { transform: translateX(0); }
    .drawer-backdrop.open { display: block; }
    .group-lbl { color: #7dd3fc; font-weight: 800; font-size: 13px; margin: 14px 0 8px; }
    .cmd-item {
      width: 100%; display: flex; justify-content: space-between; align-items: center;
      background: #061229; border: 1px solid var(--line); border-radius: 12px;
      padding: 11px 12px; color: var(--text); font-family: inherit; font-weight: 700; cursor: pointer;
    }
    .sub-card {
      background: #080f1d; border: 1px solid var(--line); border-radius: 14px;
      padding: 12px; margin-bottom: 12px;
    }
    .sub-title { font-weight: 800; font-size: 15px; color: #fbbf24; margin-bottom: 10px; }
    .field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 10px; }
    label { font-size: 13px; color: var(--muted); }
    .req { color: #f87171; font-weight: 700; }
    .opt { color: var(--muted); font-size: 12px; }
    input, select, textarea {
      width: 100%; max-width: 100%; background: #0d1729; color: var(--text); border: 1px solid var(--line);
      border-radius: 11px; padding: 10px 12px; font-family: inherit;
    }
    textarea { min-height: 82px; resize: vertical; }
    .picker-box {
      background: #0d1729; border: 1px solid var(--line); border-radius: 11px;
      padding: 6px; max-height: 220px; overflow-y: auto; display: flex; flex-direction: column; gap: 4px;
    }
    .picker-opt {
      width: 100%; text-align: right; background: #080f1d; color: var(--text);
      border: 1px solid rgba(96,165,250,.15); border-radius: 8px; padding: 9px 10px;
      font-family: inherit; font-size: 13px; cursor: pointer;
    }
    .picker-opt.selected {
      background: rgba(37,99,235,.28); border-color: #60a5fa; color: #fff; font-weight: 800;
    }
    .note { font-size: 12px; color: #fbbf24; margin-bottom: 10px; }
    .msg { font-size: 13px; margin-top: 8px; min-height: 18px; line-height: 1.5; }
    .ok { color: var(--ok); }
    .err { color: var(--err); }
    .wait { color: #93c5fd; }
    .hidden { display: none; }
    .reply-row {
      display: flex; justify-content: space-between; align-items: center; gap: 8px;
      background: #0d1729; border: 1px solid var(--line); border-radius: 10px;
      padding: 9px 10px; margin-bottom: 8px; font-size: 13px;
    }
    .fb-entry {
      background: #0d1729; border: 1px solid var(--line); border-radius: 10px;
      padding: 10px; margin-bottom: 8px; font-size: 13px;
    }
    .fb-meta { color: var(--muted); font-size: 11px; margin-top: 4px; }
    table { width: 100%; border-collapse: collapse; font-size: 12px; }
    th, td { padding: 8px 6px; border-bottom: 1px solid var(--line); text-align: right; }
  </style>
</head>
<body>
  <div id="backdrop" class="drawer-backdrop"></div>
  <aside id="drawer" class="drawer">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
      <strong>القائمة الجانبية</strong>
      <button id="closeDrawer" class="icon-btn" type="button">إغلاق ✕</button>
    </div>
    <button class="cmd-item" id="drawerHome" type="button" style="margin-bottom:10px;"><span>🏠 البداية / الأوامر</span><span>←</span></button>
    <div class="stack" id="drawerCmds"></div>
    <div class="group-lbl">الدعم والتقييم</div>
    <div class="stack">
      <button class="cmd-item" data-fb="rating" type="button"><span>⭐ تقييم البوت</span><span>←</span></button>
      <button class="cmd-item" data-fb="issue" type="button"><span>⚠️ شكوى</span><span>←</span></button>
      <button class="cmd-item" data-fb="suggestion" type="button"><span>💡 اقتراح</span><span>←</span></button>
    </div>
    <div id="adminMenu" class="hidden">
      <div class="group-lbl">قائمة الملاك 👑</div>
      <div class="stack">
        <button class="cmd-item" data-admin="stats" type="button"><span>📊 إحصائيات البوت</span><span>←</span></button>
        <button class="cmd-item" data-admin="users" type="button"><span>👥 الأعضاء المسجلين</span><span>←</span></button>
        <button class="cmd-item" data-admin="feedback_all" type="button"><span>🗂️ سجل التقييمات و المشاكل و الاقتراحات</span><span>←</span></button>
        <button class="cmd-item" data-admin="logs" type="button"><span>📁 السجل</span><span>←</span></button>
      </div>
    </div>
    <button id="logoutBtn" class="btn btn-red hidden" type="button" style="margin-top:14px;">خروج</button>
  </aside>

  <div class="app">
    <div class="topbar">
      <div style="min-width:0;">
        <div class="brand-mini">ORINA BOT <span class="anim-emoji">🤖</span></div>
        <div id="sessionText" class="sub-mini">متصل وجاهز ⚡</div>
      </div>
      <div style="display:flex;gap:8px;">
        <button id="homeBtn" class="icon-btn" type="button">🏠</button>
        <button id="menuBtn" class="icon-btn" type="button">☰</button>
      </div>
    </div>

    <div id="loginView">
      <div class="card hero">
        <div class="version-badge">الإصدار <span class="anim-emoji">🤖</span> 1.4</div>
        <div style="font-size:46px;position:relative;"><span class="anim-emoji">🤖</span></div>
        <h1>ORINA BOT</h1>
        <p>البداية — وش تنتظر دخل البوت أولاه <span class="anim-emoji-delay">🔥</span></p>
        <div class="owners-grid">
          <div class="owner-box">
            <div class="lbl">مالك البوت <span class="anim-emoji">👑</span></div>
            <div class="val">ابـو سـعـد</div>
          </div>
          <div class="owner-box">
            <div class="lbl">المطور <span class="anim-emoji-delay">🤖</span></div>
            <div class="val">بدبد قائد الشله المدرسيه <span class="anim-emoji">😎</span></div>
          </div>
        </div>
        <div class="stack">
          <a id="loginDiscordBtn" class="btn btn-blue" href="/auth/discord/login">تسجيل الدخول عبر Discord 🔐</a>
          <a id="inviteBotLink" class="btn btn-dark" href="https://discord.com/oauth2/authorize" target="_blank" rel="noreferrer">اضافه البوت 🤖</a>
        </div>
      </div>

      <div class="card">
        <h2 class="section-title">وش يميز اوريـنـا <span class="anim-emoji">🤖</span></h2>
        <p style="text-align:center;color:var(--muted);margin:0 0 12px;font-size:13px;">مميزات البوت وأوامره الفخمة <span class="anim-emoji-delay">🔥</span></p>
        <div class="feat"><div class="k">24/7</div><div class="t">خدمه البوت 24 ساعه <span class="anim-emoji">⏰</span></div><div class="d">استقرار مستمر بدون توقف ومزامنة فورية</div></div>
        <div class="feat"><div class="k">1 ث</div><div class="t">استجابه الاوامر <span class="anim-emoji-delay">⚡</span></div><div class="d">تنفيذ فوري للأوامر والبانلات والردود التلقائية</div></div>
        <div class="feat"><div class="k">10+</div><div class="t">أنظمة متكاملة <span class="anim-emoji">🛡️</span></div><div class="d">تفعيل، هوية، ترحيب، تكت، بنك، داخلية، جوال، وإعلانات</div></div>
      </div>
    </div>

    <div id="dashboardView" class="card hidden">
      <h2 class="section-title">أوامر البوت كلها تحت بالترتيب 🔥</h2>
      <div id="cmdGrid" class="grid-2"></div>
    </div>

    <div id="cmdView" class="card hidden">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;">
        <h2 id="cmdTitle" class="section-title" style="margin:0;">إعداد الأمر</h2>
        <button id="refreshResBtn" class="icon-btn" type="button">تحديث 🔄</button>
      </div>
      <div id="guildNote" class="note hidden"></div>
      <div class="field">
        <label>السيرفر <span class="req">الزامي</span></label>
        <select id="cfgGuildSelect"></select>
        <a id="reloginGuildBtn" class="btn btn-dark hidden" href="/auth/discord/login" style="margin-top:6px;">إعادة تسجيل الدخول لتحديث السيرفرات 🔄</a>
      </div>
      <div id="dynamicFields"></div>
      <div id="cmdMsg" class="msg"></div>
      <button id="retryQueueBtn" class="btn btn-dark hidden" type="button" style="margin-top:8px;">إعادة إرسال الأمر للطابور 🔁</button>
    </div>

    <div id="feedbackView" class="card hidden">
      <h2 id="fbTitle" class="section-title">تقييم البوت</h2>
      <input type="hidden" id="fbKind" value="rating" />
      <div id="fbRatingWrap" class="field">
        <label>التقييم (1 - 5)</label>
        <select id="fbRating">
          <option value="5">5 ⭐</option><option value="4">4 ⭐</option><option value="3">3 ⭐</option><option value="2">2 ⭐</option><option value="1">1 ⭐</option>
        </select>
      </div>
      <div class="field">
        <label id="fbMessageLabel">الرسالة</label>
        <textarea id="fbMessage" placeholder="اكتب هنا..."></textarea>
      </div>
      <button id="sendFbBtn" class="btn btn-blue" type="button">إرسال</button>
      <div id="fbMsg" class="msg"></div>
    </div>

    <div id="adminView" class="card hidden">
      <h2 id="adminTitle" class="section-title">لوحة الملاك 👑</h2>
      <div id="statsBox" class="hidden"></div>
      <div id="feedbackAllBox" class="hidden"></div>
      <div id="tableBox" style="overflow-x:auto;margin-top:10px;"></div>
    </div>
  </div>

  <script>
    const COMMANDS = [
      { id: "verify", num: 1, title: "التفعيل", icon: "✅" },
      { id: "auto_id", num: 2, title: "الهوية التلقائية", icon: "🪪" },
      { id: "welcome", num: 3, title: "الترحيب", icon: "🛬" },
      { id: "optional_roles", num: 4, title: "الرتب الاختيارية", icon: "🗂️" },
      { id: "tickets", num: 5, title: "التكت", icon: "🎫" },
      { id: "bank", num: 6, title: "البنك", icon: "🏦" },
      { id: "interior", num: 7, title: "شؤون الداخلية", icon: "👮" },
      { id: "phone", num: 8, title: "الجوال", icon: "📱" },
      { id: "auto_reply", num: 9, title: "الرد التلقائي", icon: "💬" },
      { id: "broadcast", num: 10, title: "انشر إعلانك", icon: "📣" },
    ];

    const $ = (id) => document.getElementById(id);
    let auth = { authenticated: false, is_admin: false };
    let activeCmd = null;
    let guildsCache = [];
    let resCache = { categories: [], channels: [], roles: [] };
    let currentConfig = {};
    let pollTimer = null;
    let pollInFlight = false;
    let lastDispatch = null;

    function stopPolling() {
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
      pollInFlight = false;
    }

    function openDrawer(open) {
      $("drawer").classList.toggle("open", open);
      $("backdrop").classList.toggle("open", open);
    }
    $("menuBtn").onclick = () => openDrawer(true);
    $("closeDrawer").onclick = () => openDrawer(false);
    $("backdrop").onclick = () => openDrawer(false);

    function showView(name) {
      for (const id of ["loginView", "dashboardView", "cmdView", "feedbackView", "adminView"]) {
        $(id).classList.add("hidden");
      }
      $(name).classList.remove("hidden");
      openDrawer(false);
      if (name !== "cmdView") stopPolling();
    }

    $("homeBtn").onclick = () => showView(auth.authenticated ? "dashboardView" : "loginView");
    $("drawerHome").onclick = () => showView(auth.authenticated ? "dashboardView" : "loginView");
    $("logoutBtn").onclick = async () => {
      stopPolling();
      const res = await fetch("/auth/logout", { method: "POST", credentials: "include" });
      if (res.ok) await init();
    };

    function renderCommands() {
      $("cmdGrid").innerHTML = COMMANDS.map((c) => `
        <button class="tile" data-cmd="${c.id}" type="button">
          <span class="ico">${c.icon}</span>
          <span class="lbl">${c.num}. ${c.title}</span>
        </button>
      `).join("");
      $("drawerCmds").innerHTML = COMMANDS.map((c) => `
        <button class="cmd-item" data-cmd="${c.id}" type="button">
          <span>${c.num}. ${c.icon} ${c.title}</span><span>←</span>
        </button>
      `).join("");
      document.querySelectorAll("[data-cmd]").forEach((btn) => {
        btn.onclick = () => {
          const cmd = COMMANDS.find((x) => x.id === btn.dataset.cmd);
          if (cmd) openCommand(cmd);
        };
      });
    }

    function esc(s) {
      return String(s ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll('"', "&quot;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;");
    }

    function pickerHtml(key, label, placeholder, tag, items, selected) {
      const selVal = String(selected || "");
      const found = (items || []).find((it) => String(it.id) === selVal);
      const badge = found ? found.name : placeholder;
      const list = (items && items.length)
        ? items.map((it) => `
            <button class="picker-opt ${String(it.id) === selVal ? "selected" : ""}" type="button"
              data-pick-key="${key}" data-pick-val="${esc(it.id)}" data-pick-name="${esc(it.name)}">${esc(it.name)}</button>
          `).join("")
        : `<div style="color:var(--muted);font-size:12px;padding:6px;">لا توجد عناصر — تأكد من إضافة البوت للسيرفر وضبط التوكن في متغيرات البيئة ثم اضغط تحديث 🔄</div>`;
      return `
        <div class="field">
          <label>${label} ${tag}</label>
          <input type="hidden" data-k="${key}" value="${esc(selVal)}" />
          <button class="btn btn-dark" type="button" data-toggle-picker="${key}" style="justify-content:space-between;">
            <span data-picker-label="${key}">${esc(badge)}</span>
            <span>▼</span>
          </button>
          <div class="picker-box hidden" id="picker_${key}">
            <button class="picker-opt ${selVal === "" ? "selected" : ""}" type="button" data-pick-key="${key}" data-pick-val="" data-pick-name="${esc(placeholder)}">${esc(placeholder)}</button>
            ${list}
          </div>
        </div>`;
    }

    function chField(key, label, tag, val) { return pickerHtml(key, label, "تحديد الروم", tag, resCache.channels, val); }
    function catField(key, label, tag, val) { return pickerHtml(key, label, "تحديد الكتاقوري", tag, resCache.categories, val); }
    function roleField(key, label, tag, val) { return pickerHtml(key, label, "تحديد الرتبه", tag, resCache.roles, val); }
    function txtField(key, label, placeholder, tag, val) {
      return `<div class="field"><label>${label} ${tag}</label><input data-k="${key}" value="${esc(val || "")}" placeholder="${esc(placeholder)}" /></div>`;
    }

    function bindPickers(container) {
      container.querySelectorAll("[data-toggle-picker]").forEach((btn) => {
        btn.onclick = () => {
          const key = btn.dataset.togglePicker;
          const box = document.getElementById(`picker_${key}`);
          if (!box) return;
          const willOpen = box.classList.contains("hidden");
          container.querySelectorAll(".picker-box").forEach((b) => b.classList.add("hidden"));
          if (willOpen) box.classList.remove("hidden");
        };
      });
      container.querySelectorAll("[data-pick-val]").forEach((opt) => {
        opt.onclick = () => {
          const key = opt.dataset.pickKey;
          const val = opt.dataset.pickVal;
          const name = opt.dataset.pickName;
          const hid = container.querySelector(`input[type="hidden"][data-k="${key}"]`);
          const lbl = container.querySelector(`[data-picker-label="${key}"]`);
          const box = document.getElementById(`picker_${key}`);
          if (hid) hid.value = val;
          if (lbl) lbl.textContent = name;
          if (box) {
            box.querySelectorAll("[data-pick-val]").forEach((o) => o.classList.toggle("selected", o === opt));
            box.classList.add("hidden");
          }
          currentConfig[key] = val;
        };
      });
    }

    function buildCommandForm(cmdId, cfg) {
      const box = $("dynamicFields");
      if (cmdId === "verify") {
        box.innerHTML = `
          <div class="sub-card">
            <div class="sub-title">التفعيل ✅</div>
            ${chField("panel_channel", "حدد الروم الذي سينرسل إليه البانل", '<span class="req">الزامي</span>', cfg.panel_channel)}
            ${roleField("auto_role", "حدد الرتبه التلقائيه", '<span class="req">الزامي</span>', cfg.auto_role)}
            <button class="btn btn-blue" data-action="send_panel" data-ch="panel_channel" type="button">ارسال البانل</button>
          </div>`;
      } else if (cmdId === "auto_id") {
        box.innerHTML = `
          <div class="sub-card">
            <div class="sub-title">الهوية التلقائية 🪪</div>
            ${chField("verify_channel", "تحديد الروم الذي سيتم التحقق من الهويات", '<span class="req">الزامي</span>', cfg.verify_channel)}
            ${txtField("id_start", "كتابه بدايه الهويات 🪪", "مثل : 1000", '<span class="req">الزامي</span>', cfg.id_start)}
            ${txtField("id_prefix", "اختصار الهوية (مثل OR أو SH)", "اختياري", '<span class="opt">اختياري</span>', cfg.id_prefix)}
            ${roleField("role_1", "تحديد الرتبه التلقائيه 🪪 — رتبه 1", '<span class="req">الزامي</span>', cfg.role_1)}
            ${roleField("role_2", "تحديد رتبه 2", '<span class="opt">اختياري</span>', cfg.role_2)}
            ${roleField("role_3", "تحديد رتبه 3", '<span class="opt">اختياري</span>', cfg.role_3)}
            ${roleField("role_4", "تحديد رتبه 4", '<span class="opt">اختياري</span>', cfg.role_4)}
            ${roleField("role_5", "تحديد رتبه 5", '<span class="opt">اختياري</span>', cfg.role_5)}
            <button class="btn btn-blue" data-action="send_command" data-ch="verify_channel" type="button">ارسال الأمر 🤖</button>
          </div>`;
      } else if (cmdId === "welcome") {
        box.innerHTML = `
          <div class="sub-card">
            <div class="sub-title">الترحيب 🛬</div>
            ${chField("welcome_channel", "تحديد روم ارسال الترحيب 🛬", '<span class="req">الزامي</span>', cfg.welcome_channel)}
            ${txtField("welcome_title", "عنوان الترحيب", "أهلاً بك في {server} 🎉", '<span class="opt">اختياري</span>', cfg.welcome_title)}
            ${txtField("welcome_text", "كتابه نص الترحيب 🛬", "حياك الله {user}", '<span class="req">الزامي</span>', cfg.welcome_text)}
            ${roleField("welcome_role", "تحديد رتبه تلقائيه للترحيب 🛬", '<span class="opt">اختياري</span>', cfg.welcome_role)}
            ${txtField("welcome_image", "رابط صوره مع الترحيب 🛬", "https://...", '<span class="opt">اختياري</span>', cfg.welcome_image)}
            <button class="btn btn-blue" data-action="send_command" data-ch="welcome_channel" type="button">ارسال الأمر 🤖</button>
          </div>`;
      } else if (cmdId === "optional_roles") {
        let rolesHtml = "";
        for (let i = 1; i <= 8; i++) {
          rolesHtml += roleField(`opt_role_${i}`, `تحديد الرتبه ${i}`, i === 1 ? '<span class="req">الزامي</span>' : '<span class="opt">اختياري</span>', cfg[`opt_role_${i}`]);
        }
        box.innerHTML = `
          <div class="sub-card">
            <div class="sub-title">الرتب الاختيارية 🗂️</div>
            ${chField("panel_channel", "تحديد روم ارسال البانل 🗂️", '<span class="req">الزامي</span>', cfg.panel_channel)}
            ${rolesHtml}
            <button class="btn btn-blue" data-action="send_panel" data-ch="panel_channel" type="button">ارسال البانل 🤖</button>
          </div>`;
      } else if (cmdId === "tickets") {
        let secs = "";
        for (let i = 1; i <= 6; i++) {
          const tag = i === 1 ? '<span class="req">الزامي</span>' : '<span class="opt">اختياري</span>';
          secs += `
            <div class="grid-2">
              ${txtField(`sec_${i}`, `القسم ${i}`, "اسم القسم", tag, cfg[`sec_${i}`])}
              ${txtField(`emoji_${i}`, "الايموجي", "🎫", '<span class="opt">اختياري</span>', cfg[`emoji_${i}`])}
            </div>`;
        }
        box.innerHTML = `
          <div class="sub-card">
            <div class="sub-title">التكت 🎫</div>
            ${chField("panel_channel", "تحديد روم ارسال البانل 🎫", '<span class="req">الزامي</span>', cfg.panel_channel)}
            ${catField("ticket_category", "تحديد كتقوري التكت 🎫", '<span class="req">الزامي</span>', cfg.ticket_category)}
            ${roleField("staff_role", "تحديد رتبه اداره التكت 🎫", '<span class="req">الزامي</span>', cfg.staff_role)}
            ${chField("log_channel", "تحديد روم لوق التكت 🎫", '<span class="req">الزامي</span>', cfg.log_channel)}
            ${txtField("welcome_msg", "كتابه رساله ترحيب التكت 🎫", "اكتب طلبك بوضوح...", '<span class="opt">اختياري</span>', cfg.welcome_msg)}
            ${secs}
            <button class="btn btn-blue" data-action="send_panel" data-ch="panel_channel" type="button">ارسال البانل 🤖</button>
          </div>`;
      } else if (cmdId === "bank") {
        box.innerHTML = `
          <div class="sub-card">
            <div class="sub-title">خدمات المواطنين الراجحي 🏦</div>
            ${chField("panel_channel", "تحديد روم ارسال البانل 🏦", '<span class="req">الزامي</span>', cfg.panel_channel)}
            ${chField("loan_channel", "تحديد روم استلام القروض 🏦", '<span class="req">الزامي</span>', cfg.loan_channel)}
            ${chField("log_channel", "تحديد روم لوق البنك 🏦", '<span class="req">الزامي</span>', cfg.log_channel)}
            ${roleField("bank_role_1", "رتبة إدارة البنك 1", '<span class="req">الزامي</span>', cfg.bank_role_1)}
            ${roleField("bank_role_2", "رتبة إدارة البنك 2", '<span class="opt">اختياري</span>', cfg.bank_role_2)}
            ${roleField("bank_role_3", "رتبة إدارة البنك 3", '<span class="opt">اختياري</span>', cfg.bank_role_3)}
            ${roleField("bank_role_4", "رتبة إدارة البنك 4", '<span class="opt">اختياري</span>', cfg.bank_role_4)}
            <button class="btn btn-blue" data-action="send_panel" data-ch="panel_channel" type="button">ارسال بانل البنك</button>
          </div>
          <div class="sub-card">
            <div class="sub-title">خدمات اداره البنك 🏦</div>
            ${chField("admin_panel_channel", "تحديد روم ارسال بانل الإدارة 🏦", '<span class="req">الزامي</span>', cfg.admin_panel_channel)}
            <button class="btn btn-blue" data-action="send_bank_admin" data-ch="admin_panel_channel" type="button">ارسال بانل الإدارة</button>
          </div>`;
      } else if (cmdId === "interior") {
        const count = Number(cfg.extra_roles_count || 1);
        let extraRows = "";
        for (let i = 2; i <= 6; i++) {
          const shown = i <= count;
          extraRows += `
            <div id="extraRoleWrap_${i}" class="${shown ? "" : "hidden"}">
              ${roleField(`fine_role_${i}`, `الرتبه ${i}`, '<span class="opt">اختياري</span>', cfg[`fine_role_${i}`])}
              ${i < 6 ? `<button class="btn btn-dark" data-add-role="${i + 1}" type="button" style="margin-bottom:10px;">اضافه رتبه +</button>` : ""}
            </div>`;
        }
        box.innerHTML = `
          <div class="sub-card">
            <div class="sub-title">رصد المخالفات 👮</div>
            ${chField("fine_channel", "تحديد روم ارسال بانل الرصد 👮", '<span class="req">الزامي</span>', cfg.fine_channel)}
            ${chField("violation_log_channel", "روم لوق المخالفات", '<span class="req">الزامي</span>', cfg.violation_log_channel)}
            ${chField("objection_channel", "روم استقبال الاعتراضات", '<span class="req">الزامي</span>', cfg.objection_channel)}
            ${roleField("fine_role_1", "تحديد رتبه رصد المخالفات 1", '<span class="req">الزامي</span>', cfg.fine_role_1)}
            ${count < 2 ? `<button class="btn btn-dark" data-add-role="2" type="button" style="margin-bottom:10px;">اضافه رتبه +</button>` : ""}
            ${extraRows}
            <button class="btn btn-blue" data-action="send_violation" data-ch="fine_channel" type="button">ارسال بانل المخالفات 🤖</button>
          </div>
          <div class="sub-card">
            <div class="sub-title">سداد المخالفات للمواطنين 👮</div>
            ${chField("pay_channel", "تحديد روم ارسال بانل السداد 👮", '<span class="req">الزامي</span>', cfg.pay_channel)}
            <button class="btn btn-blue" data-action="send_payment" data-ch="pay_channel" type="button">ارسال بانل السداد 🤖</button>
          </div>`;
        box.querySelectorAll("[data-add-role]").forEach((btn) => {
          btn.onclick = () => {
            const nextIdx = Number(btn.dataset.addRole);
            const wrap = document.getElementById(`extraRoleWrap_${nextIdx}`);
            if (wrap) wrap.classList.remove("hidden");
            btn.classList.add("hidden");
            currentConfig.extra_roles_count = Math.max(Number(currentConfig.extra_roles_count || 1), nextIdx);
          };
        });
      } else if (cmdId === "phone") {
        box.innerHTML = `
          <div class="sub-card">
            <div class="sub-title">خدمات الجوال 📱</div>
            ${chField("phone_channel", "تحديد روم ارسال البانل 📱", '<span class="req">الزامي</span>', cfg.phone_channel)}
            ${chField("sms_log_channel", "روم لوق الرسائل النصية (SMS)", '<span class="opt">اختياري</span>', cfg.sms_log_channel)}
            <button class="btn btn-blue" data-action="send_command" data-ch="phone_channel" type="button">ارسال الأمر 🤖</button>
          </div>`;
      } else if (cmdId === "auto_reply") {
        box.innerHTML = `
          <div class="sub-card">
            <div class="sub-title">اضافه رد تلقائي 💬</div>
            ${txtField("ar_trigger", "كتابه الاختصار التلقائي 💬", "يرجى كتابه الاختصار", '<span class="req">الزامي</span>', cfg.ar_trigger)}
            ${txtField("ar_reply", "كتابه رد البوت 💬", "رد البوت التلقائي", '<span class="req">الزامي</span>', cfg.ar_reply)}
            ${roleField("ar_role", "تحديد الرتبه التي يستجيب لها البوت 💬", '<span class="req">الزامي</span>', cfg.ar_role)}
            <button class="btn btn-blue" id="addReplyBtn" type="button">تأكيد اضافه رد تلقائي 💬</button>
          </div>
          <div class="sub-card">
            <div class="sub-title">حذف رد تلقائي 💬</div>
            <div class="field"><label>قائمه الردود التلقائيه</label><div id="repliesList">جارٍ التحميل...</div></div>
          </div>`;
        $("addReplyBtn").onclick = addAutoReply;
        loadAutoReplies();
      } else if (cmdId === "broadcast") {
        box.innerHTML = `
          <div class="sub-card">
            <div class="sub-title">انشر إعلانك 📣</div>
            ${chField("panel_channel", "تحديد روم ارسال البانل 📣", '<span class="req">الزامي</span>', cfg.panel_channel)}
            ${chField("ads_channel", "تحديد روم ارسال الاعلانات 📣", '<span class="req">الزامي</span>', cfg.ads_channel)}
            <button class="btn btn-blue" data-action="confirm_broadcast" data-ch="panel_channel" type="button">تأكيد الأمر 🤖</button>
          </div>`;
      }

      bindPickers(box);
      box.querySelectorAll("[data-action]").forEach((btn) => {
        btn.onclick = () => dispatchAction(btn.dataset.action, btn.dataset.ch);
      });
    }

    function collectFormConfig() {
      const cfg = { ...currentConfig };
      document.querySelectorAll("#dynamicFields [data-k]").forEach((el) => {
        cfg[el.dataset.k] = el.value.trim();
      });
      currentConfig = cfg;
      return cfg;
    }

    function setCmdMsg(text, mode = "ok") {
      $("cmdMsg").textContent = text;
      $("cmdMsg").className = "msg " + mode;
    }

    async function pollQueueStatus(queueId, attempts = 0) {
      stopPolling();
      const check = async () => {
        if (pollInFlight) return false;
        pollInFlight = true;
        attempts += 1;
        try {
          const r = await fetch(`/api/bot/queue/status/${queueId}`, { credentials: "include" });
          if (!r.ok) return false;
          const d = await r.json();
          if (d.status === "done") {
            $("retryQueueBtn").classList.add("hidden");
            setCmdMsg(`تم تنفيذ الأمر (#${queueId}) بواسطة bot.py بنجاح ✅`, "ok");
            return true;
          }
          if (d.status === "failed") {
            $("retryQueueBtn").classList.remove("hidden");
            setCmdMsg(`فشل تنفيذ الأمر (#${queueId}): ${d.error_message || "خطأ غير معروف"} ❌`, "err");
            return true;
          }
          if (d.status === "processing") {
            setCmdMsg(`البوت جاري تنفيذ الأمر (#${queueId}) الآن... ⚙️`, "wait");
          } else if (attempts >= 8) {
            $("retryQueueBtn").classList.remove("hidden");
            setCmdMsg(`الأمر (#${queueId}) لا يزال معلقاً — تأكد أن bot.py شغال على الاستضافة ⏳`, "err");
            return true;
          }
        } catch {}
        finally {
          pollInFlight = false;
        }
        return false;
      };
      if (await check()) return;
      pollTimer = setInterval(async () => {
        if (await check()) stopPolling();
      }, 2500);
    }

    async function dispatchAction(action, chKey, overrideCfg = null) {
      const guildId = $("cfgGuildSelect").value;
      if (!guildId) return setCmdMsg("اختر السيرفر أولاً", "err");
      const cfg = overrideCfg || collectFormConfig();
      const targetCh = (chKey && cfg[chKey]) ? cfg[chKey] : (cfg.panel_channel || "");
      lastDispatch = { action, chKey, cfg: { ...cfg } };
      $("retryQueueBtn").classList.add("hidden");

      const res = await fetch(`/api/commands/${activeCmd.id}/dispatch`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          guild_id: guildId,
          action,
          target_channel_id: String(targetCh || ""),
          title: `${activeCmd.icon} ${activeCmd.title}`,
          message: cfg.welcome_text || cfg.welcome_msg || "",
          config: cfg,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setCmdMsg(`تم إرسال الأمر لطابور البوت (#${data.queue_id}) — بانتظار استجابة bot.py... ⏳`, "wait");
        pollQueueStatus(data.queue_id);
      } else {
        setCmdMsg(data.detail || "فشل التنفيذ", "err");
      }
    }

    $("retryQueueBtn").onclick = () => {
      if (lastDispatch) dispatchAction(lastDispatch.action, lastDispatch.chKey, lastDispatch.cfg);
    };

    async function loadAutoReplies() {
      const guildId = $("cfgGuildSelect").value;
      const wrap = $("repliesList");
      if (!wrap || !guildId) return;
      const res = await fetch(`/api/auto-replies?guild_id=${encodeURIComponent(guildId)}`, { credentials: "include" });
      if (!res.ok) return;
      const data = await res.json();
      const items = data.items || [];
      if (!items.length) {
        wrap.innerHTML = `<div style="color:var(--muted);font-size:12px;">لا توجد ردود تلقائية مضافة</div>`;
        return;
      }
      wrap.innerHTML = items.map((it) => `
        <div class="reply-row">
          <div><strong>الرد:</strong> ${esc(it.trigger_text)} ← ${esc(it.reply_text)}</div>
          <button class="icon-btn" data-del-reply="${esc(it.id)}" type="button">حذف 🗑️</button>
        </div>
      `).join("");
      wrap.querySelectorAll("[data-del-reply]").forEach((btn) => {
        btn.onclick = async () => {
          const r = await fetch(`/api/auto-replies/${encodeURIComponent(btn.dataset.delReply)}`, { method: "DELETE", credentials: "include" });
          if (r.ok) {
            setCmdMsg("تم تأكيد الحذف ومزامنته مع البوت ✅", "ok");
            await loadAutoReplies();
          } else {
            const err = await r.json().catch(() => ({}));
            setCmdMsg(err.detail || "تعذر حذف الرد", "err");
          }
        };
      });
    }

    async function addAutoReply() {
      const guildId = $("cfgGuildSelect").value;
      const cfg = collectFormConfig();
      const res = await fetch("/api/auto-replies", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          guild_id: guildId,
          trigger_text: cfg.ar_trigger || "",
          reply_text: cfg.ar_reply || "",
          role_id: cfg.ar_role || "",
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setCmdMsg("تم تأكيد إضافة الرد التلقائي ومزامنته مع البوت ✅", "ok");
        await loadAutoReplies();
      } else {
        setCmdMsg(data.detail || "أكمل الحقول الإلزامية", "err");
      }
    }

    async function loadGuilds() {
      const sel = $("cfgGuildSelect");
      const res = await fetch("/api/discord/guilds", { credentials: "include" });
      if (!res.ok) return;
      const data = await res.json();
      guildsCache = data.guilds || [];
      $("reloginGuildBtn").classList.toggle("hidden", !data.needs_relogin);
      if (!guildsCache.length) {
        sel.innerHTML = `<option value="">لا توجد سيرفرات مملوكة أو رتبة عالية</option>`;
        return;
      }
      sel.innerHTML = guildsCache.map((g) => {
        const tag = g.bot_present === false ? " (البوت غير مضاف)" : "";
        return `<option value="${esc(g.id)}">${esc(g.name)} — ${esc(g.role_label)}${tag}</option>`;
      }).join("");
    }

    async function loadResources(guildId, forceRefresh = false) {
      resCache = { categories: [], channels: [], roles: [] };
      if (!guildId) return;
      const q = forceRefresh ? "?refresh=1" : "";
      const res = await fetch(`/api/discord/guilds/${encodeURIComponent(guildId)}/resources${q}`, { credentials: "include" });
      if (!res.ok) return;
      const data = await res.json();
      resCache = {
        categories: data.categories || [],
        channels: data.channels || [],
        roles: data.roles || [],
      };
      if (data.error) {
        $("guildNote").textContent = data.error;
        $("guildNote").classList.remove("hidden");
      } else if (data.bot_configured === false) {
        $("guildNote").textContent = "توكن البوت غير مضبوط في متغيرات البيئة";
        $("guildNote").classList.remove("hidden");
      } else {
        $("guildNote").classList.add("hidden");
      }
    }

    async function loadActiveCommandData(forceRefresh = false) {
      if (!activeCmd) return;
      stopPolling();
      const guildId = $("cfgGuildSelect").value;
      if (!guildId) {
        buildCommandForm(activeCmd.id, {});
        return;
      }
      const [cfgRes, stRes] = await Promise.all([
        fetch(`/api/commands/${activeCmd.id}/config?guild_id=${encodeURIComponent(guildId)}`, { credentials: "include" }),
        fetch(`/api/commands/${activeCmd.id}/status?guild_id=${encodeURIComponent(guildId)}`, { credentials: "include" }),
        loadResources(guildId, forceRefresh),
      ]);
      currentConfig = cfgRes.ok ? ((await cfgRes.json()).config || {}) : {};
      buildCommandForm(activeCmd.id, currentConfig);
      if (stRes.ok) {
        const st = (await stRes.json()).latest;
        if (st && st.status === "failed" && st.error_message) {
          setCmdMsg(`فشل آخر تنفيذ من البوت: ${st.error_message}`, "err");
        } else if (st && st.status === "done") {
          setCmdMsg(`آخر تنفيذ من البوت تم بنجاح ✅`, "ok");
        } else if (st && st.status === "pending") {
          setCmdMsg(`آخر أمر (#${st.id}) بانتظار سحب bot.py ⏳`, "wait");
          pollQueueStatus(st.id);
        }
      }
    }

    $("cfgGuildSelect").onchange = () => loadActiveCommandData(true);
    $("refreshResBtn").onclick = () => loadActiveCommandData(true);

    async function openCommand(cmd) {
      if (!auth.authenticated) return showView("loginView");
      activeCmd = cmd;
      $("cmdTitle").textContent = `${cmd.num}. ${cmd.icon} ${cmd.title}`;
      $("retryQueueBtn").classList.add("hidden");
      setCmdMsg("", "ok");
      showView("cmdView");
      if (!guildsCache.length) await loadGuilds();
      await loadActiveCommandData(false);
    }

    document.querySelectorAll("[data-fb]").forEach((btn) => {
      btn.onclick = () => {
        const kind = btn.dataset.fb || "rating";
        $("fbKind").value = kind;
        $("fbRatingWrap").classList.toggle("hidden", kind !== "rating");
        if (kind === "rating") {
          $("fbTitle").textContent = "⭐ تقييم البوت";
          $("fbMessageLabel").textContent = "تقييم البوت";
        } else if (kind === "issue") {
          $("fbTitle").textContent = "⚠️ شكوى";
          $("fbMessageLabel").textContent = "شكوى";
        } else {
          $("fbTitle").textContent = "💡 اقتراح";
          $("fbMessageLabel").textContent = "اقتراح";
        }
        $("fbMsg").textContent = "";
        showView("feedbackView");
      };
    });

    $("sendFbBtn").onclick = async () => {
      const kind = $("fbKind").value;
      const res = await fetch("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ kind, rating: kind === "rating" ? Number($("fbRating").value) : null, message: $("fbMessage").value.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      $("fbMsg").textContent = res.ok ? "تم الإرسال ✅" : (data.detail || "تعذر الإرسال");
      $("fbMsg").className = "msg " + (res.ok ? "ok" : "err");
      if (res.ok) $("fbMessage").value = "";
    };

    function renderFeedbackSection(title, items, showRating) {
      if (!items || !items.length) {
        return `<div class="sub-card"><div class="sub-title">${title}</div><div style="color:var(--muted);font-size:12px;">لا يوجد سجلات</div></div>`;
      }
      return `<div class="sub-card"><div class="sub-title">${title} (${items.length})</div>${
        items.map((it) => `
          <div class="fb-entry">
            <div>${showRating ? `⭐ ${esc(it.rating || 5)}/5 — ` : ""}${esc(it.message)}</div>
            <div class="fb-meta">${esc(it.username || it.user_id)} • ${esc(String(it.created_at || "").slice(0, 19))}</div>
          </div>
        `).join("")
      }</div>`;
    }

    document.querySelectorAll("[data-admin]").forEach((btn) => {
      btn.onclick = async () => {
        const mode = btn.dataset.admin;
        showView("adminView");
        $("adminTitle").textContent = btn.textContent.replace("←", "").trim();
        $("statsBox").classList.toggle("hidden", mode !== "stats");
        $("feedbackAllBox").classList.toggle("hidden", mode !== "feedback_all");
        $("tableBox").innerHTML = "";
        if (mode === "stats") {
          const r = await fetch("/api/admin/stats", { credentials: "include" });
          if (r.ok) {
            const s = await r.json();
            $("statsBox").innerHTML = `<div class="tile"><div class="ico">${esc(s.users)}</div><div class="lbl">الأعضاء المسجلين</div></div>
              <div class="tile" style="margin-top:8px;"><div class="ico">${esc(s.configured_commands)}</div><div class="lbl">الأوامر المضبوطة</div></div>
              <div class="tile" style="margin-top:8px;"><div class="ico">${esc(s.dispatched)}</div><div class="lbl">العمليات المنفذة</div></div>`;
          }
        } else if (mode === "feedback_all") {
          const r = await fetch("/api/admin/feedback", { credentials: "include" });
          if (r.ok) {
            const d = await r.json();
            $("feedbackAllBox").innerHTML =
              renderFeedbackSection("⭐ التقييمات", d.ratings, true) +
              renderFeedbackSection("⚠️ المشاكل", d.issues, false) +
              renderFeedbackSection("💡 الاقتراحات", d.suggestions, false);
          }
        } else if (mode === "users") {
          const r = await fetch("/api/admin/users", { credentials: "include" });
          if (r.ok) {
            const d = await r.json();
            $("tableBox").innerHTML = `<table><thead><tr><th>المستخدم</th><th>ID</th></tr></thead><tbody>${
              (d.users || []).map((u) => `<tr><td>${esc(u.username || "-")}</td><td>${esc(u.user_id)}</td></tr>`).join("")
            }</tbody></table>`;
          }
        } else if (mode === "logs") {
          const r = await fetch("/api/admin/logs", { credentials: "include" });
          if (r.ok) {
            const d = await r.json();
            $("tableBox").innerHTML = `<table><thead><tr><th>الفاعل</th><th>الإجراء</th><th>التفاصيل</th></tr></thead><tbody>${
              (d.logs || []).map((l) => `<tr><td>${esc(l.actor_name)}</td><td>${esc(l.action)}</td><td>${esc(l.detail)}</td></tr>`).join("")
            }</tbody></table>`;
          }
        }
      };
    });

    async function init() {
      renderCommands();
      try {
        const meRes = await fetch("/auth/me", { credentials: "include" });
        auth = await meRes.json();
        if (auth.client_id) {
          $("inviteBotLink").href = `https://discord.com/oauth2/authorize?client_id=${encodeURIComponent(auth.client_id)}&scope=bot%20applications.commands&permissions=8`;
        }
      } catch {}
      if (auth.authenticated) {
        $("sessionText").textContent = `${auth.username} (${auth.user_id})`;
        $("adminMenu").classList.toggle("hidden", !auth.is_admin);
        $("logoutBtn").classList.remove("hidden");
        await loadGuilds();
        showView("dashboardView");
      } else {
        guildsCache = [];
        $("sessionText").textContent = "متصل وجاهز ⚡";
        $("adminMenu").classList.add("hidden");
        $("logoutBtn").classList.add("hidden");
        showView("loginView");
      }
    }
    init();
  </script>
</body>
</html>
