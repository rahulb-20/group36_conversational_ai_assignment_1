# Video demonstration plan (target 16:00, allowed 12-20 minutes)

Rubric points this plan covers: every member is identified, shows their own files, explains one design
decision, runs their own component or test, and describes one technical challenge and its fix; the
application is started on screen; all five use cases are executed; no slides-only sections.

## Before recording

1. Every member has pushed their own module from their own GitHub account; tag `assignment-1` exists.
2. Record on BITS Prayogshala. One shared screen, each member takes control for their segment, camera or
   name caption on at the start of each segment.
3. Terminal font 16 pt or larger. Two terminals and one browser tab ready.
4. Freeze the clock and start clean so the slots match the report:
   ```bash
   export ASSISTANT_TODAY=2026-12-01
   rm -f assistant.db
   ```
5. Rehearse once with a timer. If a member's segment runs over 3:30, drop the optional line marked (opt).

## Running order

| Time | Who | What is on screen |
|---|---|---|
| 00:00-01:30 | Member 3 (intro) | Problem, users, architecture figure, repo tree, start-up |
| 01:30-04:45 | Member 1 | Intent classifier, FAQ retrieval, evaluation - UC5 (question part) |
| 04:45-08:00 | Member 2 | Entities and dates - UC2, invalid dates |
| 08:00-11:15 | Member 3 | Dialogue manager and state - UC1, UC3, persistence |
| 11:15-14:30 | Member 4 | Backend, API, templates - UC4, invalid referrals, UC5 (reschedule / cancel) |
| 14:30-16:00 | All | Full test run, limitations, Phase II |

### 00:00-01:30 Introduction (Member 3 speaks, all four say name + registration number)

- One sentence on the problem and the user. State clearly: no LLM and no pretrained model; locally trained classifier + rules + retrieval + templates.
- Show Figure 1 from the report (rendered on GitHub), 20 seconds.
- `git log --oneline | head` and `git tag` to show the tag and that four authors committed.
- Start the application: `python -m app.interfaces.cli --debug` (show the banner with session id and date), then quit.

### 01:30-04:45 Member 1 - intent classification, retrieval, evaluation

- **Files:** `app/nlu/intent_classifier.py`, `app/services/faq.py`, `data/intents.json`, `scripts/evaluate.py`. Show own commits: `git log --author="<name>" --oneline`.
- **Explain (design decision):** TF-IDF word + character n-grams into logistic regression; rule layer for yes/no first; why no LLM or pretrained model (closed domain, CPU-only, offline, reproducible, explainable). Show how `predict_proba` gives the confidence the manager thresholds on.
- **Run:**
  ```bash
  python -m scripts.evaluate | head -30
  pytest tests/test_units.py -k "intent or faq" -v
  ```
  Then in the CLI: `REF-2026-0006` -> `what should I bring to the appointment?` Point at `intent=faq`, the `[FAQ-01]` citation and the fact that the location question is asked again.
- **Challenge and resolution:** cross-validation accuracy (0.58) is far below held-out accuracy (0.97). Explain why (unseen wording vs shared vocabulary), that changing the classifier settings did not help, and the response: confidence thresholds in the manager, entities taking priority over weak labels, and more training utterances planned for Phase II. (opt) Show "tell me a joke" being rejected by the FAQ threshold.

### 04:45-08:00 Member 2 - entity extraction and date validation

- **Files:** `app/nlu/entities.py`, `app/nlu/dates.py`, `data/entity_test.json`.
- **Explain:** regex for the referral code, gazetteer built from `clinics.json`, RapidFuzz for typos, canonical keys; `today` is injected so parsing is reproducible; "from X to Y" and "instead of X" handling.
- **Run:**
  ```bash
  pytest tests/test_units.py -k "entities or date" -v
  ```
  CLI, new session (UC2): `Book dermatology at Hilltop with REF-2026-0002` - show three entities extracted in one turn and that only the date is asked. Then `yesterday`, `31 Feb`, `today` - three different validation messages. Then `earliest available`, `the first one`, `yes please`.
  (opt) Type `cardiolgy at hiltop` in a fresh session to show typo tolerance.
- **Challenge and resolution:** fuzzy matching turned "a specialist" into "ENT specialist"; fixed by comparing single tokens only with single-word names and excluding generic words. Second example if time: digits inside `REF-2026-0001` were being read as a date, so the code is removed from the text before date parsing.

### 08:00-11:15 Member 3 - dialogue manager, state, persistence

- **Files:** `app/dialogue/state.py`, `manager.py`, `store.py`, `tests/test_scenarios.py`.
- **Explain:** Figure 3 (stages); `DialogueState` fields; the turn pipeline in `handle`; `_resolve_label` and why thresholds differ by cost of error.
- **Run (UC1 then UC3 in one session, `--debug` on, `--session demo3`):**
  `hi` -> `I need to book a specialist appointment` -> `REF-2026-0001` -> `Riverside` -> `tomorrow`
  -> `actually make it City Centre on Thursday instead` (point at "Updated location ...", `policy:correction_invalidates_offer`, new options)
  -> `the first one` -> `yes`.
  Quit the CLI, start it again with `--session demo3`, type `status`: the booking is still there (state loaded from SQLite).
  ```bash
  pytest tests/test_scenarios.py -k "t1_ or t3_ or t12_" -v
  ```
- **Challenge and resolution:** "9 am" was classified as `goodbye` with 0.33 confidence and ended the session; and "I need a cardiologist, my referral is ..." was answered as the FAQ "do I need a referral". Fix: commands need 0.50 confidence, statements with task entities are treated as answers, a valid referral code always wins (regression test T13).

### 11:15-14:30 Member 4 - mock backend, API, templates

- **Files:** `app/services/referrals.py`, `slots.py`, `bookings.py`, `app/nlg/templates.py`, `app/interfaces/api.py`, `cli.py`.
- **Explain:** rota in `clinics.json`; hash-based availability (same slots on every machine without storing a calendar); atomic check-and-insert in `BookingStore.create`; templates so wording is fixed.
- **Run:**
  ```bash
  uvicorn app.interfaces.api:app --port 8000
  ```
  Browser at `http://localhost:8000` (UC4): `I have referral REF-2026-0004 and I'd like Lakeview tomorrow` -> shows "Neurology is not offered at Lakeview Clinic", alternatives -> `option 1` -> `yes`.
  New browser tab (negative cases): `my code is REF-12` -> `REF-2026-9999` -> `REF-2026-0007` -> hand-off message.
  Back in the first tab (UC5 second half): `I need to reschedule to next Monday` -> `1` -> `yes` -> `cancel my appointment` -> `yes`.
  ```bash
  curl -s localhost:8000/session/<session id shown on the page> | python -m json.tool | head -30
  python -c "import sqlite3; [print(r) for r in sqlite3.connect('assistant.db').execute('select id, referral_code, date, time, status from bookings')]"
  pytest tests/test_units.py -k "slots or api" -v
  ```
- **Challenge and resolution:** rescheduling must not lose the existing appointment if the user abandons the change, and a referral can be used only once. Resolution: `reschedule_of` keeps the old booking until the new one is confirmed, and `ReferralService.check(..., ignore_booking=...)` lets a reschedule reuse its own referral while any other session is refused (test T11).

### 14:30-16:00 Wrap-up (all)

- `pytest -v` full run: 22 passed, 1 expected failure. Member 2 explains the expected failure (T15, negated date) as a known defect.
- Each member names one limitation from their module (10 seconds each).
- One sentence on Phase II. Show the report's contribution matrix with the timestamps of this video.

## After recording

- Fill the real timestamps into the contribution matrix.
- Upload to Microsoft Stream, share with the faculty, and open the link in a private window to check access.
- Confirm the commit hashes shown in the video are the ones under the `assignment-1` tag.
