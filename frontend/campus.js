"use strict";
const $ = (s) => document.querySelector(s),
  app = $("#app"),
  popup = $("#popup"),
  dlg = $("#dialog");
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        ch
      ],
  );
const ic = (n) => symbols[n] || "";
const action = (a, t, n = "", c = "btn") =>
  `<button type="button" class="${c}" data-a="${a}">${ic(n)}${t}</button>`;
const icon = (a, n, l, c = "") =>
  `<button type="button" data-a="${a}" class="icon ${c}" title="${l}" aria-label="${l}">${ic(n)}</button>`;
const link = (a, t, n = "") => action(a, t, n, "link");
const chip = (a, t, on = false) => action(a, t, "", "chip" + (on ? " on" : ""));
const tile = (i, c = "") => `<span class="row-icon ${c}">${ic(i)}</span>`;
const date = (d) =>
  new Date(d + "T12:00:00").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
const prompts = [
  ["calendar-days", "When are the next mid-sem exams?", 1],
  ["book-open", "What are the Central Library timings?", 2],
  ["bed-double", "How do I apply for a hostel outpass?", 3],
];
const findDoc = (id) => db.docs.find((d) => d.id == id),
  findChat = (id) => db.chats.find((c) => c.id == id),
  findQ = (id) => db.questions.find((q) => q.id == id);
const live = (d) =>
  d && d.status === "Published" && (!d.expiry || d.expiry >= today);
const questionCount = () => db.questions.filter((q) => !q.answer).length;
let route = "",
  id = "",
  staff = false,
  scope = "All sources",
  filter = "All",
  period = 7,
  activeCat = "All",
  pickedFile,
  from = "notices",
  menuButton = null;
const brand = () =>
  `<a class="brand" href="#${staff ? "dashboard" : "home"}"><img src="rgukt.png" alt="RGUKT"><span><span class="brandname">Campus <span>Mithra</span></span><small>RGUKT RK Valley</small></span></a>`;
function navitem(target, label, i, active = false, n = 0) {
  return action(
    "go:" + target,
    esc(label) + (n ? `<span class="counter">${n}</span>` : ""),
    i,
    "navitem" + (active ? " active" : ""),
  );
}
function rail() {
  const recent = db.chats
    .slice(0, 4)
    .map((c) =>
      `<div class="recent-row">${action(
        "go:chat/" + c.id,
        `<span class="clip">${esc(c.title)}</span>`,
        "message-square",
        "recent" + (route === "chat" && id == c.id ? " active" : ""),
      )}${icon("delete:" + c.id, "trash-2", "Delete chat", "xs")}</div>`,
    )
    .join("");
  return `<aside class="rail" aria-label="Navigation"><div class="bar">${brand()}${icon("side", "x", "Close navigation", "mini")}</div>
 ${action(staff ? "go:upload" : "new", staff ? "Add source" : "New chat", "plus", "btn primary newchat")}
 <div class="rail-body"><nav>${staff ? [navitem("dashboard", "Dashboard", "layout-dashboard", route === "dashboard"), navitem("documents", "Knowledge base", "files", ["documents", "document", "edit", "upload", "write"].includes(route)), navitem("questions", "Student questions", "messages-square", ["questions", "resolve"].includes(route), questionCount()), navitem("analytics", "Analytics", "chart-no-axes-column", route === "analytics")].join("") : [navitem("history", "Chat history", "history", route === "history"), navitem("notices", "Notice board", "megaphone", ["notices", "notice"].includes(route)), navitem("saved", "Saved notices", "bookmark", route === "saved")].join("")}</nav>
 ${!staff && recent ? `<div class="recentgroup"><div class="kicker">Recent chats</div>${recent}</div>` : ""}</div>
 <div class="railfoot">${navitem("help", "Help & feedback", "circle-help").replace("go:help", "help")}
 ${action("profile", `<span class="avatar">${initials()}</span><span class="fill"><b>${esc(user.name)}</b><small>${identity()}</small></span>${ic("ellipsis")}`, "", "profile")}</div></aside>`;
}
const head = (title, sub = "", actions = "") =>
  `<div class="head"><div><h1>${esc(title)}</h1>${sub ? `<p class="sub">${esc(sub)}</p>` : ""}</div>${actions}</div>`;
const page = (content, cl = "") => `<div class="page ${cl}">${content}</div>`;
const empty = (i, t, s) =>
  `<div class="empty">${tile(i)}<h3>${t}</h3><p>${s}</p></div>`;
function compose(chat = false) {
  return `<form id="ask" class="composer"><textarea id="askbox" rows="1" aria-label="Question for Campus Mithra" maxlength="500" placeholder="${chat ? "Ask a follow-up question…" : "Ask a question about campus…"}"></textarea><div class="sendrow">${action("sources", `<span id="scope">${scope}</span>${ic("chevron-down")}`, "book-open", "sourcebtn")}<button type="submit" class="send" aria-label="Send question">${ic("send")}</button></div></form>`;
}
function home() {
  return `<section class="welcome"><div class="home-core"><img src="library.png" class="hero" alt="RGUKT RK Valley"><h1 class="greeting">Hello, <em>${esc(user.name.split(" ")[0])}</em></h1><p class="greet-sub">What would you like to know about campus?</p>${compose()}<div class="suggestions">${prompts.map(([i, q], j) => action("ask:" + j, "<span>" + q + "</span>", i, "hint")).join("")}</div></div>${footnote()}</section>`;
}
function savedButton(d) {
  const yes = db.saved.includes(d.id);
  return icon(
    "save:" + d.id,
    yes ? "bookmark-check" : "bookmark",
    yes ? "Remove from saved notices" : "Save notice",
    yes ? "active" : "",
  );
}

let db = {},
  user = null,
  csrf = "",
  today = "",
  departments = [],
  generation = "",
  busy = false,
  requestKey = 0,
  sourcePage = null;
const footnote = () =>
  `<div class="note">${generation === "gemini" ? "Gemini receives your messages and matching notices or official pages. Check cited sources." : "Answers use passages from campus notices. Check the cited source."}</div>`;
const initials = () =>
  esc(
    user.name
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((w) => w[0])
      .join("")
      .toUpperCase(),
  );
const identity = () =>
  esc(
    staff
      ? user.branch + " staff"
      : [user.batch, user.branch].filter(Boolean).join(" · "),
  );
const topbar = () =>
  `<header class="top"><div class="group">${icon("side", "panel-left", "Toggle navigation", "desk")}${icon("side", "menu", "Open navigation", "mini")}<span class="hr desk"></span><img class="mini minilogo" src="rgukt.png" alt="RGUKT"><strong class="role">${staff ? "Staff portal" : "Student portal"}</strong></div><div class="group">${route === "chat" && findChat(id) ? icon("delete:" + id, "trash-2", "Delete chat") : ""}${icon("refresh", "refresh-ccw", "Refresh")}${icon(staff ? "go:questions" : "go:notifications", "bell", "Notifications", (staff ? questionCount() : !db.seen) ? "unread" : "")}${icon("logout", "log-out", "Sign out")}</div></header>`;
function source(ref) {
  if (ref.url?.startsWith("https://www.rguktrkv.ac.in/")) {
    return `<a class="citation group" target="_blank" rel="noopener noreferrer" href="${esc(ref.url)}">${tile("book-open", "small-icon")}<span><strong>${esc(ref.title)}</strong><small>Official website \u00b7 rguktrkv.ac.in</small></span></a>`;
  }
  const d = findDoc(ref.doc);
  if (!d) return "";
  return `<div class="citation group">${tile(d.type === "PDF" ? "file-text" : "notebook-text", "small-icon")}<button class="left fill" data-a="open:${d.id}:${ref.pg}"><span><strong>${esc(d.title)}</strong><small>${esc(d.dept)} · ${d.type === "PDF" ? (ref.pg ? "Page " + ref.pg : "Staff summary") + " · " : ""}${date(d.published)}</small></span></button>${savedButton(d)}</div>`;
}
function conversation(c = findChat(id)) {
  if (!c) return historyPage();
  return `<div class="conversation"><section class="chat-thread" aria-live="polite">${c.msg
    .map((m) => {
      const conversational = ["welcome", "social", "gemini_chat"].includes(m.mode);
      const label = {
        gemini_chat: "Gemini",
        gemini_profile: "Gemini",
        profile: "Campus overview",
        gemini_missing: "Gemini",
        welcome: "Offline reply",
        social: "Offline reply",
        excerpt: "Source excerpt",
        gemini: m.refs.some((ref) => ref.url) ? "Gemini · Official sources" : "Gemini · Campus notices",
        staff: "Campus office",
      }[m.mode];
      const pending = m.mode === "waiting";
      return `<div class="user-bubble">${esc(m.q)}</div><div class="assistant"><div class="msg-head"><img src="rgukt.png" alt=""><strong>Campus Mithra</strong>${label ? `<small>${label}</small>` : ""}</div>
 ${
   m.answer
     ? `<div class="answer">${esc(m.answer)}</div>
 ${["profile", "gemini_profile"].includes(m.mode) ? '<a href="https://www.rguktrkv.ac.in/Academics.php?view=UGProgramme" target="_blank" rel="noopener noreferrer">RK Valley undergraduate programme and campus life</a>' : ""}
 ${m.refs.map(source).join("")}
 ${["welcome", "gemini_chat"].includes(m.mode) && m === c.msg.at(-1) && scope === "All sources"
   ? `<div class="chips mt">${["Exam dates", "Library hours", "Hostel outpass"].map((label, i) => chip("ask:" + i, label)).join("")}</div>`
   : ""}
 ${conversational ? "" : `<div class="msg-actions">${icon("copy:" + m.id, "copy", "Copy answer", "xs")}${icon("up:" + m.id, "thumbs-up", "Helpful", "xs " + (m.rating === "up" ? "active" : ""))}${icon("down:" + m.id, "thumbs-down", "Unhelpful", "xs " + (m.rating === "down" ? "active" : ""))}${m.mode === "gemini_missing" || m.rating === "down" ? link("forward:" + m.id, "Ask staff") : ""}</div>`}`
     : `<p class="answer">${pending ? "Your question is with the campus office. Open this chat again to see their reply." : m.mode === "outdated" ? "The original source changed or was withdrawn. Please ask again for the latest information." : "I couldn’t find a reliable answer in the available notices."}</p><div class="mt">${pending ? `<span class="pill hold">${ic("clock")} Awaiting staff reply</span>` : action("forward:" + m.id, "Ask the campus office", "messages-square")}</div>`
 }
 </div>`;
    })
    .join(
      "",
    )}</section><div class="chat-bottom">${compose(true)}${footnote()}</div></div>`;
}

function search(ph) {
  return `<label class="search">${ic("search")}<input type="search" id="search" placeholder="${ph}" aria-label="${ph}"></label>`;
}
function listing(rows) {
  return `<div class="collection">${rows.join("")}<div id="empty" ${rows.length ? "hidden" : ""}>${empty("search", "Nothing found", "Try a different search or filter.")}</div></div>`;
}
const rowattrs = (str, cat = "") =>
  `data-text="${esc(str.toLowerCase())}" data-cat="${esc(cat)}"`;
function historyPage() {
  return page(
    head(
      "Chat history",
      "Find a question or return to an earlier conversation.",
      action("new", "New chat", "plus", "btn primary"),
    ) +
      `<div class="tools">${search("Search your chats")}</div>` +
      listing(
        db.chats.map(
          (c) =>
            `<div class="entry" ${rowattrs(c.title + " " + c.msg.map((m) => m.q).join(" "))}>${tile("message-square")}<button class="fill left" data-a="go:chat/${c.id}"><span class="fill"><span class="title clip">${esc(c.title)}</span><small class="clip">${esc(c.msg.at(-1).q)}</small></span></button><small class="desk">${date(c.day)}</small>${icon("delete:" + c.id, "trash-2", "Delete chat", "xs")}</div>`,
        ),
      ),
    "narrow",
  );
}
const select = (key, options, chosen = "", l = "Select") =>
  `<select name="${key}" id="${key}" aria-label="${l}">${options.map((x) => `<option ${x === chosen ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>`;
function notices(saved = false) {
  const docs = db.docs.filter(
    (d) => live(d) && (!saved || db.saved.includes(d.id)),
  );
  return page(
    head(
      saved ? "Saved notices" : "Notice board",
      saved
        ? "Your bookmarked sources, in one place."
        : "Browse the latest campus announcements.",
    ) +
      (docs.length
        ? `<div class="tools">${search("Search notices")}${select("cat", ["All departments", ...departments], activeCat, "Department")}</div>` +
          listing(
            docs.map(
              (d) =>
                `<div class="entry" ${rowattrs([d.title, d.dept].join(" "), d.dept)}>${tile(d.type === "PDF" ? "file-text" : "notebook-text")}<button class="fill left" data-a="open:${d.id}"><span><span class="title">${esc(d.title)}</span><small>${esc(d.dept)} · ${date(d.published)}</small></span></button><span class="tag neutral desk">${d.audience}</span>${savedButton(d)}</div>`,
            ),
          )
        : empty(
            "bookmark",
            "No saved notices",
            "Use the bookmark icon on any notice to save it.",
          ) +
          `<div class="center">${action("go:notices", "Browse notices")}</div>`),
    "narrow",
  );
}
function notifications() {
  return page(
    head("Notifications", "New notices and replies from campus offices.") +
      listing(
        db.news.map(
          (n) =>
            `<button class="entry" data-a="open:${n.doc}">${tile("bell")}<span class="fill"><span class="title">${esc(n.title)}</span><small>${esc(n.detail)}</small></span><small>${date(n.day)}</small></button>`,
        ),
      ),
    "narrow",
  );
}
function status(d) {
  return live(d)
    ? '<span class="pill live">Published</span>'
    : '<span class="pill neutral">' + d.status + "</span>";
}
const metric = (i, v, t, a) =>
  `<button class="metric" data-a="go:${a}">${tile(i, "small-icon")}<span>${t}</span><b>${v}</b></button>`;
const blockTitle = (title, path) =>
  `<div class="bar section-title"><h2>${title}</h2>${link("go:" + path, "View all")}</div>`;
const qrow = (q) =>
  `<div class="entry" ${rowattrs(q.q + " " + q.dept, q.dept)}><button class="left fill" data-a="go:${q.answer ? "document/" + q.answer : "resolve/" + q.id}"><span><span class="title">${esc(q.q)}</span><small>${q.dept} · ${q.count} student${q.count === 1 ? "" : "s"} · ${date(q.day)}</small></span></button>${q.answer ? link("go:document/" + q.answer, "View reply") : action("go:resolve/" + q.id, "Answer", "", "btn answerbtn")}</div>`;
const drow = (d) =>
  `<div class="entry" ${rowattrs(d.title + " " + d.dept, d.dept)}>${tile(d.type === "PDF" ? "file-text" : "notebook-text")}<button class="left fill" data-a="go:document/${d.id}"><span><span class="title">${esc(d.title)}</span><small>${d.dept} · ${d.type} · ${date(d.published)}</small></span></button>${status(d)}${icon("manage:" + d.id, "ellipsis", "Manage source", "xs")}</div>`;
function dashboard() {
  const qs = db.questions.filter((q) => !q.answer);
  return page(
    head(
      "Staff dashboard",
      "Manage campus information and respond to students.",
      action("go:write", "Write a notice", "square-pen"),
    ) +
      metrics() +
      blockTitle("Awaiting a reply", "questions") +
      (qs.length
        ? listing(qs.slice(0, 3).map(qrow))
        : empty("check", "All caught up", "There are no new questions.")) +
      blockTitle("Recent sources", "documents") +
      listing(db.docs.slice(0, 3).map(drow)),
  );
}
function registry(questions = false) {
  const opts = questions
    ? ["All", "Unanswered", "Answered"]
    : ["All", "Published", "Archived", "Expired"];
  const rows = questions
    ? db.questions
        .filter(
          (q) =>
            filter === "All" || (filter === "Answered") === Boolean(q.answer),
        )
        .map(qrow)
    : db.docs.filter((d) => filter === "All" || filter === d.status).map(drow);
  return page(
    head(
      questions ? "Student questions" : "Knowledge base",
      questions
        ? "Review questions that campus notices couldn’t answer."
        : "Manage the sources Campus Mithra can use in student answers.",
      questions ? "" : action("go:write", "Write a notice", "square-pen"),
    ) +
      `<div class="tools">${search(questions ? "Search questions" : "Search sources")}${select("cat", ["All departments", ...departments], activeCat, "Department")}</div><div class="chips mb">${opts.map((v) => chip("filter:" + v, v, filter === v)).join("")}</div>` +
      listing(rows),
  );
}
function field(t, input) {
  return `<label class="field"><span>${t}</span>${input}</label>`;
}
const textField = (k, ph, v = "", req = true) =>
  `<input type="text" maxlength="160" name="${k}" id="${k}" placeholder="${ph}" value="${esc(v)}" ${req ? "required" : ""}>`;
const area = (name, ph, v = "") =>
  `<textarea name="${name}" placeholder="${ph}" required maxlength="${name === "feedback" ? 2000 : 20000}" rows="4">${esc(v)}</textarea>`;
function editPage() {
  const editing = route === "edit",
    upload = route === "upload",
    d = editing ? findDoc(id) : null,
    q = route === "resolve" ? findQ(id) : null;
  if (editing && !d) return registry();
  return page(
    head(
      q ? "Answer a question" : editing ? "Edit source" : "Add a source",
      q
        ? "Your reply will become a searchable FAQ for students."
        : editing
          ? "Students will see your changes in the current notice."
          : "Publish a campus update for students.",
    ) +
      `<form id="editor" class="stack">${q ? `<div class="card shade"><span class="kicker">Student question</span><h2 style="margin:10px 0">${esc(q.q)}</h2><small>${q.dept} · ${q.count} student${q.count === 1 ? "" : "s"} waiting</small></div>` : editing ? "" : `<div class="switch">${action("go:upload", "Upload PDF", "upload", upload ? "chosen" : "") + action("go:write", "Write notice", "square-pen", !upload ? "chosen" : "")}</div>`}
 ${upload ? `<label id="drop"><input type="file" id="file" accept=".pdf,application/pdf" required>${tile("cloud-upload")}<span id="filename"><b>Choose a PDF</b> or drop it here</span><small>Up to 10 MB · Searchable PDF or scan with OCR enabled.</small></label>` : ""}
 ${field(q ? "Public FAQ title (omit personal details)" : "Title", textField("title", q ? "E.g. E3 exam fee deadline" : "Give this notice a clear title", d?.title || ""))}
 <div class="two">${field("Department", select("dept", departments, user.branch, "Department"))}${field("Audience", select("audience", q ? ["All students", q.audience] : ["All students", "PUC1 students", "PUC2 students", "E1 students", "E2 students", "E3 students", "E4 students"], d?.audience || q?.audience || "All students", "Audience"))}</div>
 ${field(q ? "Your answer" : upload || d?.type === "PDF" ? "Staff summary (optional)" : "Notice text", area("answer", q ? "Write a clear answer with the relevant dates and next steps…" : upload ? "Summarise the key information from this PDF…" : "Type or paste the official announcement here…", d?.content || ""))}
 ${d?.type === "PDF" ? field("Replace PDF (optional)", '<input type="file" id="file" accept=".pdf,application/pdf">') : ""}
 ${!q ? field("Expiry date (optional)", `<input name="expiry" min="${today}" type="date" value="${d?.expiry || ""}">`) : ""}
 <div class="bar formend">${action("go:" + (q ? "questions" : editing ? "document/" + id : "documents"), "Cancel")}<button class="btn primary" type="submit">${ic("check")}${q ? "Publish reply" : editing ? "Save changes" : "Publish notice"}</button></div></form>`,
    "narrow",
  );
}
const views = {
  home,
  chat: conversation,
  history: historyPage,
  notices: () => notices(),
  saved: () => notices(true),
  notice: preview,
  notifications,
  dashboard,
  documents: () => registry(),
  questions: () => registry(true),
  document: preview,
  edit: editPage,
  upload: editPage,
  write: editPage,
  resolve: editPage,
  analytics,
};
function shell() {
  return `<div class="shell">${rail()}<button class="backdrop" data-a="side" aria-label="Close menu"></button><div class="stage">${topbar()}<main>${(views[route] || home)()}</main></div></div>`;
}
function closePop() {
  popup.innerHTML = "";
  menuButton = null;
}
let toastTimer;
function toast(t) {
  let el = $("#toast");
  el.textContent = t;
  el.classList.add("vis");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("vis"), 2700);
}
function pop(el, items) {
  if (menuButton === el) return closePop();
  menuButton = el;
  let b = el.getBoundingClientRect();
  popup.innerHTML = `<div class="pop" role="group">${items.map(([k, t, n, on]) => action(k, esc(t) + (on ? ic("check") : ""), n, "navitem" + (on ? " active" : ""))).join("")}</div>`;
  let p = popup.firstChild;
  p.style.left =
    Math.max(9, Math.min(b.left, innerWidth - p.offsetWidth - 10)) + "px";
  p.style.top =
    (b.bottom + p.offsetHeight + 15 < innerHeight
      ? b.bottom + 6
      : Math.max(8, b.top - p.offsetHeight - 6)) + "px";
}
function modal(title, body) {
  dlg.innerHTML = `<div class="bar mb"><h2>${title}</h2>${icon("cancel", "x", "Close")}</div>${body}`;
  dlg.showModal();
}
function confirmAction(title, text, a, label, extra = "") {
  modal(
    title,
    `<p>${text}</p>${extra}<div class="row mt" style="justify-content:end">${action("cancel", "Cancel") + action(a, label, "", "btn primary")}</div>`,
  );
}
function filterList() {
  const text = $("#search")?.value.toLowerCase().trim() || "";
  const cat = $("#cat")?.value || "All";
  let count = 0;
  document.querySelectorAll("[data-text]").forEach((row) => {
    row.hidden =
      !row.dataset.text.includes(text) ||
      (!cat.startsWith("All") && row.dataset.cat !== cat);
    if (!row.hidden) count++;
  });
  if ($("#empty")) $("#empty").hidden = count > 0;
}
function fileChoice(file) {
  if (!file || !/\.pdf$/i.test(file.name) || file.size > 10 * 1024 * 1024) {
    $("#file").value = "";
    pickedFile = null;
    $("#filename").textContent = "Choose a PDF (up to 10 MB)";
    toast("Choose a PDF up to 10 MB.");
    return;
  }
  pickedFile = file;
  $("#filename").textContent = file.name;
  if (!$("#title").value)
    $("#title").value = file.name.replace(/\.pdf$/i, "").replace(/[-_]+/g, " ");
}
function wireDrop() {
  const el = $("#drop");
  if (!el) {
    $("#file").onchange = (e) => {
      pickedFile = e.target.files[0];
    };
    return;
  }
  el.ondragover = (e) => {
    e.preventDefault();
    el.classList.add("drag");
  };
  el.ondragleave = () => el.classList.remove("drag");
  el.ondrop = (e) => {
    e.preventDefault();
    el.classList.remove("drag");
    $("#file").files = e.dataTransfer.files;
    fileChoice(e.dataTransfer.files[0]);
  };
  $("#file").onchange = (e) => fileChoice(e.target.files[0]);
}

function preview() {
  const d = findDoc(id);
  if (!d)
    return page(
      empty(
        "file-question",
        "Notice unavailable",
        "This notice may have been archived.",
      ),
    );
  const back = staff ? "documents" : from;
  const selected = d.passages.filter(
    (p) => sourcePage === null || p.pg === sourcePage,
  );
  const sections = selected
    .map(
      (p) =>
        `<section class="passage"><small>${d.type === "PDF" ? (p.pg ? "Page " + p.pg : "Staff summary") : "Published text"}</small><p>${esc(p.body)}</p></section>`,
    )
    .join("");
  return page(
    `<div class="bar mb">${link("go:" + back, staff ? "Knowledge base" : back.startsWith("chat/") ? "Back to chat" : back === "saved" ? "Saved notices" : "Notice board", "files")}<div class="row">${staff ? (d.status === "Expired" ? "" : action("archive:" + id, live(d) ? "Archive" : "Restore", live(d) ? "archive" : "archive-restore")) + action("go:edit/" + id, "Edit", "pencil", "btn primary") : savedButton(d)}</div></div>
 <article class="card paper"><div class="bar"><div class="group"><img src="rgukt.png" alt="RGUKT" width="28"><div><h3>RGUKT RK Valley</h3><small>${esc(d.dept)}</small></div></div><span class="tag neutral">${d.type} · v${d.version}</span></div><hr class="sep">
 <small>${date(d.published)} · ${d.audience}${d.expiry ? " · Expires " + date(d.expiry) : ""}</small><h1>${esc(d.title)}</h1>
 ${d.file ? `<div class="row mb"><a class="btn" target="_blank" rel="noopener" href="/api/documents/${d.id}/file#page=${sourcePage || 1}">${ic("file-text")} Open original PDF</a>${sourcePage !== null ? link("showall", "View all passages") : ""}</div>` : ""}
 <div class="docbody">${d.type === "PDF" ? sections : `<p>${esc(d.content)}</p>`}</div><hr class="sep"><div class="bar"><small>${d.type === "PDF" ? "Searchable passages · Adjacent excerpts may overlap" : "Campus Mithra · " + esc(d.dept)}</small>${staff ? status(d) : ""}</div></article>
 ${staff ? "" : `<div class="center mt">${action("discuss:" + id, "Ask about this notice", "message-square")}</div>`}`,
    "narrow",
  );
}
function metrics() {
  return `<div class="metrics">${
    metric(
      "messages-square",
      db.stats.slice(-7).reduce((s, d) => s + d.total, 0),
      "Questions this week",
      "analytics",
    ) +
    metric(
      "files",
      db.docs.filter(live).length,
      "Active sources",
      "documents",
    ) +
    metric("inbox", questionCount(), "Awaiting reply", "questions")
  }</div>`;
}
function analytics() {
  const rows = db.stats.slice(-period),
    totals = [0, 0, 0, 0, 0, 0, 0],
    names = [],
    topics = {};
  rows.forEach((row, i) => {
    const k = Math.floor((i * 7) / period);
    totals[k] += row.total;
    names[k] ??= date(row.day).slice(0, 6);
    Object.entries(row.depts).forEach(
      ([key, n]) => (topics[key] = (topics[key] || 0) + n),
    );
  });
  const max = Math.max(1, ...totals),
    sum = (k) => rows.reduce((s, r) => s + r[k], 0);
  return page(
    head(
      "Analytics",
      "Activity in retained student conversations.",
      `<div class="chips">${[7, 28].map((t) => chip("period:" + t, t + " days", t === period)).join("")}</div>`,
    ) +
      `<div class="card"><div class="bar"><div><h2>Student questions</h2><p class="sub">${date(rows[0].day)} – ${date(today)}</p></div><h1>${sum("total")}</h1></div><div class="graph">${totals.map((v, i) => `<div><b>${v}</b><div style="height:${(v / max) * 75}%"></div><small>${names[i]}</small></div>`).join("")}</div>${period === 28 ? "<small>Each column covers four days.</small>" : ""}
 <div class="row"><span class="pill live">${sum("answered")} matched</span><span class="pill neutral">${sum("up")} helpful</span><span class="pill hold">${sum("down")} unhelpful</span></div></div>
 <div class="card mt stack"><h2>Questions by department</h2>${
   Object.entries(topics)
     .map(
       ([t, v]) =>
         `<div class="datarow"><span>${esc(t)}</span><div><div style="width:${(100 * v) / Math.max(1, ...Object.values(topics))}%"></div></div><strong>${v}</strong></div>`,
     )
     .join("") || "<p>No questions yet.</p>"
 }</div>
 ${user.branch === "Administration" ? `<div class="card mt stack"><h2>Recent feedback</h2>${db.feedback.map((f) => `<div><small>${date(f.day)}</small><p>${esc(f.body)}</p></div>`).join("") || "<p>No feedback yet.</p>"}</div>` : ""}`,
  );
}
function signin() {
  return `<section class="sign-page"><div class="bar">${brand()}</div><div class="sign-wrap"><div class="sign-left"><img src="library.png" class="hero" alt="RGUKT RK Valley"><h1 class="greeting">Welcome to <em>Campus Mithra</em></h1><p class="greet-sub">Your campus questions, answered.</p></div><form id="login" class="card sign-card stack"><h2>Sign in</h2><p class="muted">Use your @rguktrkv.ac.in email and Campus Mithra password.</p>
 ${field("Email address", '<input type="email" name="email" autocomplete="username" required placeholder="name@rguktrkv.ac.in">')}
 ${field("Password", '<input type="password" name="password" autocomplete="current-password" required placeholder="Enter your password">')}
 <button type="submit" class="btn primary grow">Sign in</button><small>Need access? Contact your Campus Mithra administrator.</small></form></div></section>`;
}

// Persistence and navigation. Never store credentials or account data in localStorage.
async function api(path, method = "GET", payload) {
  const form = payload instanceof FormData;
  const headers = { "X-CSRF-Token": csrf };
  if (payload && !form) headers["Content-Type"] = "application/json";
  const response = await fetch("/api/" + path, {
    method,
    headers,
    body: form ? payload : JSON.stringify(payload),
    credentials: "same-origin",
    cache: "no-store",
  });
  const result = await response
    .json()
    .catch(() => ({ error: "The server sent an unexpected response." }));
  if (!response.ok) {
    if (response.status === 401 && path !== "login") {
      user = null;
      db = {};
      await sessionInfo();
      render();
    }
    throw new Error(result.error || "Request failed.");
  }
  return result;
}
function setSession(s) {
  csrf = s.csrf;
  user = s.user;
  staff = user?.role === "staff";
  today = s.day;
  departments = s.departments;
  generation = s.generation;
}
async function sessionInfo() {
  setSession(await api("session"));
}
async function sync() {
  const next = await api("state");
  db = next;
  today = db.today;
}
function go(path) {
  closePop();
  dlg.close();
  document.body.classList.remove("nav-open");
  if (location.hash === "#" + path) return render();
  location.hash = path;
}
const loadingNames = {
  home: "Opening Campus Mithra", chat: "Opening chat", history: "Loading conversations",
  notices: "Loading notices", saved: "Loading bookmarks", notifications: "Checking updates",
  dashboard: "Loading dashboard", questions: "Loading questions", documents: "Loading sources",
  document: "Opening source", notice: "Opening notice", analytics: "Loading analytics",
  edit: "Opening editor", write: "Opening editor", upload: "Preparing upload", resolve: "Opening question",
};
function pageLoader(path) {
  const main = $("main");
  if (!main) return;
  const panel = document.createElement("div");
  panel.className = "page-loader";
  panel.setAttribute("role", "status");
  const rows = path === "chat"
    ? '<div class="ghost question"></div><div class="ghost reply"></div>'.repeat(2)
    : '<div class="ghost record"><i></i><i></i></div>'.repeat(4);
  panel.innerHTML = `<div class="load-caption"><span class="spinner"></span>${loadingNames[path] || "Loading"}</div>
    <div class="ghosts" aria-hidden="true">${rows}</div>`;
  main.inert = true;
  // Keep the current content for fast requests to avoid a flash of placeholders.
  const timer = setTimeout(() => {
    main.inert = false;
    main.prepend(panel);
  }, 160);
  return () => {
    clearTimeout(timer);
    main.inert = false;
    panel.remove();
  };
}
let stopPageLoader;
async function render(refresh = false) {
  const current = ++requestKey;
  stopPageLoader?.();
  stopPageLoader = null;
  closePop();
  dlg.close();
  document.body.classList.remove("nav-open");
  if (!user) {
    app.innerHTML = signin();
    return;
  }
  const homePath = staff ? "dashboard" : "home";
  const [path, n = "", pg = ""] = location.hash.slice(1).split("/");
  const staffRoutes = [
    "dashboard",
    "documents",
    "questions",
    "document",
    "upload",
    "write",
    "edit",
    "resolve",
    "analytics",
  ];
  route =
    Object.hasOwn(views, path) && staffRoutes.includes(path) === staff
      ? path
      : homePath;
  id = /^\d+$/.test(n) ? n : "";
  sourcePage = /^\d+$/.test(pg) ? Number(pg) : null;
  if (!refresh) {
    filter = "All";
    activeCat = "All";
    scope = "All sources";
    pickedFile = null;
    stopPageLoader = pageLoader(route);
  }
  try {
    if (!refresh) await sync();
    if (current !== requestKey) return;
    if (route === "notifications" && !db.seen) {
      await api("notifications/read", "POST");
      db.seen = true;
    }
    if (route === "chat" && !findChat(id)) route = "history";
    if (route === "resolve" && (!findQ(id) || findQ(id).answer))
      route = "questions";
    if (["edit", "notice", "document"].includes(route)) {
      const d = findDoc(id);
      if (d) {
        const details = await api("documents/" + id);
        if (current !== requestKey) return;
        Object.assign(d, details);
      } else route = staff ? "documents" : "notices";
    }
    if (current !== requestKey) return;
    document.title = "Campus Mithra · " + (staff ? "Staff" : "Student") + " portal";
    app.innerHTML = shell();
    if (route === "chat") $("main").scrollTop = $("main").scrollHeight;
    if ($("#file")) {
      wireDrop();
      $('textarea[name="answer"]').required = false;
    }
    if ($("#search")) filterList();
  } catch (err) {
    if (current === requestKey) {
      if ($(".startup")) app.innerHTML = '<p class="center mt">Could not load Campus Mithra. Refresh to retry.</p>';
      toast(err.message);
    }
  } finally {
    if (current === requestKey) {
      stopPageLoader?.();
      stopPageLoader = null;
    }
  }
}
async function updateView() {
  const y = $("main")?.scrollTop,
    searchText = $("#search")?.value,
    question = $("#askbox")?.value;
  await sync();
  await render(true);
  if ($("#search") && searchText) {
    $("#search").value = searchText;
    filterList();
  }
  if ($("#askbox") && question) $("#askbox").value = question;
  if ($("main")) $("main").scrollTop = y || 0;
}
async function job(work, label = "Saving…", button = document.activeElement) {
  if (busy) return;
  busy = true;
  const loader = $("#loading");
  const inline = button?.matches("button.btn.primary") ? button : null;
  const previous = inline && Array.from(inline.childNodes);
  if (inline) {
    inline.disabled = true;
    inline.setAttribute("aria-busy", "true");
    inline.innerHTML = `<span class="spinner"></span>${esc(label)}`;
  } else {
    loader.lastElementChild.textContent = label;
    loader.hidden = false;
  }
  try {
    await work();
  } catch (e) {
    toast(e.message || "Please try again.");
  } finally {
    if (inline) {
      inline.replaceChildren(...previous);
      inline.removeAttribute("aria-busy");
      inline.disabled = false;
    }
    loader.hidden = true;
    busy = false;
  }
}
async function ask(q, doc = null) {
  q = q.trim();
  if (!q) return $("#askbox")?.focus();
  if (busy) return;
  busy = true;
  const current = ++requestKey;
  const chat = route === "chat" ? Number(id) : null;
  const selected = scope === "All sources" ? "" : scope;
  const main = $("main");
  const wasTyping = document.activeElement === $("#askbox");
  let sent = false;
  try {
    if (!chat) main.innerHTML = conversation({ msg: [] });
    const box = $("#askbox");
    box.value = "";
    box.style.height = "auto";
    $(".send").disabled = true;
    $(".chat-thread").insertAdjacentHTML("beforeend", `
      <div class="user-bubble entering">${esc(q)}</div>
      <div class="assistant awaiting" role="status" aria-label="Campus Mithra is replying">
        <div class="msg-head"><img src="rgukt.png" alt=""><strong>Campus Mithra</strong></div>
        <div class="typing-dots" aria-hidden="true"><i></i><i></i><i></i></div>
      </div>`);
    main.scrollTop = main.scrollHeight;
    if (wasTyping) box.focus({ preventScroll: true });

    const r = await api("ask", "POST", { q, doc, chat, scope: selected });
    sent = true;
    if (current !== requestKey) return;
    // The server returns the saved turn and the current metadata for its citations.
    for (const doc of r.docs) {
      const existing = findDoc(doc.id);
      if (existing) Object.assign(existing, doc);
      else db.docs.unshift(doc);
    }
    const thread = findChat(r.chat) || { id: r.chat, title: r.title, msg: [] };
    thread.day = r.day;
    thread.msg.push({ id: r.message, q, scope: selected, mode: r.mode,
                      answer: r.answer, refs: r.refs, rating: "" });
    db.chats = [thread, ...db.chats.filter((c) => c.id !== r.chat)];
    today = db.today = r.today;
    const draft = box.value;
    const focused = document.activeElement === box;
    if (!chat) history.pushState(null, "", "#chat/" + r.chat);
    await render(true);
    $(".chat-thread .assistant:last-child")?.classList.add("entering");
    restoreDraft(draft, focused);
  } catch (err) {
    if (current !== requestKey) return;
    const draft = $("#askbox")?.value;
    await render(true);
    restoreDraft(draft || (sent ? "" : q), true);
    toast(sent ? "Question sent. Refresh to see the reply." : err.message);
  } finally {
    busy = false;
  }
}
function restoreDraft(text, focus) {
  const box = $("#askbox");
  if (!box) return;
  if (text) {
    box.value = text;
    box.dispatchEvent(new Event("input", { bubbles: true }));
  }
  if (focus) box.focus({ preventScroll: true });
}
async function publish(form) {
  const f = new FormData(form),
    editing = route === "edit",
    q = route === "resolve";
  if (editing) f.set("version", findDoc(id).version);
  if (route === "upload") f.set("type", "PDF");
  if (pickedFile) f.set("file", pickedFile);
  const result = await api(
    q
      ? "questions/" + id + "/answer"
      : editing
        ? "documents/" + id
        : "documents",
    editing ? "PUT" : "POST",
    f,
  );
  go(q ? "questions" : "document/" + result.id);
  toast(q ? "Your reply is now available." : "Published and indexed.");
}
document.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  const submit = e.submitter || f.querySelector('[type="submit"]');
  if (f.id === "login")
    return job(async () => {
      setSession(
        await api("login", "POST", Object.fromEntries(new FormData(f))),
      );
      history.replaceState(null, "", staff ? "#dashboard" : "#home");
      await render();
    }, "Signing in…", submit);
  if (f.id === "ask") return ask($("#askbox").value);
  if (f.id === "editor")
    return job(() => publish(f), route === "resolve" ? "Publishing reply…" :
      pickedFile ? "Indexing PDF…" : "Publishing…", submit);
  if (f.id === "feedback")
    return job(async () => {
      await api("feedback", "POST", { body: new FormData(f).get("feedback") });
      dlg.close();
      toast("Thank you for the feedback.");
    }, "Sending feedback…", submit);
});
document.addEventListener("input", (e) => {
  if (e.target.id === "search") filterList();
  if (e.target.id === "askbox") {
    e.target.style.height = "auto";
    e.target.style.height = e.target.scrollHeight + "px";
  }
});
document.addEventListener("change", (e) => {
  if (e.target.id === "cat") {
    activeCat = e.target.value;
    filterList();
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    closePop();
    document.body.classList.remove("nav-open");
  }
  if (
    e.target.id === "askbox" &&
    e.key === "Enter" &&
    !e.shiftKey &&
    !e.isComposing
  ) {
    e.preventDefault();
    ask(e.target.value);
  }
});
function change(path, method = "POST", obj, notice, label) {
  return job(async () => {
    await api(path, method, obj);
    dlg.close();
    await updateView();
    if (notice) toast(notice);
  }, label);
}
document.addEventListener("click", async (e) => {
  let el = e.target.closest("[data-a]");
  if (!el) {
    closePop();
    return;
  }
  const [key, v, p] = el.dataset.a.split(":");
  if (key === "profile")
    return pop(el, [
      ["account", "My profile", "circle-user-round"],
      ["logout", "Sign out", "log-out"],
    ]);
  if (key === "sources")
    return pop(
      el,
      ["All sources", ...departments].map((t) => [
        "scope:" + t,
        t,
        t === "All sources" ? "book-open" : "folder",
        t === scope,
      ]),
    );
  if (key === "manage")
    return pop(el, [
      ["go:document/" + v, "View source", "eye"],
      ["go:edit/" + v, "Edit notice", "pencil"],
      ["archive:" + v, live(findDoc(v)) ? "Archive" : "Restore", "archive"],
      ["remove:" + v, "Delete source", "trash-2"],
    ]);
  closePop();
  const c = findChat(id),
    m = c?.msg.find((row) => row.id == v),
    d = findDoc(v);
  switch (key) {
    case "go":
      go(v);
      break;
    case "new":
      go("home");
      break;
    case "side":
      if (innerWidth <= 820) document.body.classList.toggle("nav-open");
      else document.body.classList.toggle("collapsed");
      break;
    case "account":
      modal(
        "My profile",
        `<div class="group"><span class="avatar">${initials()}</span><div><b>${esc(user.name)}</b><p class="muted">${identity()}</p>${esc(user.email)}</div></div><hr class="sep">${action("logout", "Sign out", "log-out")}`,
      );
      break;
    case "logout":
      job(async () => {
        setSession(await api("logout", "POST"));
        db = {};
        from = "notices";
        go("signin");
      }, "Signing out…");
      break;
    case "refresh":
      job(() => render(), "Refreshing…");
      break;
    case "scope":
      scope = v;
      $("#scope").textContent = v;
      $("#askbox").focus();
      break;
    case "period":
      period = +v;
      render(true);
      break;
    case "filter":
      filter = v;
      job(updateView, "Filtering…");
      break;
    case "ask":
      ask(prompts[v][1]);
      break;
    case "open":
      from =
        route === "chat"
          ? "chat/" + id
          : route === "saved"
            ? "saved"
            : "notices";
      go("notice/" + v + (p ? "/" + p : ""));
      break;
    case "showall":
      go("notice/" + id);
      break;
    case "discuss":
      ask("What does “" + d.title + "” say?", d.id);
      break;
    case "save":
      change(
        "documents/" + v + "/bookmark",
        "POST",
        {},
        db.saved.includes(d.id) ? "Bookmark removed." : "Notice saved.",
        db.saved.includes(d.id) ? "Removing bookmark…" : "Saving bookmark…",
      );
      break;
    case "copy": {
      let t =
        m.answer +
        "\n" +
        m.refs
          .map((ref) => ref.title + (ref.url ? " " + ref.url : "") + (ref.pg ? " · p. " + ref.pg : ""))
          .join("\n");
      try {
        await navigator.clipboard.writeText(t);
        toast("Answer copied.");
      } catch {
        modal(
          "Copy answer",
          `<textarea class="grow" rows="6" readonly>${esc(t)}</textarea>`,
        );
        dlg.querySelector("textarea").select();
      }
      break;
    }
    case "up":
    case "down":
      change(
        "messages/" + v + "/rate",
        "POST",
        { rating: m.rating === key ? "" : key },
        "Feedback recorded.",
        "Saving rating…",
      );
      break;
    case "forward":
      confirmAction(
        "Ask the campus office?",
        "The selected department may publish your question and reply as an FAQ. Leave out personal details.",
        "send:" + v,
        "Send question",
        field("Send to department", select("recipient", departments,
          m?.scope || m?.refs?.[0]?.dept || (scope === "All sources" ? "Administration" : scope),
          "Department")),
      );
      break;
    case "send":
      change(
        "messages/" + v + "/forward",
        "POST",
        { dept: $("#recipient").value },
        "Added to the staff queue.",
        "Sending question…",
      );
      break;
    case "delete":
      if (busy) return toast("Wait for the current request to finish.");
      if (!findChat(v)) return;
      confirmAction(
        "Delete this chat?",
        `This permanently deletes <strong>“${esc(findChat(v).title)}”</strong>. Questions already sent to staff stay in their queue.`,
        "confirmdelete:" + v,
        "Delete chat",
      );
      break;
    case "confirmdelete":
      job(async () => {
        await api("chats/" + v, "DELETE");
        dlg.close();
        db.chats = db.chats.filter((chat) => chat.id != v);
        if (route === "chat" && id == v) {
          history.replaceState(null, "", "#history");
          await render(true);
        } else {
          await updateView();
        }
        toast("Chat deleted.");
      }, "Deleting chat…", el);
      break;
    case "archive":
      change(
        "documents/" + v,
        "PATCH",
        { archived: live(d) },
        live(d) ? "Notice archived." : "Notice restored.",
        live(d) ? "Archiving…" : "Restoring…",
      );
      break;
    case "remove":
      confirmAction(
        "Delete source?",
        "This removes the notice, PDF, indexed passages and bookmarks. You can archive it instead.",
        "confirmremove:" + v,
        "Delete source",
      );
      break;
    case "confirmremove":
      change("documents/" + v, "DELETE", undefined, "Source deleted.", "Deleting source…");
      break;
    case "cancel":
      dlg.close();
      break;
    case "help":
      modal(
        "Help & feedback",
        `<div class="stack"><p>${staff ? "Add a source to publish a campus notice. Use Student questions to reply to an unresolved question." : "Ask a question, then open the cited notice to check the answer. Bookmark notices to save them."}</p><p class="muted">${generation === "gemini" ? "Gemini receives your question and relevant notices or official website text. " : ""}Avoid entering personal information.</p><form class="stack" id="feedback">${field("Feedback for Administration", area("feedback", "What could be easier?"))}<button class="btn primary" type="submit">Send feedback</button></form></div>`,
      );
      break;
  }
});
window.addEventListener("hashchange", () => render());
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
(async () => {
  try {
    await sessionInfo();
    await render();
  } catch (e) {
    app.innerHTML =
      '<p class="center mt">Cannot connect to Campus Mithra. Start the Flask server and refresh this page.</p>';
  }
})();
