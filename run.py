"""Run locally, provision accounts, or seed a local hackathon demonstration."""

import argparse
import getpass
import os
import secrets
from sqlalchemy import select, func
from werkzeug.security import generate_password_hash
from campusq import create_app, add_user
from campusq.models import User, Document
from campusq.rag import BATCHES, build_index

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
]


def seed(db):
    if db.scalar(select(func.count(User.id))):
        print("Database already initialized. Existing users and sources are unchanged.")
        return
    passwords = [secrets.token_urlsafe(11) for _ in range(2)]
    staff = add_user(db, "staff@example.test", passwords[0], "Academic Cell", "staff")
    add_user(db, "student@example.test", passwords[1], "Rishi", "student", "E3", "CSE")
    for title, dept, audience, body in SAMPLES:
        d = Document(
            title="[Sample] " + title,
            dept=dept,
            audience=audience,
            kind="Notice",
            content=body,
            author=staff.id,
        )
        db.add(d)
        db.flush()
        chunks = build_index(title, [(1, body)])
        for c in chunks:
            c.doc = d.id
        db.add_all(chunks)
    db.commit()
    print("\nLOCAL DEMO ONLY. Save these generated credentials. They are shown once.")
    print("Staff    staff@example.test     " + passwords[0])
    print("Student  student@example.test   " + passwords[1] + "\n")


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
    reset = sub.add_parser("reset-password")
    reset.add_argument("email")
    args = parser.parse_args()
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
                        args.branch,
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

    print(f"CampusQ is running at http://{host}:{port}  (Ctrl+C to stop)", flush=True)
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
