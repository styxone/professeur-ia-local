# Professeur IA Local (`1.0.0rc1`)

**Professeur IA Local** is a privacy-first, local-first AI learning studio and interactive study companion built with **FastAPI**, **Uvicorn**, **SQLite**, and vanilla **HTML / CSS / JavaScript** (zero frontend build step required).

Study PDFs, Word documents, Markdown, audio recordings, Microsoft Learn courses, Google Training paths, NovaSavo courses, ServiceNow tracks, and your own Udemy transcripts with an interactive voice-enabled AI professor, live full-screen illuminated visual explanations, contextual AI illustrations, chapter quizzes, spaced-repetition flashcards, and mind maps — running strictly on `127.0.0.1:8000`.

> Looking for the French installation & compilation guide? See [`GUIDE_INSTALLATION_ET_COMPILATION.md`](./GUIDE_INSTALLATION_ET_COMPILATION.md).

---

## Key Features

- **100% Local-First & Private by Design**
  - Runs exclusively on loopback (`127.0.0.1:8000`) with strict Content-Security-Policy (CSP), origin/host validation, and zero mandatory cloud telemetry.
  - Optional API keys (Gemini, Groq, OpenAI, ElevenLabs, ServiceNow) are encrypted at rest per Windows user with **Windows DPAPI** (`%LOCALAPPDATA%\ProfesseurIA\*.dpapi`) — never stored in plaintext inside the repository.
- **Flexible AI Engine (Offline or Free-Tier Online)**
  - **Local Ollama** (`llama3.2:3b`, `gemma3:4b`, `qwen2.5:1.5b`, etc.) + semantic search (`embeddinggemma`) for 100% offline study.
  - **Optional Cloud Providers**: Google Gemini (`gemini-3.1-flash-lite` / `gemini-2.5-flash` + Gemini Live), Groq, and Mistral.
  - **Full-Course Context**: The tutor indexes and sees the entire course syllabus and units (even 250+ unit Microsoft Learn courses), always citing `[Page N]`.
- **Natural Studio-Quality Voices (100% Free Options Included)**
  - **Microsoft Edge Neural TTS** (built-in, 100% free, zero API key required): studio French & English neural voices (`Vivienne`, `Rémy`, `Denise`, `Henri`, `Sylvie CA`, `Antoine CA`, `Emma`, `Andrew`) with word-level teleprompter sync.
  - **Offline Piper TTS** (`Siwis`, `Tom`) + Windows SAPI fallback for completely offline narration.
  - **Optional Premium Voices**: Gemini TTS (with automatic multi-model 429 fallback), OpenAI TTS, and ElevenLabs.
  - **Local Speech-to-Text**: Offline microphone dictation via `faster-whisper`.
- **Contextual AI Image Generator & Full-Screen Visual Stage**
  - Generates bespoke 1280×720 contextual educational vector illustrations tailored to the exact course section via **Gemini Studio** (free tier compatible, strict backend SVG XSS sanitizer, local disk cache, offline fallback, 1-click PNG export, and optional OpenAI/Gemini raster mode).
  - Presented in a **Full-Screen Illuminated Visual Stage** with voice-reactive glow while the professor narrates each visual point.
- **Immersive Full-Screen Course Experience**
  - Automatic full-screen focus mode when starting a lesson, complete **Detailed Course Table of Contents (Sommaire)** with clickable steps, spoken roadmap enumeration at course launch, animated **Top Full-Screen Progress Bar with live ETA**, `Next step` control, and **Integrated In-App YouTube Player**.
  - **Interactive First-Launch Onboarding Tour (`🧭 Guide`)**: automatically highlights and explains every key button on first startup with a glowing spotlight cutout, conversational bilingual (FR/EN) guidance, optional spoken narration (`🔊 Listen`), keyboard navigation (`←`/`→`/`Esc`), and 1-click replay anytime from the top bar.
  - **Bilingual Animated Professor Avatars (`Aria` & `Léo`)** at 60 FPS with real-time voice lip-sync, eye gaze following the lesson, natural blinking & gestures, plus selectable themes (`OriginKit Academy`, `Emerald Studio`, `Night OLED`, `Midnight`, `Day / Warm Paper`) and animated backdrops (`✦ Wire Terrain 4`, `✦ ASCII Rain`, `✦ Lattice Flight`, `✦ Particle Drift`).
- **Built-In Free Training Platforms & Profile Badge Sync**
  - **Microsoft Learn** full catalog + public profile & shared Transcript sync (badges, trophies, XP, certifications, completed modules).
  - **Google Training** (24 official free Google Cloud, AI/ML & Web.dev courses) + public profile sync (**Google Cloud Skills Boost**, **Google Developer Profile `g.dev`**, **Credly**).
  - **Amazon AWS Training** (15 official free AWS guides in French & English — Cloud Practitioner, Well-Architected, EC2, S3, IAM, VPC, Lambda, API Gateway, RDS, DynamoDB, EKS, Bedrock GenAI, SageMaker, CloudFormation & CloudWatch) + **Credly / AWS Skill Builder** badge sync.
  - **CompTIA Training** (13 complete structured free certification courses aligned to official exam objectives — **Tech+/ITF+, A+ Core 1 & 2, Network+, Security+ SY0-701, Cloud+, Linux+, CySA+, PenTest+, SecurityX/CASP+, Server+, Data+ & Project+**) + free YouTube video courses & **Credly** badge sync.
  - **Open Courses** (Python, MDN, Kubernetes, Git), **NovaSavo** (courses + certificates sync), **ServiceNow**, and **Udemy** (official transcript / `.srt` / `.vtt` / slides importer).
- **Active Recall Study Tools**
  - Auto-generated chapter quizzes & exams (answer keys stay server-side in SQLite until submission), spaced-repetition flashcards (SM-2 style scheduling + PDF figure occlusion), structured summaries, interactive mind maps, personal notes, and study audio podcasts.

---

## Architecture Overview

```mermaid
flowchart LR
  Browser["Browser UI (HTML/CSS/JS)<br/>127.0.0.1:8000"] -->|"Loopback HTTP + Strict CSP"| FastAPI["FastAPI + Uvicorn<br/>(app/main.py)"]
  FastAPI --> Learning["Tutor, Quizzes, Cards &<br/>Contextual Image Gen"]
  FastAPI --> Library["Catalogs, Voices, YouTube &<br/>Profile Badge Sync"]
  FastAPI --> SQLite["SQLite Local Store<br/>(~/.professeur_ia/)"]
  Learning --> LocalAI["Ollama Local LLM<br/>(127.0.0.1:11434)"]
  Learning -.->|"Optional User Consent"| CloudAI["Gemini / Groq / Mistral"]
  Library --> Voice["Edge Neural TTS (Free)<br/>Piper Offline / Whisper"]
```

---

## System Requirements

| Component | Minimum | Recommended |
| :--- | :--- | :--- |
| **Operating System** | Windows 10 (64-bit), macOS 12+, or Linux | Windows 11 (64-bit) |
| **Python** | CPython **3.11** (64-bit) | CPython **3.11 or 3.12** (64-bit, added to `PATH`) |
| **RAM** | 8 GB (with cloud LLM like Gemini/Groq) | 16 GB+ (with local Ollama + Whisper + Piper) |
| **Disk Space** | 1.5 GB (lightweight install) | 6–8 GB (with local Ollama, Whisper, Piper & OCR models) |
| **Browser** | Modern Edge, Chrome, or Firefox | Microsoft Edge or Google Chrome |
| **Ollama (optional)** | Required only for 100% offline LLM | [ollama.com](https://ollama.com) + `llama3.2:3b` + `embeddinggemma` |

---

## Quick Start

For full step-by-step instructions, manual setup, troubleshooting, and desktop packaging, read **[`INSTALL.md`](./INSTALL.md)**.

### Windows (1-Click All-in-One Installer — Installs Python, Ollama, Voices & Shortcuts Automatically)

1. Download or clone the repository:
   ```powershell
   git clone https://github.com/styxone/professeur-ia-local.git
   cd professeur-ia-local
   ```
2. **Double-click `INSTALLER_PROFESSEUR_IA.bat`** — or run the PowerShell prerequisite installer directly:
   ```powershell
   # Full all-in-one install (automatically installs Python 3.12, Ollama, Whisper, offline Piper voices, free Edge TTS & Desktop shortcut)
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup-professeur-ia.ps1

   # Fast cloud-ready install (skips Ollama; installs Python, free Edge Neural TTS + Whisper & launches immediately)
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup-professeur-ia.ps1 -SkipOllama -Launch
   ```
3. **Double-click `LANCER_PROFESSEUR_IA.bat`** (or the **Professeur IA** Desktop shortcut) to start the server and open **`http://127.0.0.1:8000`** automatically!

### macOS (1-Click All-in-One Installer — Homebrew, Python 3.12, Ollama & Voices)

1. Download or clone the repository:
   ```bash
   git clone https://github.com/styxone/professeur-ia-local.git
   cd professeur-ia-local
   ```
2. **Double-click `INSTALLER_PROFESSEUR_IA_MAC.command`** in Finder — or run in Terminal:
   ```bash
   chmod +x setup-professeur-ia-mac.sh INSTALLER_PROFESSEUR_IA_MAC.command LANCER_PROFESSEUR_IA_MAC.command start.sh
   ./setup-professeur-ia-mac.sh            # Full install (Homebrew, Python 3.12, Ollama, Whisper, Piper, Edge TTS)
   # Or lightweight cloud-ready install:
   ./setup-professeur-ia-mac.sh --skip-ollama --launch
   ```
3. **Double-click `LANCER_PROFESSEUR_IA_MAC.command`** (or run `./start.sh --semantic`) to launch and open **`http://127.0.0.1:8000`**.

### Linux (Bash)

```bash
git clone https://github.com/styxone/professeur-ia-local.git
cd professeur-ia-local
chmod +x install.sh start.sh
./install.sh --voice --skip-model
./start.sh
```

---

## Initial Configuration

1. Open `http://127.0.0.1:8000` and click **`⚙️ Settings and data`** (`Paramètres et données`) in the bottom-left sidebar to open the centered settings modal.
2. **Voice Engine**:
   - **Microsoft Edge Neural TTS** works out of the box for free with no API key required.
   - Choose **Local (Piper / Windows SAPI)** for completely offline speech.
3. **AI Provider**:
   - Use **Local (Ollama)** offline, or paste a free **Google Gemini API key** (from [aistudio.google.com](https://aistudio.google.com/)) or **Groq API key** to enable fast online tutoring, **Gemini Studio contextual AI images**, and **Gemini Live** voice conversations.
4. **ServiceNow REST API (`x-sn-apikey`) & Other API Keys**:
   - Follow the complete step-by-step guide in **[`INSTALL.md` §5](./INSTALL.md#5-post-install-setup--acquiring-api-keys-voices--platform-connectors)** (or **[`GUIDE_INSTALLATION_ET_COMPILATION.md` §5](./GUIDE_INSTALLATION_ET_COMPILATION.md#5-configuration-initiale--acqu%C3%A9rir-vos-cl%C3%A9s-api-voix-et-connecteurs)** in French) for acquiring **Gemini**, **Groq**, **OpenAI**, **ElevenLabs**, and **ServiceNow PDI (`x-sn-apikey` Inbound Auth Profile → REST API Key → REST API Access Policies)** credentials.
5. **Profile & Badges Sync (Optional)**:
   - Open **Microsoft Learn**, **Google Training**, **AWS**, or **CompTIA** and expand **My Profile & Badges** to connect your public Microsoft Learn profile / shared Transcript URL, Google Cloud Skills Boost public profile, `g.dev`, or Credly profile.

---

## Verification, Testing & Release Packaging

```powershell
# 1. Bytecode & JavaScript syntax verification
.\.venv\Scripts\python.exe -m compileall -q app tests
node --check app\assets\study.js

# 2. Full unit test suite
.\.venv\Scripts\python.exe -m pytest -q

# 3. Full End-to-End browser tests (Playwright + Microsoft Edge)
$env:PLAYWRIGHT_BROWSER = "msedge"
.\.venv\Scripts\python.exe -m pytest tests/test_browser.py -q

# 4. Build a clean distributable ZIP archive (excludes secrets, .venv, local DB & caches)
.\build_release.ps1
```

---

## Project Structure

```text
professeur-ia-local/
├── app/
│   ├── main.py             # FastAPI app, HTTP diagnostic middleware & file upload routes
│   ├── local_access.py     # Strict loopback-only middleware, CSP & request boundaries
│   ├── learning.py         # Tutor, streaming chat, lessons, quizzes, flashcards, contextual images
│   ├── image_gen.py        # Multi-engine contextual AI image generator, SVG sanitizer & cache
│   ├── library.py          # Speech/TTS, catalogs, Udemy/NovaSavo/ServiceNow & profile badge routes
│   ├── profile_badges.py   # Microsoft Learn & Google (Skills Boost / g.dev / Credly) badge sync
│   ├── remote_tts.py       # Free Microsoft Edge Neural TTS + optional OpenAI/ElevenLabs TTS
│   ├── gemini_live.py      # Gemini Live bidirectional voice & Gemini TTS auto-fallback
│   ├── learn_import.py     # Microsoft Learn catalog & multi-unit importer
│   ├── open_courses.py     # Curated Google Training & Open Courses catalog + importer
│   ├── novasavo.py         # NovaSavo connector, course importer & certificate sync
│   ├── servicenow.py       # ServiceNow training tracks & KB integration
│   ├── media.py            # PDF, DOCX, Whisper STT, OCR & local Piper/SAPI audio
│   ├── model.py            # Ollama + Gemini/Groq/Mistral transport layer
│   ├── credentials.py      # Windows DPAPI encrypted API key storage
│   ├── diagnostics.py      # Rotating diagnostic logger (~/.professeur_ia/professeur-ia.log)
│   ├── index.html          # Single-page application shell
│   └── assets/             # study.js, study.css, course-icons.svg, animated avatar media
├── tests/                  # Automated unit, security & Playwright browser E2E tests
├── install.ps1 / install.sh
├── start.ps1   / start.sh
├── build_release.ps1       # Clean distributable ZIP builder
├── requirements.txt        # Core dependencies (FastAPI, Uvicorn, PyPDF, Edge TTS, PyAV, etc.)
├── requirements-voice.txt  # Optional Whisper local speech-to-text
├── requirements-ocr.txt    # Optional Tesseract OCR for scanned PDFs
├── INSTALL.md              # Detailed step-by-step English installation & deployment guide
└── GUIDE_INSTALLATION_ET_COMPILATION.md  # Complete French guide
```

---

## Validation Status

Current engineering status is maintained in [STATUS.md](./STATUS.md). Phase 2D is **NOT VALIDATED / FAIL** until independent Qwen review, Antigravity validation, and the owner's human classroom acceptance test (30 minutes, at least 10 physical microphone interruptions, overall score >= 90/100 with every category >= 80%) are completed. Round 7 hybrid architecture, real cancellation, API budget/consent, and progressive validated delivery are documented in `../reports/ROUND7-*.md` with raw evidence in `../professoria-round7/evidence/`; Round 6 history remains in `../reports/ROUND6-*.md`.

## Security & Data Privacy Notes

- **Never commit** `%LOCALAPPDATA%\ProfesseurIA\*.dpapi` (your encrypted API keys) or `%USERPROFILE%\.professeur_ia\` (your personal courses, SQLite DB, notes, logs, and generated image cache).
- Rotating runtime logs are stored locally at `%USERPROFILE%\.professeur_ia\professeur-ia.log` and inspectable via `GET http://127.0.0.1:8000/diagnostics/logs`.

---

## Author & License

- **Author**: **[@styxone](https://github.com/styxone)**
- **Repository**: [github.com/styxone/professeur-ia-local](https://github.com/styxone/professeur-ia-local)
- **License**: Released freely under the **[MIT License](./LICENSE)** — Copyright © 2026 **styxone**.
