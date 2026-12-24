# Professeur IA Local

**[English](#english) · [Français](#français)**

---

## English

**Professeur IA Local** is an AI teacher that runs on your own computer. Give it a course (PDF, Word, Markdown, subtitles, audio, video, or a Microsoft, Google, AWS, CompTIA, NovaSavo, ServiceNow or Udemy course) and it teaches it to you on an interactive whiteboard, in French or English, with a voice, diagrams, examples, quizzes and flashcards. You can interrupt it with a question at any time, by keyboard or microphone, and it resumes where it stopped.

The app runs only on `http://127.0.0.1:8000`. Your courses, profiles and progress stay on your computer.

### What it does
- **Lessons on an interactive whiteboard**, step by step, with diagrams synchronised with the voice and citations of the course pages.
- **Questions at any time** (keyboard or microphone, transcribed locally with Whisper); the professor answers and resumes the lesson.
- **Student questionnaire** on first launch: first name, language, subjects, level, goal, time per day, way of learning, tone, avatar, and a male or female voice. The answers adapt *how* the professor teaches, never the facts of the course.
- **Profiles**: one database per student, with **New profile** and **Delete profile** (confirmation by typing the name; files are moved aside, not erased).
- **Study tools**: quizzes with corrections, spaced-repetition flashcards, summary, audio, notes, mind map (study plan of the whole course), progress, document view.
- **Training platforms**: Microsoft Learn, Google, AWS, CompTIA, Udemy, NovaSavo, ServiceNow, and the built-in **Azure Labo Practice** lab.
- **Voices**: Vivienne, Rémy, Emma and Andrew online (free, no key); Siwis, Pierre and Lessac offline (Piper); optional offline Marc, Claire and Kokoro Siwis.
- **Avatars** (Nova & Atlas, Aria & Léo, photorealistic, Temi) and six themes.

### Requirements
- Windows 10/11 64-bit (tested on Windows 11), macOS 12+ or Linux.
- Python 3.11 or 3.12 (64-bit) — the Windows installer can install it.
- Microsoft Edge or Google Chrome.
- **Recommended: a DeepSeek API key** for the best teaching quality. DeepSeek is **paid per use** from a prepaid balance: create an account and a key at **[platform.deepseek.com](https://platform.deepseek.com/)** ([API keys page](https://platform.deepseek.com/api_keys), [pricing](https://api-docs.deepseek.com/quick_start/pricing)). With DeepSeek, the student's question, the relevant course passages and the useful part of the conversation are sent to DeepSeek, after the app asks for permission.
- **Without any key**, the app still works fully on your computer with **[Ollama](https://ollama.com/download)** (free, local AI; 16 GB of RAM recommended).

### Install (Windows)
1. Download this repository (green **Code** button → **Download ZIP**) or `git clone https://github.com/styxone/professeur-ia-local.git`.
2. Double-click **`INSTALLER_PROFESSEUR_IA.bat`**.
3. Start with **`LANCER_PROFESSEUR_IA.bat`** or the **Professeur IA** desktop shortcut. The browser opens http://127.0.0.1:8000.
4. Add your DeepSeek key: **⚙️ Settings and data → API Providers & Keys → DeepSeek API → Save → Test**, then choose **Online AI → DeepSeek** (or **Mode A — Automatic hybrid**).

macOS, Linux, manual installation, every API key (DeepSeek, Groq, Gemini, Qwen, Mistral, OpenAI, ElevenLabs), the offline voices, and how to create accounts on each training platform (including ServiceNow): **[INSTALL.md](./INSTALL.md)**.

### Other AI and voice services (optional)
| Service | Get a key | Cost |
| :--- | :--- | :--- |
| Groq | [console.groq.com/keys](https://console.groq.com/keys) | Free plan with limits |
| Google Gemini | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | Free tier with limits |
| Qwen (Alibaba Cloud) | [Model Studio API keys](https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/api-key) | Pay as you go |
| Mistral | [console.mistral.ai/api-keys](https://console.mistral.ai/api-keys) | See Mistral |
| OpenAI voices | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) | Paid |
| ElevenLabs voices | [elevenlabs.io API keys](https://elevenlabs.io/app/settings/api-keys) | See ElevenLabs |

### Privacy
- Keys are encrypted on Windows with DPAPI for your Windows user (`%LOCALAPPDATA%\ProfesseurIA\credentials\`), never stored in the project folder.
- Data is stored in `~/.professeur_ia/`. In **Mode B — Local only**, nothing leaves your computer.

### Status
This is a development version. Automated tests pass on the development PC; full human validation (long lessons, many microphone interruptions, scoring by teachers) is still to be done.

---

## Français

**Professeur IA Local** est un professeur IA qui fonctionne sur votre ordinateur. Donnez-lui un cours (PDF, Word, Markdown, sous-titres, audio, vidéo, ou un cours Microsoft, Google, AWS, CompTIA, NovaSavo, ServiceNow ou Udemy) et il vous l'enseigne sur un tableau interactif, en français ou en anglais, avec une voix, des schémas, des exemples, des quiz et des fiches. Vous pouvez l'interrompre par une question à tout moment, au clavier ou au micro, et il reprend là où il s'était arrêté.

L'application fonctionne seulement sur `http://127.0.0.1:8000`. Vos cours, profils et progrès restent sur votre ordinateur.

### Ce qu'elle fait
- **Leçons sur un tableau interactif**, pas à pas, avec des schémas synchronisés avec la voix et les pages du cours citées.
- **Questions à tout moment** (clavier ou micro, transcrit sur votre ordinateur avec Whisper) ; le professeur répond puis reprend la leçon.
- **Questionnaire de l'élève** au premier lancement : prénom, langue, sujets, niveau, objectif, temps par jour, façon d'apprendre, ton, avatar, et une voix d'homme ou de femme. Les réponses adaptent *la manière* d'enseigner, jamais les faits du cours.
- **Profils** : une base de données par élève, avec **Nouveau profil** et **Supprimer le profil** (confirmation en écrivant le nom ; les fichiers sont mis de côté, pas effacés).
- **Outils d'étude** : quiz corrigés, fiches de révision espacée, résumé, audio, notes, carte mentale (plan d'étude de tout le cours), progression, vue document.
- **Plateformes de formation** : Microsoft Learn, Google, AWS, CompTIA, Udemy, NovaSavo, ServiceNow, et le laboratoire intégré **Azure Labo Practice**.
- **Voix** : Vivienne, Rémy, Emma et Andrew en ligne (gratuites, sans clé) ; Siwis, Pierre et Lessac hors ligne (Piper) ; Marc, Claire et Siwis Kokoro hors ligne en option.
- **Avatars** (Nova et Atlas, Aria et Léo, photoréalistes, Temi) et six thèmes.

### Prérequis
- Windows 10/11 64 bits (testé sous Windows 11), macOS 12+ ou Linux.
- Python 3.11 ou 3.12 (64 bits) — l'installateur Windows peut l'installer.
- Microsoft Edge ou Google Chrome.
- **Recommandé : une clé API DeepSeek** pour la meilleure qualité d'enseignement. DeepSeek est **payant à l'usage** sur un solde prépayé : créez un compte et une clé sur **[platform.deepseek.com](https://platform.deepseek.com/)** ([page des clés API](https://platform.deepseek.com/api_keys), [tarifs](https://api-docs.deepseek.com/quick_start/pricing)). Avec DeepSeek, la question de l'élève, les passages utiles du cours et la partie utile de la conversation sont envoyés à DeepSeek, après que l'application a demandé la permission.
- **Sans aucune clé**, l'application fonctionne entièrement sur votre ordinateur avec **[Ollama](https://ollama.com/download)** (IA locale gratuite ; 16 Go de mémoire vive conseillés).

### Installation (Windows)
1. Téléchargez ce dépôt (bouton vert **Code** → **Download ZIP**) ou `git clone https://github.com/styxone/professeur-ia-local.git`.
2. Double-cliquez sur **`INSTALLER_PROFESSEUR_IA.bat`**.
3. Démarrez avec **`LANCER_PROFESSEUR_IA.bat`** ou le raccourci **Professeur IA** du bureau. Le navigateur ouvre http://127.0.0.1:8000.
4. Ajoutez votre clé DeepSeek : **⚙️ Paramètres et données → Fournisseurs et clés API → DeepSeek API → Enregistrer → Tester**, puis choisissez **IA en ligne → DeepSeek** (ou **Mode A — Hybride automatique**).

macOS, Linux, installation manuelle, toutes les clés API (DeepSeek, Groq, Gemini, Qwen, Mistral, OpenAI, ElevenLabs), les voix hors ligne, et la création de compte sur chaque plateforme de formation (dont ServiceNow) : **[GUIDE_INSTALLATION_ET_COMPILATION.md](./GUIDE_INSTALLATION_ET_COMPILATION.md)**.

### Autres services d'IA et de voix (facultatifs)
| Service | Obtenir une clé | Coût |
| :--- | :--- | :--- |
| Groq | [console.groq.com/keys](https://console.groq.com/keys) | Offre gratuite avec limites |
| Google Gemini | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | Niveau gratuit avec limites |
| Qwen (Alibaba Cloud) | [Clés API Model Studio](https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/api-key) | Paiement à l'usage |
| Mistral | [console.mistral.ai/api-keys](https://console.mistral.ai/api-keys) | Voir Mistral |
| Voix OpenAI | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) | Payant |
| Voix ElevenLabs | [Clés API ElevenLabs](https://elevenlabs.io/app/settings/api-keys) | Voir ElevenLabs |

### Confidentialité
- Sous Windows, les clés sont chiffrées avec DPAPI pour votre utilisateur Windows (`%LOCALAPPDATA%\ProfesseurIA\credentials\`), jamais dans le dossier du projet.
- Les données sont dans `~/.professeur_ia/`. En **Mode B — Local uniquement**, rien ne quitte votre ordinateur.

### État
Version en développement. Les tests automatiques passent sur le PC de développement ; la validation humaine complète (longues leçons, nombreuses interruptions au micro, notation par des enseignants) reste à faire.

---

Licence : voir [LICENSE](./LICENSE). Validation : [VALIDATION.md](./VALIDATION.md).
