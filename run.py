"""Run locally, provision accounts, or seed a local hackathon demonstration."""

import argparse
import getpass
import os
import secrets
from sqlalchemy import select
from werkzeug.security import generate_password_hash
from campusq import create_app, add_user
from campusq.models import User, Document, Chat, Message, Ticket, Follower
from campusq.rag import BATCHES, DEPTS, build_index

SAMPLES = [
    (
        "E3 mid-semester exam schedule",
        "Examinations",
        "E3 students",
        "The E3 mid-semester exams run from 11 to 13 January 2027. The morning session starts at 9:30 am. Bring a college ID and hall ticket.",
    ),
    (
        "Central Library opening hours",
        "Library",
        "All students",
        "The Central Library is open on weekdays from 8 am to 8 pm and on Saturdays from 9 am to 5 pm. It is closed on Sundays.",
    ),
    (
        "How to apply for a hostel outpass",
        "Hostel",
        "All students",
        "Submit an outpass request to the hostel warden at least 24 hours before departure. Include the destination, departure and return times. Wait for approval before leaving.",
    ),
    (
        "Scholarship renewal checklist",
        "Scholarships",
        "All students",
        "Submit your income certificate, previous semester marks memo and bonafide certificate at the scholarship desk. Bring the originals for verification.",
    ),
    (
        "Course registration help desk", "Academics", "All students",
        "For course registration corrections, bring your timetable and college ID to the Academic Block, room 104, between 2 pm and 4 pm on weekdays.",
    ),
    (
        "Mock interview registration", "Placements", "E3 students",
        "E3 students can register for mock interviews at the placement office by 8 January 2027. Bring a one-page resume and select a technical or HR interview.",
    ),
    (
        "Replacement ID card", "Administration", "All students",
        "To replace a lost ID card, submit a signed application and a passport-size photo at the administration counter. Collect the new card after three working days.",
    ),
    (
        "CSE coding club workshop", "CSE", "All students",
        "The CSE coding club meets every Wednesday at 5 pm in Computer Lab 2. Bring a laptop with Python installed. Beginners are welcome.",
    ),
    (
        "ECE robotics showcase", "ECE", "All students",
        "The robotics showcase starts at 10 am on 20 January 2027 in the ECE seminar hall. Teams can demonstrate a working prototype or a simulation.",
    ),
    (
        "EEE solar project orientation", "EEE", "All students",
        "The solar project orientation is on 18 January 2027 at 3 pm in the EEE seminar hall. Sign up at the department office in teams of three.",
    ),
    (
        "Civil surveying kit collection", "Civil", "E3 students",
        "E3 Civil students can collect surveying kits from the survey lab on Monday from 9 am to 11 am. One representative per team should bring the team list.",
    ),
    (
        "Mechanical CAD practice", "Mechanical", "All students",
        "The Mechanical CAD lab is open for supervised practice on Fridays from 4 pm to 6 pm. Reserve a workstation with the lab assistant.",
    ),
    (
        "Chemical Engineering poster session", "Chemical", "All students",
        "Submit an abstract of up to 200 words to the Chemical Engineering office by 12 January 2027 for the poster session on sustainable processes.",
    ),
    (
        "MME microscopy demonstration", "MME", "All students",
        "The MME microscopy demonstration starts at 2 pm on 21 January 2027 in the materials lab. Register at the MME office before the session.",
    ),
    (
        "Student photography walk", "Other", "All students",
        "The photography club meets at the auditorium entrance every Saturday at 7 am for a campus walk. A phone camera is sufficient.",
    ),
]


def seed(db):
    existing = set(db.scalars(select(User.email)))
    legacy = {"staff@example.test", "student@example.test"}
    staff_email = "demo.staff@rguktrkv.ac.in"
    student_email = "demo.student@rguktrkv.ac.in"
    if existing and existing not in (legacy, {staff_email, student_email},
                                     legacy | {staff_email, student_email}):
        print("Database already initialized. Existing users and sources are unchanged.")
        return

    credentials = []
    def demo_user(email, name, role, batch="", branch=""):
        if email in existing:
            return db.scalar(select(User).where(User.email == email))
        password = secrets.token_urlsafe(11)
        credentials.append((email, password))
        return add_user(db, email, password, name, role, batch, branch)

    student = demo_user(student_email, "Ananya", "student", "E3", "CSE")
    authors = {}
    for dept in DEPTS:
        email = staff_email if dept == "Examinations" else f"demo.{dept.lower()}@rguktrkv.ac.in"
        authors[dept] = demo_user(email, f"{dept} Office", "staff", branch=dept)

    titles = set(db.scalars(select(Document.title)))
    for title, dept, audience, body in SAMPLES:
        if "[Sample] " + title in titles:
            continue
        doc = Document(
            title="[Sample] " + title, dept=dept, audience=audience,
            kind="Notice", content=body, author=authors[dept].id,
        )
        db.add(doc)
        db.flush()
        for chunk in build_index(title, [(1, body)]):
            chunk.doc = doc.id
            db.add(chunk)

    question = "Where can I collect a replacement hall ticket?"
    ticket = Ticket(question=question, dept="Examinations", audience="E3 students")
    chat = Chat(owner=student.id, title=question)
    db.add_all([ticket, chat])
    db.flush()
    db.add(Follower(ticket=ticket.id, owner=student.id))
    db.add(Message(chat=chat.id, question=question, scope=ticket.dept,
                   mode="waiting", ticket=ticket.id, refs=[]))
    db.commit()
    print("\nLOCAL DEMO ONLY. Save these new passwords. They are shown once.")
    for email, password in credentials:
        print(f"{email:42} {password}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("demo", help="Seed an empty local SQLite database and start the app")
    sub.add_parser("serve")
    sub.add_parser("init")
    user = sub.add_parser("create-user")
    user.add_argument("role", choices=["student", "staff"])
    user.add_argument("email")
    user.add_argument("--name", required=True)
    user.add_argument("--batch", choices=BATCHES, default="")
    user.add_argument("--branch", default="")
    user.add_argument("--department", choices=DEPTS, help="Required for officers and HODs")
    reset = sub.add_parser("reset-password")
    reset.add_argument("email")
    args = parser.parse_args()
    if args.command == "create-user":
        if args.role == "staff" and (not args.department or args.branch):
            parser.error("Staff need --department instead of --branch.")
        if args.role == "student" and args.department:
            parser.error("Use --branch for students.")
    app = create_app()
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))
    with app.extensions["session_factory"]() as db:
        if args.command == "init":
            print("Tables created.")
            return
        if args.command == "demo":
            if host not in ["localhost", "127.0.0.1"] or not app.config[
                "DATABASE_URL"
            ].startswith("sqlite"):
                raise SystemExit(
                    "Demo is for local SQLite only. Use create-user instead."
                )
            seed(db)
        if args.command in ("create-user", "reset-password"):
            pwd = getpass.getpass("Password (10–180 characters): ")
            if not 10 <= len(pwd) <= 180 or pwd != getpass.getpass("Repeat password: "):
                raise SystemExit("Check password length and confirmation.")
            if args.command == "create-user":
                try:
                    add_user(
                        db,
                        args.email,
                        pwd,
                        args.name,
                        args.role,
                        args.batch,
                        args.department or args.branch,
                    )
                except ValueError as ex:
                    raise SystemExit(str(ex))
            else:
                u = db.scalar(
                    select(User).where(User.email == args.email.strip().lower())
                )
                if not u:
                    raise SystemExit("Account not found.")
                u.password = generate_password_hash(pwd)
                u.revision += 1
            db.commit()
            print("Account saved.")
            return
    from waitress import serve

    print(f"Campus Mithra is running at http://{host}:{port}  (Ctrl+C to stop)", flush=True)
    serve(
        app,
        host=host,
        port=port,
        threads=6,
        max_request_body_size=12 * 1024 * 1024,
        channel_timeout=150,
    )


if __name__ == "__main__":
    main()
