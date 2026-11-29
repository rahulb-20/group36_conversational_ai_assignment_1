# Specialist Referral Scheduling Assistant

[![CI](https://github.com/rahulb-20/group36_conversational_ai_assignment_1/actions/workflows/ci.yml/badge.svg)](https://github.com/rahulb-20/group36_conversational_ai_assignment_1/actions/workflows/ci.yml)
[![CD](https://github.com/rahulb-20/group36_conversational_ai_assignment_1/actions/workflows/cd.yml/badge.svg)](https://github.com/rahulb-20/group36_conversational_ai_assignment_1/actions/workflows/cd.yml)

Conversational AI (S1-26_AIMLCZG521) - Assignment 1, Phase I. Appendix A project 2:
*collect a mock referral code, specialty and preferred location; check simulated slots and offer alternatives.*

A task-oriented, multi-turn assistant built **without any LLM or pretrained model**; the only learned component is trained locally in about 0.1 s:

| Layer | Technique |
|---|---|
| Intent classification | TF-IDF (word + character n-grams) + logistic regression (scikit-learn), plus a yes/no rule layer |
| Entity extraction | Regex + gazetteer + RapidFuzz typo matching + a deterministic date parser |
| Dialogue management | Frame-based slot filling on a finite-state machine, state persisted in SQLite |
| Knowledge | TF-IDF retrieval over a mock clinic policy guide, answers cited by id |
| Backend | Mock referral register, deterministic slot schedule, SQLite bookings |
| Response generation | Templates (nothing is generated, so nothing is hallucinated) |
| Interfaces | Terminal chat, FastAPI JSON API, minimal browser page |

All data is synthetic. No credentials, no external calls, CPU only.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt                        # exact tested versions: requirements.lock.txt
```

Developed and tested with Python 3.13. The code avoids 3.10+ only syntax, but other versions are untested.

## Run

```bash
# Terminal chat. --debug prints intent, entities and the policy trace for each turn.
python -m app.interfaces.cli --debug

# HTTP API + browser page at http://localhost:8000
uvicorn app.interfaces.api:app --port 8000
curl -X POST localhost:8000/chat -H "Content-Type: application/json" \
     -d '{"session_id": "demo-1", "message": "I need a cardiologist, my referral is REF-2026-0001"}'
```

For screenshots and the video, freeze the clock so everyone sees the same slots:

```bash
export ASSISTANT_TODAY=2026-12-01        # Windows PowerShell: $env:ASSISTANT_TODAY="2026-12-01"
```

Useful demo data: active referrals `REF-2026-0001` (cardiology) to `REF-2026-0006`, `REF-2026-0010`;
expired `REF-2026-0007`; already used `REF-2026-0008`; cancelled `REF-2026-0009`.
Locations: Riverside, Hilltop, City Centre, Lakeview. Neurology runs only at City Centre.

## Test and evaluate

```bash
pytest -v                          # 22 tests pass, 1 expected failure documenting a known defect
python -m scripts.run_transcripts  # rewrites docs/transcripts/*.md (5 use cases + 3 negative cases)
python -m scripts.evaluate         # rewrites docs/evaluation_results.md
```

## CI/CD (GitHub Actions)

| Workflow | Trigger | What it does |
|---|---|---|
| `.github/workflows/ci.yml` | every push to `main`, every pull request | Tests on Python 3.11, 3.12 and 3.13; replays the 8 scripted conversations; runs the evaluation and fails if a report objective is missed (`scripts/quality_gate.py`); starts the API and books an appointment over HTTP (`scripts/smoke_api.py`). Evaluation results appear in the run summary and as an artifact |
| `.github/workflows/cd.yml` | push to `main`, tags `assignment-*` / `v*` | Re-runs the tests, builds the container image, smoke-tests the running container, publishes it to `ghcr.io/rahulb-20/group36_conversational_ai_assignment_1`. For a tag it also creates a GitHub Release with a source archive and the report |

Run the published image (after the first successful CD run; the package is private until you make it public):

```bash
docker run --rm -p 8000:8000 ghcr.io/rahulb-20/group36_conversational_ai_assignment_1:latest
# or build locally
docker build -t referral-assistant . && docker run --rm -p 8000:8000 referral-assistant
```

## Repository layout

```
app/
  config.py                  settings, thresholds, frozen-clock switch
  nlu/preprocess.py          text normalisation
  nlu/intent_classifier.py   rule layer + TF-IDF / logistic regression classifier
  nlu/entities.py            referral code, specialty, location, choice extraction
  nlu/dates.py               date and time-of-day parser with validation
  dialogue/state.py          DialogueState dataclass and stages
  dialogue/manager.py        policy: label resolution, slot filling, search, booking
  dialogue/store.py          session persistence (SQLite)
  services/referrals.py      mock referral validation
  services/slots.py          simulated schedule and alternatives
  services/bookings.py       booking store (atomic create / cancel)
  services/faq.py            retrieval over the policy guide
  nlg/templates.py           every sentence the assistant can say
  interfaces/cli.py, api.py  terminal chat and FastAPI app
data/                        synthetic clinics, referrals, FAQ, intent and entity data
scripts/                     scenarios, transcript generator, evaluation, quality gate, API smoke test
.github/workflows/           CI and CD pipelines
Dockerfile                   API container image
tests/                       scenario tests (T1-T15) and unit tests
docs/                        report draft, video plan, transcripts, evaluation results
```

## Submission checklist

- [ ] Each member commits their own module (see the contribution matrix, section 9 of the report), then `git tag assignment-1 && git push --tags`
- [ ] Run on BITS Prayogshala and add screenshots to the report
- [ ] Fill in names, registration numbers, commit links and video timestamps in the contribution matrix
- [ ] Record the video following docs/VIDEO_PLAN.md and check faculty access on Microsoft Stream
- [ ] Keep the AI-assistance disclosure in the report accurate
