# Campus Mithra

**A student help desk for RGUKT RK Valley.** Ask a question in plain language, check the source behind the answer, or send the question to the department responsible.

## Problem statement

An E3 student asks **“What is the last date to pay the exam fee?”** The exam timetable lists the test dates. The payment deadline might be on page two of a separate circular, and an older circular might apply to a different batch.

Students have to find the right document, check whether it still applies, and work out whom to ask if a detail is missing. When several students ask the same question privately, staff repeat the answer and the next student still has to start from scratch.

## Solution approach

Campus Mithra connects a searchable collection of campus notices with a question queue for each department. **One staff reply can help both the student who asked and the next student who searches.**

1. **Departments publish information.** Officers and heads of department upload PDFs, write notices and choose the student batches each notice applies to. They can revise or archive their own department’s material.
2. **Students ask in chat.** Campus Mithra searches current notices and FAQs available to that student. It matches both keywords and meaning, so students can ask in their own words without knowing a document’s title.
3. **Students can verify the answer.** Gemini uses the matching passages to write a reply. Students can open the cited notice or PDF page. The offline demo shows the matching text directly.
4. **Staff fill gaps.** If the sources don’t answer the question, the student can choose **Ask the campus office**. Campus Mithra groups repeated questions from the same batch and department. An officer publishes a reply as a searchable FAQ, and students who asked can see it in their original chats.

## Example from the offline demo

Follow the [quick setup](docs/SETUP.md#quick-start). Sign in as the student in one window and the Examinations officer in a private window.

| Step | What happens |
| --- | --- |
| **1. Ask** | The student asks **What is the last date to pay the E3 exam fee?** The timetable gives no payment deadline, so the student selects **Ask the campus office** and chooses **Examinations**. |
| **2. Publish** | The officer uses **Add source** to publish the [sample fee notice](examples/Exam_Fee_Notice.pdf) for **E3 students** under the title **E3 exam fee deadline**. |
| **3. Verify** | The student asks again and gets **15 January 2027**. The citation opens **page 2** of the PDF. |
| **4. Resolve** | The officer opens **Student questions** and publishes an FAQ reply. The student refreshes the original chat to see it. |

## How the AI finds evidence

A local model called **MiniLM** finds passages that match the question. **Gemini** uses those passages to write a cited answer. This approach is called retrieval-augmented generation (RAG). Some questions can also use [selected official RK Valley pages](docs/SETUP.md#official-website-sources).

If a department replaces or withdraws a cited notice, the chat hides the old answer and prompts the student to ask again.

## Demo credentials

The offline demo includes **15 fictional notices, 15 department officers, one student and one pending question**. On first launch, the terminal prints a separate password for each account. Save the passwords before closing it.

| Account | Email | What to try |
| --- | --- | --- |
| Student | `demo.student@rguktrkv.ac.in` | Ask a question, open a citation or bookmark a notice. |
| Examinations officer | `demo.staff@rguktrkv.ac.in` | Answer the pending hall ticket question. |
| CSE officer | `demo.cse@rguktrkv.ac.in` | Edit the coding club notice. |

The [Supabase demo](docs/SETUP.md#supabase-demo-logins) uses separate credentials. Demo officers can sign in locally only.

[Setup and deployment](docs/SETUP.md) · [Technical details](docs/ENGINEERING.md) · [Credits](docs/ATTRIBUTION.md)
