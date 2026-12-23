<!doctype html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>ORINA BOT</title>
  <style>
    :root{
      --bg:#061024;--side:#091733;--card:#0e2147;--inp:#07132a;--bd:#1e3f7a;
      --txt:#eff6ff;--mut:#93c5fd;--bl:#2563eb;--gold:#d4af37;--gold2:#facc15;
    }
    *{box-sizing:border-box}
    body{margin:0;font-family:system-ui,-apple-system,sans-serif;background:var(--bg);color:var(--txt);min-height:100vh}
    .spinner{width:38px;height:38px;border:4px solid rgba(212,175,55,.25);border-top-color:var(--gold2);border-radius:50%;animation:spin .8s linear infinite;margin:0 auto 12px}
    @keyframes spin{to{transform:rotate(360deg)}}
    .center-box{max-width:440px;margin:38px auto;padding:16px;text-align:center}
    .logo-wrap{width:116px;height:116px;margin:0 auto 16px;border-radius:26px;overflow:hidden;border:2px solid var(--gold);box-shadow:0 10px 30px rgba(212,175,55,.22)}
    .logo-wrap img{width:100%;height:100%;object-fit:cover;display:block}
    .card{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:16px;margin-bottom:12px}
    .gold-btn{
      display:block;width:100%;background:linear-gradient(135deg,var(--gold),var(--gold2));
      color:#111827;font-weight:800;text-decoration:none;border:0;border-radius:12px;
      padding:12px 16px;font-size:15px;cursor:pointer;margin-bottom:10px;
    }
    .features{margin-top:16px;line-height:2.1;color:var(--mut);font-size:13px}
    .layout{display:flex;min-height:100vh}
    .sidebar{width:250px;flex-shrink:0;background:var(--side);border-left:1px solid var(--bd);padding:12px 10px;position:sticky;top:0;height:100vh;overflow:auto}
    .nav-btn{width:100%;text-align:right;background:transparent;border:0;color:var(--txt);padding:9px 11px;border-radius:10px;cursor:pointer;font-size:13px;display:block;margin-bottom:3px}
    .nav-btn:hover{background:rgba(59,130,246,.18)}
    .nav-btn.active{background:var(--bl);font-weight:700}
    .main{flex:1;padding:14px;max-width:960px;width:100%}
    .topbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between;background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:10px 14px;margin-bottom:12px}
    .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:8px;margin-top:8px}
    input,select,textarea{width:100%;background:var(--inp);border:1px solid var(--bd);color:var(--txt);border-radius:10px;padding:9px 10px;font-size:13px}
    .btn{background:var(--bl);border:0;color:#fff;padding:9px 14px;border-radius:10px;font-weight:700;cursor:pointer;font-size:13px;text-decoration:none;display:inline-flex;align-items:center;gap:6px}
    .btn.sec{background:#173468}
    .muted{color:var(--mut);font-size:12px}
    .hidden{display:none}
    .menu-btn{display:none}
    .list-row{padding:8px 10px;border-bottom:1px solid var(--bd);display:flex;justify-content:space-between;gap:8px;font-size:12px}
    @media(max-width:820px){.menu-btn{display:inline-flex}.sidebar{position:fixed;right:-265px;z-index:40;transition:.2s}.sidebar.open{right:0}}
  </style>
</head>
<body>
  <div id="loaderScreen" class="center-box">
    <div class="spinner"></div>
    <div class="muted">جارٍ تحميل القائمة...</div>
  </div>

  <!-- شاشة البداية الإجبارية -->
  <div id="authScreen" class="center-box hidden">
    <div class="logo-wrap">
      <!-- شعار أورينا المرفق -->
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" width="116" height="116">
        <defs>
          <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#e5e7eb"/>
            <stop offset="50%" stop-color="#9ca3af"/>
            <stop offset="100%" stop-color="#4b5563"/>
          </linearGradient>
        </defs>
        <rect width="200" height="200" rx="40" fill="url(#g)"/>
        <text x="100" y="102" text-anchor="middle" font-family="Tahoma,sans-serif" font-size="44" font-weight="800" fill="#111827">اورينا</text>
        <path d="M100 124 v26 M88 134 q12 10 24 0 M72 156 q28-14 56 0" stroke="#111827" stroke-width="5" fill="none" stroke-linecap="round"/>
      </svg>
    </div>
    <div class="card">
      <a class="gold-btn" href="/auth/discord/login">تسجيل الدخول</a>
      <a id="inviteLink" class="gold-btn" target="_blank" rel="noopener">اضافه البوت</a>
      <div class="features">
        <div>لوحات تكت وهوية وترحيب وبنك وشؤون داخلية</div>
        <div>رد تلقائي مربوط برتبة وإزالة فورية</div>
        <div>إحصائيات حية وتغيير صورة البوت للبرايم</div>
      </div>
    </div>
  </div>

  <div id="appLayout" class="layout hidden">
    <aside id="sidebar" class="sidebar">
      <div style="padding:8px;border-bottom:1px solid var(--bd);margin-bottom:8px">
        <div style="font-weight:800">ORINA BOT</div>
        <div class="muted" id="userInfo"></div>
      </div>
      <div id="navBox"></div>
    </aside>

    <main class="main">
      <div class="topbar">
        <div style="display:flex;gap:8px;align-items:center">
          <button class="btn sec menu-btn" onclick="toggleSide()">☰</button>
          <select id="guildSelect" style="min-width:220px" onchange="onGuildChange()"></select>
        </div>
        <button class="btn sec" onclick="logout()">خروج</button>
      </div>
      <div id="toast" class="muted" style="margin-bottom:8px"></div>

      <!-- 1. الهوية -->
      <section class="card view" data-v="id">
        <h3 style="margin-top:0">الهوية 🪪</h3>
        <div class="grid">
          <select class="ch" id="idCh"></select>
          <select class="role" id="idR1"></select>
          <select class="role" id="idR2"></select>
          <select class="role" id="idR3"></select>
          <select class="role" id="idR4"></select>
          <select class="role" id="idR5"></select>
          <select class="role" id="idR6"></select>
          <select class="role" id="idR7"></select>
        </div>
        <div style="margin-top:10px"><button class="btn" onclick="sendId()">إرسال الهوية</button></div>
      </section>

      <!-- 2. الترحيب -->
      <section class="card view hidden" data-v="welcome">
        <h3 style="margin-top:0">الترحيب 🛬</h3>
        <div class="grid">
          <select class="ch" id="welCh"></select>
          <select class="role" id="welRole"></select>
          <select id="welDm"><option value="false">هل يرسل ترحيب بالخاص؟ لا</option><option value="true">هل يرسل ترحيب بالخاص؟ نعم</option></select>
          <input id="welMsg" placeholder="رسالة الترحيب" />
        </div>
        <div style="margin-top:10px"><button class="btn" onclick="sendWelcome()">حفظ وإرسال</button></div>
      </section>

      <!-- 3. التكت -->
      <section class="card view hidden" data-v="ticket">
        <h3 style="margin-top:0">التكت 🎫 — /16_ticket_panel</h3>
        <div class="grid">
          <select class="ch" id="tkPanelCh"></select>
          <select class="role" id="tkSupportRole"></select>
          <select class="ch" id="tkLogCh"></select>
        </div>
        <div id="tkSections" style="margin-top:10px"></div>
        <div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap">
          <button class="btn sec" onclick="addTicketSection()">+ إضافة قسم (حد 6)</button>
          <button class="btn" onclick="sendTicket()">إرسال بانل التكت</button>
        </div>
      </section>

      <!-- 4. الرد التلقائي -->
      <section class="card view hidden" data-v="autoreply">
        <h3 style="margin-top:0">الرد التلقائي 🤖</h3>
        <div class="grid">
          <input id="arTrigger" placeholder="الكلمة" />
          <input id="arReply" placeholder="الرد" />
          <select class="role" id="arRole"></select>
        </div>
        <div style="margin-top:10px"><button class="btn" onclick="saveAutoReply()">حفظ الرد التلقائي</button></div>
        <h4 style="margin:14px 0 6px">إزالة الرد التلقائي</h4>
        <div id="arList" class="card" style="padding:0"></div>
      </section>

      <!-- 5. البنك -->
      <section class="card view hidden" data-v="bank">
        <h3 style="margin-top:0">البنك 🏦</h3>
        <div class="grid">
          <select class="ch" id="bankCitCh"></select>
          <button class="btn" onclick="sendCmd('05_bank_panel',{channel_id:v('bankCitCh')})">إرسال /05_bank_panel</button>
        </div>
        <hr style="border-color:var(--bd);margin:14px 0" />
        <div class="grid">
          <select class="ch" id="bankAdmCh"></select>
          <select class="role" id="bankR1"></select>
          <select class="role" id="bankR2"></select>
          <select class="role" id="bankR3"></select>
          <select class="role" id="bankR4"></select>
          <select class="role" id="bankR5"></select>
        </div>
        <div style="margin-top:10px"><button class="btn" onclick="sendBankAdmin()">إرسال /06_bank_admin_panel</button></div>
      </section>

      <!-- 6. شؤون الداخليه -->
      <section class="card view hidden" data-v="interior">
        <h3 style="margin-top:0">شؤون الداخليه 👮</h3>
        <div class="grid">
          <select class="ch" id="intCh"></select>
          <select class="role" id="intR1"></select>
          <select class="role" id="intR2"></select>
          <select class="role" id="intR3"></select>
          <select class="role" id="intR4"></select>
          <select class="role" id="intR5"></select>
        </div>
        <div style="margin-top:10px"><button class="btn" onclick="sendInterior()">إرسال بانل المخالفات</button></div>
      </section>

      <!-- 7. الجوال -->
      <section class="card view hidden" data-v="phone">
        <h3 style="margin-top:0">الجوال 📱</h3>
        <div class="grid">
          <select class="ch" id="phoneCh"></select>
          <button class="btn" onclick="sendCmd('08_phone_panel',{channel_id:v('phoneCh')})">إرسال /08_phone_panel</button>
        </div>
      </section>

      <!-- 8. ارسل إعلانك -->
      <section class="card view hidden" data-v="announce">
        <h3 style="margin-top:0">ارسل إعلانك 📣</h3>
        <div class="grid">
          <select class="ch" id="annPanelCh"></select>
          <select class="ch" id="annTargetCh"></select>
        </div>
        <div style="margin-top:10px"><button class="btn" onclick="sendCmd('17_announce_panel',{channel_id:v('annPanelCh'),announce_channel_id:v('annTargetCh')})">إرسال /17_announce_panel</button></div>
      </section>

      <!-- 9-11 -->
      <section class="card view hidden" data-v="rating">
        <h3 style="margin-top:0">تـقـيـيـم الـبوت 🤍</h3>
        <select id="rateVal"><option value="5">5 ⭐</option><option value="4">4 ⭐</option><option value="3">3 ⭐</option><option value="2">2 ⭐</option><option value="1">1 ⭐</option></select>
        <textarea id="rateTxt" rows="3" style="margin-top:8px"></textarea>
        <div style="margin-top:8px"><button class="btn" onclick="sendFb('rating','rateTxt','rateVal')">إرسال</button></div>
      </section>
      <section class="card view hidden" data-v="issue">
        <h3 style="margin-top:0">رفع مشكله ⚠️</h3>
        <textarea id="issueTxt" rows="3"></textarea>
        <div style="margin-top:8px"><button class="btn" onclick="sendFb('issue','issueTxt')">إرسال</button></div>
      </section>
      <section class="card view hidden" data-v="suggestion">
        <h3 style="margin-top:0">اقتراحاتكم 🗳️</h3>
        <textarea id="sugTxt" rows="3"></textarea>
        <div style="margin-top:8px"><button class="btn" onclick="sendFb('suggestion','sugTxt')">إرسال</button></div>
      </section>

      <!-- برايم صورة البوت -->
      <section class="card view hidden" data-v="prime_avatar">
        <h3 style="margin-top:0">تغيير صورة البوت (برايم) 💎</h3>
        <input type="file" accept="image/*" id="avatarFile" />
        <div style="margin-top:10px"><button class="btn" onclick="sendAvatar()">تحديث صورة البوت</button></div>
      </section>

      <!-- مالك الداشبورد 🤖 -->
      <section class="card view hidden" data-v="owner_stats">
        <h3 style="margin-top:0">احصائيات البوت 🤖</h3>
        <div class="grid">
          <div class="card"><div class="muted">عدد السيرفرات</div><div id="owGuilds" style="font-size:22px;font-weight:800">0</div></div>
          <div class="card"><div class="muted">عدد اعضاء السيرفرات</div><div id="owMembers" style="font-size:22px;font-weight:800">0</div></div>
        </div>
      </section>
      <section class="card view hidden" data-v="owner_logs"><h3 style="margin-top:0">لوق التقييم و الشكوى و الاقتراحات 🗳️</h3><div id="owLogs"></div></section>
      <section class="card view hidden" data-v="owner_prime">
        <h3 style="margin-top:0">اشتراك البرايم 💎</h3>
        <div class="grid">
          <input id="primeUid" placeholder="يوزر / ID الشخص" />
          <select id="primeDur"><option value="permanent">دائم 💎</option><option value="month">شهر</option><option value="week">اسبوع</option><option value="day">يوم</option></select>
        </div>
        <div style="margin-top:10px"><button class="btn" onclick="grantPrime()">تفعيل البرايم</button></div>
      </section>
      <section class="card view hidden" data-v="owner_members"><h3 style="margin-top:0">الاعضاء المسجلين في الموقع 📱</h3><div id="owMembersList"></div></section>
    </main>
  </div>

  <script>
    const BASE_NAV = [
      ["id","الهوية 🪪"],["welcome","الترحيب 🛬"],["ticket","التكت 🎫"],["autoreply","الرد التلقائي 🤖"],
      ["bank","البنك 🏦"],["interior","شؤون الداخليه 👮"],["phone","الجوال 📱"],["announce","ارسل إعلانك 📣"],
      ["rating","تـقـيـيـم الـبوت 🤍"],["issue","رفع مشكله ⚠️"],["suggestion","اقتراحاتكم 🗳️"],
      ["prime_avatar","صورة البوت (برايم) 💎"]
    ];
    const OWNER_NAV = [
      ["owner_stats","احصائيات البوت 🤖"],["owner_logs","لوق التقييم و الشكوى و الاقتراحات 🗳️"],
      ["owner_prime","اشتراك البرايم 💎"],["owner_members","الاعضاء المسجلين في الموقع 📱"]
    ];
    let tkCount = 0;
    const v = (id) => (document.getElementById(id)?.value || "").trim();
    const toast = (m) => { document.getElementById("toast").textContent = m; };
    const toggleSide = () => document.getElementById("sidebar").classList.toggle("open");
    const logout = () => fetch("/auth/logout",{method:"POST",credentials:"include"}).then(()=>location.href="/");

    function addTicketSection(){
      if(tkCount>=6) return toast("الحد الأقصى 6 قوائم داخل التكت");
      tkCount++;
      const d = document.createElement("div");
      d.className = "card tk-sec";
      d.innerHTML = `<div class="grid">
        <select class="ch tk-cat"></select>
        <input class="tk-name" maxlength="7" placeholder="اسم القسم (حد 7)" />
        <input class="tk-wel" placeholder="رسالة ترحيب التذكرة" />
      </div>`;
      document.getElementById("tkSections").appendChild(d);
      if(window.__lastOpts) fillOpts(window.__lastOpts.channels||[], window.__lastOpts.roles||[]);
    }

    function buildNav(isOwner){
      const box = document.getElementById("navBox");
      let html = BASE_NAV.map(([k,t],i)=>`<button class="nav-btn ${i===0?'active':''}" data-v="${k}">${t}</button>`).join("");
      if(isOwner){
        html += `<div class="muted" style="padding:10px 8px 4px;font-weight:700">مالك الداشبورد 🤖</div>`;
        html += OWNER_NAV.map(([k,t])=>`<button class="nav-btn" data-v="${k}">${t}</button>`).join("");
      }
      box.innerHTML = html;
      box.querySelectorAll(".nav-btn").forEach(b=>b.onclick=()=>{
        box.querySelectorAll(".nav-btn").forEach(x=>x.classList.remove("active"));
        b.classList.add("active");
        const key = b.dataset.v;
        document.querySelectorAll(".view").forEach(s=>s.classList.toggle("hidden", s.dataset.v!==key));
        document.getElementById("sidebar").classList.remove("open");
        if(key==="autoreply") loadAutoReplies();
        if(key.startsWith("owner_")) loadOwner();
      });
    }

    function fillOpts(channels, roles){
      window.__lastOpts = {channels, roles};
      const ch = `<option value="">اختر الروم داخل السيرفر</option>` + channels.map(c=>`<option value="${c.id}">${c.type==="category"?"📁":" #"} ${c.name}</option>`).join("");
      const rl = `<option value="">اختر الرتبة داخل السيرفر</option>` + roles.map(r=>`<option value="${r.id}">@${r.name}</option>`).join("");
      document.querySelectorAll("select.ch").forEach(s=>{ const cur=s.value; s.innerHTML=ch; if(cur) s.value=cur; });
      document.querySelectorAll("select.role").forEach(s=>{ const cur=s.value; s.innerHTML=rl; if(cur) s.value=cur; });
    }

    async function loadGuildOptions(){
      const gid = v("guildSelect") || "1583842545463599176";
      const opts = await (await fetch(`/api/guild/options?guild_id=${encodeURIComponent(gid)}`,{credentials:"include"})).json();
      fillOpts(opts.channels||[], opts.roles||[]);
      if(!(opts.channels||[]).length) toast("لم يتم العثور على رومات بعد — تأكد أن البوت داخل السيرفر المحدد");
    }

    async function onGuildChange(){ await loadGuildOptions(); await loadAutoReplies(); }

    async function sendCmd(command, data){
      const gid = v("guildSelect") || "1583842545463599176";
      const r = await fetch("/api/commands",{method:"POST",credentials:"include",headers:{"Content-Type":"application/json"},body:JSON.stringify({guild_id:gid,channel_id:data.channel_id||"",command,data})});
      const o = await r.json();
      toast(r.ok ? `تم الإرسال إلى السيرفر (${command})` : (o.detail||"فشل"));
    }

    function sendId(){
      const roles = ["idR1","idR2","idR3","idR4","idR5","idR6","idR7"].map(v).filter(Boolean);
      if(!roles.length) return toast("رتبة الهوية الأولى إلزامية");
      sendCmd("id_panel",{channel_id:v("idCh"),roles});
    }
    function sendWelcome(){
      if(!v("welRole")) return toast("رتبة الترحيب إلزامية");
      sendCmd("welcome_panel",{channel_id:v("welCh"),role_id:v("welRole"),dm_welcome:v("welDm")==="true",message:v("welMsg")});
    }
    function sendTicket(){
      const sections = [...document.querySelectorAll(".tk-sec")].slice(0,6).map(el=>({
        category_id:el.querySelector(".tk-cat").value.trim(),
        name:el.querySelector(".tk-name").value.trim().slice(0,7),
        welcome:el.querySelector(".tk-wel").value.trim()
      })).filter(s=>s.name);
      sendCmd("16_ticket_panel",{channel_id:v("tkPanelCh"),support_role_id:v("tkSupportRole"),log_channel_id:v("tkLogCh"),sections});
    }
    async function saveAutoReply(){
      await sendCmd("auto_reply_panel",{trigger:v("arTrigger"),reply:v("arReply"),role_id:v("arRole")});
      loadAutoReplies();
    }
    async function loadAutoReplies(){
      const gid = v("guildSelect") || "1583842545463599176";
      const d = await (await fetch(`/api/auto-replies?guild_id=${encodeURIComponent(gid)}`,{credentials:"include"})).json();
      document.getElementById("arList").innerHTML = (d.items||[]).map(x=>`<div class="list-row"><span><b>${x.trigger}</b> — ${x.reply}</span><button class="btn sec" onclick="delAr('${encodeURIComponent(x.trigger)}')">إزالة</button></div>`).join("") || `<div class="list-row muted">لا توجد ردود</div>`;
    }
    async function delAr(tr){
      const gid = v("guildSelect") || "1583842545463599176";
      await fetch(`/api/auto-replies/${tr}?guild_id=${encodeURIComponent(gid)}`,{method:"DELETE",credentials:"include"});
      loadAutoReplies();
    }
    function sendBankAdmin(){
      const roles = ["bankR1","bankR2","bankR3","bankR4","bankR5"].map(v).filter(Boolean);
      if(!roles.length) return toast("رتبة إدارة البنك الأولى إلزامية");
      sendCmd("06_bank_admin_panel",{channel_id:v("bankAdmCh"),roles});
    }
    function sendInterior(){
      const roles = ["intR1","intR2","intR3","intR4","intR5"].map(v).filter(Boolean);
      if(!roles.length) return toast("رتبة العسكري الأولى إلزامية");
      sendCmd("interior_fines_panel",{channel_id:v("intCh"),roles});
    }
    function sendFb(kind, txtId, rateId){
      fetch("/api/feedback",{method:"POST",credentials:"include",headers:{"Content-Type":"application/json"},body:JSON.stringify({kind,message:v(txtId),rating:rateId?Number(v(rateId)):null})}).then(r=>toast(r.ok?"تم الإرسال":"تعذر الإرسال"));
    }
    function sendAvatar(){
      const f = document.getElementById("avatarFile").files?.[0];
      if(!f) return toast("اختر صورة");
      const rd = new FileReader();
      rd.onload = ()=>sendCmd("prime_bot_avatar",{data_url:rd.result});
      rd.readAsDataURL(f);
    }
    async function loadOwner(){
      const r = await fetch("/api/owner/overview",{credentials:"include"});
      if(!r.ok) return;
      const d = await r.json();
      document.getElementById("owGuilds").textContent = d.stats?.guilds_count ?? 0;
      document.getElementById("owMembers").textContent = d.stats?.members_count ?? 0;
      document.getElementById("owLogs").innerHTML = (d.feedback||[]).map(x=>`<div class="list-row"><span>[${x.kind}] ${x.username||x.user_id}: ${x.message}</span></div>`).join("") || `<div class="muted">لا يوجد</div>`;
      document.getElementById("owMembersList").innerHTML = (d.members||[]).map((m,i)=>`<div class="list-row"><span>${i+1}. @${m.username||m.user_id} (${m.user_id})</span><span>${m.prime_active?m.prime_plan:"عادي"}</span></div>`).join("") || `<div class="muted">لا يوجد</div>`;
    }
    async function grantPrime(){
      const r = await fetch("/api/owner/prime",{method:"POST",credentials:"include",headers:{"Content-Type":"application/json"},body:JSON.stringify({user_id:v("primeUid"),duration:v("primeDur")})});
      toast(r.ok?"تم تفعيل البرايم":"تعذر التفعيل");
      loadOwner();
    }

    async function init(){
      addTicketSection();
      const st = await (await fetch("/api/bot/status")).json().catch(()=>({}));
      if(st.invite_url) document.getElementById("inviteLink").href = st.invite_url;
      const me = await (await fetch("/auth/me",{credentials:"include"})).json();
      document.getElementById("loaderScreen").classList.add("hidden");
      if(!me.authenticated){ document.getElementById("authScreen").classList.remove("hidden"); return; }
      document.getElementById("appLayout").classList.remove("hidden");
      document.getElementById("userInfo").textContent = `@${me.username||me.user_id}`;
      const gs = me.managed_guilds || [];
      document.getElementById("guildSelect").innerHTML = gs.length
        ? gs.map(g=>`<option value="${g.id}">${g.name}</option>`).join("")
        : `<option value="1583842545463599176">السيرفر الافتراضي</option>`;
      buildNav(Boolean(me.is_owner));
      await loadGuildOptions();
    }
    init();
  </script>
</body>
</html>
