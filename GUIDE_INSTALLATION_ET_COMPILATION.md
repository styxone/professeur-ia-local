# Guide complet d’installation, de compilation et de distribution — Professeur IA local (`1.0.0rc1`)

Ce document explique **tous les prérequis**, la **procédure d’installation pas à pas** pour de nouveaux utilisateurs, la **vérification / compilation**, ainsi que la **création d’un paquet distribuable** (ZIP propre ou exécutable Windows) de **Professeur IA local**.

---

## 1. Présentation rapide de l’architecture

- **Backend** : Python (`FastAPI` + `Uvicorn`), exécuté strictement en local sur `127.0.0.1:8000` (aucune exposition réseau externe).
- **Frontend** : HTML / CSS / JavaScript natif (`app/index.html`, `app/assets/study.css`, `app/assets/study.js`), sans étape de build Node/Webpack requise.
- **Stockage local** : SQLite dans `%USERPROFILE%\.professeur_ia\` (documents, sessions, quiz, fiches, progression, cache d’images contextuelles et journaux rotatifs).
- **Sécurité des clés API** : chiffrement Windows **DPAPI** par utilisateur dans `%LOCALAPPDATA%\ProfesseurIA\*.dpapi` (jamais stockées en clair dans le dossier du projet).
- **Fonctionnalités incluses** :
  - Tuteur IA local (Ollama) ou distant (Gemini, Groq, Mistral) avec plan complet du cours et citations de pages.
  - Voix neuronales **100 % gratuites** via **Microsoft Edge Neural TTS** (Vivienne, Rémy, Denise, Henri, Sylvie, Antoine, Emma, Andrew) + voix hors ligne **Piper** (`Siwis`, `Tom`) + voix optionnelles Gemini / OpenAI / ElevenLabs.
  - **Images contextuelles IA** (Gemini Studio haute définition + cache local + repli hors ligne local + export PNG).
  - **Lecteur YouTube intégré** directement dans l’espace d’étude.
  - **Catalogues gratuits** : Microsoft Learn, Formation Google, cours ouverts, Udemy, ServiceNow, NovaSavo (synchronisation et certificats).
  - **Mode grand écran immersif**, **avatar vidéo animé**, **quiz**, **fiches de révision**, **carte mentale** et **conversation vocale**.

---

## 2. Prérequis système (pour chaque poste utilisateur)

| Composant | Minimum requis | Recommandé |
| :--- | :--- | :--- |
| **Système d’exploitation** | Windows 10 (64 bits) | Windows 11 (64 bits) |
| **Python** | CPython **3.11** (64 bits) | CPython **3.11 ou 3.12** (64 bits) avec `PATH` activé |
| **Mémoire vive (RAM)** | 8 Go (mode Gemini/Groq) | 16 Go+ (avec Ollama local + Whisper + Piper) |
| **Espace disque libre** | 1,5 Go (installation légère) | 6 à 8 Go (avec modèles Ollama, Whisper, Piper, OCR) |
| **Navigateur Web** | Microsoft Edge, Chrome ou Firefox récent | Microsoft Edge / Chrome (micro + audio + plein écran) |
| **Ollama (optionnel si IA distante)** | Ollama Windows (`ollama.com`) | Ollama + `llama3.2:3b` (ou `gemma3:4b`) + `embeddinggemma` |
| **Node.js (développeurs uniquement)** | Non requis pour les utilisateurs | Node.js 18+ (pour `node --check` lors des vérifications) |

### Installation des prérequis de base sur un nouveau PC Windows

1. **Installer Python 3.11 / 3.12 (64 bits)** :
   - Télécharger depuis [python.org/downloads/windows](https://www.python.org/downloads/windows/).
   - **Important** : cocher **« Add python.exe to PATH »** durant l’installation.
   - Vérifier dans PowerShell :
     ```powershell
     python --version
     ```
2. **Installer Ollama (pour le fonctionnement 100 % hors ligne)** :
   - Télécharger depuis [ollama.com/download/windows](https://ollama.com/download/windows).
   - Lancer Ollama une fois pour démarrer le service local sur `127.0.0.1:11434`.
   - *(Si l’utilisateur souhaite uniquement utiliser une clé API Gemini ou Groq gratuite sans modèle local, Ollama peut être ignoré grâce à l’option `-SkipModel`.)*

---

## 3. Procédure d’installation pas à pas (Windows)

### Méthode 1 — Installation tout-en-un en 1 clic (recommandée pour un nouveau PC)

Double-cliquez simplement sur **`INSTALLER_PROFESSEUR_IA.bat`** (ou lancez `setup-professeur-ia.ps1` dans PowerShell) :

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup-professeur-ia.ps1
```

Ce script installe **automatiquement tous les prérequis manquants** via `winget` :
- **Python 3.12 (64 bits)** si absent,
- **Ollama** (sauf option `-SkipOllama`),
- L’environnement `.venv` et toutes les dépendances (FastAPI, Uvicorn, PyPDF, **Microsoft Edge Neural TTS gratuit**, Whisper micro local, voix hors ligne Piper),
- Les modèles Ollama locaux (`llama3.2:3b` + `embeddinggemma`),
- Un **raccourci sur le Bureau (`Professeur IA`)** et **`LANCER_PROFESSEUR_IA.bat`** qui lance le serveur et ouvre automatiquement `http://127.0.0.1:8000`.

Options utiles : `-SkipOllama` (sans Ollama, mode clé Gemini/Groq), `-Minimal` (installation ultra-rapide), `-Ocr`, `-RunTests`, `-Launch`.

### Méthode 2 — Installation avancée via `install.ps1`

Ouvrir **PowerShell** dans le dossier du projet (`professeur-ia-local`) :

```powershell
cd C:\chemin\vers\professeur-ia-local
```

Si Windows bloque l’exécution des scripts locaux pour la session courante :

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### Option A — Installation complète recommandée (IA locale + Micro + Voix hors ligne + OCR + Recherche sémantique + Tests)

```powershell
.\install.ps1 -Voice -Piper -Ocr -Semantic -Tests
```

### Option B — Installation rapide sans Ollama (utilisation avec Gemini / Groq + Voix gratuites Microsoft Edge Neural)

```powershell
.\install.ps1 -Voice -SkipModel
```

### Détail des options de `install.ps1`

| Option | Rôle |
| :--- | :--- |
| *(aucune)* | Crée l’environnement `.venv`, installe `requirements.txt` (FastAPI, Uvicorn, PyPDF, PyPDFium2, `edge-tts`, `av`, WebSockets) et télécharge le modèle Ollama par défaut (`llama3.2:3b`). |
| `-Voice` | Installe `faster-whisper` (`requirements-voice.txt`) et pré-télécharge le modèle de reconnaissance vocale (`base`, ou variable `$env:WHISPER_MODEL`). |
| `-Piper` | Installe `piper-tts` et télécharge les voix françaises hors ligne (`fr_FR-tom-medium`, `fr_FR-siwis-medium`) dans `.models\piper`. |
| `-Ocr` | Installe `tesserocr` (`requirements-ocr.txt`) et télécharge les données OCR vérifiées SHA-256 (`fra`, `eng`) dans `.models\tessdata`. |
| `-Semantic` | Télécharge le modèle d’embeddings Ollama (`embeddinggemma`) pour la recherche sémantique avancée dans les cours. |
| `-SkipModel` | Ignore la vérification et le téléchargement des modèles Ollama. |
| `-Tests` | Lance `pytest -q` automatiquement à la fin de l’installation pour valider le poste. |

### Installation manuelle (Linux / macOS ou sans `install.ps1`)

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows PowerShell : .\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-voice.txt   # optionnel (dictée micro locale Whisper)
pip install "piper-tts>=1.3,<2"         # optionnel (voix locale Piper)
```

---

## 4. Lancement de l’application

### Lancement recommandé (Windows)

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -Semantic
```

- Pour utiliser un autre port (ex. `8080`) :
  ```powershell
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -Port 8080 -Semantic
  ```
- Ouvrir ensuite dans le navigateur : **`http://127.0.0.1:8000`**

### Lancement manuel (tous systèmes)

```bash
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

---

## 5. Configuration initiale après installation

1. Cliquer sur le bouton **`⚙️ Paramètres et données`** dans le panneau de gauche (fenêtre modale centrale).
2. **Voix (100 % gratuit par défaut)** :
   - **Microsoft Edge Neural TTS** fonctionne immédiatement sans clé API (`Vivienne`, `Rémy`, `Denise`, `Henri`, `Sylvie CA`, `Antoine CA`, `Emma`, `Andrew`).
   - En mode hors ligne strict, sélectionner **Piper** (`Siwis` / `Tom`) ou la voix système Windows.
3. **Moteur IA** :
   - **Local (Ollama)** : fonctionne sans Internet une fois le modèle téléchargé.
   - **Gemini (recommandé pour vitesse + images contextuelles IA Studio + Gemini Live)** : coller la clé API Gemini gratuite (`aistudio.google.com`) dans la fenêtre Paramètres → cliquer sur **Appliquer**.
   - **OpenAI / ElevenLabs (optionnels)** : uniquement si vous souhaitez ajouter leurs voix payantes ou la génération photo OpenAI.

---

## 6. Compilation, vérification et tests complets

Professeur IA est une application Python/Web : la phase de « compilation / build » consiste à **compiler et vérifier le bytecode Python**, **vérifier la syntaxe JavaScript**, **valider les tests unitaires**, puis **exécuter les tests navigateur de bout en bout (E2E)**.

### Étape 1 — Compilation bytecode Python & contrôle de syntaxe JS

```powershell
.\.venv\Scripts\python.exe -m compileall -q app tests
node --check app\assets\study.js
```

### Étape 2 — Exécution de tous les tests unitaires

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

### Étape 3 — Tests navigateur complets (Playwright + Microsoft Edge)

Si `playwright` est installé dans l’environnement de test :

```powershell
$env:PLAYWRIGHT_BROWSER = "msedge"
.\.venv\Scripts\python.exe -m pytest tests/test_browser.py -q
```

---

## 7. Préparer une distribution pour d’autres personnes

### A. Créer une archive ZIP propre (méthode recommandée)

> **ATTENTION — Sécurité & Confidentialité** :
> Ne partagez **JAMAIS** les éléments suivants :
> - `%LOCALAPPDATA%\ProfesseurIA\*.dpapi` (vos clés API chiffrées)
> - `%USERPROFILE%\.professeur_ia\` (vos cours personnels, notes, progression, logs, cache)
> - `.venv\` (environnement Python spécifique à votre machine)
> - `__pycache__\`, `.pytest_cache\`

Script PowerShell prêt à l’emploi pour générer un paquet ZIP propre à envoyer à d’autres personnes :

```powershell
$Source = (Get-Location).Path
$Stage  = Join-Path $env:TEMP "professeur-ia-dist"
$ZipOut = Join-Path (Split-Path $Source -Parent) "professeur-ia-local-1.0-rc1.zip"

if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
New-Item -ItemType Directory -Force -Path $Stage | Out-Null

# Copier uniquement les fichiers nécessaires à l'installation
$Items = @(
    "app", "tests", "install.ps1", "start.ps1",
    "requirements.txt", "requirements-voice.txt", "requirements-ocr.txt",
    "README.md", "GUIDE_INSTALLATION_ET_COMPILATION.md", "VALIDATION.md"
)
foreach ($item in $Items) {
    $srcPath = Join-Path $Source $item
    if (Test-Path $srcPath) {
        Copy-Item -Recurse -Force $srcPath (Join-Path $Stage $item)
    }
}

# Nettoyer les caches Python dans le staging
Get-ChildItem -Path $Stage -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

if (Test-Path $ZipOut) { Remove-Item -Force $ZipOut }
Compress-Archive -Path "$Stage\*" -DestinationPath $ZipOut -CompressionLevel Optimal
Remove-Item -Recurse -Force $Stage
Write-Host "Archive prête à distribuer : $ZipOut"
```

La personne qui reçoit le ZIP n’a qu’à :
1. Décompresser l’archive.
2. Lancer `.\install.ps1 -Voice -Piper -Semantic` (ou `-SkipModel` sans Ollama).
3. Lancer `.\start.ps1 -Semantic` et ouvrir `http://127.0.0.1:8000`.

### B. Compiler un exécutable Windows autonome (optionnel — PyInstaller)

Si vous souhaitez distribuer un dossier autonome `.exe` sans demander l’installation de Python sur le PC cible :

1. Installer PyInstaller dans `.venv` :
   ```powershell
   .\.venv\Scripts\python.exe -m pip install pyinstaller
   ```
2. Créer un petit point d’entrée `run_desktop.py` (lance Uvicorn + ouvre automatiquement le navigateur) :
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
3. Compiler le dossier autonome (`--onedir` recommandé pour un démarrage rapide) :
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
4. Le dossier généré dans `dist\ProfesseurIA\` contient `ProfesseurIA.exe` prêt à copier sur un autre PC Windows 64 bits.
   *(Note : pour les voix hors ligne Piper ou l’OCR, copier également le dossier `.models\` à côté de `ProfesseurIA.exe`.)*

---

## 8. Journaux de diagnostic et dépannage

- **Journal rotatif de l’application** : `%USERPROFILE%\.professeur_ia\professeur-ia.log` (également consultable via `GET http://127.0.0.1:8000/diagnostics/logs`).
- **Port 8000 déjà occupé** :
  ```powershell
  Get-NetTCPConnection -LocalPort 8000 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
  ```
- **Le navigateur affiche une ancienne interface après mise à jour** : appuyer sur `Ctrl + F5` (rechargement forcé sans cache).
- **Erreur PowerShell « l’exécution de scripts est désactivée »** : lancer avec :
  ```powershell
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -Semantic
  ```
- **Ollama ne répond pas** : vérifier qu’Ollama est ouvert dans la barre des tâches Windows ou lancer `ollama serve`, puis vérifier `ollama list`.
- **Voix Edge Neural sans son** : vérifier la connexion Internet et que `edge-tts` + `av` sont bien installés (`.\.venv\Scripts\python.exe -c "import edge_tts, av; print('OK')"`).
