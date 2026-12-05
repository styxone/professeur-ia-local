# Detailed Installation, Build & Deployment Guide — Professeur IA Local

This guide walks new users, contributors, and packagers through every prerequisite, automated and manual installation steps, optional offline/online voice and AI setup, verification tests, and clean distribution packaging.

---

## 1. Prerequisites

### Required on Every Machine
1. **Python 3.11 or 3.12 (64-bit)**
   - **Windows**: Download from [python.org/downloads/windows](https://www.python.org/downloads/windows/) and make sure to check **"Add python.exe to PATH"** during installation.
   - **macOS**: `brew install python@3.12`
   - **Ubuntu / Debian Linux**: `sudo apt update && sudo apt install -y python3.12 python3.12-venv python3-pip`
   - Verify:
     ```bash
     python --version   # or python3 --version
     ```
2. **Modern Web Browser**
   - Microsoft Edge, Google Chrome, or Firefox (required for Web Audio playback, microphone dictation, and full-screen course mode).

### Optional Components (Recommended)
3. **Ollama (for 100% Offline Local AI)**
   - Download from [ollama.com/download](https://ollama.com/download).
   - Launch Ollama once so the local server listens on `http://127.0.0.1:11434`.
   - Recommended models:
     - Chat/Tutor: `llama3.2:3b` (default) or `gemma3:4b` or `qwen2.5:1.5b` (lightweight)
     - Semantic search (`-Semantic`): `embeddinggemma`
   - *Skip Ollama if you prefer using a free Google Gemini or Groq API key via the Settings modal.*
4. **Git** (to clone or update the repository): [git-scm.com](https://git-scm.com/downloads).
5. **Node.js 18+** *(developers only)*: used solely for `node --check app/assets/study.js` syntax checks; **not** needed to run the app.

---

## 2. Automated Installation (Recommended)

### A. Windows — All-in-One Prerequisite Installer (`setup-professeur-ia.ps1` / `INSTALLER_PROFESSEUR_IA.bat`)

On a fresh Windows 10/11 (64-bit) PC with **nothing pre-installed**, simply double-click **`INSTALLER_PROFESSEUR_IA.bat`** or run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup-professeur-ia.ps1
```

This single script automatically:
1. Installs **Python 3.12 (64-bit)** via `winget` if Python 3.11+ is missing.
2. Installs and starts **Ollama** via `winget` (skip with `-SkipOllama` if using a free Gemini/Groq API key).
3. Creates `.venv` and installs all core dependencies (FastAPI, Uvicorn, PyPDF, free Microsoft Edge Neural TTS, PyAV, WebSockets).
4. Installs **Whisper** local speech-to-text and offline **Piper** French neural voices (skip with `-Minimal`).
5. Pulls the local Ollama tutor and semantic search models (`llama3.2:3b` + `embeddinggemma`).
6. Verifies Python bytecode compilation and creates a **Desktop shortcut (`Professeur IA`)** + **`LANCER_PROFESSEUR_IA.bat`** (auto-starts server and opens `http://127.0.0.1:8000`).

Available flags for `setup-professeur-ia.ps1`: `-SkipOllama`, `-Minimal`, `-Ocr`, `-RunTests`, `-NoShortcut`, `-Launch`.

### B. Windows — Advanced Component Installer (`install.ps1`)

Open PowerShell in the project folder:

```powershell
cd path\to\professeur-ia-local
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Choose the installation profile that fits your hardware:

1. **Full Local + Cloud Studio Setup (Recommended)**:
   ```powershell
   .\install.ps1 -Voice -Piper -Ocr -Semantic -Tests
   ```
2. **Fast Lightweight Setup (No Ollama required — uses free Edge Neural voices + Gemini/Groq API key)**:
   ```powershell
   .\install.ps1 -Voice -SkipModel
   ```
3. **Minimal Install (Core app + free Microsoft Edge Neural TTS only)**:
   ```powershell
   .\install.ps1 -SkipModel
   ```

#### All `install.ps1` Flags Explained

| Flag | What it installs |
| :--- | :--- |
| *(none)* | Creates `.venv`, installs `requirements.txt` (`fastapi`, `uvicorn`, `pypdf`, `pypdfium2`, `websockets`, `edge-tts`, `av`, `httpx`, `pytest`), and pulls the default Ollama model (`llama3.2:3b`). |
| `-Voice` | Installs `faster-whisper` (`requirements-voice.txt`) and downloads the local Whisper speech-to-text model (`base`, override with `$env:WHISPER_MODEL`). |
| `-Piper` | Installs `piper-tts` and downloads offline French neural voices (`fr_FR-tom-medium`, `fr_FR-siwis-medium`) into `.models\piper`. |
| `-Ocr` | Installs `tesserocr` (`requirements-ocr.txt`) and downloads SHA-256 verified Tesseract language data (`fra`, `eng`) into `.models\tessdata`. |
| `-Semantic` | Pulls the `embeddinggemma` Ollama embedding model for semantic full-course search. |
| `-SkipModel` | Skips Ollama checks and model downloads (ideal for cloud-key or low-RAM setups). |
| `-Tests` | Runs `pytest -q` at the end of setup to verify the installation. |

### C. macOS — All-in-One Prerequisite Installer (`setup-professeur-ia-mac.sh` / `INSTALLER_PROFESSEUR_IA_MAC.command`)

On Apple Silicon or Intel Macs, double-click **`INSTALLER_PROFESSEUR_IA_MAC.command`** in Finder (or run `./setup-professeur-ia-mac.sh` in Terminal):

```bash
chmod +x setup-professeur-ia-mac.sh INSTALLER_PROFESSEUR_IA_MAC.command LANCER_PROFESSEUR_IA_MAC.command start.sh
./setup-professeur-ia-mac.sh
```

This script automatically installs **Homebrew** (if missing), **Python 3.12**, **Ollama** (unless `--skip-ollama`), `.venv`, all core dependencies + free Microsoft Edge Neural TTS, Whisper STT, offline Piper voices, and local Ollama models. Start anytime by double-clicking **`LANCER_PROFESSEUR_IA_MAC.command`**.

### D. Linux (Bash)

```bash
cd path/to/professeur-ia-local
chmod +x install.sh start.sh

# Full install with Ollama + Whisper + Piper + Semantic search + Tests
./install.sh --voice --piper --semantic --tests

# Lightweight install without Ollama
./install.sh --voice --skip-model
```

---

## 3. Manual Step-by-Step Installation

If you prefer installing packages manually without the installer script:

```bash
# 1. Create and activate a virtual environment
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

# 2. Install core dependencies (includes FastAPI, Uvicorn, PDF engine, free Edge Neural TTS & PyAV)
python -m pip install --upgrade pip
pip install -r requirements.txt

# 3. Optional: Local microphone speech-to-text (Whisper)
pip install -r requirements-voice.txt

# 4. Optional: Offline Piper neural voices
pip install "piper-tts>=1.3,<2"
python -m piper.download_voices --download-dir .models/piper fr_FR-tom-medium fr_FR-siwis-medium

# 5. Optional: OCR for scanned PDFs (64-bit Python)
pip install --only-binary=:all: -r requirements-ocr.txt

# 6. Optional: Pull local Ollama models
ollama pull llama3.2:3b
ollama pull embeddinggemma
```

---

## 4. Starting the Application

### Windows
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -Semantic
```
Custom port example (`8080`):
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -Port 8080 -Semantic
```

### macOS / Linux
```bash
./start.sh --semantic
# Or custom port:
./start.sh --port 8080 --semantic
```

### Direct Uvicorn Launch (Any OS)
```bash
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Then open **`http://127.0.0.1:8000`** in your browser.

---

## 5. Post-Install Setup — Acquiring API Keys, Voices & Platform Connectors

All API keys and connector credentials are encrypted locally per Windows user via **Windows DPAPI** (`%LOCALAPPDATA%\ProfesseurIA\credentials\*.dpapi`) — never saved in plaintext inside the project folder. On macOS/Linux, you can also export `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY`, or `ELEVENLABS_API_KEY` as environment variables before launching `./start.sh`.

### 5.1 Voices (No API Key Required by Default)
1. Click **`⚙️ Settings and data`** (`Paramètres et données`) in the bottom-left sidebar.
2. **Microsoft Edge Neural TTS** works immediately (**100% free, unlimited, no API key**).
3. Switch to **Piper** (`Siwis` / `Tom`) or **Local SAPI** for 100% offline narration.

### 5.2 AI Study Engine Keys (Optional — Skip if Using Local Ollama Only)
Open **`⚙️ Settings and data` → Online AI** (`IA en ligne`), paste your key, and click **Apply** (`Appliquer`):

- **Google Gemini *(Recommended Free Tier — unlocks fast tutoring, Gemini Studio contextual AI images & Gemini Live)***:
  1. Sign in at [aistudio.google.com/apikey](https://aistudio.google.com/apikey).
  2. Click **Create API key** → choose or create a Google Cloud project → copy the key (`AIza…`).
  3. Paste it into **Gemini API key** in Settings → **Apply**.
- **Groq *(Free Tier — ultra-fast Llama/Mixtral fallback)***:
  1. Sign in at [console.groq.com/keys](https://console.groq.com/keys).
  2. Click **Create API Key**, name it (e.g., `ProfesseurIA`), and copy the key (`gsk_…`).
  3. Select **Groq** in Online AI → paste into **Groq API key** → **Apply**.
- **OpenAI TTS / Image *(Optional Paid)***:
  1. Go to [platform.openai.com/api-keys](https://platform.openai.com/api-keys) → **Create new secret key** (`sk-…`).
  2. Select **OpenAI TTS** under Read-aloud engine → paste the key → **Apply**.
- **ElevenLabs TTS *(Optional Paid/Freemium)***:
  1. Go to [elevenlabs.io](https://elevenlabs.io/) → click your **Profile icon → API Keys → Create API Key** (`sk_…`).
  2. Select **ElevenLabs TTS** under Read-aloud engine → paste the key → **Apply**.

### 5.3 ServiceNow Connection & API Key (`x-sn-apikey`) — Exact Step-by-Step Guide

Recent ServiceNow releases (including Personal Developer Instances — PDIs — on **Brazil / Yokohama / Zurich**) restrict legacy Basic Authentication by default. Using a **ServiceNow REST API Key (`x-sn-apikey`)** bypasses Basic Auth restrictions cleanly.

#### Prerequisite: Free Personal Developer Instance (PDI)
1. Create or sign in to a free developer account at [developer.servicenow.com](https://developer.servicenow.com/).
2. Request an instance (`devXXXXXX.service-now.com`) and make sure it is awake (click **Start Building** if it is hibernating).

#### Method A — ServiceNow API Key (`x-sn-apikey`) *(Recommended)*
Inside your ServiceNow instance, open the top-left **All** navigator menu and complete these 3 steps:

1. **Create an Inbound Authentication Profile**:
   - Search **`Inbound Authentication Profile`** → click **New** → choose **`Create API Key authentication profiles`**.
   - **Name**: `ProfesseurIA Key`
   - **Auth Parameter**: select **`x-sn-apikey - Auth Header`** → click **Submit**.
2. **Generate the REST API Key (Token)**:
   - Search **`REST API Key`** → click **New**.
   - **Name**: `ProfesseurIA` · **User**: `admin` (or a dedicated API user with KB read access).
   - **Right-click the grey header bar → Save** (important: do not just click Submit before copying!).
   - Click the **lock icon** next to the **Token** field and **copy the generated API key**.
3. **Link the Key Profile to the Table API**:
   - Search **`REST API Access Policies`** → click **New**.
   - **Name**: `ProfesseurIA Table` · **REST API**: **`Table API`** · check **Apply to all tables**.
   - In **Inbound Authentication Profiles**, add **`ProfesseurIA Key`** → click **Submit**.

**Connect inside Professeur IA**:
- Open the **ServiceNow** tab → enter your instance (`devXXXXXX.service-now.com`) → set Authentication to **`ServiceNow API Key (x-sn-apikey)`** → paste the Token from Step 2 → click **Test & Save connection**.

#### Method B — Basic Authentication (`admin` + Password) *(Alternative)*
1. On a brand-new PDI, click **Start Building** on [developer.servicenow.com](https://developer.servicenow.com/) first so your admin password (found under **Manage instance password**) is activated.
2. If ServiceNow returns HTTP `401`/`403` due to Basic Auth restriction:
   - Open `sys_user.list` → open your user (`admin` or dedicated user) → **Roles** tab → add **`snc_basic_auth_api_access`** → **Save**; **or**
   - Click your **avatar (top-right) → Elevate Role → check `security_admin` → Update**, then set system property `glide.authenticate.basic_auth.restriction.enforce` to `false`.
   - *(Note: never mix the Developer Portal `admin` password with a separate custom user account's password.)*

### 5.4 Course Profile & Badges Sync (Optional, Read-Only)
- **Microsoft Learn**: open *Microsoft Learn* → *My Profile & Badges* → paste your public profile URL (`https://learn.microsoft.com/en-us/users/<username>`) and optional shared Transcript URL.
- **Google Training**: open *Google Training* → *My Profile & Badges* → paste your public **Google Cloud Skills Boost** (`cloudskillsboost.google/public_profiles/...`), **Google Developer Profile** (`g.dev/...`), or **Credly** (`credly.com/users/...`) URL.
- **AWS & CompTIA**: connect your public **Credly** (`credly.com/users/...`) profile URL inside the **AWS** or **CompTIA** tab to display your earned certifications & badges.
- **NovaSavo**: sign in inside the **NovaSavo** tab with your free NovaSavo account email and password (stored encrypted with DPAPI) to sync your courses and certificates.

---

## 6. Verification, Compilation & Automated Tests

```powershell
# Compile-check all Python modules
.\.venv\Scripts\python.exe -m compileall -q app tests

# Verify JavaScript syntax (optional, requires Node.js)
node --check app\assets\study.js

# Run all unit & API tests
.\.venv\Scripts\python.exe -m pytest -q

# Run full Playwright browser E2E tests (requires Playwright + Microsoft Edge)
$env:PLAYWRIGHT_BROWSER = "msedge"
.\.venv\Scripts\python.exe -m pytest tests/test_browser.py -q
```

---

## 7. Packaging & Distributing to Other Users

### Option A — Clean Distributable ZIP (`build_release.ps1`)
Run the included release script to compile-check the codebase, run unit tests, and produce a clean ZIP archive free of secrets, `.venv`, personal SQLite databases, and caches:

```powershell
.\build_release.ps1
```

Recipients simply unzip the file, run `.\install.ps1` (or `./install.sh`), and launch `.\start.ps1 -Semantic`.

### Option B — Standalone Windows `.exe` via PyInstaller (Optional)
```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
```
Create a launcher `run_desktop.py`:
```python
import threading, time, webbrowser, uvicorn
from app.main import app

def open_browser():
    time.sleep(1.5)
    webbrowser.open("http://127.0.0.1:8000")

if __name__ == "__main__":
    threading.Thread(target=open_browser, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8000, proxy_headers=False)
```
Build the standalone folder:
```powershell
.\.venv\Scripts\pyinstaller.exe --noconfirm --onedir --name "ProfesseurIA" `
    --add-data "app;app" `
    --hidden-import "uvicorn.logging" `
    --hidden-import "uvicorn.loops.auto" `
    --hidden-import "uvicorn.protocols.http.auto" `
    --hidden-import "uvicorn.lifespan.on" `
    --hidden-import "edge_tts" `
    run_desktop.py
```

---

## 8. Troubleshooting

- **Port `8000` already in use**:
  - Windows: `Get-NetTCPConnection -LocalPort 8000 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }`
  - Or launch on another port: `.\start.ps1 -Port 8080 -Semantic`.
- **Browser shows stale UI after an update**: press **`Ctrl + F5`** (hard reload).
- **PowerShell script execution blocked**: run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -Semantic`.
- **Diagnostic logs**: check `%USERPROFILE%\.professeur_ia\professeur-ia.log` or open `http://127.0.0.1:8000/diagnostics/logs`.
