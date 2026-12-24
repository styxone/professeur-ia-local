# Guide d'installation et d'utilisation — Professeur IA Local

*English version: [INSTALL.md](./INSTALL.md)*

Ce guide couvre les prérequis, l'installation sous Windows, macOS et Linux, les services d'IA et de voix (avec les liens officiels pour créer un compte et obtenir une clé API), les plateformes de formation, et toutes les parties de l'application.

Configuration testée : Windows 11, Python 3.11 (64 bits), Ollama, Microsoft Edge et Google Chrome. Les installateurs macOS et Linux sont fournis, mais n'ont pas été retestés avec cette version.

---

## 1. Prérequis

### Obligatoires
| Élément | Où l'obtenir | Remarques |
| :--- | :--- | :--- |
| Windows 10/11 64 bits, macOS 12+ ou Linux | — | Windows 11 est le système testé. |
| Python 3.11 ou 3.12, 64 bits | [python.org/downloads](https://www.python.org/downloads/) | Sous Windows, cochez **« Add python.exe to PATH »**. L'installateur Windows peut l'installer pour vous. |
| Un navigateur récent | Microsoft Edge ou Google Chrome | Nécessaire pour le son, le micro et les leçons en plein écran. |
| Environ 2 Go d'espace disque | — | 6 à 8 Go avec les modèles Ollama, Whisper et les voix. |

### Recommandés
| Élément | Où l'obtenir | Pourquoi |
| :--- | :--- | :--- |
| **Une clé API DeepSeek** (payante à l'usage) | [platform.deepseek.com](https://platform.deepseek.com/) | Meilleure qualité d'enseignement et meilleure vitesse. Voir la section 5.1. |
| **Ollama** (gratuit) | [ollama.com/download](https://ollama.com/download) | IA locale, sans Internet et sans clé. Sert aussi de secours quand l'IA en ligne n'est pas disponible. |
| 16 Go de mémoire vive | — | Pour l'IA locale, la reconnaissance vocale et les voix ensemble. 8 Go suffisent avec une IA en ligne. |

### Facultatifs
- **Git** ([git-scm.com](https://git-scm.com/downloads)) pour cloner et mettre à jour le projet.
- **Node.js 18+**, seulement pour les développeurs qui veulent vérifier le JavaScript avec `node --check`.

---

## 2. Installation

### 2.1 Windows — installateur en un clic (recommandé)

1. Téléchargez le projet : bouton vert **Code** → **Download ZIP** sur GitHub, puis décompressez-le, ou :
   ```powershell
   git clone https://github.com/styxone/professeur-ia-local.git
   cd professeur-ia-local
   ```
2. Double-cliquez sur **`INSTALLER_PROFESSEUR_IA.bat`**, ou lancez :
   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup-professeur-ia.ps1
   ```
   L'installateur :
   1. installe Python 3.12 avec `winget` si Python 3.11+ est absent ;
   2. installe et démarre Ollama avec `winget` (à éviter avec `-SkipOllama`) ;
   3. crée `.venv` et installe les paquets de `requirements.txt` ;
   4. installe la reconnaissance vocale Whisper et les voix hors ligne Piper **Siwis** (française, femme), **Pierre** (français, homme) et **Lessac** (anglais) (à éviter avec `-Minimal`) ;
   5. télécharge les modèles d'IA locale `llama3.2:3b` et `embeddinggemma` avec Ollama ;
   6. vérifie l'installation et crée un raccourci **Professeur IA** sur le bureau.

   Options : `-SkipOllama`, `-Minimal`, `-Ocr` (PDF scannés), `-RunTests`, `-NoShortcut`, `-Launch`.
3. Démarrez avec **`LANCER_PROFESSEUR_IA.bat`** ou le raccourci du bureau. Le navigateur ouvre **http://127.0.0.1:8000**.

### 2.2 macOS
```bash
git clone https://github.com/styxone/professeur-ia-local.git
cd professeur-ia-local
chmod +x setup-professeur-ia-mac.sh INSTALLER_PROFESSEUR_IA_MAC.command LANCER_PROFESSEUR_IA_MAC.command start.sh
./setup-professeur-ia-mac.sh            # ou double-clic sur INSTALLER_PROFESSEUR_IA_MAC.command
./setup-professeur-ia-mac.sh --skip-ollama --launch   # installation légère, IA en ligne seulement
```
Démarrez ensuite avec **`LANCER_PROFESSEUR_IA_MAC.command`** ou `./start.sh --semantic`.

### 2.3 Linux
```bash
git clone https://github.com/styxone/professeur-ia-local.git
cd professeur-ia-local
chmod +x install.sh start.sh
./install.sh --voice --piper --semantic     # avec Ollama
./install.sh --voice --skip-model           # sans Ollama
./start.sh
```

### 2.4 Installation manuelle (tous systèmes)
```bash
python -m venv .venv
# Windows : .\.venv\Scripts\Activate.ps1     macOS/Linux : source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt                 # application
pip install -r requirements-voice.txt           # Whisper (micro) + Piper (voix hors ligne)
python -m piper.download_voices --download-dir .models/piper fr_FR-siwis-medium fr_FR-upmc-medium en_US-lessac-medium
pip install --only-binary=:all: -r requirements-ocr.txt   # facultatif : PDF scannés
ollama pull llama3.2:3b                          # facultatif : IA locale
ollama pull embeddinggemma                       # facultatif : recherche sémantique
```
Démarrage : `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers`, puis ouvrez http://127.0.0.1:8000.

### 2.5 Mise à jour
Cliquez sur **⚙️ Paramètres et données → 🔄 Mettre à jour (GitHub)**, ou lancez `METTRE_A_JOUR_PROFESSEUR_IA.bat` (Windows) / `METTRE_A_JOUR_PROFESSEUR_IA_MAC.command` (macOS). Vos cours, profils et clés sont conservés : ils sont hors du dossier du projet (voir la section 8). Après une mise à jour, faites **Ctrl + F5** dans le navigateur.

---

## 3. Premier démarrage

1. **Questionnaire de l'élève.** À la première ouverture, un court questionnaire (environ deux minutes) demande le prénom, la langue, les sujets, le niveau, l'objectif, le temps par jour et les jours d'étude, la façon d'apprendre, le ton du professeur, l'avatar et une **voix d'homme ou de femme**. **« Répondre plus tard »** le passe ; le bouton **👤** en haut le rouvre quand on veut.
2. **Ce que les réponses changent.** La langue, le niveau, l'avatar et la voix s'appliquent tout de suite. La façon d'apprendre, le ton et l'objectif guident *la manière* d'enseigner (par exemple plus d'exemples, ou un petit exercice après chaque explication) ; le contenu du cours et ses faits ne changent pas. Après les minutes du jour, un petit message propose d'arrêter ou de continuer (la leçon n'est jamais coupée). Les sujets choisis passent en premier, avec une ★, dans les catalogues de cours. Sans réponses, l'application fonctionne comme avant.
3. **Visite guidée.** Le bouton **🧭 Guide** explique chaque bouton. La première fois, elle démarre après le questionnaire.

---

## 4. Profils

- **⚙️ Paramètres et données → Profil local** : choisir un profil, **Nouveau profil** ou **Supprimer le profil**.
- Chaque profil a sa propre base de données : cours ouverts, progression, quiz, notes, réponses au questionnaire et ses propres clés API.
- **Supprimer le profil** demande d'écrire le nom du profil. Le profil principal ne peut pas être supprimé. Les fichiers ne sont pas effacés : ils sont déplacés dans un dossier `deleted` à côté des profils (`~/.professeur_ia/data.sqlite3.profiles/deleted/`), pour pouvoir réparer une erreur à la main.

---

## 5. Services d'IA et clés API

Ouvrez **⚙️ Paramètres et données** (en bas à gauche). Les clés en ligne se saisissent dans **« Fournisseurs et clés API »** : collez la clé, cliquez sur **Enregistrer**, puis **Tester**. Sous Windows, les clés sont chiffrées avec Windows DPAPI pour l'utilisateur Windows et le profil d'étude (`%LOCALAPPDATA%\ProfesseurIA\credentials\`) ; elles ne sont jamais écrites dans le dossier du projet. Sous macOS/Linux, définissez les variables d'environnement indiquées ci-dessous avant de démarrer.

**Ce qui est envoyé en ligne.** Avec une IA en ligne, la question de l'élève, les passages utiles du cours et la partie utile de la conversation sont envoyés à ce fournisseur. L'application demande la permission d'abord (une case permet de s'en souvenir). En **Mode B — Local uniquement**, rien n'est envoyé : tout fonctionne sur votre ordinateur avec Ollama.

### 5.1 DeepSeek — recommandé
- **Pourquoi :** les meilleurs résultats dans nos essais pour les leçons, les réponses et la vérification.
- **Coût :** payant à l'usage (au jeton) sur un solde prépayé — voir la [page officielle des tarifs](https://api-docs.deepseek.com/quick_start/pricing). L'application a un **plafond de dépense** (Paramètres → *Modes IA, Agents & Budget*) et repasse en IA locale quand il est atteint.
- **Obtenir une clé :**
  1. Créez un compte sur [platform.deepseek.com](https://platform.deepseek.com/).
  2. Ajoutez du crédit dans **Top up** sur la plateforme.
  3. Ouvrez [platform.deepseek.com/api_keys](https://platform.deepseek.com/api_keys) → **Create new API key** → copiez-la (elle commence par `sk-`). Elle n'est affichée qu'une fois.
- **Dans l'application :** Paramètres → *Fournisseurs et clés API* → **DeepSeek API** → collez → **Enregistrer** → **Tester**. Cliquez ensuite sur **IA en ligne** et choisissez **DeepSeek** comme *Moteur IA pour les cours*, ou choisissez **Mode A — Hybride automatique** (DeepSeek avec secours local) ou **Mode C — Cloud préféré**.
- Variable d'environnement (macOS/Linux) : `DEEPSEEK_API_KEY`.

### 5.2 Autres fournisseurs d'IA (facultatifs)
| Fournisseur | Compte et clé | Coût (site officiel) | Où la saisir | Variable d'environnement |
| :--- | :--- | :--- | :--- | :--- |
| **Ollama** (local) | [ollama.com/download](https://ollama.com/download) | Gratuit, sur votre PC | Rien à saisir ; choisissez le modèle sous *IA locale* | — |
| **Groq** | [console.groq.com/keys](https://console.groq.com/keys) → *Create API Key* | Offre gratuite avec limites ; offre payante pour plus | *Fournisseurs et clés API* → Groq | `GROQ_API_KEY` |
| **Google Gemini** | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) → *Create API key* | Niveau gratuit avec limites ([tarifs](https://ai.google.dev/gemini-api/docs/pricing)) ; Google peut utiliser les données du niveau gratuit pour améliorer ses produits | *Fournisseurs et clés API* → Gemini | `GEMINI_API_KEY` |
| **Qwen** (Alibaba Cloud Model Studio) | [Clés API Model Studio (région Singapour)](https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/api-key) — [page d'aide](https://www.alibabacloud.com/help/en/model-studio/get-api-key) | Paiement à l'usage | *Fournisseurs et clés API* → Qwen | `QWEN_API_KEY` |
| **Mistral** | [console.mistral.ai/api-keys](https://console.mistral.ai/api-keys) | Voir le site de Mistral | Variable d'environnement seulement | `MISTRAL_API_KEY` |

### 5.3 Les huit agents d'enseignement
Paramètres → *Configuration individuelle des 8 agents* permet de choisir, agent par agent, l'IA utilisée (enseignement, documents, illustration, mise en page, quiz, qualité, traduction, voix). **Profil hybride recommandé** règle Ollama + DeepSeek ; **Tout en Local (Ollama)** règle Ollama partout.

---

## 6. Voix

Choisissez le moteur dans Paramètres → **Moteur de lecture (voix)**.

| Voix | Moteur | Internet | Clé | Remarques |
| :--- | :--- | :--- | :--- | :--- |
| **Vivienne** (FR, femme), **Rémy** (FR, homme), **Emma** (EN, femme), **Andrew** (EN, homme) | Voix neuronales Microsoft Edge | Oui | Aucune, gratuit | Voix en ligne par défaut. |
| **Siwis** (FR, femme), **Pierre** (FR, homme), **Lessac** (EN) | Piper | Non | Aucune | Installées par les installateurs (section 2). |
| **Siwis** (Kokoro, FR, femme) | Kokoro | Non | Aucune | Facultative, voir 6.1. |
| **Marc** (FR/EN, homme), **Claire** (EN, femme) | Supertonic 3 | Non | Aucune | Facultatives, voir 6.1. |
| Voix Windows | Windows SAPI | Non | Aucune | Secours d'urgence. |
| Voix OpenAI | OpenAI | Oui | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) (payant) | Clé dans le champ de la voix OpenAI. `OPENAI_API_KEY`. |
| Voix ElevenLabs | ElevenLabs | Oui | [elevenlabs.io → API keys](https://elevenlabs.io/app/settings/api-keys) | Clé dans le champ de la voix ElevenLabs. `ELEVENLABS_API_KEY`. |

- Choisir une **voix d'homme ou de femme** dans le questionnaire (ou l'avatar Atlas/Nova) choisit aussi la voix hors ligne du même sexe : Pierre ou Siwis en français, Marc ou Claire en anglais quand elles sont installées. Si la voix en ligne n'est pas disponible, la voix hors ligne garde le même sexe.
- **Micro :** posez vos questions à voix haute et interrompez le professeur. La parole est transcrite sur votre ordinateur avec Whisper (`requirements-voice.txt`).

### 6.1 Voix hors ligne supplémentaires (facultatives)
Ces fichiers ne sont **pas** inclus dans ce dépôt. Téléchargez-les depuis leurs sources officielles et acceptez vous-même leurs licences.
1. `pip install -r extra-voices-requirements.txt` (sherpa-onnx 2.0.4 et kokoro-onnx 0.6.1).
2. **Kokoro Siwis :** sur [github.com/thewh1teagle/kokoro-onnx/releases](https://github.com/thewh1teagle/kokoro-onnx/releases) (version *model-files-v1.0*), placez `kokoro-v1.0.int8.onnx` et `voices-v1.0.bin` dans `.models/kokoro/`.
3. **Supertonic 3 (Marc, Claire) :** sur [github.com/k2-fsa/sherpa-onnx/releases](https://github.com/k2-fsa/sherpa-onnx/releases) (*tts-models*), téléchargez `sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2` et décompressez-le dans `.models/supertonic3/`. Licence du modèle : voir [huggingface.co/Supertone/supertonic-3](https://huggingface.co/Supertone/supertonic-3).
4. Redémarrez l'application. Vitesse mesurée sur un i5-10400 : Pierre et Siwis (Piper) moins de 0,5 s par phrase ; Marc et Claire environ 2 à 3 s pour une longue phrase ; Kokoro environ 3 à 4 s.

---

## 7. Cours et plateformes de formation

### 7.1 Vos propres cours
- **Ajouter un cours** (panneau de gauche) : PDF, Word (`.docx`), Markdown, sous-titres (`.srt`/`.vtt`), audio ou vidéo (`.mp3`, `.wav`, `.m4a`, `.ogg`, `.flac`, `.mp4`, `.mov`, `.mkv`, `.webm` — transcrits sur votre ordinateur).
- **Lien d'un cours** : collez l'adresse d'un cours Microsoft Learn, Google, AWS, NovaSavo ou autre et cochez **« Je suis autorisé à importer ce contenu »**.
- Les PDF scannés demandent l'option OCR (section 2).

### 7.2 Plateformes (boutons à droite : *Pratiquer et ressources externes*)
| Plateforme | Compte | Ce que fait l'application |
| :--- | :--- | :--- |
| **Formation Microsoft** (Microsoft Learn) | Compte Microsoft gratuit sur [learn.microsoft.com](https://learn.microsoft.com/) | Parcourir le catalogue gratuit et importer un cours. *🏅 Mon profil & Mes badges* : collez l'adresse de votre profil public pour afficher vos réussites. |
| **Formation Google** | Compte Google ; [Google Cloud Skills Boost](https://www.cloudskillsboost.google/), [g.dev](https://g.dev/) | Parcourir les cours gratuits de Google et les importer. Collez un profil public Skills Boost, g.dev ou Credly pour afficher vos badges. |
| **Formation AWS** | Compte gratuit sur [skillbuilder.aws](https://skillbuilder.aws/) | Guides AWS gratuits à importer ; profil Credly pour les badges. |
| **Formation CompTIA** | [comptia.org](https://www.comptia.org/) ; badges sur [Credly](https://www.credly.com/) | Cours structurés selon les objectifs d'examen (A+, Network+, Security+…) ; badges Credly. |
| **Udemy** | Votre compte sur [udemy.com](https://www.udemy.com/) | Udemy n'a pas d'API d'import : collez la transcription d'une leçon, ou importez les fichiers `.srt`/`.vtt`/diapositives/vidéo de cours que vous possédez. |
| **NovaSavo** | Compte gratuit sur [novasavo.com](https://novasavo.com/courses) | Chercher et importer des cours gratuits en français ; connexion (courriel et mot de passe, chiffrés avec DPAPI) pour télécharger vos certificats. |
| **ServiceNow** | Voir 7.3 | Importer des articles de la base de connaissances de votre instance ; liens vers ServiceNow University et des cours vidéo. |
| **Azure Labo Practice** | Aucun | Laboratoire d'entraînement intégré (portail Azure / Microsoft 365 simulé) avec exercices guidés ; aucun vrai compte Azure n'est utilisé. |

### 7.3 ServiceNow — créer un compte et se connecter
1. **Formation (gratuite) :** créez un identifiant ServiceNow (ServiceNow ID) et connectez-vous à [ServiceNow University](https://learning.servicenow.com/).
2. **Instance de développeur (PDI gratuite) :** connectez-vous sur [developer.servicenow.com](https://developer.servicenow.com/) avec le même identifiant et demandez une **Personal Developer Instance** (`devXXXXXX.service-now.com`). Réveillez-la avec **Start Building** si elle est en veille. Le mot de passe admin se trouve sous **Manage instance password**.
3. **Connexion dans l'application** (onglet ServiceNow → *1. Connecter votre instance ServiceNow*) : saisissez l'instance, choisissez l'authentification, puis **Tester et connecter**.
   - **Clé API (`x-sn-apikey`), recommandée** — dans votre instance :
     1. *Inbound Authentication Profile* → **New** → *Create API Key authentication profiles* → Name `ProfesseurIA Key`, Auth Parameter **`x-sn-apikey - Auth Header`** → Submit.
     2. *REST API Key* → **New** → Name `ProfesseurIA`, User `admin` (ou un utilisateur qui peut lire la base de connaissances) → clic droit sur l'en-tête → **Save** → cliquez sur le cadenas à côté de **Token** et copiez-le.
     3. *REST API Access Policies* → **New** → Name `ProfesseurIA Table`, REST API **Table API**, cochez **Apply to all tables**, ajoutez `ProfesseurIA Key` sous *Inbound Authentication Profiles* → Submit.
   - **Basique (utilisateur + mot de passe)** : fonctionne si votre instance autorise l'authentification basique ; en cas d'erreur 401/403, donnez à l'utilisateur le rôle `snc_basic_auth_api_access`.
   - **Jeton OAuth2** : collez un jeton créé dans l'instance.
4. *2. Rechercher et importer depuis votre Knowledge Base* : cherchez des articles et importez-les comme cours.

---

## 8. Tout ce que fait l'application

- **Professeur** : **Commencer une leçon** ouvre le **tableau interactif** en plein écran ; le professeur explique pas à pas, avec des schémas synchronisés avec la voix, des exemples et de petites vérifications, et cite les pages du cours. Posez une question à tout moment (clavier ou micro) : il répond, puis reprend là où il s'était arrêté.
- **Chat avec la source / Chat avec l'IA** : réponses tirées du cours seulement, ou réponses générales.
- **Vue document** : affiche la page du cours à côté des explications ; un nouveau clic revient à la présentation normale.
- **Conversation** : dialogue à voix haute avec le professeur.
- **Quiz** : questions avec corrections et explications ; les réponses restent sur le serveur jusqu'à l'envoi.
- **Fiches** : révision espacée.
- **Résumé**, **Audio** (écouter un cours), **Notes**, **Carte mentale** (un plan d'étude de tout le cours), **Progression**.
- **Avatars** : Nova et Atlas, Aria et Léo (animés), photoréalistes, Temi (vidéo). **Thèmes** : Aurore boréale, OriginKit Academy, Emerald Studio, Nuit sombre, Bleu minuit, Jour/Papier ; fonds animés.
- **Français et anglais** partout (menu de langue en haut).
- **Vos données** : sur votre ordinateur dans `~/.professeur_ia/` (Windows : `C:\Users\<vous>\.professeur_ia\`), une base par profil. **Exporter ce profil** dans les Paramètres enregistre les données du profil en JSON.

---

## 9. Vérifications et tests (développeurs)
```powershell
.\.venv\Scripts\python.exe -m compileall -q app tests
node --check app\assets\study.js
pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m pytest -q
```
Certains tests ont besoin des voix Piper ou d'Ollama, et sont ignorés ou échouent quand ils ne sont pas installés.

### Archive de distribution
`.\build_release.ps1` crée un ZIP propre, sans `.venv`, bases de données, caches ni clés.

---

## 10. Dépannage
- **Port 8000 déjà utilisé :** `.\start.ps1 -Port 8080 -Semantic`.
- **Page ancienne après une mise à jour :** **Ctrl + F5**.
- **Scripts bloqués par PowerShell :** `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -Semantic`.
- **Pas de voix d'homme hors ligne :** installez Piper Pierre (section 2.4) ou Marc (section 6.1).
- **Le bouton « Tester » de DeepSeek échoue :** vérifiez la clé, puis votre solde sur [platform.deepseek.com](https://platform.deepseek.com/).
- **Journaux :** `%USERPROFILE%\.professeur_ia\professeur-ia.log` ou http://127.0.0.1:8000/diagnostics/logs.
