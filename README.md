# CampusQ | RGUKT RK Valley

CampusQ is a student-built help desk for a college hackathon. Officials publish notices and answer outstanding questions. Students search those sources in chat, check citations, save notices and ask the office for help. The RGUKT illustration and logo are included.

## Start on Windows

1. Extract the entire ZIP to a writable folder. Keep the `model`, `frontend` and `campusq` directories beside `run.py`.
2. Install 64-bit Python 3.12 or 3.11 if needed. Enable the Python launcher during setup.
3. Double-click `Start_CampusQ.bat`. The first run needs internet to install Python packages. Wait until the server prints its address.
4. Copy both generated passwords from the terminal. They appear only when the demo database is first created. Keep the window open.
5. Open [CampusQ on this computer](http://127.0.0.1:5000). Sign in as `staff@example.test` in a normal window and `student@example.test` in an InPrivate or incognito window. Separate windows prevent the accounts from sharing a login cookie.

The Windows launcher uses SQLite on the current machine. On Linux or macOS, run `sh start.sh` with Python 3.12 installed. Stop the server with Ctrl+C. The database persists across restarts. Opening `frontend/index.html` directly will not run the API.

### Manual setup in Windows PowerShell

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py demo
```

On Linux or macOS, substitute `python3` for `py -3.12` and `.venv/bin/python` for `.venv\Scripts\python.exe`. No Node installation, API key, separate database service or model download is required for this configuration.

**Lost a demo password?** Stop the app and run these commands for the accounts you need. Password entry is hidden. Restart the app afterwards.

```powershell
.venv\Scripts\python.exe run.py reset-password staff@example.test
.venv\Scripts\python.exe run.py reset-password student@example.test
```

## Five-minute demonstration

1. As the student, ask “What are the Central Library timings?” Open the source and bookmark it.
2. Ask “What is the last date to pay the E3 exam fee?” The sample timetable does not contain a fee deadline. Choose **Ask the campus office** and confirm.
3. As staff, refresh the dashboard. Open **Add source**, choose `examples/Exam_Fee_Notice.pdf`, enter “E3 exam fee deadline”, choose **Examinations** and **E3 students**, and publish. Leave the summary empty to test PDF extraction.
4. Ask the same question again in the student window. The supplied example gives 15 January 2027 on page 2. Click the citation and open the original PDF.
5. To resolve the earlier queue entry as well, open **Student questions** in the staff window. Publish a short FAQ confirming the same date. The student can refresh notifications or reopen the original chat. A PDF upload alone does not close an open question.
6. To demonstrate a changed deadline, archive the FAQ and edit the original PDF source to replace the file, or archive the original and publish a replacement text notice. Re-ask the question. The app hides citations whose source version is no longer current.

All sample dates, procedures and times are fictional. Replace the examples before a real pilot.

## What is included

| Component | Implementation |
| --- | --- |
| Responsive UI | Existing CampusQ design in HTML, CSS and JavaScript with local fonts and icons |
| Server | Flask, SQLAlchemy and Waitress. Flask serves the frontend and JSON routes on one origin |
| Accounts | Administrator-created student and staff accounts, password hashing, signed sessions, CSRF tokens and server-side role checks |
| Database | Local SQLite by default. PostgreSQL with pgvector is also supported, including a Supabase database connection |
| Retrieval | Bundled MiniLM ONNX model, 384-dimensional embeddings, cosine similarity, keyword coverage, department and audience filters |
| PDF ingestion | PyMuPDF, optional English Tesseract OCR, page-aware chunks and protected original PDFs |
| Answers | Local cited excerpts by default. Optional Gemini generation with supporting passage IDs |
| Student workflow | Follow-up questions, history, ratings, bookmarks, in-app notifications and escalation |
| Staff workflow | Add, revise, replace, archive, restore and delete sources. Publish FAQ replies and view feedback and analytics |

The original browser-only design gallery and role switcher are omitted from the connected app. The server assigns the portal after authentication. The separate website preview still uses sample data.

## Enable generative answers

Copy `.env.example` to `.env` and set the following values. Restart the server.

```dotenv
GEMINI_API_KEY=your-own-key
GEMINI_MODEL=gemini-3.1-flash-lite
```

Use a currently available text model for your account. Keep keys on the server. With Gemini enabled, every question (even with no matches) and up to four relevant passages leave the machine for the Google API. Obtain approval for that use before uploading institutional material. Provider quotas or charges may apply.

Without a key the app shows an exact passage labelled **Source excerpt**. With a key, CampusQ asks Gemini to separate cited campus facts from general explanations and advice. Only the campus section has citations. General guidance can appear even without matching notices. Use **Ask staff** for confirmation. If Gemini fails or returns invalid citations or unsupported numbers in the campus section, CampusQ shows the best matching excerpt or offers a staff referral when there is no match.

On Windows, use `.\.venv\Scripts\python.exe run.py serve` with your configured PostgreSQL database. If you previously disabled dotenv for demo mode, open a new PowerShell window first so the app reads `.env`. Always verify time-sensitive answers against the linked document.

## Start with your own accounts and data

Use a new data folder to keep real work separate from the demo. Put `CAMPUSQ_DATA=./college-data` in `.env`. Use `serve` instead of `demo`. Set passwords of at least 10 characters when prompted.

```powershell
.venv\Scripts\python.exe run.py init
.venv\Scripts\python.exe run.py create-user staff office@example.org --name "Academic Office"
.venv\Scripts\python.exe run.py create-user student student@example.org --name "Student One" --batch E3 --branch CSE
.venv\Scripts\python.exe run.py serve
```

Allowed student batches are PUC1, PUC2, E1, E2, E3 and E4. Staff can manage all departments. The audience controls visibility. A department is a search filter. The classroom prototype has no public signup or email delivery. Only an operator with terminal access can create staff accounts or reset passwords.

## PostgreSQL and Supabase

1. Use a dedicated PostgreSQL database with the `vector` extension available. For Supabase, obtain the direct or session-pooler PostgreSQL connection string in the project dashboard. Use the database password, not an API key.
2. Set `DATABASE_URL` in `.env`. URL-encode credentials and use TLS on remote hosts. The template shows where the address goes.
3. Run `python run.py init` with the project virtual environment. Startup ensures the extension and a private `campusq` schema exist. The database role needs permission to create and use these objects. The application keeps that schema outside the public API.
4. Create accounts with the commands above. Start `python run.py serve`. SQLite data does not migrate automatically.

The application uses its own Flask authentication and stores original PDF bytes in the selected database so metadata, file and index changes commit together. Supabase Auth and Storage keys are unnecessary. Keep the database URL private.

## Inputs and limits

- Upload text PDFs up to 10 MB and 80 pages. The parser caps total text at 180,000 characters and 450 indexed passages. Very large or slow files should be split.
- English OCR runs on image pages with little embedded text if the Tesseract binary and English language data are installed. Set `TESSERACT_CMD` if it is not on the executable search path. The file chooser also supports a staff summary.
- English is the primary retrieval language. The model is bundled under `model/`. No campus data is embedded in its weights.
- Access is restricted to current, published notices for the signed-in batch. Expiry is inclusive in India time. Uploaded PDFs should contain information appropriate for the selected audience.
- This is a small-campus application. Retrieval scores the visible corpus per query, and indexing runs within the publish request. Do not use the prototype for individual marks, medical or financial records.

## Tests

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
```

The included tests use temporary SQLite databases. OCR skips when Tesseract is unavailable. Model-provider requests in tests are mocked. See [the engineering notes](docs/ENGINEERING.md) for the API, design decisions and test coverage.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Python command fails | Install 64-bit Python 3.12 and use the manual commands in a fresh folder. Avoid copying an old virtual environment. |
| ONNX Runtime DLL fails to load on Windows | Check that Python is 64-bit and the Microsoft Visual C++ 2015–2022 x64 runtime is installed. |
| Port 5000 is busy | Put `PORT=5050` in `.env`, restart, and visit http://127.0.0.1:5050. |
| Sign-in succeeds but another tab changes role | Use a separate incognito window or browser profile. |
| Changes do not appear in another window | Press the refresh icon. In-app notifications load on navigation or refresh. |
| No new demo passwords appear | The database already has accounts. Use `reset-password` for the email you need. |
| Gemini is unavailable | Verify the server key, account quota and model ID. Local excerpts still work. |
| A PDF cannot be indexed | Try a searchable PDF or use **Write notice**. Check Tesseract installation for scans. |

For a deployment beyond a hackathon, use HTTPS, `COOKIE_SECURE=1`, a stable random `SECRET_KEY`, persistent backups, request limits at the reverse proxy and a dedicated service account. Review data retention, staff access and provider terms before using real records. See [attribution](docs/ATTRIBUTION.md) before distributing the application.

