"""Persistent data, isolated from other PostgreSQL schemas on shared hosts."""

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import (
    create_engine,
    event,
    Column,
    Integer,
    String,
    Text,
    LargeBinary,
    DateTime,
    ForeignKey,
    JSON,
    Boolean,
    text,
)
from sqlalchemy.orm import declarative_base, deferred, sessionmaker
from pgvector.sqlalchemy import Vector

Base = declarative_base()


def now():
    return datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)


def today():
    return now().date().isoformat()


class User(Base):
    __tablename__ = "accounts"
    id = Column(Integer, primary_key=True)
    email = Column(String(254), nullable=False, unique=True)
    password = Column(String(512), nullable=False)
    name = Column(String(100), nullable=False)
    role = Column(String(12), nullable=False)
    batch = Column(String(8), default="")
    branch = Column(String(50), default="")
    revision = Column(Integer, default=1)
    seen = Column(DateTime)


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    title = Column(String(180), nullable=False)
    dept = Column(String(80), nullable=False)
    audience = Column(String(32), nullable=False)
    kind = Column(String(15), nullable=False)
    content = Column(Text, default="")
    filename = Column(String(255))
    pdf = deferred(Column(LargeBinary))
    expiry = Column(String(10))
    archived = Column(Boolean, default=False)
    published = Column(DateTime, default=now, index=True)
    version = Column(Integer, nullable=False, default=1)
    author = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    __mapper_args__ = {"version_id_col": version}
    __table_args__ = {"sqlite_autoincrement": True}


class Chunk(Base):
    __tablename__ = "chunks"
    id = Column(Integer, primary_key=True)
    doc = Column(
        Integer,
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    page = Column(Integer, nullable=False)
    body = Column(Text, nullable=False)
    embedding = Column(Vector(384).with_variant(JSON(), "sqlite"), nullable=False)


class Chat(Base):
    __tablename__ = "chats"
    id = Column(Integer, primary_key=True)
    owner = Column(Integer, ForeignKey("accounts.id"), index=True)
    title = Column(String(100))
    updated = Column(DateTime, default=now)
    __table_args__ = {"sqlite_autoincrement": True}


class Ticket(Base):
    __tablename__ = "questions"
    id = Column(Integer, primary_key=True)
    question = Column(Text, nullable=False)
    key = Column(String(64), unique=True)
    dept = Column(String(80))
    audience = Column(String(32))
    created = Column(DateTime, default=now)
    resolved = Column(DateTime)
    answer = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"))


class Follower(Base):
    __tablename__ = "followers"
    ticket = Column(
        Integer, ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True
    )
    owner = Column(Integer, ForeignKey("accounts.id"), primary_key=True)


class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True)
    chat = Column(
        Integer, ForeignKey("chats.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created = Column(DateTime, default=now, index=True)
    question = Column(Text, nullable=False)
    scope = Column(String(80))
    answer = Column(Text)
    mode = Column(String(32))
    refs = Column(JSON, default=list)
    rating = Column(String(8), default="")
    ticket = Column(Integer, ForeignKey("questions.id"))
    __table_args__ = {"sqlite_autoincrement": True}


class Bookmark(Base):
    __tablename__ = "bookmarks"
    owner = Column(Integer, ForeignKey("accounts.id"), primary_key=True)
    doc = Column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )


class Feedback(Base):
    __tablename__ = "feedback"
    id = Column(Integer, primary_key=True)
    owner = Column(Integer, ForeignKey("accounts.id"))
    body = Column(Text)
    created = Column(DateTime, default=now)


def database(url):
    pg = url.startswith(("postgresql:", "postgres:", "postgresql+psycopg:"))
    if pg:
        url = "postgresql+psycopg:" + url.split(":", 1)[1]
        engine = create_engine(
            url, pool_pre_ping=True, connect_args={"prepare_threshold": None}
        )
        with engine.begin() as con:
            con.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            con.execute(text("CREATE SCHEMA IF NOT EXISTS campusq"))
            con.execute(text("REVOKE ALL ON SCHEMA campusq FROM PUBLIC"))
            con.execute(text("SET LOCAL search_path TO campusq, public, extensions"))
            Base.metadata.create_all(con)
    else:
        engine = create_engine(
            url, connect_args={"timeout": 30, "check_same_thread": False}
        )

        @event.listens_for(engine, "connect")
        def pragmas(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA journal_mode=WAL")

        Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    if pg:

        @event.listens_for(factory, "after_begin")
        def set_path(session, transaction, conn):
            conn.execute(text("SET LOCAL search_path TO campusq, public, extensions"))

    return factory
