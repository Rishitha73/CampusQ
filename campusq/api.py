"""Same-origin API. Never trust a role, identity or source citation from the browser."""

from datetime import date, timedelta
from collections import Counter, defaultdict
import io, hashlib
from flask import Blueprint, abort, g, jsonify, request, send_file, current_app
from sqlalchemy import select, delete, func
from werkzeug.utils import secure_filename
from . import required, official
from .models import (
    Document,
    Chunk,
    Chat,
    Ticket,
    Follower,
    Message,
    Bookmark,
    Feedback,
    now,
    today,
)
from .rag import (
    DEPTS,
    AUDIENCES,
    active,
    allowed,
    build_index,
    extract_pdf,
    retrieve,
    conversational_reply,
    generate,
)

api = Blueprint("api", __name__)
student = required("student")
staff = required("staff")


def data():
    obj = (
        request.form
        if request.mimetype == "multipart/form-data"
        else request.get_json()
    )
    if not hasattr(obj, "get"):
        abort(400, "Expected a form or JSON object.")
    return obj


def field(obj, key, size, optional=False):
    v = obj.get(key, "")
    if (
        not isinstance(v, str)
        or "\x00" in v
        or len(v) > size
        or not optional
        and not v.strip()
    ):
        abort(400, f"Check the {key} field (maximum {size} characters).")
    return v.strip()


def number(value):
    if not str(value).isdigit() or len(str(value)) > 9:
        abort(400, "Invalid record number.")
    return int(value)


def ok(**kwargs):
    g.db.commit()
    return jsonify(ok=True, **kwargs)


def fetch_document(ident):
    stmt = select(Document).where(Document.id == ident)
    if g.user.role == "student":
        stmt = stmt.where(allowed(g.user))
    else:
        stmt = stmt.where(Document.dept == g.user.branch)
    d = g.db.scalar(stmt)
    if d is None:
        abort(404, "Notice unavailable.")
    return d


def display(d):
    status = (
        "Archived"
        if d.archived
        else "Expired" if d.expiry and d.expiry < today() else "Published"
    )
    return dict(
        id=d.id,
        title=d.title,
        dept=d.dept,
        audience=d.audience,
        published=d.published.date().isoformat(),
        expiry=d.expiry,
        status=status,
        version=d.version,
        type=d.kind,
        file=d.filename,
    )


def get_ticket(ident):
    ticket = g.db.get(Ticket, ident)
    if ticket is None:
        abort(404, "Question not found.")
    return ticket


def message(ident):
    msg = g.db.scalar(
        select(Message).join(Chat).where(Message.id == ident, Chat.owner == g.user.id)
    )
    if not msg:
        abort(404, "Question not found.")
    return msg


def serialize_message(m, docs):
    refs = m.refs or []
    mode = m.mode
    answer = m.answer
    # Old responses may contain uncited advice from before source-only generation.
    if mode in {"general", "hybrid", "overview"}:
        mode, answer, refs = "outdated", None, []
    if m.ticket:
        ticket = get_ticket(m.ticket)
        if not ticket.answer:
            mode = "waiting"
        else:
            d = docs.get(ticket.answer)
            if d:
                refs = [
                    dict(
                        doc=d.id,
                        version=d.version,
                        pg=1,
                        quote=d.content,
                        title=d.title,
                        dept=d.dept,
                    )
                ]
                answer = d.content
                mode = "staff"
            else:
                mode = "outdated"
    if any(
        (r["url"] not in official.URLS if "url" in r else
         r["doc"] not in docs or docs[r["doc"]].version != r["version"])
        for r in refs
    ):
        mode = "outdated"
        refs = []
        answer = None
    return dict(
        id=m.id, q=m.question, scope=m.scope, rating=m.rating, answer=answer, refs=refs, mode=mode
    )


def staff_state():
    department = g.user.branch
    counts = dict(
        g.db.execute(
            select(Follower.ticket, func.count()).join(Ticket)
            .where(Ticket.dept == department).group_by(Follower.ticket)
        ).all()
    )
    questions = [
        dict(
            id=t.id,
            q=t.question,
            dept=t.dept,
            audience=t.audience,
            count=counts.get(t.id, 0),
            day=t.created.date().isoformat(),
            answer=t.answer,
        )
        for t in g.db.scalars(select(Ticket).where(Ticket.dept == department).order_by(Ticket.created.desc()))
    ]
    start = now().date() - timedelta(days=27)
    stats = [
        dict(
            day=(start + timedelta(days=i)).isoformat(),
            total=0,
            depts={},
            answered=0,
            up=0,
            down=0,
        )
        for i in range(28)
    ]
    for m in g.db.scalars(select(Message).where(
        Message.created >= start, Message.mode.not_in(("welcome", "social", "gemini_chat"))
    )):
        index = (m.created.date() - start).days
        if not 0 <= index < len(stats):
            continue
        row = stats[index]
        dept = m.refs[0]["dept"] if m.refs else m.scope or "Other"
        if dept != department:
            continue
        row["total"] += 1
        row["answered"] += bool(m.refs)
        row["depts"][dept] = row["depts"].get(dept, 0) + 1
        if m.rating in ("up", "down"):
            row[m.rating] += 1
    feedback = [
        dict(body=f.body, day=f.created.date().isoformat())
        for f in g.db.scalars(select(Feedback).order_by(Feedback.id.desc()).limit(40))
    ] if department == "Administration" else []
    return dict(questions=questions, stats=stats, feedback=feedback)


@api.get("/state")
@required()
def state():
    staff_mode = g.user.role == "staff"
    stmt = select(Document).order_by(Document.published.desc())
    if not staff_mode:
        stmt = stmt.where(allowed(g.user))
    else:
        stmt = stmt.where(Document.dept == g.user.branch)
    docs = {d.id: d for d in g.db.scalars(stmt)}
    result = dict(
        docs=[display(d) for d in docs.values()],
        today=today(),
        saved=[],
        chats=[],
        news=[],
        questions=[],
    )
    if staff_mode:
        result.update(staff_state())
        return jsonify(result)
    uid = g.user.id
    result["saved"] = [
        n
        for n in g.db.scalars(select(Bookmark.doc).where(Bookmark.owner == uid))
        if n in docs
    ]
    grouped = defaultdict(list)
    for m in g.db.scalars(
        select(Message).join(Chat).where(Chat.owner == uid).order_by(Message.id)
    ):
        grouped[m.chat].append(serialize_message(m, docs))
    result["chats"] = [
        dict(
            id=c.id, title=c.title, day=c.updated.date().isoformat(), msg=grouped[c.id]
        )
        for c in g.db.scalars(
            select(Chat).where(Chat.owner == uid).order_by(Chat.updated.desc())
        )
    ]
    replies = set(
        g.db.scalars(select(Ticket.answer).join(Follower).where(Follower.owner == uid))
    )
    result["news"] = [
        dict(
            title=(
                "The office replied to your question"
                if d.id in replies
                else "Campus notice"
            ),
            detail=d.title,
            doc=d.id,
            day=d.published.date().isoformat(),
        )
        for d in list(docs.values())[:30]
    ]
    result["seen"] = all(
        g.user.seen and g.user.seen >= d.published for d in docs.values()
    )
    return jsonify(result)


@api.post("/notifications/read")
@student
def seen():
    g.user.seen = now()
    return ok()


@api.get("/documents/<int:ident>")
@required()
def details(ident):
    d = fetch_document(ident)
    chunks = g.db.execute(
        select(Chunk.page, Chunk.body).where(Chunk.doc == ident).order_by(Chunk.id)
    ).all()
    return jsonify(
        **display(d),
        content=d.content,
        passages=[dict(pg=p, body=b) for p, b in chunks],
    )


@api.get("/documents/<int:ident>/file")
@required()
def download(ident):
    d = fetch_document(ident)
    if not d.pdf:
        abort(404, "This notice has no PDF.")
    return send_file(
        io.BytesIO(d.pdf),
        mimetype="application/pdf",
        download_name=d.filename,
        as_attachment=False,
    )


def publish(obj, doc=None, ticket=None):
    title = field(obj, "title", 160)
    dept = field(obj, "dept", 80)
    audience = field(obj, "audience", 32)
    if dept not in DEPTS or audience not in AUDIENCES:
        abort(400, "Choose a listed department and audience.")
    if dept != g.user.branch:
        abort(403, "You can publish only for your assigned department.")
    if ticket and (ticket.answer or audience not in ("All students", ticket.audience)):
        abort(409, "Check the question status and audience.")
    expiry = field(obj, "expiry", 10, True) or None
    if expiry:
        try:
            expiry = date.fromisoformat(expiry).isoformat()
        except ValueError:
            abort(400, "Invalid expiry date.")
        if expiry < today():
            abort(400, "Choose today or a later expiry date.")
    upload = request.files.get("file")
    if doc and str(doc.version) != str(obj.get("version")):
        abort(409, "This notice changed. Reopen it before editing.")
    if ticket and upload:
        abort(400, "Use a text reply.")
    pdf = upload.read() if upload else (doc.pdf if doc else None)
    kind = (
        "FAQ" if ticket else "PDF" if pdf is not None else doc.kind if doc else "Notice"
    )
    if obj.get("type") == "PDF" and pdf is None:
        abort(400, "Choose a PDF.")
    body = field(obj, "answer", 20000, kind == "PDF")
    pages = extract_pdf(pdf) if pdf is not None else []
    if body:
        pages.insert(0, (0 if pdf else 1, body))
    chunks = build_index(title, pages)
    if doc is None:
        doc = Document()
        g.db.add(doc)
    else:
        g.db.execute(delete(Chunk).where(Chunk.doc == doc.id))
    doc.title = title
    doc.kind = kind
    doc.author = g.user.id
    doc.dept = dept
    doc.content = body
    doc.audience = audience
    doc.expiry = expiry
    doc.published = now()
    doc.archived = False
    if upload:
        doc.pdf = pdf
        doc.filename = (
            secure_filename(upload.filename).rsplit(".", 1)[0][:180] or "notice"
        ) + ".pdf"
    g.db.flush()
    for c in chunks:
        c.doc = doc.id
    g.db.add_all(chunks)
    if ticket:
        ticket.answer = doc.id
        ticket.resolved = now()
    return ok(id=doc.id)


@api.post("/documents")
@staff
def create():
    return publish(data())


@api.put("/documents/<int:ident>")
@staff
def edit(ident):
    return publish(data(), fetch_document(ident))


@api.patch("/documents/<int:ident>")
@staff
def visibility(ident):
    d = fetch_document(ident)
    archived = data().get("archived")
    if type(archived) != bool:
        abort(400)
    if not archived and d.expiry and d.expiry < today():
        abort(400, "Edit the expired notice to set a new date.")
    d.archived = archived
    return ok()


@api.delete("/documents/<int:ident>")
@staff
def remove(ident):
    d = fetch_document(ident)
    g.db.delete(d)
    return ok()


@api.post("/documents/<int:ident>/bookmark")
@student
def bookmark(ident):
    d = fetch_document(ident)
    key = (g.user.id, d.id)
    saved = g.db.get(Bookmark, key)
    if saved:
        g.db.delete(saved)
    else:
        g.db.add(Bookmark(owner=g.user.id, doc=ident))
    return ok()


@api.post("/ask")
@student
def ask():
    obj = data()
    q = field(obj, "q", 500)
    scope = field(obj, "scope", 80, True)
    if scope and scope not in DEPTS:
        abort(400, "Invalid search scope.")
    doc_id = number(obj["doc"]) if obj.get("doc") else None
    if doc_id:
        fetch_document(doc_id)
    c = None
    if obj.get("chat"):
        c = g.db.get(Chat, number(obj["chat"]))
        if not c or c.owner != g.user.id:
            abort(404, "Conversation not found.")
    fallback = conversational_reply(q, g.user.name)
    previous = None
    online = current_app.config["OFFICIAL_LOOKUP"]
    lookup = official.lookup(q) if online and not (fallback or scope or doc_id) else None
    passages = [] if fallback else retrieve(g.db, g.user, q, scope, doc_id)
    if (
        not fallback
        and c
        and len(q.split()) <= 7
        and q.lower().startswith(
            (
                "what about",
                "and ",
                "how about",
                "when does it",
                "is it",
                "can i do that",
            )
        )
    ):
        last = g.db.scalar(
            select(Message)
            .where(Message.chat == c.id, Message.mode.not_in(("welcome", "social", "gemini_chat")))
            .order_by(Message.id.desc())
        )
        if last and (not scope or scope == last.scope):
            previous = last.question
        if previous and online and not (lookup or scope or doc_id) and last.refs and "url" in last.refs[0]:
            lookup = official.lookup(previous)
        if (previous and not passages and last.refs and "doc" in last.refs[0]
                and (not doc_id or doc_id == last.refs[0]["doc"])):
            passages = retrieve(
                g.db, g.user, last.question.rstrip("?.! ") + " " + q, scope, last.refs[0]["doc"]
            )
    # Release any database transaction while waiting on an optional external model.
    g.db.commit()
    public = official.passage(lookup, q)
    if public:
        passages = [public, *passages[:3]]
    ans, refs, mode = generate(
        q, passages, current_app.config, previous=previous, fallback=fallback,
        scoped=bool(scope or doc_id),
    )
    local = [r for r in refs if "doc" in r]
    visible = {}
    if local:
        visible = {d.id: d for d in g.db.scalars(
            select(Document).where(allowed(g.user), Document.id.in_([r["doc"] for r in local]))
        )}
        if any(r["doc"] not in visible or visible[r["doc"]].version != r["version"] for r in local):
            abort(409, "The source changed. Ask again.")
    if not c:
        c = Chat(owner=g.user.id, title=q[:70])
        g.db.add(c)
        g.db.flush()
    c.updated = now()
    m = Message(chat=c.id, question=q, scope=scope, mode=mode, answer=ans, refs=refs)
    g.db.add(m)
    g.db.flush()
    return ok(chat=c.id, message=m.id, mode=mode, answer=ans, refs=refs,
              title=c.title, day=c.updated.date().isoformat(), today=today(),
              docs=[display(d) for d in visible.values()])


@api.delete("/chats/<int:ident>")
@student
def delete_chat(ident):
    chat = g.db.get(Chat, ident)
    if not chat or chat.owner != g.user.id:
        abort(404)
    g.db.delete(chat)
    return ok()


@api.post("/messages/<int:ident>/rate")
@student
def rate(ident):
    m = message(ident)
    value = data().get("rating")
    if value not in ("up", "down", ""):
        abort(400)
    m.rating = value
    return ok()


@api.post("/messages/<int:ident>/forward")
@student
def forward(ident):
    m = message(ident)
    if m.ticket and not get_ticket(m.ticket).answer:
        return ok(id=m.ticket)
    dept = field(data(), "dept", 80)
    if dept not in DEPTS:
        abort(400, "Choose a department to receive your question.")
    m.scope = dept
    audience = g.user.batch + " students"
    normalized = " ".join(m.question.casefold().split()).rstrip("?.!")
    key = hashlib.sha256(
        (dept + "|" + audience + "|" + normalized).encode()
    ).hexdigest()
    t = g.db.scalar(select(Ticket).where(Ticket.key == key))
    if t and t.answer:
        t.key = None
        g.db.flush()
        t = None
    if not t:
        t = Ticket(question=m.question, key=key, dept=dept, audience=audience)
        g.db.add(t)
        g.db.flush()
    m.ticket = t.id
    m.refs = []
    m.answer = None
    m.mode = "waiting"
    if not g.db.get(Follower, (t.id, g.user.id)):
        g.db.add(Follower(ticket=t.id, owner=g.user.id))
    return ok(id=t.id)


@api.post("/questions/<int:ident>/answer")
@staff
def answer_ticket(ident):
    ticket = g.db.scalar(
        select(Ticket)
        .where(Ticket.id == ident, Ticket.dept == g.user.branch)
        .with_for_update()
    )
    if not ticket:
        abort(404)
    return publish(data(), ticket=ticket)


@api.post("/feedback")
@required()
def feedback():
    g.db.add(Feedback(owner=g.user.id, body=field(data(), "body", 2000)))
    return ok()
