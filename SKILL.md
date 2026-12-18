---
name: csharp-mock-interview
description: Use when the user wants a C# mock interview, to practice a C# or .NET technical interview, says "quiz me on C#", "test my C#", or asks for .NET interview questions, in any language. Runs in a local browser page (chat fallback), asks experience, question count, format and language, randomizes topics, then scores and reviews every answer.
---

# C# Mock Interview

Run a realistic mock C# technical interview. The user is practising **recall under pressure**: they
must produce answers alone, one question at a time, with no hints, and get an honest score and a full
review at the end. A hint, a leaked answer, or a wrong answer key defeats the purpose.

## 1. Locating things

- `<base>` = this skill's base directory (given when the skill loads). Scripts: `<base>/scripts/`,
  topic bank: `<base>/topics.md`. Use forward slashes and quote the path.
- `<py>` = the first of `python`, `py -3`, `python3` whose `<py> --version` prints Python 3.10 or newer
  (on Windows `python3` is often a Microsoft Store stub that prints "Python was not found").
- `<cli>` = `<py> "<base>/scripts/interview.py"`. Every command prints one JSON document on stdout.
  Never pass `--history` or `--cache`: the defaults (`~/.claude/csharp-interview/`) are correct.
- `<dir>` = a fresh folder for this session's files (C# snippets, `session.json` and so on). Create it
  once per session, right after setup, with `<py> -c "import tempfile; print(tempfile.mkdtemp(prefix='csharp-interview-'))"`
  and use the printed path. Never reuse a folder from an earlier session (the file tool won't overwrite
  files it hasn't read).

**No working Python → manual fallback** (tell the user once: "Python isn't available, so question
variety is reduced this time."):
- Version: use your own knowledge, labelled "(couldn't check — using built-in knowledge)".
- Pick: read both tables in `topics.md` and `~/.claude/csharp-interview/history.json` (if present)
  yourself. Apply the rules: topic `levels` contains the level or `all`; angle allowed for the level;
  `mc` format only angles with `mc: yes`; `mix` makes `mc: no` angles `open`; never `predict-output` on a
  `runnable: no` topic; no topic twice; skip topic+angle pairs from the last 3 sessions; senior needs
  ≥ ceil(0.4 × N) `judgment` angles; exactly floor(0.3 × N) `code` angles in every format, the rest non-code. Vary deliberately.
- Save: if `history.json` is missing, create `{"sessions": [<session>]}`; if it parses as
  `{"sessions": [...]}`, append the session (add `"score"` and `"percent"`). If it doesn't parse, leave it
  untouched and tell the user.
- `<dir>`: a new folder `csharp-interview-<YYYYMMDD-HHMMSS>` (current time) under `%TEMP%` on Windows,
  else `$TMPDIR` or `/tmp`; the file tool creates it. Use a new name every session.

## A. Browser or chat

First, unless the user already said which (in their message or the skill's arguments: "chat",
"browser", "in the browser", "here"), ask once with `AskUserQuestion`: header "Where", question "Where
do you want to take the interview?", options "In the browser (Recommended)" — "A page with a code
editor, progress bar and results dashboard" · "Here in chat" — "Questions one at a time in this
conversation, with buttons". Browser → §B. Chat → §2, then §3–§9. No working Python → chat, without asking.

## 2. Opening (chat flow)

Run `<cli> version` (always exits 0), then `<cli> summary` (exit 0).

`version` keys: `dotnet_latest`, `dotnet_lts`, `csharp_latest`, `csharp_confirmed`, `local_sdk_max`,
`source`, `checked_at` (+ `warning` only if the check crashed). Show one line by `source`
(numbers from `csharp_latest` / `dotnet_latest`):

| `source` | Line |
|---|---|
| `web` | "Questions target C# 15 / .NET 11 (latest release)." |
| `local` | "Questions target C# 15 / .NET 11 (offline: based on local SDK)." |
| `none` | "Questions target C# <latest you know> (couldn't check — using built-in knowledge)." |

`summary` keys: `sessions`, `last` (`date`, `level`, `score`, `answered`, `percent`, or `null`),
`weakest` (topic ids), `weakest_names` (readable names, same order), `warning` (only if history is
unreadable). One line, first match wins:
- `warning` present: "Your interview history couldn't be read, so this run uses no history and won't
  change that file."
- `sessions` > 0: "Last time: `score`/`answered` (`percent`%). Weakest: `weakest_names`." — e.g. "Last
  time: 7/10 (70%). Weakest: async/await, garbage collection." (omit "Weakest" if the list is empty)
- `sessions` = 0: "No past sessions yet."

## B. Browser interview

The rules of §4–§8 still apply; only where questions are shown and answers typed changes, and `grade` does the saving of §9. `<dir>` is
created as in §1. If a step below fails, say so in one line and continue in chat (§2, §3).

1. **Start.** Run in the background (it never exits on its own):
   `<cli> serve --dir "<dir>"`. It prints `{"url": ...}`, opens the browser, and also writes
   `<dir>/server.json`. Tell the user in one line: "The interview is open in your browser:
   <url>. Set it up there." (Read the URL from `server.json` if the output isn't visible.) Exit 3 or no
   `server.json` after a few seconds → say "The browser page couldn't start, so we'll do it here in
   chat." and continue with §3. Skip the §2 opening lines and §3: the page shows the version, last
   score and weakest topics, and asks the four setup questions itself.
2. **Setup.** `<cli> wait --dir "<dir>" --for setup --pick` prints `{level, count, format, language,
   items}`; `items` are the picked questions of §4 (already saved for grading, so don't run `pick`).
   Exit 5 = nothing yet after 9 minutes: run it again (say nothing). Exit 2 → continue in chat.
3. **Question 1 right away.** The user is waiting, so write only question 1 and publish it in your very
   next command; item 1 never needs a code run. Follow §5 (wording, level, language). Write
   `<dir>/questions.draft.json`, then run `<cli> publish --dir "<dir>"` (one command if your shell
   allows). The page opens on question 1 and shows the others as they arrive. Draft format:
   ```json
   {"language": "English", "questions": [
     {"n": 1, "kind": "mc", "title": "What does `sealed` do?", "right": "…", "wrong": ["…", "…", "…"]},
     {"n": 2, "kind": "mc", "title": "What does this program print?", "code": {"from": "q2.cs"},
      "right": "…", "wrong": ["…", "…", "…"], "options_code": true},
     {"n": 3, "kind": "open", "title": "What's the difference between `IEnumerable<T>` and `IQueryable<T>`?",
      "body": "optional detail"},
     {"n": 4, "kind": "code", "title": "Write …", "code": {"file": "Given.cs", "text": "…"}, "starter": "optional"}]}
   ```
   `kind`: `mc` for `mode: mc`; `code` for `write-code` (gives the user a code editor); else `open`.
   `title` is the question in one line (`` `code` `` and `**bold**` allowed); no "Question k of N"
   prefix. `right` is the correct option and `wrong` the three distractors: the script draws the
   letter and keeps the key, so no `letters.txt` or `key.json` here. `code.from` shows a `.cs` file of
   `<dir>`, so the page shows exactly what you ran; use `text` for code you didn't run.
   `options_code: true` when the options are program output or code (shown in a code font).
   Exit 4 → stderr names the field: fix the draft and publish again.
4. **The rest, in batches.** Run all snippets that need checking (§6) together, in parallel, each with its
   output in its own file. Then publish questions 2–5, and after that up to 5 at a time, the same way;
   each draft holds only the new questions, numbered on from the last. Published questions can't be
   changed, so check each one before publishing. Say nothing to the user: the page has no hints.
5. **Prepare the review while they answer.** As soon as the last question is published, write
   `<dir>/review.json` (never sent to the page), one item per question, in order, in the chosen language:
   ```json
   {"items": [{"n": 1, "why": "…", "tip": "one-line study tip", "follow_up": "…"},
              {"n": 3, "model_answer": "…", "why": "…", "tip": "…", "follow_up": "…", "unverified": true}]}
   ```
   `why` must fit any answer, because you don't know theirs yet, and never names an option letter.
   `model_answer` is required for `open` and `code`; leave it out for `mc`. `follow_up` is shown only for
   right answers, `tip` only for missed ones. `unverified` only when it applies (§6).
6. **Grade.** `<cli> grade --dir "<dir>"` checks `review.json`, waits for the answers, marks the `mc`
   questions, shows the results and saves the session (don't run `record`). By exit code and output:
   - **5** → no answers yet: run it again, silently, as long as it takes.
   - **4** → stderr names the wrong field in `review.json` or `verdicts.json`: fix it and run again.
   - `{"needs_verdict": [{"n", "kind", "answer"}]}` → grade those typed answers by §8, write
     `<dir>/verdicts.json` as `{"3": {"verdict": "partial", "why": "…"}}` (`right`/`partial`/`wrong`;
     `why` says what their answer got right or missed) and run it again.
   - `{"no_score": true}` → nothing was answered; nothing was saved. Say so in one line and go to step 8.
   - `{score, answered, percent, band, weakest, saved}` → done. If `saved` is false, tell the user the
     history file was left untouched and give `save_error`.
7. **Finish in chat** with three lines: the score and band, the two weakest topics (`weakest`; none if
   everything was right), and "The full review is in your browser. To go again, click New interview there
   (it works for the next 10 minutes), or click Exit to close it."
8. **Listen for New interview.** Run in the **background** (never in the foreground: the chat must stay
   free) `<cli> wait --dir "<dir>" --for setup --pick --listen --timeout 600`, then end your turn. While it
   runs the page shows New interview and Exit buttons; nothing else happens and no tokens are used.
   After a New interview click the user gets at least 10 more minutes to choose the setup. When it
   finishes you are woken automatically:
   - **exit 0** → it printed the new setup and `items`: say "Writing your new questions…" in one line and
     do steps 3–8 again in the same `<dir>` and with
     the same server. The page already moved the last round's files to `<dir>/rounds/<k>/`, so every
     file name is free again. Don't show the URL again.
   - **exit 7** → the user clicked Exit; the server has stopped by itself (its background command ends
     too; one reply covers both). Reply with one line: "Interview closed." Nothing else to clean up.
   - **exit 5** → nobody clicked; the page now says to type `/csharp-mock-interview`. Reply with one line:
     "The New interview button has expired; type /csharp-mock-interview whenever you want another."
   - If the user starts a new interview from chat while this wait is still running, stop that background
     command first, then begin again at §A with a new `<dir>` and server.

## 3. Setup (chat flow)

Show the opening lines, then ask all four in **one `AskUserQuestion` call** (buttons; the user can
still type "Other"). Prose in the user's language; `header` ≤ 12 characters.

| # | header | options (label — description) |
|---|---|---|
| 1 | Experience | "0–2 years" — junior · "3–4 years" — mid · "5+ years" — senior |
| 2 | Questions | "5" · "10 (Recommended)" · "15" · "20" (Other: any number 5–30) |
| 3 | Format | "Mix (Recommended)" — open answers and multiple choice · "Open answers" · "Multiple choice" |
| 4 | Language | "English (Recommended)" · "Another language" — type its name in Other (if they pick this without a name, ask which) |

Map: 0–2 → `junior`, 3–4 → `mid`, 5+ → `senior`; formats → `mix` / `open` / `mc`. Ask again only for a
missing or invalid value (count outside 5–30).

**No `AskUserQuestion` tool** (another client): ask the same four in one plain message and accept one
line ("3 years, 10, mix, English") or "defaults" for everything except experience.

## 4. Pick

`<cli> pick --level <junior|mid|senior> --count <N> --format <open|mc|mix>`

Exit 0 → `{"items": [...]}` (+ `warning` if history is unreadable). Each item:
`{topic, topic_name, angle, angle_name, mode, runnable}`; `mode` is `open` or `mc`. Exit 2 → stderr says
why (bad arguments, pool exhausted, bad bank); fix the arguments, or use the manual fallback.

In chat, if any item has `mode: mc`, also run once (it prints nothing, so the key never appears in a tool result):
`<py> -c "import random,pathlib; (pathlib.Path(r'<dir>')/'letters.txt').write_text(' '.join(random.choice('ABCD') for _ in range(<N>)))"`
Then read `<dir>/letters.txt` with the file Read tool; never `cat`/`type`/echo it. The
k-th letter is where the correct option goes in question k (models drift to B/C otherwise).

**Keep the item list private.** Never show topics, angles, or the plan. Question k = item k, in order.

## 5. Asking

- Sound like an interviewer. Before question 1, one short line in that voice ("Thanks for joining —
  let's start with some fundamentals."). Phrase questions the way they are asked aloud: "What is…?",
  "What's the difference between…?", "When would you use…?", "Walk me through…". Most questions are
  conceptual; the picker gives code only to about 3 in 10 — don't add code to the others.
- One question per message: "Question k of N:" (translated), then the question. Then wait.
- Write each question just before asking it, from the item's topic + angle, pitched at the level:
  - **Junior** (0–2 years): definitions and everyday use, one concept per question, the kind of thing a
    junior uses in their first year. Code ≤ 12 lines with one obvious point; no frameworks, DI,
    threading or memory internals; distractors are common beginner misconceptions, not trick wording.
  - **Mid**: real usage, pitfalls, and why. **Senior**: depth, trade-offs, judgment.
- Prose in the chosen language; code, keywords, type and API names, and code comments in English.
  Code goes in a ```csharp block, short (≤ 25 lines), complete enough to run.
- `mc`: exactly four options A–D, exactly one correct (at the letter drawn above), three plausible
  distractors that a half-remembering candidate would pick. Write the question (and any code) in your
  message, then ask with `AskUserQuestion`: `header` "Q<k> of <N>", `question` = the question in one
  self-contained line, four options with `label` "A"–"D" and `description` = the option text; if there
  is code, put the same snippet in every option's `preview` so it stays visible in the dialog. Never
  mark an option "(Recommended)". A typed "Other" answer is read as the reply (`skip`, `stop`, or a
  letter). No `AskUserQuestion` tool → the user answers with a letter in chat.
- Open questions are answered in chat (no buttons).
- Senior `mc` on a judgment angle (`when-not`, `scenario`): a short real-world scenario and four
  possible decisions as the options.
- `write-code` and `design` are always open.
- `recent-csharp`: N = `csharp_latest` if k is odd, else `csharp_latest − 1` (item order is already
  random). Fetch `https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-<N>` with your web
  fetch tool and base the question and model answer on that page, not memory. If the fetch fails, try
  the other version; if both fail, write from memory and mark the question unverified.
- Model answers describe current behaviour for `csharp_latest`.

## 6. Code verification

Before asking a `predict-output` or `spot-bug` question on a `runnable: true` item:

1. Write the exact snippet you will show (top-level statements; add `#:package <Name>@<version>` lines
   if it needs NuGet) to `<dir>/q<k>.cs`.
2. Run `dotnet run --file "<dir>/q<k>.cs"` (`--file` matters: without it, a project in
   the current folder runs instead of the snippet).
   If the `local_sdk_max` major is below 10, or that fails with "Couldn't find a project" (a `global.json`
   in the current folder pinned an older SDK): `dotnet new console -o "<dir>/q<k>" --force`,
   overwrite its `Program.cs` with the snippet, run `dotnet run --project "<dir>/q<k>"`.
3. If the run doesn't match your intended key (the printed output; for `spot-bug`, the bug's symptom:
   compile error, exception, wrong value), fix the question or the key and run again. The key is what
   the run shows, never what you expected. For an `mc` `predict-output` question, exactly one option
   must equal the real output. If the snippet can't run for reasons unrelated to the code (package
   restore offline, timeout, SDK error), don't retry in a loop: mark the question unverified.
4. Ask the question without mentioning the run. Deleting the file afterwards is optional.

Mark a code question **unverified** and don't run it when: the item is `runnable: false`; `dotnet` is
missing (`local_sdk_max` is `null`); or it uses a C# version newer than the local SDK supports
(C# = SDK major + 4).

## 7. During the test

- **No feedback, hints, or correctness signals.** No "Correct", "Close", "Good thinking", no follow-up
  probing that steers toward the answer, no change of tone after a wrong answer. Reply only with a short
  neutral acknowledgement and the next question: "Got it. Question 4 of 10: …".
- "Was that right?" → "I'll go through every answer in the review at the end."
- Clarifying the question's wording is fine (an interviewer would); explaining the concept is not.
- MC reply that isn't one letter (e.g. "B or C") → ask for one letter.
- "next", "pass", or an empty answer on an open question → treat as `skip`.
- **`skip` / "I don't know"** (any language) → result `skipped`, move on.
- **`stop`** (any language) → end now. Grade, review and save only the questions already answered or
  skipped; the question just asked and the rest are dropped. If none was answered or skipped yet, say
  the test ended before any answer, so there is no score and nothing is saved, and stop there (skip
  §8 and §9).

## 8. Grading and review

Points: right 1, partial 0.5, wrong 0, skipped 0. MC is right or wrong only. Open answers: **partial**
= core idea right but a key point missing or slightly wrong. Grade what the user wrote, not what they
probably meant; don't round up. `write-code`: correctness first, then idiom (you may run their code with
the step 6 method).

Review **every** question in order, in the chosen language:

```
**k. <question, shortened to one line>**
Your answer: <their answer, or "skipped">
Verdict: ✅ right | 🟡 partial | ❌ wrong | ⏭ skipped   (+ "· unverified" when it applies)
Model answer: <the correct / model answer>
Why: <explanation; for ✅ still explain>
Follow-up an interviewer might ask: <one question — ✅ only>
```

Then:

```
Score: X / A (P%) — <band>
By topic:
- <topic_name>: <points> / <asked>
Weakest topics:
- <topic>: <one-line study tip>
```

- A = questions answered or skipped (after `stop`, unasked ones don't count); A ≥ 1 here, because §7
  ends the test without a score when nothing was answered. P = round(100 × X / A).
- "By topic": one line per topic asked, points over questions on that topic; only in this final summary.
- Band: P < 50 → "not ready yet"; 50–75 → "close"; P > 75 → "interview-ready at this level".
- 2–3 weakest topics: lowest results in this session; if fewer than 2 missed, add from `summary` `weakest`.

## 9. Save

Always save, including after `stop` (only a test stopped before any answer, §7, is not saved).

Write `<dir>/session.json` with the file tool (UTF-8, non-ASCII text as-is):

```json
{"date": "YYYY-MM-DD", "level": "mid", "format": "mix", "language": "English", "requested": 10,
 "questions": [{"topic": "async-await", "angle": "spot-bug", "mode": "mc", "result": "partial"}]}
```

`date` = today, YYYY-MM-DD. `requested` = N from setup. `questions` = asked questions in order, `topic`
/ `angle` / `mode` copied from the pick items; `result` is `right`, `partial`, `wrong` or `skipped`.

Run `<cli> record --file "<dir>/session.json"`.

| Exit | Meaning | Do |
|---|---|---|
| 0 | Saved; stdout = stored session with `score`, `percent` | "Saved to your interview history." |
| 2 | Session file missing or not valid JSON | Rewrite it and run again |
| 4 | Session JSON has a wrong field; stderr names it | Fix that field and run again |
| 3 | History file is damaged or couldn't be written | Tell the user it was left untouched; give the path from stderr |

## Common mistakes

| Mistake | Fix |
|---|---|
| "Nice!" / "Not quite" after an answer | Neutral acknowledgement only; verdicts wait for the review |
| Showing the picked topics or "next: LINQ" | The plan stays private |
| Correct option always B | Chat: use the letters from `letters.txt`. Browser: give `right`/`wrong`, the script draws it |
| Printing the letters (`print`, `cat`, echo) | Write them to `letters.txt`, read with the Read tool |
| Key for a code question taken from memory | Run it (step 6) or mark it unverified |
| Reviewing only wrong answers | Every question gets the full template |
| Asking questions in chat while the page is open | In the browser flow every question goes in `questions.draft.json` |
| Writing all the questions before publishing the first | Publish question 1 alone at once, then batches |
| Waiting for the answers before writing the explanations | `review.json` is written while the user answers |
| "Option C is wrong because…" in `review.json` | You don't know the letters: describe the option instead |
| A second reply when the server's command ends after Exit | One line, "Interview closed.", covers both |
| Running the `--listen` wait in the foreground | Background only, so the chat stays free and idle costs nothing |
| Skipping the save after `stop` | Save the answered part (stopped before any answer: no score, no save) |
