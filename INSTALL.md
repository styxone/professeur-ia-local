# Installation and User Guide — Professeur IA Local

*Version en français : [GUIDE_INSTALLATION_ET_COMPILATION.md](./GUIDE_INSTALLATION_ET_COMPILATION.md)*

This guide covers the prerequisites, installation on Windows, macOS and Linux, the AI and voice services (with the official links to create an account and get an API key), the training platforms, and every part of the application.

Tested configuration: Windows 11, Python 3.11 (64-bit), Ollama, Microsoft Edge and Google Chrome. macOS and Linux installers are provided but have not been re-tested with this version.

---

## 1. Prerequisites

### Required
| Item | Where to get it | Notes |
| :--- | :--- | :--- |
| Windows 10/11 64-bit, macOS 12+ or Linux | — | Windows 11 is the tested system. |
| Python 3.11 or 3.12, 64-bit | [python.org/downloads](https://www.python.org/downloads/) | On Windows, tick **"Add python.exe to PATH"**. The Windows installer can install it for you. |
| A modern browser | Microsoft Edge or Google Chrome | Needed for audio, microphone and full-screen lessons. |
| About 2 GB of free disk space | — | 6–8 GB with Ollama models, Whisper and voices. |

### Recommended
| Item | Where to get it | Why |
| :--- | :--- | :--- |
| **A DeepSeek API key** (paid per use) | [platform.deepseek.com](https://platform.deepseek.com/) | Best teaching quality and speed. See section 5.1. |
| **Ollama** (free) | [ollama.com/download](https://ollama.com/download) | Local AI that works without Internet and without any key. Used as a fallback when online AI is unavailable. |
| 16 GB of RAM | — | For local AI, speech recognition and voices together. 8 GB is enough with an online AI. |

### Optional
- **Git** ([git-scm.com](https://git-scm.com/downloads)) to clone and update the project.
- **Node.js 18+**, only for developers who want to run `node --check` on the JavaScript.

---

## 2. Installation

### 2.1 Windows — one-click installer (recommended)

1. Download the project: green **Code** button → **Download ZIP** on GitHub and unzip it, or:
   ```powershell
   git clone https://github.com/styxone/professeur-ia-local.git
   cd professeur-ia-local
   ```
2. Double-click **`INSTALLER_PROFESSEUR_IA.bat`**, or run:
   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup-professeur-ia.ps1
   ```
   The installer:
   1. installs Python 3.12 with `winget` if Python 3.11+ is missing;
   2. installs and starts Ollama with `winget` (skip it with `-SkipOllama`);
   3. creates `.venv` and installs the packages of `requirements.txt`;
   4. installs Whisper speech recognition and the offline Piper voices **Siwis** (French, female), **Pierre** (French, male) and **Lessac** (English) (skip with `-Minimal`);
   5. downloads the local AI models `llama3.2:3b` and `embeddinggemma` with Ollama;
   6. checks the installation and creates a **Professeur IA** desktop shortcut.

   Options: `-SkipOllama`, `-Minimal`, `-Ocr` (scanned PDFs), `-RunTests`, `-NoShortcut`, `-Launch`.
3. Start the app with **`LANCER_PROFESSEUR_IA.bat`** or the desktop shortcut. The browser opens **http://127.0.0.1:8000**.

### 2.2 macOS
```bash
git clone https://github.com/styxone/professeur-ia-local.git
cd professeur-ia-local
chmod +x setup-professeur-ia-mac.sh INSTALLER_PROFESSEUR_IA_MAC.command LANCER_PROFESSEUR_IA_MAC.command start.sh
./setup-professeur-ia-mac.sh            # or double-click INSTALLER_PROFESSEUR_IA_MAC.command
./setup-professeur-ia-mac.sh --skip-ollama --launch   # lighter install, online AI only
```
Then start with **`LANCER_PROFESSEUR_IA_MAC.command`** or `./start.sh --semantic`.

### 2.3 Linux
```bash
git clone https://github.com/styxone/professeur-ia-local.git
cd professeur-ia-local
chmod +x install.sh start.sh
./install.sh --voice --piper --semantic     # with Ollama
./install.sh --voice --skip-model           # without Ollama
./start.sh
```

### 2.4 Manual installation (any system)
```bash
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1     macOS/Linux: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt                 # core application
pip install -r requirements-voice.txt           # Whisper (microphone) + Piper (offline voices)
python -m piper.download_voices --download-dir .models/piper fr_FR-siwis-medium fr_FR-upmc-medium en_US-lessac-medium
pip install --only-binary=:all: -r requirements-ocr.txt   # optional: scanned PDFs
ollama pull llama3.2:3b                          # optional: local AI
ollama pull embeddinggemma                       # optional: semantic search
```
Start: `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers`, then open http://127.0.0.1:8000.

### 2.5 Updating
Click **⚙️ Settings and data → 🔄 Check & Install Update** in the app, or run `METTRE_A_JOUR_PROFESSEUR_IA.bat` (Windows) / `METTRE_A_JOUR_PROFESSEUR_IA_MAC.command` (macOS). Your courses, profiles and keys are kept: they live outside the project folder (see section 8). After an update, press **Ctrl + F5** in the browser.

---

## 3. First start

1. **Student questionnaire.** On first opening, a short questionnaire (about two minutes) asks the student's first name, language, subjects, level, goal, time per day and study days, how they learn best, the teacher's tone, the professor avatar and a **male or female voice**. **"Answer later"** skips it; the **👤** button in the top bar reopens it at any time.
2. **What the answers change.** Language, level, avatar and voice are applied at once. The ways of learning, tone and goal guide *how* the professor teaches (for example more examples or a short exercise after each explanation); the course content and its facts do not change. After the daily minutes, a gentle message offers to stop or continue (the lesson is never cut). The chosen subjects are shown first, with a ★, in the course catalogs. Without answers, the app behaves as before.
3. **Guided tour.** The **🧭 Guide** button explains every button. It starts automatically after the questionnaire the first time.

---

## 4. Profiles

- **⚙️ Settings and data → Local profile**: choose a profile, **New profile**, or **Delete profile**.
- Each profile has its own database: courses opened, progress, quizzes, notes, questionnaire answers and its own API keys.
- **Delete profile** asks you to type the profile's name. The main profile cannot be deleted. The files are not erased: they are moved into a `deleted` folder next to the profiles (`~/.professeur_ia/data.sqlite3.profiles/deleted/`), so a mistake can be undone by hand.

---

## 5. AI services and API keys

Open **⚙️ Settings and data** (bottom-left). Online keys are entered in **"API Providers & Keys"** (French: *Fournisseurs et clés API*): paste the key, click **Save** (*Enregistrer*), then **Test** (*Tester*). On Windows, keys are encrypted with Windows DPAPI for the current Windows user and study profile (`%LOCALAPPDATA%\ProfesseurIA\credentials\`); they are never written inside the project folder. On macOS/Linux, set the environment variables listed below before starting the app.

**What is sent online.** With an online AI, the student's question, the relevant course passages and the useful part of the conversation are sent to that provider. The app asks for permission first (a box can remember the permission). In **Mode B — Local only**, nothing is sent: everything runs on your computer with Ollama.

### 5.1 DeepSeek — recommended
- **Why:** best results in our tests for lessons, answers and checking.
- **Cost:** paid per use (per token) from a prepaid balance — see the [official pricing page](https://api-docs.deepseek.com/quick_start/pricing). The app has a **budget cap** (Settings → *AI Operating Modes & Budget*) and falls back to local AI when it is reached.
- **Get a key:**
  1. Create an account at [platform.deepseek.com](https://platform.deepseek.com/).
  2. Add credit under **Top up** on the platform.
  3. Open [platform.deepseek.com/api_keys](https://platform.deepseek.com/api_keys) → **Create new API key** → copy it (it starts with `sk-`). It is shown only once.
- **In the app:** Settings → *API Providers & Keys* → **DeepSeek API** → paste → **Save** → **Test**. Then click **Online AI** and choose **DeepSeek** as *Study AI engine*, or choose **Mode A — Automatic hybrid** (DeepSeek with local fallback) or **Mode C — Cloud preferred**.
- Environment variable (macOS/Linux): `DEEPSEEK_API_KEY`.

### 5.2 Other AI providers (optional)
| Provider | Get an account and key | Cost (from the official site) | Where to enter it | Environment variable |
| :--- | :--- | :--- | :--- | :--- |
| **Ollama** (local) | [ollama.com/download](https://ollama.com/download) | Free, runs on your PC | Nothing to enter; choose the model under *Local AI* | — |
| **Groq** | [console.groq.com/keys](https://console.groq.com/keys) → *Create API Key* | Free plan with rate limits; paid plan for more | *API Providers & Keys* → Groq | `GROQ_API_KEY` |
| **Google Gemini** | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) → *Create API key* | Free tier with limits ([pricing](https://ai.google.dev/gemini-api/docs/pricing)); free-tier data may be used by Google to improve its products | *API Providers & Keys* → Gemini | `GEMINI_API_KEY` |
| **Qwen** (Alibaba Cloud Model Studio) | [Model Studio API keys (Singapore region)](https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/api-key) — [help page](https://www.alibabacloud.com/help/en/model-studio/get-api-key) | Pay as you go | *API Providers & Keys* → Qwen | `QWEN_API_KEY` |
| **Mistral** | [console.mistral.ai/api-keys](https://console.mistral.ai/api-keys) | See Mistral's site | Environment variable only | `MISTRAL_API_KEY` |

### 5.3 The eight teaching agents
Settings → *Per-Agent Provider Routing (8 agents)* lets you choose, agent by agent, which AI is used (teaching, documents, illustration, layout, quizzes, quality, translation, voice). **Apply recommended hybrid profile** sets Ollama + DeepSeek; **Reset all to Local** sets Ollama everywhere.

---

## 6. Voices

Choose the engine in Settings → **Read-aloud engine** (*Moteur de lecture*).

| Voice | Engine | Internet | Key | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Vivienne** (FR, female), **Rémy** (FR, male), **Emma** (EN, female), **Andrew** (EN, male) | Microsoft Edge neural voices | Yes | None, free | Default online voices. |
| **Siwis** (FR, female), **Pierre** (FR, male), **Lessac** (EN) | Piper | No | None | Installed by the installers (section 2). |
| **Siwis** (Kokoro, FR, female) | Kokoro | No | None | Optional, see 6.1. |
| **Marc** (FR/EN, male), **Claire** (EN, female) | Supertonic 3 | No | None | Optional, see 6.1. |
| Windows voices | Windows SAPI | No | None | Emergency fallback. |
| OpenAI voices | OpenAI | Yes | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) (paid) | Enter the key in the OpenAI voice field. `OPENAI_API_KEY`. |
| ElevenLabs voices | ElevenLabs | Yes | [elevenlabs.io → API keys](https://elevenlabs.io/app/settings/api-keys) | Enter the key in the ElevenLabs voice field. `ELEVENLABS_API_KEY`. |

- Choosing a **male or female voice** in the questionnaire (or the Atlas/Nova avatar) also picks the offline voice of the same gender: French Pierre or Siwis, English Marc or Claire when installed. If the online voice is not available, the offline voice keeps the same gender.
- **Microphone:** ask questions out loud and interrupt the professor. Speech is transcribed locally with Whisper (`requirements-voice.txt`).

### 6.1 Extra offline voices (optional)
These files are **not** included in this repository. Download them from their official sources and accept their licences yourself.
1. `pip install -r extra-voices-requirements.txt` (sherpa-onnx 2.0.4 and kokoro-onnx 0.6.1).
2. **Kokoro Siwis:** from [github.com/thewh1teagle/kokoro-onnx/releases](https://github.com/thewh1teagle/kokoro-onnx/releases) (release *model-files-v1.0*), put `kokoro-v1.0.int8.onnx` and `voices-v1.0.bin` in `.models/kokoro/`.
3. **Supertonic 3 (Marc, Claire):** from [github.com/k2-fsa/sherpa-onnx/releases](https://github.com/k2-fsa/sherpa-onnx/releases) (*tts-models*), download `sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2` and unpack it into `.models/supertonic3/`. Model licence: see [huggingface.co/Supertone/supertonic-3](https://huggingface.co/Supertone/supertonic-3).
4. Restart the app. Speed measured on an i5-10400: Pierre and Siwis (Piper) under 0.5 s per sentence; Marc and Claire about 2–3 s for a long sentence; Kokoro about 3–4 s.

---

## 7. Courses and training platforms

### 7.1 Your own courses
- **Add a course** (left panel): PDF, Word (`.docx`), Markdown, subtitles (`.srt`/`.vtt`), audio or video (`.mp3`, `.wav`, `.m4a`, `.ogg`, `.flac`, `.mp4`, `.mov`, `.mkv`, `.webm` — transcribed locally).
- **Course link**: paste the address of a Microsoft Learn, Google, AWS, NovaSavo or other course and tick **"I am authorized to import this content"**.
- Scanned PDFs need the OCR option (section 2).

### 7.2 Platforms (buttons on the right: *Practice and external resources*)
| Platform | Account | What the app does |
| :--- | :--- | :--- |
| **Microsoft Learn** (*Formation Microsoft*) | Free Microsoft account at [learn.microsoft.com](https://learn.microsoft.com/) | Browse the free catalog and import a course. *🏅 Connect my profile & sync badges*: paste your public profile URL to show your achievements. |
| **Google** (*Formation Google*) | Google account; [Google Cloud Skills Boost](https://www.cloudskillsboost.google/), [g.dev](https://g.dev/) | Browse free Google courses and import them. Paste a public Skills Boost, g.dev or Credly profile to show badges. |
| **AWS** (*Formation AWS*) | Free account at [skillbuilder.aws](https://skillbuilder.aws/) | Free AWS guides to import; Credly profile for badges. |
| **CompTIA** (*Formation CompTIA*) | [comptia.org](https://www.comptia.org/); badges on [Credly](https://www.credly.com/) | Structured courses aligned to exam objectives (A+, Network+, Security+…); Credly badges. |
| **Udemy** | Your Udemy account at [udemy.com](https://www.udemy.com/) | Udemy has no import API: paste a lecture transcript, or import `.srt`/`.vtt`/slides/video files of courses you own. |
| **NovaSavo** | Free account at [novasavo.com](https://novasavo.com/courses) | Search and import free French courses; sign in (email and password, encrypted with DPAPI) to download your certificates. |
| **ServiceNow** | See 7.3 | Import Knowledge Base articles from your instance; links to ServiceNow University and video courses. |
| **Azure Labo Practice** | None | Built-in practice lab (simulated Azure / Microsoft 365 portal) with guided exercises; no real Azure account is used. |

### 7.3 ServiceNow — create an account and connect
1. **Learning (free):** create a ServiceNow ID and sign in to [ServiceNow University](https://learning.servicenow.com/).
2. **Developer instance (free PDI):** sign in at [developer.servicenow.com](https://developer.servicenow.com/) with the same ServiceNow ID and request a **Personal Developer Instance** (`devXXXXXX.service-now.com`). Wake it with **Start Building** if it is hibernating. Your admin password is under **Manage instance password**.
3. **Connect in the app** (ServiceNow tab → *1. Connect your ServiceNow instance*): enter the instance, choose the authentication, then **Test & Save connection**.
   - **API key (`x-sn-apikey`), recommended** — in your instance:
     1. *Inbound Authentication Profile* → **New** → *Create API Key authentication profiles* → Name `ProfesseurIA Key`, Auth Parameter **`x-sn-apikey - Auth Header`** → Submit.
     2. *REST API Key* → **New** → Name `ProfesseurIA`, User `admin` (or a user that can read the knowledge base) → right-click the header → **Save** → click the lock next to **Token** and copy it.
     3. *REST API Access Policies* → **New** → Name `ProfesseurIA Table`, REST API **Table API**, tick **Apply to all tables**, add `ProfesseurIA Key` under *Inbound Authentication Profiles* → Submit.
   - **Basic (user + password)**: works if your instance allows basic authentication; if you get error 401/403, give the user the role `snc_basic_auth_api_access`.
   - **OAuth2 token**: paste a bearer token you created in the instance.
4. *2. Search & import Knowledge Base*: search articles and import them as a course.

---

## 8. Everything in the app

- **Professor** (*Professeur*): **Start a lesson** opens the **interactive board** in full screen; the professor explains step by step with diagrams synchronised with the voice, examples and short checks, and cites the course pages. Ask a question at any time (keyboard or microphone): the professor answers and resumes where it stopped.
- **Chat with the source / Chat with AI**: answers based on the course only, or general answers.
- **Document view** (*Vue document*): shows the course page next to the explanations; click again to return to the normal layout.
- **Conversation**: spoken dialogue with the professor.
- **Quiz**: questions with corrections and explanations; answers stay on the server until you submit.
- **Flashcards** (*Fiches*): spaced repetition.
- **Summary** (*Résumé*), **Audio** (listen to a course), **Notes**, **Mind map** (*Carte mentale*: a study plan of the whole course), **Progress** (*Progression*).
- **Avatars**: Nova & Atlas, Aria & Léo (animated), photorealistic, Temi (video). **Themes**: Northern Lights, OriginKit Academy, Emerald Studio, Night OLED, Midnight, Day/Paper; animated backgrounds.
- **French and English** everywhere (language menu at the top).
- **Your data**: stored on your computer in `~/.professeur_ia/` (Windows: `C:\Users\<you>\.professeur_ia\`), one database per profile. **Export this profile** in Settings saves the profile's data as JSON.

---

## 9. Checks and tests (developers)
```powershell
.\.venv\Scripts\python.exe -m compileall -q app tests
node --check app\assets\study.js
pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m pytest -q
```
Some tests need the Piper voices or Ollama and are skipped or fail when these are not installed.

### Packaging
`.\build_release.ps1` builds a clean ZIP without `.venv`, databases, caches or keys.

---

## 10. Troubleshooting
- **Port 8000 already used:** `.\start.ps1 -Port 8080 -Semantic`.
- **Page looks old after an update:** **Ctrl + F5**.
- **Scripts blocked by PowerShell:** `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -Semantic`.
- **No offline male voice:** install Piper Pierre (section 2.4) or Marc (section 6.1).
- **DeepSeek "Test" fails:** check the key, then your balance on [platform.deepseek.com](https://platform.deepseek.com/).
- **Logs:** `%USERPROFILE%\.professeur_ia\professeur-ia.log` or http://127.0.0.1:8000/diagnostics/logs.
