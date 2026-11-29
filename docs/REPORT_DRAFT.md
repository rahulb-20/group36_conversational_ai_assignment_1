# Specialist Referral Scheduling Assistant - Technical Report (draft)

Conversational AI (S1-26_AIMLCZG521), Assignment 1, Phase I.
Items in [square brackets] must be filled in by the group. Convert to PDF for submission.

**Group:** [number] | **Members:** [name - registration no.] x 4
**GitHub:** [link, tag `assignment-1`] | **Video:** [Microsoft Stream link]

## Abstract

Patients who receive a specialist referral usually have to phone a front desk to find out which clinic
runs that specialty and when a slot is free. This project is a text assistant that takes a referral
code, specialty, preferred location and date, validates each against mock services, offers free slots
or the nearest alternatives, and returns a confirmation the patient can act on. It carries context
across turns, asks only for missing information, applies corrections, and refuses requests outside
its scope. It uses no LLM and no pretrained model: a small locally trained intent classifier, rule-based entity extraction,
a frame-based dialogue manager, TF-IDF retrieval and templates. All data is synthetic.

## 1. Problem definition (D1)

| Item | Description |
|---|---|
| Title | Specialist Referral Scheduling Assistant |
| Domain | Healthcare administration (Appendix A, project 2) |
| Real-world problem | Booking a first specialist visit needs a valid referral, the right clinic and a free slot; today that is a phone call during office hours |
| Target users | Adult patients (or carers) holding a referral code from a general practitioner |
| Expected benefits | Booking outside office hours, fewer calls to the front desk, fewer bookings rejected later for an invalid referral |
| In scope | Validate referral, collect specialty / location / date, offer slots and alternatives, confirm, reschedule, cancel, answer clinic-policy questions with a citation |
| Out of scope | Medical advice, diagnosis, emergencies, payments, real patient records, real clinic systems |

**Measurable objectives**

| # | Objective | Target | Measured (see section 6) |
|---|---|---|---|
| O1 | Scripted task scenarios completed correctly | 100% of 8 | 8 of 8 |
| O2 | Intent accuracy on held-out utterances (deployed pipeline) | >= 90% | 96.6% (59 utterances) |
| O3 | Slot extraction accuracy on labelled utterances | >= 95% | 100% (33 slots, 20 utterances) |
| O4 | Median response time per turn on CPU | < 100 ms | about 2 ms |
| O5 | No booking is ever created with an invalid, expired or reused referral | 0 violations | 0 (tests T6, T7, T11) |

**Functional requirements**

- FR1 Accept free text and recognise intent and entities.
- FR2 Keep referral, specialty, location, date and time preference across turns.
- FR3 Ask for the first missing item only; accept several items in one message.
- FR4 Validate the referral code (format, existence, expiry, single use, specialty match) and dates.
- FR5 Search simulated slots; when none match, explain why and offer alternatives.
- FR6 Apply user corrections at any stage and refresh the offers.
- FR7 Confirm before booking, cancelling or rescheduling; return a confirmation id and next steps.
- FR8 Answer clinic questions from the policy guide with the source id, then resume the task.
- FR9 Refuse medical advice and out-of-scope requests; redirect emergencies; hand off after repeated failure.
- FR10 Persist each session so a restart does not lose the conversation.

### Use cases

| ID | Scenario | Example user input | Expected behaviour | Output | Success criterion |
|---|---|---|---|---|---|
| UC1 | Step-by-step booking | "I need to book" -> "REF-2026-0001" -> "Riverside" -> "tomorrow" -> "2" -> "yes" | Asks one missing item per turn, remembers earlier answers, offers slots, confirms | Confirmation id + checklist | Booking row exists with the stated referral, location and date |
| UC2 | One-shot request | "Book dermatology at Hilltop with REF-2026-0002" | Fills three slots from one message and asks only for the date | Slot options | Referral code is not asked again; booking completes in 4 turns |
| UC3 | Correction | After options are shown: "actually make it City Centre on Thursday instead" | Replaces location and date, states what changed, discards old offers, searches again | Updated options | Final booking is at City Centre on Thursday; no Riverside slot remains on offer |
| UC4 | No availability | "REF-2026-0004 ... Lakeview tomorrow" (neurology is not run at Lakeview) | Explains the reason, offers nearest alternatives; state follows the chosen alternative | Alternative options, then confirmation | Booking exists for neurology at a location that offers it |
| UC5 | Question mid-flow, reschedule, cancel | "what should I bring?" while booking; later "reschedule to Friday"; "cancel my appointment" | Answers with citation and re-asks the pending question; old booking kept until the new one is confirmed; cancel needs confirmation | Cited answer, new confirmation id, cancellation notice | Both bookings end `cancelled`; referral reusable |

Full transcripts: `docs/transcripts/UC1.md` ... `UC5.md` (generated by `python -m scripts.run_transcripts`).

## 2. Architecture (D2)

### High-level view

```mermaid
flowchart LR
    U[User] -->|text| I[Interfaces<br/>cli.py / api.py]
    I --> DM[Dialogue manager<br/>manager.py]
    DM --> PRE[Preprocess<br/>preprocess.py]
    PRE --> IC[Intent classifier<br/>rules + TF-IDF/LogReg]
    PRE --> EE[Entity extractor<br/>regex + gazetteer + fuzzy<br/>dates.py]
    IC --> DM
    EE --> DM
    DM <--> ST[(Session store<br/>SQLite)]
    DM --> RS[Referral service]
    DM --> SS[Slot service]
    DM --> BS[(Booking store<br/>SQLite)]
    DM --> FAQ[FAQ retriever<br/>TF-IDF cosine]
    DM --> NLG[Templates<br/>templates.py]
    NLG -->|reply| I
    RS -.reads.-> D1[(referrals.json)]
    SS -.reads.-> D2[(clinics.json)]
    FAQ -.reads.-> D3[(faq.json)]
```

*Figure 1. Component diagram. Solid arrows are calls made on every turn; dotted arrows are data files loaded at start-up.*

### Turn pipeline

```mermaid
sequenceDiagram
    participant U as User
    participant M as DialogueManager.handle
    participant N as NLU
    participant S as Services
    U->>M: message, session_id
    M->>M: load state, guard empty / too-long input
    M->>N: normalise, extract entities (knows pending slot), classify intent
    N-->>M: intent + confidence, entities
    M->>M: resolve label (thresholds + context)
    M->>M: global commands, stage rules
    M->>S: validate referral / date, search slots, book
    S-->>M: result
    M->>M: choose next action, render template
    M->>M: save state and history
    M-->>U: reply (+ intent, entities, trace for debugging)
```

*Figure 2. What happens for one user message.*

### Dialogue state machine

```mermaid
stateDiagram-v2
    [*] --> collecting
    collecting --> offering: all four slots valid, slots found
    collecting --> collecting: missing or invalid value, FAQ, fallback
    offering --> confirming: option chosen
    offering --> offering: more options
    offering --> collecting: correction
    confirming --> booked: yes
    confirming --> offering: no
    confirming --> collecting: correction
    booked --> cancel_confirm: cancel
    cancel_confirm --> collecting: yes
    cancel_confirm --> booked: no
    booked --> collecting: reschedule
    booked --> ended: goodbye
```

*Figure 3. Stages stored in `DialogueState.stage`.*

### Dialogue state design

`DialogueState` (app/dialogue/state.py) is one JSON document per session:

| Field | Purpose |
|---|---|
| `slots` | referral_code, specialty, location, date `{start, days, label, flexible}`, time_pref |
| `referral` | validated referral record; fixes which specialty may be booked |
| `pending_slot` | what the last prompt asked for, so short answers ("any", "today") are read in context |
| `offered`, `seen_slot_ids`, `selected` | options on screen, options already shown, chosen option |
| `booking_id`, `reschedule_of` | confirmed booking; booking being replaced |
| `invalid_referral_attempts`, `fallback_count` | counters that trigger hand-off / escalating help |
| `history` | last 50 turns with intent and stage, for audit and evaluation |

### Module interfaces

| Module | Interface | Input -> output |
|---|---|---|
| Intent classifier | `IntentClassifier.predict(text)` | text -> `IntentResult(label, confidence, source, ranking)` |
| Entity extractor | `EntityExtractor.extract(text, today, expected, offering)` | text + context -> dict of canonical entities or error codes |
| Date parser | `parse_date(text, today)` | text -> `DateResult(start, days, label, flexible, error)` |
| Referral service | `ReferralService.check(code, today, ignore_booking)` | code -> `ok / not_found / expired / used / cancelled` |
| Slot service | `find(...)`, `alternatives(...)` | specialty, location, date window, time pref -> slot list (+ which constraint was relaxed) |
| Booking store | `create`, `cancel`, `get` | slot + referral -> confirmation id; raises `BookingError` on clash |
| FAQ retriever | `FaqRetriever.search(query)` | query -> (entry or None, cosine score) |
| Dialogue manager | `DialogueManager.handle(session_id, text)` | message -> `Reply(text, stage, slots, intent, confidence, entities, trace)` |
| API | `POST /chat`, `GET /session/{id}`, `POST /reset/{id}`, `GET /health` | JSON |

### Technology decisions

| Decision | Chosen | Alternatives considered | Reason and trade-off |
|---|---|---|---|
| Intent model | TF-IDF word + char n-grams -> logistic regression (scikit-learn), trained locally | Pretrained language-model classifier; LLM prompt; Naive Bayes; linear SVM | Trains in 0.1 s on 219 utterances, needs no download or GPU, and gives probabilities the manager can threshold. Naive Bayes and SVM give no better accuracy here and SVM has no native probabilities. A pretrained model would generalise better to unseen wording (section 6) but adds a large dependency and a download for a 15-intent closed domain; the entity layer and thresholds compensate instead |
| Closed-class replies | Lexicon rules for yes / no | Train them like other intents | A lexicon is more reliable than a model for "ok", "nope"; rules run first |
| Entities | Regex + gazetteer + RapidFuzz | Trained NER model | Vocabulary is closed (6 specialties, 4 locations, one code format); rules are exact, explainable and need no labelled data. Does not generalise to unseen vocabulary |
| Dates | Own parser with injected `today` | `dateparser` / `duckling` | Deterministic, testable, explicit validation errors. Covers fewer formats |
| Dialogue management | Frame-based slot filling on an FSM | Rasa; LLM agent | Small, original code we can fully explain; every decision is traceable. New flows need new code |
| Retrieval | TF-IDF cosine over 13 policy entries, similarity threshold | Dense vector search; RAG with a generator | Corpus is tiny; answers are returned verbatim with an id, so they cannot be invented |
| Response generation | Templates | LLM generation | Safety-relevant domain: wording is fixed and auditable |
| Persistence | SQLite (sessions as JSON, bookings as rows) | In-memory dict; Redis | Zero setup, survives restarts, transactional booking |
| Interface | FastAPI + CLI + one static page | Streamlit / Gradio | API is callable and testable with `TestClient`; CLI `--debug` shows the pipeline |

## 3. Implementation summary (D3)

Start-up: `python -m app.interfaces.cli --debug` or `uvicorn app.interfaces.api:app --port 8000`.

Key mechanisms, with where to find them:

1. **Label resolution** (`manager._resolve_label`). The classifier output is combined with context using
   asymmetric thresholds: below 0.30 the label is ignored; commands that end or change the task
   (goodbye, restart, cancel, reschedule, hand-off) need 0.50; below 0.60 an utterance that carries task
   entities is treated as an answer. A well-formed referral code always wins over an informational label.
2. **Slot filling with validation** (`manager._apply_entities`). The referral is processed first because
   it fixes the permitted specialty. Each replaced value produces an explicit "Updated X: old -> new" note.
3. **Correction handling**. Any slot change while options or a confirmation are on screen clears
   `offered` / `selected` and triggers a fresh search, so a stale option can never be booked.
4. **Alternatives** (`SlotService.alternatives`). Relaxes one constraint at a time (time of day, then date,
   then location) and reports which one, so the reply can explain it.
5. **Deterministic availability** (`SlotService._externally_taken`). A SHA-256 hash of the slot id decides
   whether a slot is "taken by someone else": pseudo-random but identical on every machine.
6. **Safe booking** (`manager._book`, `BookingStore.create`). Referral and slot are re-checked immediately
   before the insert, inside one lock; a reschedule cancels the old booking only at that point.
7. **Grounded answers** (`FaqRetriever`). Verbatim policy text plus `[FAQ-nn]`; below the similarity
   threshold the assistant says it did not understand rather than guessing.

[Add screenshots from BITS Prayogshala: application start-up, one CLI conversation with `--debug`,
the browser page, `pytest -v` output.]

## 4. Conversation transcripts

See `docs/transcripts/` - five use cases (UC1-UC5) and three negative scenarios (N1-N3), each with the
intent, confidence, stage and policy trace per turn. Paste UC1-UC5 into the PDF.

## 5. Tests and results (D4)

Run with `pytest -v`. Clock frozen at 2026-12-01; each test uses an empty database.

| ID | Type | Input (abridged) | Expected | Actual |
|---|---|---|---|---|
| T1 | Scenario UC1 | hi / book / REF-2026-0001 / Riverside / tomorrow / 2 / yes | Booked for 2026-12-02 at Riverside with that referral | Pass |
| T2 | Scenario UC2 | "Book dermatology at Hilltop with REF-2026-0002" | Three slots filled; only the date is asked | Pass |
| T3 | Scenario UC3 | "actually make it City Centre on Thursday instead" after offers | Location and date replaced, new offers, booking at City Centre | Pass |
| T4 | Scenario UC4 | REF-2026-0004 / Lakeview / tomorrow | "Neurology is not offered at Lakeview Clinic", alternatives, booking at City Centre | Pass |
| T5 | Scenario UC5 | question mid-flow, reschedule to Friday, cancel | Cited answer and resume; old booking cancelled on reschedule; cancel after confirmation | Pass |
| T6 | Negative | REF-12, REF-2026-9999, REF-2026-8888 | Format error, not-found error, hand-off on third failure; no slot filled | Pass |
| T7 | Negative | REF-2026-0007 (expired), REF-2026-0008 (used) | Refused with reason | Pass |
| T8 | Edge | yesterday / today / 31 Feb / 2027-12-25 | Each rejected with a specific reason; date stays empty | Pass |
| T9 | Edge | wants dermatology, referral is for cardiology | Mismatch explained; cardiology kept | Pass |
| T10 | Negative | weather question, medicine question, "severe chest pain", empty, gibberish, 500 characters | Refusal / emergency notice / fallback; state unchanged | Pass |
| T11 | Edge | second session reuses a booked referral | Refused; booked slot no longer offered | Pass |
| T12 | Persistence | new manager on the same database | Conversation resumes with earlier slots | Pass |
| T13 | Regression | "I need a cardiologist, my referral is REF-2026-0001" | Fills slots (not answered as an FAQ) | Pass |
| T14 | Edge | "no preference" after the location question | Sets location only, not the date | Pass |
| T15 | **Unsuccessful** | "I can't come on Friday" | Friday should not be selected | **Fails (known defect D-01)**, recorded as an expected failure |

Plus 8 unit tests in `tests/test_units.py` (classifier, rules, retrieval, entities, dates, slots, API).

[Add the `pytest -v` screenshot.]

## 6. Evaluation metrics and results

Why these metrics: the system is a pipeline, so each stage is measured where its errors originate, and
the end-to-end measure is task success, which is what a patient experiences.

| Metric | Why it suits this application | Result |
|---|---|---|
| Intent accuracy and macro-F1 | 15 intents of unequal size; macro-F1 stops frequent intents hiding weak ones | 5-fold CV: accuracy 0.580 +/- 0.050, macro-F1 0.573 +/- 0.049. Held-out (59 utterances): accuracy 0.966, macro-F1 0.967 for rules + model |
| Slot accuracy / exact match | A wrong referral code or date makes the booking wrong even if the intent is right | 1.000 / 1.000 on 20 utterances (33 slots) |
| FAQ top-1 accuracy with rejection | A wrong policy answer is worse than no answer | 16 of 16 (13 answerable, 3 unanswerable) |
| Task success rate, turns per task | End-to-end outcome and effort | 8 of 8 scenarios; mean 6.0 turns |
| Latency per turn (mean, p50, p95; 5 repeats) | Chat must feel immediate on a CPU-only lab machine | about 1.7 ms mean, 2.9 ms p95 in-process [re-measure on Prayogshala] |

**Reading the intent numbers honestly.** Cross-validation and the held-out set disagree sharply. Each
training utterance is a distinct phrasing, so a held-out fold contains wording the model has never seen
and lexical features cannot bridge it: 0.58 is a pessimistic estimate. The held-out set was written by
the same authors as the training set and shares vocabulary with it: 0.97 is optimistic. Real users will
fall in between. A quick comparison of eight classifier settings moved CV accuracy by less than
0.05, so the limit is the amount of training data and the lexical features, not the classifier.
This is why the dialogue manager does not trust low-confidence labels and leans on entities and
context, and why enlarging `data/intents.json` is the first Phase II task.
The entity and FAQ test sets are small and were written alongside the code; the FAQ threshold (0.20) was
chosen on those 16 queries, so those figures are not independent estimates.

**Reproducibility.** Seed 42; frozen clock; Python 3.13.18; scikit-learn 1.9.1; numpy 2.5.3; RapidFuzz
3.14.6; FastAPI 0.165.0 (full list in `requirements.lock.txt`). Model: scikit-learn `LogisticRegression`
(C=20, balanced class weights, max 2000 iterations) on a union of word (1-2) and character (2-5) TF-IDF
features; no pretrained weights, so no model identifier or quantisation applies; inference batch size 1.
Workload: the 8 scripted scenarios (48 turns) repeated 5 times.

## 7. Limitations and known defects

- **D-01 Negated dates.** "I can't come on Friday" selects Friday. Negation is handled for locations and
  specialties only (test T15).
- **Intent generalisation.** See section 6; unusual phrasings without entities fall back to "I didn't
  understand".
- **Questions that name a clinic or specialty** ("do you have cardiology at Hilltop?") are answered from the
  general policy entry rather than from the live schedule.
- **Closed vocabulary.** New specialties, locations or date formats need data or code changes. English only.
- **"3 pm"** is reduced to "afternoon"; an exact-time search is not supported, and 12:00-12:59 counts as afternoon.
- **One request per session**; no user authentication, so anyone holding a code can book with it.
- **Synthetic schedule.** Availability is a hash, not a calendar; no concurrency beyond one process.

## 8. Proposed Phase II extension

Larger intent training set and an independently written test set, re-evaluated; negation
and multi-constraint dates; schedule-aware answers to availability questions; reminders and waiting
list; input and output guardrail tests; conversation logging with metrics dashboard (AgentOps);
authentication mock; containerised deployment.

## 9. Individual contribution matrix (D5)

Suggested ownership. Each member must commit their own files from their own GitHub account, be able to
explain them, and run them in the video.

| Member | Registration No. | Technical contribution | Files / functions | Video timestamp | Demonstrated component | Repository evidence |
|---|---|---|---|---|---|---|
| Member 1 | [Reg] | Intent classification, FAQ retrieval, evaluation | `app/nlu/intent_classifier.py`, `app/nlu/preprocess.py`, `app/services/faq.py`, `data/intents.json`, `data/faq.json`, `scripts/evaluate.py` | [mm:ss-mm:ss] | Runs `scripts.evaluate`; FAQ question mid-flow (UC5) | [commit links] |
| Member 2 | [Reg] | Entity extraction, normalisation, date validation | `app/nlu/entities.py`, `app/nlu/dates.py`, `data/entity_test.json`, entity and date tests | [mm:ss-mm:ss] | One-shot request (UC2); invalid dates (T8) | [commit links] |
| Member 3 | [Reg] | Dialogue state, policy, persistence | `app/dialogue/state.py`, `manager.py`, `store.py`, `tests/test_scenarios.py` | [mm:ss-mm:ss] | UC1 and correction (UC3) with `--debug`; restart persistence (T12) | [commit links] |
| Member 4 | [Reg] | Mock backend, templates, API and CLI | `app/services/referrals.py`, `slots.py`, `bookings.py`, `app/nlg/templates.py`, `app/interfaces/*`, `data/clinics.json`, `data/referrals.json` | [mm:ss-mm:ss] | Alternatives (UC4) through the API; invalid referrals (T6, T7) | [commit links] |

## 10. AI assistance disclosure

[Edit so that it is accurate.] An AI assistant (Claude, Anthropic) was used to draft the initial code
structure, test scenarios and this report outline. The group reviewed, ran and modified the code, wrote
[list what you changed or added], and each member can explain and reproduce their module. No LLM or
pretrained model is used inside the application at run time.

## 11. References

- Jurafsky, D. and Martin, J. H. *Speech and Language Processing*, 3rd ed. draft, chapter on chatbots and dialogue systems (frame-based dialogue, slot filling).
- Pedregosa, F. et al. (2011). Scikit-learn: Machine Learning in Python. *JMLR* 12.
- RapidFuzz documentation; FastAPI documentation; SQLite documentation.
- Course handout, lectures L1-L8. [Add the lecture references you relied on.]
