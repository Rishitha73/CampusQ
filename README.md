# Campus Mithra

**A student help desk for RGUKT RK Valley.** Students can ask questions, check citations, bookmark notices and send unanswered questions to the right department. Officers and HODs manage their own department's notices, PDF uploads and FAQ replies.

Campus Mithra is an independent hackathon project. All sample notices, dates, accounts and procedures are fictional.

## Credentials

### Render deployment

When deploying with [render.yaml](render.yaml), copy the values of `DATABASE_URL` and `GEMINI_API_KEY` from the project’s local `.env` file into the corresponding private fields in Render. Keep the database URL exactly as stored, including any encoded characters such as `%40`.

| Setting | Where to find it |
| --- | --- |
| `DATABASE_URL` | Local `.env` or the Supabase project’s PostgreSQL connection settings |
| `GEMINI_API_KEY` | Local `.env` or Google AI Studio |
| `SECRET_KEY` | Generated automatically by the Render Blueprint |

### Supabase demo logins

| Role | Campus Mithra email | Where it works |
| --- | --- | --- |
| E3 student | `demo.student@rguktrkv.ac.in` | Local `serve` and hosted mode using the same Supabase database |
| CSE officer | `demo.cse@rguktrkv.ac.in` | Local `serve` only |
| Examinations officer | `demo.examinations@rguktrkv.ac.in` | Local `serve` only |
| Other officers | `demo.<department>@rguktrkv.ac.in` | Local `serve` only. Use the lowercase department name. |

On the original setup computer, open `instance/README.md` for the demo passwords. Git ignores that file and `.env`. Keep both private. For a fresh deployment, create your own [accounts](#start-with-your-own-accounts-and-data).

The offline SQLite demo uses separate passwords printed on first launch, even when the email address matches a Supabase account.

## Quick start

Use **demo** to explore fictional data offline. Use **serve** for your configured database and Gemini. Both modes serve the web interface and API on the same port.

### 1. Install dependencies

Open PowerShell in the folder containing `run.py`. If you already have a working virtual environment, skip this step.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Keep the `frontend`, `campusq` and `model` folders beside `run.py`. The retrieval model is included. You do not need Node.js or Docker.

### 2. Run the local demo

Use a fresh PowerShell window. These commands skip the project `.env` for this session and use the local SQLite database. The demo creates sample records in an empty database and can upgrade earlier demo accounts. It leaves custom account sets unchanged.

```powershell
$env:PYTHON_DOTENV_DISABLED = "1"
.\.venv\Scripts\python.exe run.py demo
```

Open [Campus Mithra](http://127.0.0.1:5000). Keep the terminal open and save the generated passwords. Each new account has a separate password, displayed once. Press **Ctrl+C** to stop the server.

| Local demo account | Email | What to try |
| --- | --- | --- |
| E3 student | `demo.student@rguktrkv.ac.in` | Ask a question or open the hall ticket conversation |
| Examinations officer | `demo.staff@rguktrkv.ac.in` | Reply to the sample hall ticket question |
| CSE officer | `demo.cse@rguktrkv.ac.in` | Edit the coding club notice |
| Other department officers | `demo.<department>@rguktrkv.ac.in` | Replace the department with its lowercase name, such as `library` |

The demo includes **15 notices, 15 officers, one student and one open question**. Try “When does the CSE coding club meet?” or “What are the Central Library timings?” Open a private browser window to use the staff account and student account side by side.

If you lose a local password, stop the server and run the relevant command in the same PowerShell session. Password entry is hidden.

```powershell
.\.venv\Scripts\python.exe run.py reset-password demo.staff@rguktrkv.ac.in
.\.venv\Scripts\python.exe run.py reset-password demo.student@rguktrkv.ac.in
```

On Linux or macOS, use `PYTHON_DOTENV_DISABLED=1 sh start.sh` with Python 3.12 installed. For manual commands, use `.venv/bin/python`.

### 3. Run with Supabase and Gemini

Use a **new PowerShell window** so the app reads `.env`. If the connection and API key are already configured, run this command.

```powershell
.\.venv\Scripts\python.exe run.py serve
```

The configured database has its own accounts. Running `serve` never imports the local sample data. See [Supabase setup](#postgresql-and-supabase) and [Gemini setup](#enable-generative-answers) for a new installation.

## Five-minute demonstration

1. As the student, ask “What are the Central Library timings?” Open the source and bookmark it.
2. Ask “What is the last date to pay the E3 exam fee?” The sample timetable does not contain a fee deadline. Choose **Ask the campus office** and choose **Examinations**.
3. As staff, refresh the dashboard. Open **Add source**, choose `examples/Exam_Fee_Notice.pdf`, enter “E3 exam fee deadline”, choose **Examinations** and **E3 students**, and publish. Leave the summary empty to test PDF extraction.
4. Ask the same question again in the student window. The supplied example gives 15 January 2027 on page 2. Click the citation and open the original PDF.
5. To resolve the earlier queue entry as well, open **Student questions** in the staff window. Publish a short FAQ confirming the same date. The student can refresh notifications or reopen the original chat. A PDF upload alone does not close an open question.
6. To demonstrate a changed deadline, archive the FAQ and edit the original PDF source to replace the file, or archive the original and publish a replacement text notice. Re-ask the question. The app hides citations whose source version is no longer current.

All sample dates, procedures and times are fictional. Replace the examples before a real pilot.

## What is included

| Component | Implementation |
| --- | --- |
| Responsive UI | HTML, CSS and JavaScript with local fonts, animated loading states and icons |
| Server | Flask, SQLAlchemy and Waitress. Flask serves the frontend and JSON routes on one origin |
| Accounts | Administrator-created student and staff accounts, password hashing, signed sessions, CSRF tokens and server-side role checks |
| Database | Local SQLite by default. PostgreSQL with pgvector is also supported, including a Supabase database connection |
| Retrieval | Bundled MiniLM ONNX model, 384-dimensional embeddings, cosine similarity, keyword coverage, department and audience filters |
| PDF ingestion | PyMuPDF, optional English Tesseract OCR, page-aware chunks and protected original PDFs |
| Answers | Local cited excerpts by default. Optional Gemini generation with supporting passage IDs |
| Student workflow | Follow-up questions, history, ratings, bookmarks, in-app notifications and escalation |
| Staff workflow | Add, revise, replace, archive, restore and delete sources. Publish FAQ replies and view feedback and analytics |

## Official website sources

With Gemini configured, an all-sources question about a listed topic can use the official RK Valley website alongside local notices. Campus Mithra maps topics such as the director, departments and academic calendar to fixed HTTPS pages in campusq/official.py. The site receives a request for a public page without the student's message. Links in answers come from the server. Only visible page text is used. Linked PDFs, redirects and pages outside this list are not searched. A page can be out of date, so check the cited dates. Department and single-notice searches stay within their selected sources.

Page requests run alongside local retrieval. Each process shares in-flight requests and caches successful results for 15 minutes. If the website times out, local retrieval still works. The chat renders the saved answer and citation details from the ask response without downloading the entire history again.

## Enable generative answers

Edit `.env` and set the following values. Restart the server.

```dotenv
GEMINI_API_KEY=your-own-key
GEMINI_MODEL=gemini-3.1-flash-lite
```

Use a currently available text model for your account. Keep keys on the server. With Gemini enabled, all chat messages, the previous question for recognized follow-ups and up to four relevant passages leave the machine for the Google API. Obtain approval for that use before uploading institutional material. Provider quotas or charges may apply.

Gemini handles greetings and clarifications directly. Unfiltered campus introductions and general campus life questions also use a short profile based on the [RK Valley undergraduate programme](https://www.rguktrkv.ac.in/Academics.php?view=UGProgramme). For campus facts it uses matching, current notices and FAQs available to the student. Familiar greetings have a local fallback when Gemini is unavailable. Campus Mithra validates passage IDs and checks numbers against citations. Check the cited sources for accuracy. If the key is absent, the provider fails or citations fail validation, the app labels a direct quote as **Source excerpt**. With insufficient evidence students can select a department and forward the question.

On Windows, use `.\.venv\Scripts\python.exe run.py serve` with your configured PostgreSQL database. If you previously disabled dotenv for demo mode, open a new PowerShell window first so the app reads `.env`. Always verify time-sensitive answers against the linked document.

## Start with your own accounts and data

Use a new data folder to keep real work separate from the demo. Put `CAMPUSQ_DATA=./college-data` in `.env`. Use `serve` instead of `demo`. Set passwords of at least 10 characters when prompted.

```powershell
.venv\Scripts\python.exe run.py init
.venv\Scripts\python.exe run.py create-user staff hod.cse@rguktrkv.ac.in --name "CSE HOD" --department CSE
.venv\Scripts\python.exe run.py create-user student r210001@rguktrkv.ac.in --name "Student One" --batch E3 --branch CSE
.venv\Scripts\python.exe run.py serve
```

Allowed student batches are PUC1, PUC2, E1, E2, E3 and E4. Replace example addresses with verified @rguktrkv.ac.in college IDs. Administrators must verify ownership and staff appointment before provisioning a Campus Mithra password. College SSO is not connected. Each officer or HOD needs one --department from run.py create-user --help. The staff branch stores this assignment. Existing non-college accounts and unassigned staff cannot log in. Create new college accounts for them. Staff manage sources and questions only within their department. Administration receives general app feedback. Students can search across departments within their allowed audience. The classroom prototype has no public signup or email delivery. Only an operator with terminal access can create staff accounts or reset passwords.

## PostgreSQL and Supabase

1. Use a dedicated PostgreSQL database with the `vector` extension available. For Supabase, obtain the direct or session-pooler PostgreSQL connection string in the project dashboard. Use the database password, not an API key.
2. Set `DATABASE_URL` in `.env`. URL-encode credentials and use TLS on remote hosts. For a Supabase pooler URL without other query parameters, append `?sslmode=require`.
3. Run `python run.py init` with the project virtual environment. Startup ensures the extension and a private `campusq` schema exist. The database role needs permission to create and use these objects. The application keeps that schema outside the public API.
4. Create accounts with the commands above. Start `python run.py serve`. SQLite data does not migrate automatically.

The application uses its own Flask authentication and stores original PDF bytes in the selected database so metadata, file and index changes commit together. Supabase Auth and Storage keys are unnecessary. Keep the database URL private.

## Deploy as a Python web service

For Render, create a Blueprint from the `deploy-campus-mithra` branch using [render.yaml](render.yaml). Enter `DATABASE_URL` and `GEMINI_API_KEY` in Render's private settings. The Blueprint uses one free Python service in Frankfurt, generates a separate session key and leaves automatic deployments off. Use a manual deploy when the branch changes.

Use a dedicated PostgreSQL database with pgvector. Keep `.env`, session keys and local databases out of Git. Hosted mode requires PostgreSQL over TLS and HTTPS session cookies. It blocks staff addresses beginning with `demo.` while leaving local access unchanged. Provision verified staff accounts with individual passwords for hosted access.

| Setting | Value |
| --- | --- |
| Python | 3.12 |
| Build command | `python -m pip install -r requirements.txt` |
| Start command | `python run.py serve` |
| Health check | `/healthz` |
| Hosted mode | `CAMPUS_MITHRA_HOSTED=1` |
| Host | `HOST=0.0.0.0` |
| Port | Use the hosting provider's `PORT` variable |
| HTTPS sessions | `COOKIE_SECURE=1` and a stable `SECRET_KEY` of at least 32 random characters |
| Database | Set `DATABASE_URL` as a private environment variable |
| AI | Set `GEMINI_API_KEY` and `GEMINI_MODEL` privately if using Gemini |

Use the hosting provider's secret settings. Generate a new session secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Confirm that the deployed site loads over HTTPS and test one student and one department account. The internal Python package and database schema retain the name `campusq` for compatibility.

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

