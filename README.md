# Shtap: Multilingual Clinical Triage

> *Shtap* (Armenian **շտապ**, "urgent", as in *շտապ օգնություն*, ambulance) reads symptoms in Armenian, Russian and English, and pulls urgent ones out of the booking queue.

**Authors:** Vahe Sardaryan and Ani Hayrapetyan · Project S5, Université Française en Arménie (UFAR), 2026 · Supervisor: Varazdat Avetisyan, PhD

**Live demo: [shtap.doq.am](https://shtap.doq.am)** · staff sign-in `dr.grigoryan` / `demo1234`

A clinical decision-support system that reads free-text symptom descriptions in **Armenian, Russian or English** (also Armenian and Russian typed in Latin letters), maps them to **SNOMED CT** concepts, assigns an explainable **5-level priority**, and runs an **automated priority router**: urgent appointment requests are intercepted and on-duty staff are alerted in real time, with escalation up the on-call chain.

```
"Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք։ Ջերմություն չունեմ։"   (age 58, diabetic)

 P1 IMMEDIATE   score 100   (lang hy, ~6 ms)
  + 29857009   Chest pain (finding)          ← “կուրծքս ուժեղ ցավում” [radiating, severe]
  + 52613005   Excessive sweating (finding)  ← “քրտինք”
  - 386661006  Fever (finding)               negated by “չունեմ”
  Rules: CARDIO_ACS_SUSPECTED · CARDIO_RADIATING_CHEST_PAIN · CARDIO_CHEST_PAIN_ADULT · CARDIO_CHEST_PAIN_COMORBID
  → Booking intercepted · CRITICAL alert → on-duty physician (live on the dashboard)
```

<p>
  <img src="docs/screenshots/landing.png" alt="Landing page: the symptom form beside the headline, under the red emergency bar" width="49%">
  <img src="docs/screenshots/symptom-checker.png" alt="Result for an Armenian description, with the understood words highlighted" width="49%">
  <img src="docs/screenshots/staff-dashboard.png" alt="Staff alert queue with priority lanes and the on-call chain" width="49%">
  <img src="docs/screenshots/staff-handling.png" alt="After I'm handling this: the view moves to In progress, the card is highlighted and a message says where it went" width="49%">
  <img src="docs/screenshots/request-status.png" alt="Check my request: the stages of a request by its reference" width="49%">
  <img src="docs/screenshots/knowledge.png" alt="Knowledge base: the SNOMED CT concepts with their IS-A parents and acuity weights" width="49%">
</p>

| | |
|---|---|
| **Backend** | Python 3.13 · FastAPI · SQLAlchemy 2 (async) · SQLite / PostgreSQL · JWT auth · Server-Sent Events |
| **Frontend** | React 19 · TypeScript (strict) · Vite · React Router 7 · own native form controls on the public pages, **Material Plus** (Material Design 3 components on Base UI) on the staff screens, one brand layer for both · Montserrat, Inter and Noto Sans Armenian, self-hosted · Tabler icons · Vitest + Testing Library · Playwright E2E |
| **Knowledge** | **SNOMED CT** subset (83 concepts) verified against the International Edition through a FHIR terminology server, with its **IS-A hierarchy**; 102 inference rules, which can be written as SNOMED CT subsumption constraints (`<< 131148009 \|Bleeding\|`) |
| **NLP** | Deterministic regex-semantic extractor, trilingual negation and temporality, a one-edit typo layer, semantic fallback with a threshold **tuned on development data** ([docs/tuning.md](docs/tuning.md)): char n-grams (default) or **HuggingFace `paraphrase-multilingual-MiniLM-L12-v2`** as an int8 ONNX model (118 MB, no PyTorch; one build flag puts it in the Docker image) |
| **Real patients' words** | RepVig: 44 real Reddit posts with physicians' levels: **41% blind** (laypeople 62%, apps 68%, LLMs 68%), both emergencies intercepted; 57% after fixes, not blind ([docs/repvig-benchmark.md](docs/repvig-benchmark.md)) |
| **Quality** | 1,681 backend + 79 frontend + 106 browser (Playwright, incl. axe WCAG 2 A/AA scans: no serious or critical issues) tests · every rule has a trigger test · load test · 96.5% branch coverage (CI gate 90%) · ruff · mypy · ESLint · CI on every pull request |
| **Evaluation** | Frozen held-out corpus (25 vignettes × 3 languages): **61/75** inputs agree with author-assigned levels in the blind run (v1: 32/75; keyword baseline: 17/75); 63/75 after fixing two errors that run found (no longer blind). Its wording partly shaped the lexicon, so the external benchmark is the figure for generalisation. See [docs/evaluation.md](docs/evaluation.md). **External benchmark** on 45 published, physician-labelled vignettes: 59% correct in the blind run, vs 53% for 22 symptom checker apps and 61% for 91 laypeople; emergencies were its weak spot. After fixing what it found: 76%, 80% of emergencies (not blind) ([docs/external-benchmark.md](docs/external-benchmark.md)). **Against plain ChatGPT** on the same cases: ChatGPT is more accurate on the physicians' cases (81% vs 76%, emergencies 93% vs 80%), but asked twice it changed 18 of 210 answers, 6 of them across the urgent line, and its level sometimes depended on the language; Shtap changed none ([docs/llm-comparison.md](docs/llm-comparison.md)) |
| **Hosting** | **OVH** VPS (Docker container behind nginx, Let's Encrypt HTTPS) · DNS on **Cloudflare** · one-command deploy (`make deploy`); live at https://shtap.doq.am |

> 📖 **Academic report: [docs/REPORT.md](docs/REPORT.md)** · **Full technical guide: [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md)**

> **Not a medical device.** A research prototype; reference levels were assigned by the authors, not by clinicians. See [Limitations](#limitations).

## Requirements coverage

The project brief (topic 11, *Multilingual Automated Medical Triage Classifier*), point by point:

| The brief asks for | Where it is | How to check |
|---|---|---|
| NLP that evaluates symptoms written in **Armenian, Russian or English** | `app/nlp/`: language detection, regex-semantic extractor, trilingual negation and temporality, and a reader for Armenian and Russian typed in Latin letters | `tests/test_cross_lingual.py` (625 tests); in the held-out run every vignette got the same priority in all three languages (25/25) |
| …matched to a **structured medical taxonomy** | every finding is a SNOMED CT concept with its code (`app/knowledge/data/snomed_ct_subset.yaml`) | each result lists the SCTIDs; *How this was decided* → SNOMED CT codes |
| …with **clinical risk priorities** as output | five levels, P1–P5 (informed by MTS and ESI), with the score breakdown and every rule that fired | held-out: 61/75 blind agreement with the authors' labels, κ<sub>w</sub> 0.87 ([evaluation](docs/evaluation.md)); 45 published physician-labelled vignettes: 59% blind ([external benchmark](docs/external-benchmark.md)) |
| Knowledge layer **built on the SNOMED CT ontology** | 83 concepts checked against the 2026-07-01 International Edition through a FHIR terminology server (`scripts/snomed_sync.py`); their IS-A hierarchy (301 ancestor concepts) is stored and used for subsumption in the rules. The app refuses to start if a code's name differs from the release | `python -m scripts.snomed_sync --check`; `tests/test_knowledge_base.py::TestSnomedHierarchy`; the *Is a* column on the Knowledge page |
| **Rule inference tables** scoring **symptom combinations** and **demographic variables** | `app/knowledge/data/inference_rules.yaml`: 102 rules, of which 57 cover symptom combinations (some read risk context such as a recent operation or malaria travel), 23 demographics (age bands, pregnancy, recent birth, chronic conditions), 20 red flags and 2 vital signs | `tests/test_inference.py`; `tests/test_rule_coverage.py` (an input that must fire each rule); the Rules tab of the Knowledge page |
| A **priority router** that **intercepts the booking loop** for high-urgency classifications | `app/orchestration/router.py` + `booking.py`: P1 booking stopped ("call an ambulance"), P2 paused for a call-back, unclear text held for a nurse | `tests/test_orchestration.py`; the booking demo on the live site |
| …and **alerts on-duty staff** through **high-priority notification queues** | `app/orchestration/notifications.py`: a priority queue, the on-duty roster, escalation nurse → physician → senior on-call, acknowledgement deadlines, a live dashboard (SSE) with sound and desktop notifications, optional Telegram paging, and a closed loop: unanswered calls and the outcome are recorded | `tests/test_orchestration.py`; `scripts/load_test.py` (100 urgent bookings reach all 10 open dashboards) |
| A **FastAPI** backend | `app/main.py`, `app/api/` | OpenAPI docs at `/docs` |
| **Lightweight HuggingFace transformers**… | `paraphrase-multilingual-MiniLM-L12-v2` as an int8 ONNX model (118 MB, ONNX Runtime, no PyTorch), a selectable backend for the semantic layer. `docker build --build-arg SEMANTIC_BACKEND=transformer` puts the model in the image; CI builds that image and checks it offline | `tests/test_transformer.py`; evaluation §1, §5, §6 |
| …**or fine-tuned regex-semantic classifiers** | the default engine: regex lexicon plus a character-trigram semantic fallback whose threshold `scripts/tune.py` chooses on development data only | [docs/tuning.md](docs/tuning.md); `tests/test_tuning.py` fails if the default leaves the tuned range |
| A **comprehensive test suite of cross-lingual symptom queries** | 1,681 backend tests. The cross-lingual ones require the same priority and the same SNOMED CT codes in every language. Also 79 frontend and 106 browser tests | `make check-all` |

Production runs the regex-semantic engine with the char-trigram fallback. On the development probes MiniLM recovered 7 of 34 misspellings and paraphrases at its tuned threshold, against 20 of 34 for char trigrams, and none that the trigrams missed; 6 of its 7 are fixed by the typo layer before either fallback runs ([docs/tuning.md](docs/tuning.md)). On the held-out set all three variants agree on the same 63/75. The HuggingFace backend stays one flag away.

---

## What it does

**For patients** (public, no sign-up; the page follows the browser language, and the result answers in the language the symptoms were written in)

* **Describe the symptoms in your own words**, in any of the three languages, in any alphabet.
* **Check urgency**: the result opens in a dialog with one of five levels, what to do now, and **your own message with the understood words highlighted** (negated ones struck through). *How this was decided* shows every rule and point. Nothing is booked at this step.
* **Request appointment** from the result, with a name and phone number. Urgent requests are not booked: at P1 the patient is told to call an ambulance and the doctor on duty is alerted; at P2 the booking is paused and staff are alerted to call back; unclear text is held for a nurse's review.
* The page works the same on a phone: the photograph becomes a banner, the emergency bar and the header stay pinned, and the section links move into a menu.

<p><img src="docs/screenshots/landing-phone.png" alt="The landing page on a phone, in Armenian: the emergency bar pinned above the header, the photograph as a banner, the headline and the three steps" width="30%"></p>

* Every request gets a **reference number** (`BKG-…`). **Check my request** in the header shows where it is: received → sent to the clinic team → (moved up) → picked up by a clinician → dealt with by the clinic. It shows the stage only, never names, phone numbers, symptoms or the clinical outcome, and once the request is closed it repeats the safety-net advice (contact the clinic again, or 103 / 112, if things get worse).

**For clinic staff** (sign-in)

* **Alert queue**, updated live: waiting alerts in **priority lanes** (Critical → High → Normal), **numbered in the order to handle them** (most urgent first, oldest first within a lane). Each card shows the patient, a tap-to-call phone number, what to do, their own words and the findings; codes and history are under *Details*. **I'm handling this** (with an optional note) acknowledges the alert and stops escalation; the view then follows the card to *In progress*, highlights it and moves the keyboard focus to it. Every action answers with a short message (taken, unanswered call logged, closed with its outcome and a *View* link, or what failed).
* **Closing the loop** (*In progress*): after acknowledging, the clinician logs each unanswered call with **No answer**, then **Record outcome**: sent to emergency care, seen or booked today, appointment booked, advice given, could not reach the patient, or other (the categories of the NHS Wales 111 final outcomes). A request is never closed silently: *could not reach* needs three logged calls (NHS 111 and GP call-back practice) and, for an urgent request, a note on what was done next; *other* needs a note. A tick records that safety-net advice was given.
* **Reaching staff who are not looking at the dashboard**: each clinician can turn on a **sound** and **desktop notifications** for critical and high alerts on their device; with a bot token configured, the person the alert is assigned to is also paged on **Telegram**: each clinician links their own account from the dashboard with **Connect Telegram** (a QR code or link that opens the clinic's bot; one press of *Start*), and can disconnect there or with `/stop`. Notifications and pages carry the priority and a link only, never the patient's name, words or findings, because they can appear on a locked screen or pass through a third party. Normal alerts stay on the dashboard (alarm fatigue).
* **Response times** (last 24 h, per priority): median time to pick up, how many were picked up within their window, and how requests ended. The API also gives the 90th percentile, time to first contact, time to resolve and the overdue count.
* **Who gets alerts**: the on-call chain. An alert goes to someone on shift at step 1 (nurses); if nobody acknowledges in time (Critical 1 min, High 5 min, Normal 30 min) it moves to step 2 (physicians), then step 3 (senior on-call). Critical alerts start with the physicians. At the top of the chain the alert is re-sent up to three times and then stays overdue at the top of the queue. With nobody on shift, alerts wait as *Unassigned* and go out as soon as someone starts a shift. Each clinician switches their own shift on and off.
<p><img src="docs/screenshots/staff-outcome.png" alt="Closing the loop: after one unanswered call the clinician records the outcome; could not reach the patient stays locked until three calls" width="60%"></p>

* **Audit log** (admin): every sign-in, booking, alert, escalation, acknowledgement, call attempt, outcome and shift change. **Knowledge base** (public): the SNOMED CT concepts and rules behind every score.

## Quick start

```bash
make install        # Python venv + npm packages
make run            # builds the React app, serves everything on http://localhost:8000
```

* **Symptom checker** (public): http://localhost:8000
* **Staff dashboard**: http://localhost:8000/staff, sign in as `dr.grigoryan` / `demo1234`
* **API docs** (OpenAPI): http://localhost:8000/docs

Demo accounts (seeded in dev only, refused in prod): `nurse.hakobyan`, `nurse.ivanova`, `dr.grigoryan`, `dr.petrosyan`, `dr.sargsyan`, `admin`. All use the password `demo1234`. The public demo at https://shtap.doq.am runs with these accounts on purpose.

**Try the loop** (locally or on the live demo):

1. Open the dashboard in one tab (as `dr.grigoryan`) and the symptom checker in another.
2. Pick the *Possible stroke* example and press **Check urgency**. The example is in Russian, so the result answers in Russian: press **Записаться на приём** (Request appointment), enter any name and phone number, then **Отправить заявку** (Send request).
3. The booking is stopped, and the CRITICAL alert appears in the queue at once. Note the reference number the patient got.
4. Press **Check my request** in the patient tab: the request is *with the clinic team*. Press **I'm handling this** on the dashboard, then **Refresh**: *a clinician has picked up your request*.
5. On the dashboard open **In progress**, press **Record outcome**, choose *Sent to emergency care* and **Save and close**. **Refresh** in the patient tab: *your request has been dealt with*. The *Response times* panel now counts it.
6. Sign in as `admin` and open **Audit log** to see the whole trail.

Other commands: `make e2e` (106 browser tests, needs Playwright) · `make dev` (hot reload on :5173) · `make check` (lint, types, unit tests: CI's backend and frontend jobs) · `make check-all` (adds the browser and load tests) · `make evaluate` · `make tune` (semantic thresholds) · `make snomed-check` (subset vs the SNOMED CT release) · `make screenshots` (re-capture the README images in a real browser) · `make docker-hf` (image with the HuggingFace model) · `make compose` (API + PostgreSQL) · CLI: `.venv/bin/python -m scripts.demo "Бабушка упала и не дышит"`

## Deployment

The live demo, **https://shtap.doq.am**, is hosted on an **OVH VPS**: Shtap runs in its own Docker container, published only on localhost, behind nginx with a Let's Encrypt certificate. The domain's DNS is on **Cloudflare**: an A record pointing at the OVH server, set to *DNS only* (not proxied), so HTTPS ends at nginx on the server.

```bash
make deploy        # = deploy/ovh/deploy.sh
```

Builds and runs Shtap on any server with Docker, nginx and certbot, over SSH. Defaults: SSH alias `ovh`, domain `shtap.doq.am`, local port 8100; change them with `SHTAP_HOST`, `SHTAP_DOMAIN` and `SHTAP_PORT`. The script:

1. uploads the source (never `.git`, `.env*`, databases or build output),
2. builds the image on the server, with every Python package at the exact version in `constraints.txt` (the versions CI tested), and replaces the `shtap` container; the data stays in the `shtap-data` volume. The image that was live is kept as `shtap:previous`: if the new container fails its health check, the script prints its logs, starts the previous image again and fails,
3. generates the token-signing secret on the server the first time (it never leaves the server),
4. installs an nginx site and a Let's Encrypt certificate of its own if they are missing, and nothing else on the server is touched,
5. checks `/health` over HTTPS.

The container trusts `X-Forwarded-For` only from the proxy hop (`127.0.0.1` and Docker's bridge network, `TRUSTED_PROXIES` in `deploy.sh`), so the rate limit sees the address nginx saw, never one a visitor wrote (`tests/test_proxy_headers.py`). It is safe to re-run. Point the domain's DNS record at the server before the first run (for shtap.doq.am: the Cloudflare A record above), because certbot checks it. `make docker` and `make compose` (API + PostgreSQL) run the same image locally.

### Setting up a clinic's team

Demo accounts exist only in demo mode, and `TRIAGE_ENV=prod` refuses them. A real clinic adds its own clinicians with `scripts/manage_staff.py`, on the server inside the container:

```bash
ssh ovh 'sudo docker exec -it shtap python -m scripts.manage_staff add --username dr.avagyan \
  --name "Dr. A. Avagyan" --role physician --staff-id D-03 --languages hy,ru'     # password asked twice, hidden
ssh ovh 'sudo docker exec -it shtap python -m scripts.manage_staff list'
```

Roles are `triage_nurse` (step 1 of the on-call chain), `physician` (step 2) and `senior_physician` (step 3); `--rank` overrides the step. `add-admin` creates an administrator, `passwd` sets a new password, and `deactivate` blocks the account and ends the shift of someone who left (reversible with `activate`, history kept). Passwords need at least 10 characters and are stored as scrypt hashes; every change is in the audit log.

**Telegram paging (optional).** One bot per clinic, created once by whoever runs Shtap; after that each clinician connects their own Telegram from the dashboard.

1. In Telegram, open @BotFather, send `/newbot`, and save the token to a file outside the repository (it is a password).
2. In the server's `shtap.env`, set `TRIAGE_TELEGRAM_BOT_TOKEN` and `TRIAGE_PUBLIC_URL=https://shtap.doq.am`; the next deploy picks them up. `python -m scripts.telegram_setup --token-file ~/.shtap_telegram_token` checks the bot first; the token is never printed.
3. Each clinician signs in, presses **Connect Telegram** on the dashboard, scans the QR code (or opens the link) and presses *Start* in the bot. The dashboard then shows the Telegram name it was linked to. The link code is random (192 bits), works once, expires after 10 minutes and is stored only as a SHA-256 hash; Shtap fetches the *Start* message by long polling, so no public webhook is needed.
4. Optional, for staff who cannot use the dashboard button: `TRIAGE_TELEGRAM_CHAT_IDS=D-01=<chat id>` maps a staff ID to a chat by hand (`scripts/telegram_setup.py` lists the chats that pressed *Start* and `--test <chat id>` sends a test page). A clinician's own link takes precedence.

Each page says only the priority, the time left, a link and the alert reference; acknowledging stays on the signed-in dashboard. Every link and unlink is in the audit log. The token is part of Telegram's request URLs, so the HTTP client's request logging is switched off and a log filter masks anything shaped like a bot token (`app/core/logsafety.py`, tested). On the public demo only Dr. Grigoryan (D-01) is mapped, so a stranger's test emergency sends one page, not a chain of reminders.

### Continuous deployment

The last CI job, **deploy**, runs the same `make deploy` from GitHub Actions: on `main` only (a merged pull request, or **Actions → CI → Run workflow**), and only after the backend, frontend, browser and Docker jobs have passed. Pull requests never deploy, and GitHub gives no secrets to runs started from forks. Until the secrets below exist, the job is skipped with a notice.

One-time setup (needs `gh` signed in and the `ovh` SSH alias working):

```bash
# 1. A key used only by GitHub Actions, made in a temporary folder outside the repository: it ends up only in the GitHub secret
D=$(mktemp -d) && ssh-keygen -t ed25519 -N "" -C shtap-github-actions -f "$D/key"

# 2. Allow it on the server, without agent or port forwarding and without a terminal
ssh ovh "echo 'no-agent-forwarding,no-port-forwarding,no-X11-forwarding,no-pty $(cat "$D/key.pub")' >> ~/.ssh/authorized_keys"

# 3. The "production" environment and its secrets; the host key is read over the SSH connection you already trust
REPO=vaheSardaryan-staff/project-shtap
HOST=$(ssh -G ovh | awk '/^hostname /{print $2}')
gh api -X PUT "repos/$REPO/environments/production" >/dev/null
gh secret set DEPLOY_SSH_KEY --repo "$REPO" --env production < "$D/key"
gh secret set DEPLOY_HOST    --repo "$REPO" --env production --body "$HOST"
gh secret set DEPLOY_USER    --repo "$REPO" --env production --body ubuntu
ssh ovh 'cat /etc/ssh/ssh_host_ed25519_key.pub' | awk -v h="$HOST" '{print h, $1, $2}' \
  | gh secret set DEPLOY_KNOWN_HOSTS --repo "$REPO" --env production
rm -r "$D"
```

Recommended: in **Settings → Environments → production**, add yourself under *Required reviewers*, so each deploy waits for one click (useful on the day of a live demo, since a redeploy restarts the container), and limit *Deployment branches* to `main`. To revoke CI's access, delete the `shtap-github-actions` line from `~/.ssh/authorized_keys` on the server.

#### Hardening the deploy key

The setup above lets the key log in as `ubuntu`, which has full sudo on a server that also runs DOQ: whoever obtains the key (a leaked secret, a compromised workflow) controls the whole server. The `no-*` options only block forwarding and terminals. Two ways for the server's owners to narrow it:

* **A dedicated user with sudo for Docker and nginx only.** Create a `shtap-deploy` user that owns `/opt/shtap`, move the key to its `authorized_keys`, set the `DEPLOY_USER` secret to it, and allow only the commands `deploy.sh` runs (`sudo visudo -f /etc/sudoers.d/shtap-deploy`; check each path with `command -v`, and put the user's uid and gid in place of 1001):

  ```
  Cmnd_Alias SHTAP = /usr/bin/docker, /usr/sbin/nginx -t, /usr/bin/systemctl reload nginx, \
    /usr/bin/mkdir -p /opt/shtap/src, /usr/bin/chown -R 1001\:1001 /opt/shtap, \
    /usr/bin/tee /etc/nginx/sites-available/shtap, /usr/bin/ln -sf /etc/nginx/sites-available/shtap /etc/nginx/sites-enabled/shtap, \
    /usr/bin/test -d /etc/letsencrypt/live/shtap.doq.am, \
    /usr/bin/certbot --nginx -d shtap.doq.am --cert-name shtap.doq.am --non-interactive --agree-tos --redirect
  shtap-deploy ALL=(root) NOPASSWD: SHTAP
  ```

  This removes general root access. `sudo docker` is still root-equivalent, though (a container can mount the host's disk), so this guards against mistakes more than against an attacker.
* **Restrict what the key can run, in `authorized_keys`.** Put `restrict` in front of the key (one option that turns off forwarding, terminals and `~/.ssh/rc`, replacing the four `no-*` options) and add `command="/usr/local/bin/shtap-deploy-gate"`. Every login with the key then runs that root-owned script instead of the command the client sent, which arrives in `$SSH_ORIGINAL_COMMAND`. The gate allows only the `rsync --server …` upload into `/opt/shtap/src/` and a fixed copy of the server half of `deploy.sh` kept on the server. That half has to move there, because today it is sent as `bash -s`, which a gate cannot check. The key can then only upload the source and rebuild the `shtap` container. (`from="…"` cannot help: GitHub-hosted runners have no fixed addresses.)

---

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    P[Symptom checker<br/>public] ---|REST| API
    S[Staff dashboard<br/>JWT] ---|REST + SSE| API
  end
  subgraph Server[FastAPI process]
    API[api/<br/>routers · DTOs · auth] --> ORCH[orchestration/<br/>booking · router · alerts · accounts]
    API --> ENG[engine/<br/>triage service · rule inference]
    ORCH --> ENG
    ENG --> NLP[nlp/<br/>normalise · language · extract · negation · temporality]
    NLP --> KB[(knowledge/<br/>SNOMED CT · lexicon · rules<br/>YAML, validated at start-up)]
    ORCH --> PORTS{{domain/ports}}
    PERS[persistence/<br/>SQLAlchemy repositories] -. implements .-> PORTS
    ORCH --> BUS[event bus] --> API
  end
  PERS --> DB[(SQLite / PostgreSQL)]
```

The design is **layered with dependency inversion**. `domain/` is plain dataclasses and repository interfaces with no framework imports. `orchestration/` depends only on those interfaces, and `persistence/` implements them. Only `container.py` (the composition root) knows the concrete classes. Full design, sequence diagrams and data model: **[docs/architecture.md](docs/architecture.md)**. The reasons for each major choice are recorded in **[docs/adr/](docs/adr/)**.

```
app/
  core/           config (fail-fast in prod), security (scrypt, JWT), rate limit, middleware
  domain/         triage · booking · alerts · staff dataclasses, repository ports
  knowledge/      SNOMED CT subset, multilingual lexicon, inference rules (YAML) + validators
  nlp/            normaliser, language ID, romanized input, tokenizer, typo layer, extractor, negation, temporality, semantic fallback
  engine/         TriageService (use case), InferenceEngine (scoring + safety floors), messages
  orchestration/  BookingService, PriorityRouter, AlertService (queue, escalation), EventBus, accounts
  persistence/    SQLAlchemy models, repositories (optimistic locking), UTC datetime type
  api/            DTOs, auth dependencies, routers: triage, bookings, alerts, staff, auth, events, knowledge, telegram, ops
  container.py    composition root          main.py   app factory, health, SPA serving
frontend/src/     api client + SSE parser · auth · pages (landing + checker, alert queue, audit, knowledge)
                  components (result, highlights, request tracker, alert card, on-call chain) · i18n (hy/ru/en) · tests
tests/            unit, integration (real SQLite), HTTP contract, cross-lingual and romanized corpora, e2e/ (Playwright)
scripts/          evaluate.py (report + baseline), load_test.py, demo.py (CLI), e2e_demo.py (browser walk-through)
deploy/ovh/       one-command deploy: deploy.sh, nginx site template
docs/             academic report, technical guide, architecture, ADRs, evaluation report, defence guide, screenshots
LICENSE           MIT (code); SNOMED CT content excluded
```

## How a request flows

1. **NLP** (`nlp/`): Unicode/orthographic normalisation → script-based language ID (code-switching flagged); Latin text is also read as **romanized Armenian and Russian** ("glukhs cavum e", "bolit golova") and the reading the lexicon understands best wins → offset-preserving tokens → one-edit **typo correction** towards the lexicon's own stems (kept only if a pattern then reads the word; highlights still point at what was typed) → **phrase and order-free proximity matchers** over morphological stems → **negation** (pre / gap / post scopes, pseudo-negation, three languages) → **temporality** ("last year" ⇒ past history, unless "since"/"still") → typo-tolerant **semantic fallback** with polarity and stopword guards → vitals (°C/°F) and demographics (age, pregnancy, postpartum).
2. **Inference** (`engine/inference.py`): `score = max(finding) + capped burden + Σ rule adds`, then **safety floors**: rules can only raise urgency, so a high-risk pattern (FAST-positive stroke, fever under 3 months, postpartum haemorrhage) is never averaged away. Every point appears in `score_breakdown`, and every rule carries a written clinical rationale.
3. **Routing** (`orchestration/router.py`): an explicit policy table. P1 → intercept + CRITICAL alert; P2 → call-back + HIGH; P3 → same-day slot + notice; uncertain → nurse review (never silently auto-booked).
4. **Alerting** (`orchestration/notifications.py`): a persisted priority queue (CRITICAL first). Responders are chosen by rank and patient language. Unacknowledged alerts escalate nurse → physician → senior; at the top of the chain the last responder is reminded up to three times, then the alert stays overdue instead of being re-sent forever. Alerts raised while nobody is on duty are delivered when someone starts a shift. Each change is a version-checked write, so a concurrent acknowledgement can never be overwritten. Every state change is pushed to dashboards over **SSE** and written to the **audit log**.
5. **Follow-up** (`BookingService.progress`): the patient's reference shows the request's stages, read from the alert's history. It returns the stage and the clinician's role only, so a leaked reference reveals nothing personal.

## API

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/api/v1/triage` | public, rate-limited | Classify one description |
| POST | `/api/v1/bookings` | public, rate-limited | Book → triage → route → book / intercept / hold |
| POST | `/api/v1/bookings/track` | public, rate-limited | A request's stages by its reference (`{"reference": "BKG-…"}`); no personal details |
| POST | `/api/v1/auth/login` · GET `/auth/me` | public, rate-limited / token | Staff sign-in (JWT) |
| GET | `/api/v1/alerts[/{id}]` | staff | Alert feed, open and most urgent first |
| POST | `/api/v1/alerts/{id}/acknowledge` | rostered clinician | Acknowledge **as the signed-in user** (stops escalation) |
| POST | `/api/v1/alerts/{id}/attempts` | rostered clinician | Log an unanswered call to the patient (acknowledges an open alert) |
| POST | `/api/v1/alerts/{id}/resolve` | rostered clinician | Record the outcome and close the loop (`{"outcome": "SEEN_TODAY", "note": …, "safety_net": true}`) |
| GET | `/api/v1/alerts/metrics?hours=24` | staff | Response times and outcomes per priority |
| GET | `/api/v1/alerts/policy` | staff | Acknowledgement time limits, reminder limit, calls required before "could not reach" |
| GET | `/api/v1/events` | staff | Live updates, `text/event-stream` |
| GET · PATCH | `/api/v1/staff` · `/staff/{id}` | staff · staff (self) or admin | Roster · duty status |
| GET | `/api/v1/telegram` | staff | Whether your Telegram is connected |
| POST · DELETE | `/api/v1/telegram/link` | rostered clinician | One-time *Connect Telegram* link (10 min) · disconnect |
| GET | `/api/v1/bookings[/{id}]` | staff | Booking records |
| POST | `/api/v1/triage/batch` | staff | Batch QA (up to 100 descriptions) |
| GET | `/api/v1/audit` | admin | Append-only audit trail |
| GET | `/api/v1/ontology/concepts[/{ref}]` · `/rules` | public | Knowledge base (transparency) |
| GET | `/health` · `/api/v1/stats` | public · staff | Liveness/readiness (DB probe) · counters |

## Evaluation

`make evaluate` regenerates [docs/evaluation.md](docs/evaluation.md). The method:

* The **development corpus** (71 vignettes × 3 languages) was used for tuning, so its 100% only measures fit. The semantic thresholds are tuned on development data only ([docs/tuning.md](docs/tuning.md)).
* The **held-out corpus** (25 × 3) is checksum-guarded by a test and never fed the thresholds, but it is **not clean evidence of generalisation**. It was committed together with the v2 lexicon (the earlier history was squashed, so git cannot show it was frozen first), v1 was scored on it, the phenomena behind v1's failures shaped the development corpus, and 16 lexicon patterns match held-out wording no development sentence contained. Read its figures as fit to wording we had seen; the generalisation figure is the external blind benchmark below ([report](docs/REPORT.md) §5.1, §6.14, §8).
* **Blind vs current.** The blind v2 run (commit `07d3fe2`) agreed on 61/75. Two of its errors were real gaps: a Russian possessive infant age and English "isn't drinking". Lexicon 2.2.0 fixed them, with new development sentences as tests. Held-out runs after that fix are no longer blind for those vignettes, so the blind figure is the one to quote.
* The three language versions of a vignette are not independent, so confidence intervals **resample whole vignettes**. The report also shows per-language results, a confusion matrix, what each error does to the booking workflow, a no-fuzzy ablation and a keyword baseline.

| Held-out (25 vignettes × 3) | Agree | 95% CI (vignette bootstrap) | Under | Urgent P1/P2 flagged | κ<sub>w</sub> |
|---|---:|---:|---:|---:|---:|
| **Default engine, blind run** (commit `07d3fe2`) | **61/75** | 66.7–94.7% | 11 | 35/36 | 0.87 |
| Default engine, current (after the 2 disclosed fixes; not blind) | 63/75 | 68.0–96.0% | 9 | 36/36 | 0.90 |
| Ablation: no fuzzy fallback, current | 63/75 | 68.0–96.0% | 9 | 36/36 | 0.90 |
| Engine + HuggingFace MiniLM (int8 ONNX), current | 63/75 | 68.0–96.0% | 9 | 36/36 | 0.90 |
| v1 (before this work) | 32/75 | — | 38 | — | — |
| Keyword baseline | 17/75 | 10.7–36.0% | 53 | 11/36 | 0.15 |

These are agreement rates with labels assigned by the authors, not clinical accuracy. Of the 9 inputs still rated lower than the reference, all fall under the disputed labels discussed in the report: a self-reported heart attack (ESI level 2, 3 inputs) and a week or two of back or knee pain (P4 vs P5, 6 inputs). Current urgent sensitivity 36/36 has an exact 95% interval of 73.5–100%; 12/15 reference-P1 inputs get exactly P1 (told to call an ambulance), the other 3 are the heart-attack self-report at P2.

**Robustness to one typo** (evaluation §8): with the two middle letters of each input's longest word swapped ("bleeding" → "bledeing"), 73/75 held-out inputs keep their level and none drops from P1–P2; with the typo layer switched off, 52/75 do and 16 urgent inputs drop. Development: 212/213 vs 164/213.

### External benchmark: 45 published vignettes

The held-out set is small and written by us, so `make benchmark` also runs Shtap on the **45 vignettes that researchers have used since 2015 to audit symptom checkers** (Semigran et al., BMJ 2015). Physicians wrote and labelled them: 15 need emergency care, 15 a doctor, 15 self-care. English is the published lay wording, verbatim; Russian and Armenian were machine-translated by a model instance with no access to our code, and are not yet reviewed by native speakers. The protocol (inputs, the mapping P1–P2 → emergency, P3–P4 → doctor, P5 → self-care, metrics) was frozen with the file before the single run. The comparators are public datasets on the same vignettes. `make external-check` re-downloads every source and checks the file against it.

| Same 45 vignettes | Overall | Emergency cases recognised | Non-emergency | Self-care |
|---|---:|---:|---:|---:|
| **Shtap, 3 languages** (135 inputs) | **59%** (CI 47–72%) | **53%** | 82% | 42% |
| Shtap, English only (45) | 60% | 47% | 87% | 47% |
| 22 symptom checker apps, 2020 (796 evaluations) | 53% | 57% | 67% | 35% |
| 91 laypeople (4,095 evaluations) | 61% | 67% | 68% | 47% |

Shtap is in the range of commercial apps and laypeople overall and best on non-emergency cases, but it **recognises fewer emergencies than laypeople**: 8 of 45 emergency inputs got an ordinary appointment with no alert (a swollen leg after a hospital stay, fever after travel to a malaria area, an older man's cough with fever). Warning signs that depended on context were not modelled.

**After the run** we fixed what it exposed (report §6.11): three SNOMED CT concepts (leg pain, erythema, trismus), risk context read from anywhere in the message (a recent hospital stay or operation, malaria travel), eight rules, negated lists («Боли в животе и температуры нет», «Փորացավ կամ ջերմություն չունի»), a "history of" cue that reached too far, «нос не дышит», and four false matches. Each fix was tested on new development sentences, never on the benchmark's. Re-run on the same vignettes, the current code scores **76%** and recognises **80% of emergencies**, books none of them without an alert, and gives the same level in all three languages for 45/45. That is **not blind**: the fixes were chosen after seeing the failures. The blind 59% stays the figure to quote ([frozen copy](docs/external-benchmark-blind.md)). The held-out result did not change (63/75).

**Romanized input:** all 62 development inputs (31 vignettes typed in Latin letters, Armenian and Russian) are read in the right language and get the same priority as their native-script originals, and all 96 English inputs of the development and held-out corpora still read as English. These vignettes were written while building the reader, so this measures fit, not generalisation (evaluation report §7).

**Adversarial review:** before the defence we ran 53 inputs meant to break it. 16 came back too low, including "gunshot wound to the chest" (P4) and "I took a whole bottle of pills" (P5). Lexicon 2.1 / rules r3 fix 12; the other 4 follow deliberate rules (e.g. a self-reported heart attack is P2, as in ESI). The fixed cases and harmless look-alikes are a regression set, `tests/data/adversarial_cases.yaml`, and the held-out result is unchanged ([report](docs/REPORT.md) §6.8).

**Second adversarial review:** we then typed 75 inputs a clinician on the jury might try, in all three languages. 16 disagreed with the level we expected: a fall followed by numb legs got P4, "sudden loss of vision in one eye" P3, and overdoses stated as a number of tablets («Выпил 30 таблеток»), a snake bite, testicular pain, a nosebleed that won't stop and an electric shock were not recognised at all (held for a nurse); "my father died of a heart attack" alerted staff as if it were the patient's. Follow-up probes found the same for heat stroke, broken waters, labour, reduced fetal movements and sexual assault. SNOMED CT subset 2.3 / lexicon 2.5 / rules r6 add ten verified concepts, thirteen rules, family history (ConText's *experiencer*) and a negation-scope fix; two inputs stay P2 by a deliberate rule ("I can't breathe"). All 75 now pass, the regression set is 37 vignettes × 3 languages (111/111), and the held-out (63/75) and external (76%) results are unchanged ([report](docs/REPORT.md) §6.12).

**Third review:** red flags a clinician would try first were still too low: a rash that doesn't fade under a glass with fever (P4), "my neck is *very* stiff" with fever (P4), "sudden headache, worst ever" (P4), a bee sting with a tight throat and wheezing (P3), cut wrists that won't stop bleeding (P3); and "a nosebleed and a bit dizzy" got an ambulance. One swapped pair of letters lowered urgency on 22 of 75 held-out inputs ("bledeing very heavily": P1 → P5), and 13 of the 85 rules never fired on any corpus input. SNOMED CT subset 2.4 / lexicon 2.6 / rules r7 add two verified concepts (non-blanching rash, self-inflicted injury), eleven rules (non-blanching rash P1/P2, NICE NG240; worst headache ever P2; breathing problem or collapse after an allergen P1, WAO criterion 2; self-harm P2, with bleeding that won't stop P1; bleeding with dizziness P2 unless heavy, unstoppable or gastrointestinal), the typo layer and a trigger test for every rule (`tests/test_rule_coverage.py`). The regression set is now 52 vignettes × 3 (156/156); held-out (63/75) and external (76%) unchanged ([report](docs/REPORT.md) §6.14).

**Fourth review:** 74 new messages written the way a clinician would type emergencies. 15 fell outside their acceptable level: 5 emergencies were booked with no alert (a rash that doesn't fade when pressed, in Russian and Armenian wording; "my baby has been vomiting green"; tearing pain between the shoulder blades), "he collapsed and isn't responding" was only P3, and "fever not responding to paracetamol" was P1. Subset 2.5 / lexicon 2.7 / rules r8 add urinary retention, four modifiers (tearing pain P2, green vomit P2 under 5, sore throat with drooling or a muffled voice P2, a deformed limb P3), read "isn't responding", "had a fit" and stopped bleeding correctly, and stop the fuzzy layer from overruling the lexicon. All 102 probe cases pass (`tests/data/clinical_probe_cases.yaml`, development data, not blind); held-out and external unchanged ([report](docs/REPORT.md) §6.15). A blind rating kit for a physician is in [`docs/clinician-review/`](docs/clinician-review/README.md).

**Real patients' words (RepVig):** 44 posts in which people described their own symptoms on Reddit r/AskDocs, with levels set by two physicians (Kopka et al., *Sci Rep* 2024). The posts are not stored here; `make repvig-fetch` downloads their June 2023 archive copies, checked by SHA-256. **Blind run: 41%** (95% CI 26–57%), well below laypeople (62%), symptom-checker apps (68%) and LLMs (68%); both emergencies intercepted. The typo layer had turned "tried" into "tired", "this has me confused" was read as confusion, and lumps and period problems were unknown. Subset 2.6 / lexicon 2.8 / rules r9 add three concepts (lump, no periods, irregular periods), stop the typo layer from changing real English words (`scripts/spelling_protected.py`) and fix the misreadings: 57% after the fixes, not blind ([docs/repvig-benchmark.md](docs/repvig-benchmark.md), [report](docs/REPORT.md) §6.16).

## Configuration

All settings are environment variables. See [.env.example](.env.example). With `TRIAGE_ENV=prod` the app **refuses to start** if the JWT secret is weak, if demo accounts are enabled, or if the database is in-memory.

## Limitations

* **Clinical validity**: reference levels for the development and held-out sets come from the authors' MTS/ESI reasoning, and the held-out set was written by the same people. The external benchmark uses physicians' labels, but on 45 written vignettes; its blind run showed Shtap missing emergencies that depend on context. Those gaps are fixed, but the improvement is measured on the same vignettes, so a fresh external set is needed to confirm it. Clinician-labelled real messages with inter-rater agreement are required before any clinical claim. Software of this kind would likely fall under medical-device regulation; no classification has been assessed.
* **Language coverage**: romanized Armenian and Russian ("glukhs cavum e", "bolit golova") are handled, but measured only on a 62-input development set written by the authors (evaluation report §7); unusual spellings can still be missed. The typo layer corrects one swapped, missing or extra letter per word, not a wrong letter or two errors in one word. The evaluation's two real phrasing gaps (a Russian possessive infant age, English "isn't drinking") are fixed, but other phrasings will exist.
* **Follow-up**: Shtap records the outcome the clinician reports (and every unanswered call), but it is not connected to a telephone system or a medical record, so it cannot confirm that a call happened or that the patient was seen. The acknowledgement time limits are demo defaults, not clinically validated. Desktop notifications reach a browser that is open; push to a locked phone (Web Push, which on iPhone needs the site installed as an app) is future work, and Telegram paging needs each clinician to start the bot once.
* **Scale**: one API process. The event bus, rate limiter and alert queue are in-process. The interfaces are designed so they can be replaced with Redis or PostgreSQL LISTEN/NOTIFY ([ADR-0004](docs/adr/0004-live-updates-sse.md)).
* **SNOMED CT**: a subset of 83 concepts, checked against the 2026-07-01 International Edition with their IS-A hierarchy (`scripts/snomed_sync.py`, via a public FHIR terminology server). It is not the full terminology. Production use needs a SNOMED CT licence, and ideally the app would query a licensed terminology server at run time.
* **Schema migrations** use `create_all`. Alembic would be added before the first production deployment.

## Licence

The code is released under the [MIT licence](LICENSE), © 2026 Vahe Sardaryan and Ani Hayrapetyan. The photograph on the landing and sign-in pages (`frontend/public/images/`) was generated by the authors. The notification bell icon comes from [SVG Repo](https://www.svgrepo.com); the Telegram logo is Telegram's trademark and appears only on the button that links to Telegram.

`app/knowledge/data/snomed_ct_subset.yaml` and `snomed_ct_hierarchy.yaml` contain a small set of SNOMED CT® concept identifiers, descriptions and IS-A relationships. SNOMED CT® is a registered trademark of SNOMED International. That content is not covered by the MIT licence: its use is governed by the SNOMED CT Affiliate Licence Agreement, and any use beyond this academic prototype needs a SNOMED CT licence.
