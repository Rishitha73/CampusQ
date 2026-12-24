"""Run with python -m pytest. The standard suite only uses temporary databases."""

import io, os, secrets, shutil
from datetime import timedelta
from unittest.mock import Mock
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
            add_user(db, name + "@example.test", "test-password", name, role, batch)
        db.commit()
    yield a
    a.extensions["session_factory"].kw["bind"].dispose()


def login(app, who):
    c = app.test_client()
    s = c.get("/api/session").get_json()
    response = c.post(
        "/api/login",
        json=dict(email=who + "@example.test", password="test-password"),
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
    assert st["feedback"][0]["body"] == "Useful deadline notice"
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
        ticket = c.post(path).json["id"]
        assert c.post(path).json["id"] == ticket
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


def test_hybrid_and_general_answers(app, monkeypatch):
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
    assert result["mode"] == "hybrid"
    assert "3 installments" in result["answer"]
    assert result["refs"][0]["quote"] == sent()["passages"][0]["text"]
    assert len(result["refs"]) == 1
    respond("", [], "Ask staff to confirm the deadline.")
    assert ask(other)["mode"] == "general"
    assert sent()["passages"] == []
    respond("", [], "A stack uses last-in, first-out ordering.")
    general = ask(student, "Explain a stack in data structures")
    assert general["mode"] == "general" and not general["refs"]
    assert "last-in" in general["answer"]
    assert sent()["passages"] == []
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
    a = login(app, "staff")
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
    assert "RK Valley" in ask(student, q)["answer"]
    staff.post("/api/documents", json=notice())
    result = ask(student, q)
    assert result["mode"] == "overview"
    assert result["answer"] == ask(student, "Tell me about the campus.")["answer"]
    assert "E3 exam fee" in result["answer"]
    assert not ask(login(app, "ravi"), q)["refs"]
    assert not ask(student, q, scope="Library")["refs"]
    assert ask(student, "What is the campus bus fee?")["mode"] == "missing"
    app.config["GEMINI_API_KEY"] = "mock"
    call = Mock()
    monkeypatch.setattr("campusq.rag.requests.post", call)
    call.return_value.json.return_value = {"candidates": [{"content": {"parts": [
        {"text": '{"answer":"E3 exam fee notice available.","sources":[1],"guidance":"Keep a calendar."}'}
    ]}}]}
    result = ask(student, q)
    assert "Keep a calendar" in result["answer"] and len(result["refs"]) == 1
    assert "tell me about the campus" in call.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
    call.side_effect = requests.Timeout()
    assert "RK Valley" in ask(student, q)["answer"]


def test_real_demo_prompts(app):
    from run import SAMPLES

    a = login(app, "staff")
    s = login(app, "rishi")
    for title, dept, audience, text in SAMPLES:
        assert (
            a.post(
                "/api/documents",
                json=notice(title=title, dept=dept, audience=audience, answer=text),
            ).status_code
            == 200
        )
    for q, t in [
        ("When are the next mid-sem exams?", "11 to 13"),
        ("What are the Central Library timings?", "8 am"),
        ("How do I apply for a hostel outpass?", "warden"),
    ]:
        assert t in ask(s, q)["answer"]
    assert ask(s, "What is the last date to pay the E3 exam fee?")["mode"] == "missing"
