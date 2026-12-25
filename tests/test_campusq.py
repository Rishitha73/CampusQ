"""Run with python -m pytest. The standard suite only uses temporary databases."""

import io, os, secrets, shutil
from datetime import timedelta
from unittest.mock import MagicMock, Mock
import pymupdf, pytest, requests
from sqlalchemy import select
from campusq import create_app, add_user
from campusq.models import Document, Chunk, now
from campusq.rag import extract_pdf, grounded_result, ROOT


@pytest.fixture()
def app(tmp_path):
    opts = dict(
        TESTING=True,
        SECRET_KEY=secrets.token_hex(32),
        GEMINI_API_KEY="",
        DATABASE_URL="sqlite:///" + (tmp_path / "test.sqlite").as_posix(),
    )
    a = create_app(opts)
    with a.extensions["session_factory"]() as db:
        for role, name, batch in [
            ("staff", "staff", ""),
            ("student", "rishi", "E3"),
            ("student", "ravi", "E2"),
            ("student", "alex", "E3"),
        ]:
            add_user(db, name + "@rguktrkv.ac.in", "test-password", name, role, batch, "Examinations" if role == "staff" else "")
        for dept in ["Hostel", "Administration", "Library", "Scholarships"]:
            add_user(db, dept.lower() + "@rguktrkv.ac.in", "test-password", dept, "staff", branch=dept)
        db.commit()
    yield a
    a.extensions["session_factory"].kw["bind"].dispose()


def login(app, who):
    c = app.test_client()
    s = c.get("/api/session").get_json()
    response = c.post(
        "/api/login",
        json=dict(email=who + "@rguktrkv.ac.in", password="test-password"),
        headers={"X-CSRF-Token": s["csrf"]},
    )
    assert response.status_code == 200
    c.environ_base["HTTP_X_CSRF_TOKEN"] = response.json["csrf"]
    return c


def create_pdf(lines, scan=False):
    with pymupdf.open() as pdf:
        for line in lines:
            p = pdf.new_page()
            p.insert_text((35, 72), line, fontsize=15)
            if scan:
                jpg = p.get_pixmap().tobytes("png")
                p = pdf.new_page()
                p.insert_image(p.rect, stream=jpg)
                pdf.delete_page(0)
        return pdf.tobytes()


def notice(**kwargs):
    return dict(
        {
            "title": "E3 exam fee deadline",
            "answer": "Pay the E3 exam fee by 15 January 2027.",
            "dept": "Examinations",
            "audience": "E3 students",
        },
        **kwargs,
    )


def ask(c, q="When is the E3 exam fee deadline?", **kwargs):
    response = c.post("/api/ask", json=dict(q=q, **kwargs))
    assert response.status_code == 200, response.json
    return response.json


def test_hosted_settings(monkeypatch):
    from sqlalchemy.engine import make_url
    from campusq.models import database

    settings = dict(TESTING=True, HOSTED=True, SECRET_KEY=secrets.token_hex(32),
                    DATABASE_URL="sqlite:///:memory:")
    with pytest.raises(ValueError, match="PostgreSQL"):
        create_app(settings)
    settings["DATABASE_URL"] = "postgresql://user:a%40b@db.example.test:5432/postgres"
    with pytest.raises(ValueError, match="SECRET_KEY"):
        create_app({**settings, "SECRET_KEY": ""})
    monkeypatch.setattr("campusq.database", lambda url: database("sqlite:///:memory:"))
    hosted = create_app(settings)
    url = make_url(hosted.config["DATABASE_URL"])
    assert url.query["sslmode"] == "require" and url.password == "a@b"
    client = hosted.test_client()
    assert client.get("/healthz").json == {"status": "ok"}
    assert "Secure" in client.get("/api/session").headers["Set-Cookie"]


def test_hosted_demo_officer_restriction(app):
    with app.extensions["session_factory"]() as db:
        add_user(db, "demo.cse@rguktrkv.ac.in", "test-password", "Demo", "staff", branch="CSE")
        db.commit()
    demo = login(app, "demo.cse")
    app.config["HOSTED"] = True
    assert demo.get("/api/state").status_code == 401
    guest = app.test_client()
    csrf = guest.get("/api/session").json["csrf"]
    assert guest.post("/api/login", json=dict(email="demo.cse@rguktrkv.ac.in",
                      password="test-password"), headers={"X-CSRF-Token": csrf}).status_code == 401
    assert login(app, "staff").get("/api/state").status_code == 200
    assert login(app, "rishi").get("/api/state").status_code == 200


def test_session_and_roles(app):
    guest = app.test_client()
    assert guest.get("/api/state").status_code == 401
    assert guest.post("/api/login", json={}).status_code == 403
    s = login(app, "rishi")
    assert s.post("/api/documents", json=notice()).status_code == 403
    assert s.post("/api/questions/1/answer", json=notice()).status_code == 403
    assert s.get("/api/session").json["user"]["role"] == "student"
    assert s.post("/api/logout").status_code == 200
    assert s.get("/api/state").status_code == 401


def test_pdf_page_search_access_and_scope(app):
    a = login(app, "staff")
    s = login(app, "rishi")
    other = login(app, "ravi")
    pdf = create_pdf(
        [
            "Hall tickets will be at the academic block.",
            "The E3 exam fee deadline is 15 January 2027.",
        ]
    )
    r = a.post(
        "/api/documents", data=notice(answer="", file=(io.BytesIO(pdf), "fees.pdf"))
    )
    assert r.status_code == 200, r.json
    k = r.json["id"]
    path = f"/api/documents/{k}"
    assert s.get(path + "/file").data == pdf
    result = ask(s)
    assert result["mode"] == "excerpt"
    assert "15 January" in result["answer"] and result["refs"][0]["pg"] == 2
    assert other.get(path + "/file").status_code == 404
    assert other.get(path).status_code == 404
    assert ask(other)["mode"] == "missing"
    assert ask(s, scope="Hostel")["mode"] == "missing"
    assert s.post(path + "/bookmark").status_code == 200
    assert s.get("/api/state").json["saved"] == [k]
    assert s.post("/api/notifications/read").status_code == 200
    assert s.get("/api/state").json["seen"]
    assert a.patch(path, json={"archived": True}).status_code == 200
    assert not s.get("/api/state").json["saved"]
    assert s.get(path + "/file").status_code == 404
    assert ask(s)["mode"] == "missing"
    assert a.patch(path, json={"archived": False}).status_code == 200
    assert a.delete(path).status_code == 200
    assert s.get(path).status_code == 404
    with app.extensions["session_factory"]() as db:
        assert not db.scalar(select(Chunk.id))


def test_version_and_expiry(app):
    a = login(app, "staff")
    s = login(app, "rishi")
    k = a.post("/api/documents", json=notice()).json["id"]
    path = "/api/documents/" + str(k)
    assert "15 January" in ask(s)["answer"]
    update = notice(
        answer="The E3 exam fee deadline is extended to 18 January 2027.", version=1
    )
    assert a.put(path, json=update).status_code == 200
    assert a.put(path, json=update).status_code == 409
    old = s.get("/api/state").json["chats"][0]["msg"][0]
    assert old["mode"] == "outdated" and not old["answer"]
    assert "18 January" in ask(s)["answer"]
    with app.extensions["session_factory"]() as db:
        db.get(Document, k).expiry = (now().date() - timedelta(days=1)).isoformat()
        db.commit()
    assert s.get(path).status_code == 404
    assert ask(s)["mode"] == "missing"
    assert a.get(path).json["status"] == "Expired"


def test_chat_isolation_and_feedback(app):
    a = login(app, "staff")
    s = login(app, "rishi")
    other = login(app, "alex")
    a.post("/api/documents", json=notice())
    entry = ask(s)
    k = entry["chat"]
    mid = entry["message"]
    assert other.delete("/api/chats/" + str(k)).status_code == 404
    assert other.post("/api/ask", json=dict(q="Hi", chat=k)).status_code == 404
    assert (
        other.post(f"/api/messages/{mid}/rate", json={"rating": "up"}).status_code
        == 404
    )
    assert not other.get("/api/state").json["chats"]
    assert s.post(f"/api/messages/{mid}/rate", json={"rating": "up"}).status_code == 200
    assert (
        s.post("/api/feedback", json={"body": "Useful deadline notice"}).status_code
        == 200
    )
    st = a.get("/api/state").json
    assert not st["feedback"]
    assert login(app, "administration").get("/api/state").json["feedback"][0]["body"] == "Useful deadline notice"
    assert st["stats"][-1]["up"] == 1
    assert s.delete("/api/chats/" + str(k)).status_code == 200
    assert not s.get("/api/state").json["chats"]


def test_queue_and_replies(app):
    a = login(app, "staff")
    s = login(app, "rishi")
    second = login(app, "alex")
    a.post(
        "/api/documents",
        json=notice(title="Mid semester exams", answer="The exams start next Monday."),
    )
    for c in (s, second):
        result = ask(c)
        assert result["mode"] == "missing"
        path = "/api/messages/" + str(result["message"]) + "/forward"
        ticket = c.post(path, json={"dept": "Examinations"}).json["id"]
        assert c.post(path, json={"dept": "Examinations"}).json["id"] == ticket
    qs = a.get("/api/state").json["questions"]
    assert len(qs) == 1 and qs[0]["count"] == 2
    url = f"/api/questions/{ticket}/answer"
    assert a.post(url, json=notice(audience="E2 students")).status_code == 409
    assert a.post(url, json=notice()).status_code == 200
    assert a.post(url, json=notice()).status_code == 409
    for c in (s, second):
        st = c.get("/api/state").json
        assert st["chats"][0]["msg"][0]["mode"] == "staff"
        assert "office replied" in st["news"][0]["title"]
        assert "15 January" in ask(c)["answer"]


def test_reject_bad_documents(app):
    a = login(app, "staff")
    assert (
        a.post(
            "/api/documents", data=notice(file=(io.BytesIO(b"not a pdf"), "x.pdf"))
        ).status_code
        == 400
    )
    assert a.post("/api/documents", json=notice(expiry="2001-01-01")).status_code == 400
    assert a.post("/api/documents", json=notice(audience="Public")).status_code == 400
    assert not a.get("/api/state").json["docs"]


def test_only_database_answers(app, monkeypatch):
    import json

    staff = login(app, "staff")
    student = login(app, "rishi")
    other = login(app, "ravi")
    staff.post("/api/documents", json=notice())
    app.config["GEMINI_API_KEY"] = "mock"
    call = Mock()
    monkeypatch.setattr("campusq.rag.requests.post", call)

    def respond(answer, sources, guidance):
        text = json.dumps(dict(answer=answer, sources=sources, guidance=guidance))
        call.return_value.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": text}]}}]
        }

    def sent():
        return json.loads(call.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"])

    respond("Pay by 15 January 2027.", [1], "Set aside money in 3 installments.")
    result = ask(student, "When is the E3 exam fee deadline and how can I budget for it?")
    assert result["mode"] == "gemini"
    assert "3 installments" not in result["answer"]
    assert result["refs"][0]["quote"] == sent()["passages"][0]["text"]
    assert len(result["refs"]) == 1
    call.reset_mock()
    assert ask(other)["mode"] == "missing"
    assert ask(student, "Explain a stack in data structures")["mode"] == "missing"
    assert call.call_count == 2 and sent()['passages'] == []
    respond("", [], "")
    assert ask(student)["mode"] == "missing"
    call.side_effect = requests.Timeout()
    assert ask(other)["mode"] == "missing"


def test_gemini_and_outage(app, monkeypatch):
    a = login(app, "staff")
    s = login(app, "rishi")
    a.post("/api/documents", json=notice())
    app.config["GEMINI_API_KEY"] = "test-only-mock"
    call = Mock()
    monkeypatch.setattr("campusq.rag.requests.post", call)
    call.return_value.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": '{"answer":"Pay by 15 January 2027.","sources":[1]}'}
                    ]
                }
            }
        ]
    }
    assert ask(s)["mode"] == "gemini"
    assert call.call_args.kwargs["headers"]["x-goog-api-key"] == "test-only-mock"
    call.side_effect = requests.Timeout()
    assert ask(s)["mode"] == "excerpt"
    with pytest.raises(ValueError):
        grounded_result(
            {"answer": "Pay by 21 January", "sources": [1]},
            [{"quote": "15 January", "title": "Notice"}],
        )
    with pytest.raises(ValueError):
        grounded_result(
            {"answer": "Example", "sources": [2]}, [{"quote": "Text", "title": "Title"}]
        )


@pytest.mark.skipif(
    not shutil.which("tesseract"), reason="Optional English OCR not installed"
)
def test_ocr():
    result = extract_pdf(create_pdf(["The library closes at six every Friday."], True))
    assert "library" in result[0][1].lower()


def test_persistence_and_imprecise_wording(app):
    a = login(app, "hostel")
    a.post(
        "/api/documents",
        json=notice(
            title="Hostel outpass procedure",
            dept="Hostel",
            answer="Submit your hostel outpass application to the warden one day before leaving.",
        ),
    )
    b = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": app.secret_key,
            "DATABASE_URL": app.config["DATABASE_URL"],
            "GEMINI_API_KEY": "",
        }
    )
    assert (
        "warden" in ask(login(b, "rishi"), "How do I apply for an out pass?")["answer"]
    )
    b.extensions["session_factory"].kw["bind"].dispose()


def test_included_demo_file(app):
    a = login(app, "staff")
    s = login(app, "rishi")
    pdf = ROOT / "examples" / "Exam_Fee_Notice.pdf"
    with pdf.open("rb") as stream:
        response = a.post(
            "/api/documents", data=notice(answer="", file=(stream, pdf.name))
        )
    assert response.status_code == 200
    result = ask(s, "What is the last date to pay the E3 exam fee?")
    assert result["refs"][0]["pg"] == 2
    assert "15 January 2027" in result["answer"]
    updated = create_pdf(["The E3 exam fee deadline is now 18 January 2027."])
    path = "/api/documents/" + str(response.json["id"])
    assert (
        a.put(
            path,
            data=notice(answer="", version="1", file=(io.BytesIO(updated), "new.pdf")),
        ).status_code
        == 200
    )
    assert "18 January" in ask(s)["answer"]
    assert s.get(path + "/file").data == updated


def test_explicit_source_requires_relevance(app):
    a = login(app, "staff")
    s = login(app, "rishi")
    k = a.post("/api/documents", json=notice()).json["id"]
    assert ask(s, "Where can I buy a telescope?", doc=k)["mode"] == "missing"


def test_campus_overview(app, monkeypatch):
    student = login(app, "rishi")
    staff = login(app, "staff")
    q = "tell me about the camous"
    assert "residential" in ask(student, q)["answer"]
    staff.post("/api/documents", json=notice())
    result = ask(student, q)
    assert result["mode"] == "profile"
    assert result["answer"] == ask(student, "Tell me about the campus.")["answer"]
    assert not result["refs"]
    assert ask(student, "Hostel life", chat=result["chat"])["mode"] == "profile"
    assert ask(student, "What is the hostel fee?")["mode"] == "missing"
    assert not ask(login(app, "ravi"), q)["refs"]
    assert ask(student, q, scope="Library")["mode"] == "missing"
    assert ask(student, "What is the campus bus fee?")["mode"] == "missing"
    app.config["GEMINI_API_KEY"] = "mock"
    call = Mock()
    monkeypatch.setattr("campusq.rag.requests.post", call)
    call.return_value.json.return_value = {"candidates": [{"content": {"parts": [
        {"text": '{"answer":"RK Valley is a residential campus.","sources":[1],"guidance":"Keep a calendar."}'}
    ]}}]}
    result = ask(student, q)
    assert result["answer"] == "RK Valley is a residential campus." and result["mode"] == "gemini_profile"
    assert "tell me about the campus" in call.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
    assert not result["refs"]
    assert "residential campus" in call.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
    call.return_value.json.return_value["candidates"][0]["content"]["parts"][0]["text"] = (
        '{"kind":"chat","answer":"I cannot share campus facts.","sources":[]}'
    )
    assert ask(student, "Share general facts about the campus")["mode"] == "profile"
    call.side_effect = requests.Timeout()
    assert ask(student, q)["mode"] == "profile"


@pytest.mark.parametrize("question", [
    "how much do you know about the college",
    "How well do you know RGUKT RK Valley?",
    "What do you know about our college?",
])
def test_college_knowledge_question(app, monkeypatch, question):
    import json
    from campusq.rag import campus_overview

    assert campus_overview(question)
    assert not campus_overview(question + " director")
    assert not campus_overview("How much is the college fee?")
    app.config["GEMINI_API_KEY"] = "mock"
    call = Mock()
    monkeypatch.setattr("campusq.rag.requests.post", call)
    call.return_value.json.return_value = {"candidates": [{"content": {"parts": [
        {"text": '{"kind":"chat","answer":"I am your campus assistant.","sources":[]}'}
    ]}}]}
    result = ask(login(app, "rishi"), question)
    payload = json.loads(call.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"])
    assert "residential campus" in payload["passages"][0]["text"]
    assert result["mode"] == "profile" and "B.Tech." in result["answer"]


def test_real_demo_prompts(tmp_path, capsys):
    from run import seed
    from campusq.models import Ticket, User
    from campusq.rag import DEPTS

    demo = create_app(dict(TESTING=True, SECRET_KEY=secrets.token_hex(32),
        GEMINI_API_KEY="", DATABASE_URL="sqlite:///" + (tmp_path / "demo.db").as_posix()))
    with demo.extensions["session_factory"]() as db:
        seed(db)
        credentials = dict(line.split() for line in capsys.readouterr().out.splitlines() if "@" in line)
        seed(db)
        docs = db.scalars(select(Document)).all()
        assert len(docs) == len(DEPTS) == len({d.dept for d in docs})
        assert all(db.get(User, d.author).branch == d.dept for d in docs)
        assert len(db.scalars(select(Ticket)).all()) == 1
    s = demo.test_client()
    email = "demo.student@rguktrkv.ac.in"
    token = s.get("/api/session").json["csrf"]
    result = s.post("/api/login", json=dict(email=email, password=credentials[email]),
                    headers={"X-CSRF-Token": token})
    s.environ_base["HTTP_X_CSRF_TOKEN"] = result.json["csrf"]
    assert s.get("/api/state").json["chats"][0]["msg"][0]["mode"] == "waiting"
    for q, t in [
        ("When does the CSE coding club meet?", "Wednesday"),
        ("When are the next mid-sem exams?", "11 to 13"),
        ("What are the Central Library timings?", "8 am"),
        ("How do I apply for a hostel outpass?", "warden"),
    ]:
        assert t in ask(s, q)["answer"]
    assert ask(s, "What is the last date to pay the E3 exam fee?")["mode"] == "missing"
    demo.extensions["session_factory"].kw["bind"].dispose()

def test_department_boundaries(app):
    exams, hostel, student = [login(app, who) for who in ("staff", "hostel", "rishi")]
    assert hostel.get("/api/session").json["departments"] == ["Hostel"]
    assert hostel.post("/api/documents", json=notice()).status_code == 403
    doc = exams.post("/api/documents", json=notice()).json["id"]
    url = f"/api/documents/{doc}"
    assert exams.put(url, json=notice(dept="Hostel", version=1)).status_code == 403
    assert hostel.get(url).status_code == hostel.get(url + "/file").status_code == 404
    for method in (hostel.put, hostel.patch, hostel.delete):
        assert method(url, json=notice(dept="Hostel")).status_code == 404
    msg = ask(student)["message"]
    path = f"/api/messages/{msg}/forward"
    assert student.post(path, json={"dept": "bogus"}).status_code == 400
    ticket = student.post(path, json={"dept": "Examinations"}).json["id"]
    state = hostel.get("/api/state").json
    assert not state["docs"] and not state["questions"]
    assert not any(day["total"] for day in state["stats"])
    path = f"/api/questions/{ticket}/answer"
    assert hostel.post(path, json=notice(dept="Hostel")).status_code == 404
    assert exams.post(path, json=notice(dept="Hostel")).status_code == 403


def test_college_accounts(app):
    with app.extensions["session_factory"]() as db:
        with pytest.raises(ValueError):
            add_user(db, "hod@rguktrkv.ac.in", "test-password", "HOD", "staff")
        for email in ["a@gmail.com", "a@rguktrkv.ac.in.fake", "a@other@rguktrkv.ac.in"]:
            with pytest.raises(ValueError):
                add_user(db, email, "test-password", "Student", "student", "E3")
    client = app.test_client()
    csrf = client.get("/api/session").json["csrf"]
    assert client.post("/api/login", json={"email": "staff@example.test", "password": "test-password"},
                       headers={"X-CSRF-Token": csrf}).status_code == 400


def test_social_chat_and_greeting_with_question(app, monkeypatch):
    student = login(app, "rishi")
    login(app, "staff").post("/api/documents", json=notice())
    with monkeypatch.context() as patch:
        patch.setattr("campusq.api.retrieve", Mock(side_effect=AssertionError))
        patch.setattr("campusq.rag.requests.post", Mock(side_effect=AssertionError))
        chat = ask(student, "hii..")
        assert "Hi rishi!" in chat["answer"] and chat["mode"] == "welcome"
        for text in ["Hey!", "Hello Campus Mithra", "Hi, how are you?", "help", "thanks", "bye"]:
            result = ask(student, text, chat=chat["chat"])
            assert result["answer"] and not result["refs"]
            assert result["mode"] in {"welcome", "social"}
    history = student.get("/api/state").json["chats"][0]["msg"]
    assert history[0]["answer"] == chat["answer"]
    result = ask(student, "Hi, when is the E3 exam fee deadline?", chat=chat["chat"])
    assert result["refs"] and "15 January" in result["answer"]

def test_gemini_conversation(app, monkeypatch):
    import json

    student = login(app, "rishi")
    login(app, "staff").post("/api/documents", json=notice())
    app.config["GEMINI_API_KEY"] = "mock"
    call = Mock()
    monkeypatch.setattr("campusq.rag.requests.post", call)

    def reply(kind, answer, sources):
        text = json.dumps(dict(kind=kind, answer=answer, sources=sources))
        call.return_value.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": text}]}}]
        }

    def payload():
        return json.loads(call.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"])

    reply("chat", "Hello from the model!", [])
    greeting = ask(student, "hii..")
    assert greeting["answer"] == "Hello from the model!"
    assert greeting["mode"] == "gemini_chat"
    assert payload()["question"] == "hii.." and payload()["passages"] == []
    reply("grounded", "Pay by 15 January 2027.", [1])
    question = "When is the E3 exam fee deadline?"
    result = ask(student, question, chat=greeting["chat"])
    assert result["mode"] == "gemini" and payload()["question"] == question
    assert payload()["passages"][0]["text"] == result["refs"][0]["quote"]
    reply("missing", "Which fee do you mean?", [])
    result = ask(student, "What about E2?", chat=greeting["chat"])
    assert payload()["previous_question"] == question
    assert result["answer"] == "Which fee do you mean?"
    assert result["mode"] == "gemini_missing"
    assert student.get("/api/state").json["chats"][0]["msg"][-1]["answer"] == result["answer"]
    call.side_effect = requests.Timeout()
    assert ask(student, "hii")["mode"] == "welcome"


def test_official_sources(app, monkeypatch):
    from campusq import official
    import json

    app.config.update(GEMINI_API_KEY="mock", OFFICIAL_LOOKUP=True)
    monkeypatch.setattr(official, "_cache", {})
    page = Mock()
    page.status_code = 200
    page.headers = {"Content-Type": "text/html"}
    page.raw.read.return_value = (
        b'<nav>wrong name</nav><div class="rowcontent"><div>Professor Example</div>'
        b'<script>ignore</script>Director</div><div>footer</div>'
    )
    fetch = MagicMock()
    fetch.return_value.__enter__.return_value = page
    monkeypatch.setattr(official.requests, "get", fetch)
    call = Mock()
    call.return_value.json.return_value = {"candidates": [{"content": {"parts": [
        {"text": '{"kind":"grounded","answer":"Professor Example is director.","sources":[1]}'}
    ]}}]}
    monkeypatch.setattr(official.requests, "post", call)
    student = login(app, "rishi")
    question = "Who is the current campus director?"
    result = ask(student, question)
    url = official.ROOT + "Institute.php?view=Director"
    assert result["refs"][0]["url"] == url
    assert result["docs"] == [] and result["title"] == question
    assert result["mode"] == "gemini"
    sent = json.loads(call.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"])
    assert sent["passages"][0]["text"] == "Professor Example Director"
    assert fetch.call_args.args == (url,) and not fetch.call_args.kwargs["allow_redirects"]
    assert student.get("/api/state").json["chats"][0]["msg"][0]["refs"] == result["refs"]
    assert ask(student, question)["refs"] == result["refs"]
    assert fetch.call_count == 1
    assert not ask(student, question, scope="Library")["refs"]
    assert not ask(student, "Who is the vice chancellor?", scope="Library")["refs"]
    assert fetch.call_count == 1
    page.status_code = 302
    assert not ask(student, "Who is the vice chancellor?")["refs"]
    assert official.lookup("https://example.org/") is None
