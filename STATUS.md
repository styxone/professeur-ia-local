# Journal de reprise de Professeur IA local

## Tableau interactif SVG

Le panneau Tableau interactif charge le moteur SVG et son adaptateur vocal depuis la navigation principale. Le fond blanc et les libellés noirs sont aussi intégrés au SVG exporté. Le stylo démarre en noir. Les schémas se retrouvent dans l’historique par profil et par document.

Dans une copie isolée sous Windows, `python -m pytest -q` a donné 63 réussites et 8 tests conditionnels ignorés. Avec `PLAYWRIGHT_BROWSER=msedge`, `python -m pytest tests/test_interactive_board.py -q` a donné 2 réussites. La recette couvre le dessin progressif, la pause, les commandes, le tracé manuel, l’export SVG, la restauration après rechargement et la largeur mobile. La synthèse et la transcription sont simulées pour ce test. La qualité sonore avec le matériel de l’utilisateur reste à évaluer.

## Point de départ

Le code livré reprend l’archive v0.4 et son schéma de données. Les 14 tests d’origine ont été exécutés sous Windows dans un environnement virtuel, sur une base isolée. Résultat · 14 réussites en 1,84 s. Python 3.11.6 et pytest 9.2.0 ont servi à la validation.

Le périmètre s’appuie sur les démonstrations publiques de tutorat, révision, quiz, fiches, podcasts, transcription et suivi de Graspr. Le mandat fixe le périmètre du projet local. [Démonstration publique](https://graspr.ai/)

## Avancement par étape

| Étape | Changements intégrés | Vérifications |
| --- | --- | --- |
| 0.5 | Professeur avec sessions persistantes, niveaux, plan de leçon, synthèse, questions de compréhension, ouvertures de sources et quiz persistants | Tests d’API de persistance, isolement, corrigé absent avant remise, rejet des citations invalides et idempotence de remise. Essais réels sur un cours de sciences |
| 0.6 | Micro navigateur, Whisper mis en cache, voix Windows WinRT/SAPI, lecture segmentée, arrêt, répétition et choix oral au quiz | Edge avec microphone simulé et réponse de synthèse simulée. WAV français produit par Windows et transcrit par Whisper depuis le cache local |
| 0.7 | Examens, fiches planifiées, historique, pages à réviser et scores | Horaires de révision et double remise testés. Priorité de révision vérifiée après une réponse incorrecte |
| 0.8 | PDF texte et scannés, DOCX, import audio/vidéo, extraits horodatés, index sémantique, scripts de cours et de podcast, liens HTTPS autorisés | OCR réel sur un PDF image. Transcription réelle de WAV français et anglais et d’une vidéo MP4 générée. Import DOCX de test et requête HTTPS réelle vers une page publique de l’IANA. Index Ollama réel et recherche vectorielle simulée sur un synonyme |
| 0.9 | Bibliothèque responsive français/anglais, paramètres, profils, export et suppression | Edge desktop et largeur 390 px. Cloisonnement des bases, export et suppression exercés. Envoi distant simulé avec et sans consentement |
| 1.0 RC | Scripts PowerShell, migration et sauvegarde SQLite, restrictions d’hôte et d’origine, tailles bornées, téléchargement initial et documentation | Installation avec les options voix, OCR et sémantique dans une copie isolée. Démarrage testé via `/health` et `/settings` sur la boucle locale. Migration testée sur une base v0.4 de référence |

## Écarts observés et corrections

- Un premier essai Ollama a retourné une structure de quiz invalide. La génération impose désormais un schéma JSON et conserve les questions validées d’un essai à l’autre.
- Un corrigé généré a initialement associé la rotation terrestre à « 48 heures » malgré une explication indiquant « 24 heures ». Le modèle fournit désormais le texte de la réponse. Le serveur l’associe à la page et à l’explication, puis construit l’index après mélange des choix.
- Les premiers exemples de leçon du modèle ont révélé des erreurs factuelles ou des formulations trompeuses. Le tuteur sépare maintenant l’explication de la question de vérification. Une sortie de recette reliait encore à tort la révolution de la Terre à la cause de sa rotation. La réussite des tests d’intégration ne valide pas la qualité pédagogique des réponses.
- Le premier lancement de l’installateur dans Windows PowerShell a révélé un problème de passage des guillemets lors de l’initialisation Whisper. Le passage des paramètres par arguments a corrigé l’échec.

## Dernière exécution sous Windows

- Résultat de la suite complète · **29 tests réussis en 132,15 s**, sans test ignoré. Commande `python -m pytest -q -s -p no:cacheprovider` avec Edge et les composants réels activés selon le README. Windows 25H2, build 26200.9974, Edge 158.0.4370.45, Python 3.11.6 et GPU GTX 1070.
- Ollama `llama3.2:3b` a servi à la leçon, au suivi de session, au quiz, à l’examen de huit questions, aux fiches et au script de podcast. Le quiz a pris 11,94 s et l’examen 42,83 s sur ce support. L’index a utilisé `embeddinggemma`.
- Le WAV Windows et la transcription Whisper depuis le cache ont été vérifiés en français et en anglais. Une vidéo MP4 de test a également été importée et transcrite. Le test OCR a retrouvé le texte d’une page PDF image.
- Mesure sur un PDF synthétique de 120 pages et 127 814 caractères · import en 0,47 s, indexation de 120 passages en 6,45 s et recherche avec génération en 2,78 s. La réponse a inclus la dernière page dans ses sources. Ces temps décrivent cet essai et ce matériel.
- L’import HTTPS et la présence de l’URL dans l’export ont été vérifiés avec une page publique. Les vérifications TLS sont restées actives. [Page de test de l’IANA](https://www.iana.org/domains/reserved)
## Recette finale

La validation humaine sur microphone physique, avec Internet déconnecté et sur plusieurs matières reste à faire. La recette doit aussi couvrir des supports réels plus variés et un service distant configuré pour valider ce parcours facultatif. Utiliser le [protocole de recette](VALIDATION.md) avant de publier la version 1.0 finale.


### Voix Piper

Tom et Siwis installés et vérifiés par génération WAV. Tom répond sur le serveur local. Suite de base après intégration · 24 tests réussis, 5 essais facultatifs ignorés.

Lecture des podcasts en un seul flux WAV et marge avant écrêtage pour Piper. Deux voix vérifiées avec génération WAV après changement.

### Visuels pédagogiques

Schémas, frises et graphiques intégrés à l’historique. Schéma Azure généré avec Ollama réel. Affichage et ouverture d’un élément testés dans Edge. Suite · 26 réussites, 4 essais facultatifs ignorés.

La demande de visuel attend la fin d’une leçon déjà lancée et le nouveau visuel défile dans la zone visible. Suite Edge et API · 26 tests réussis, 4 essais facultatifs ignorés.

### Thème futuriste

Interface nuit, boutons avec dégradé, onglets contrastés et accent cyan pour les visuels. Vérifiée dans Edge sur ordinateur et à largeur mobile. Suite · 26 réussites et 4 essais facultatifs ignorés.

Navigation verticale à droite en grand écran, salle d’étude au centre et bibliothèque à gauche. Position des trois colonnes et adaptation mobile vérifiées dans Edge.

Leçon débutant lancée après import PDF. Edge vérifie le niveau débutant, le visuel et la reprise de la conversation après rechargement. Suite · 26 réussites, 4 essais facultatifs ignorés.

La lecture retire les marqueurs Markdown de titre et de mise en valeur, tout en conservant les mots. Edge vérifie le texte réellement envoyé à la synthèse.

La lecture des réponses du professeur est à 90 % de sa vitesse initiale. Edge vérifie la vitesse réellement appliquée au lecteur.

Lecture professeur découpée par phrases, vitesse réglée dans Piper ou Windows plutôt que par le navigateur. Durée supérieure vérifiée sur les WAV de Tom et Claude, et réponse WAV vérifiée sur le serveur.

Vue document avec aperçu PDF, navigation, recherche, zoom, téléchargement et minuteur. Isolation des fichiers par profil et rendu de page vérifiés. Suite Edge et API · 27 réussites, 4 essais facultatifs ignorés.

Illustration pédagogique locale en PNG, avec page source et persistance dans la conversation. Edge vérifie le rendu et le fichier téléchargé. Suite · 27 tests réussis.

Conversation vocale locale par tours automatiques avec détection de pause et suivi des pages citées. Edge vérifie l’enchaînement avec un microphone simulé. Suite · 27 tests réussis, 4 essais facultatifs ignorés.

Onglets Résumé (illustration facultative) et Carte mentale (branches repliables avec page source). Edge vérifie l’affichage et la conservation. Résumé et carte Azure réussis avec Ollama réel. Suite · 27 réussites, 4 essais facultatifs ignorés.

Carte mentale redessinée autour du sujet central, avec zoom, zone défilante et vue agrandie. Branche repliable et commandes vérifiées sous Edge.

Carte mentale centrée avec branches à gauche et à droite, déplacement par glisser, zoom et tout déplier/replier. Disposition et commandes vérifiées dans Edge · 27 tests réussis.

Carte mentale · zoom de 50 à 150 %, icônes Agrandir et Réduire. Parcours Edge vérifié, 27 tests réussis.

Icônes thématiques sur les branches de carte mentale et points lumineux au centre, vérifiés dans Edge.

Agrandissement des illustrations dans une visionneuse intégrée. Ouverture depuis le résumé, retour et téléchargement PNG vérifiés dans Edge.

Lecture audio des résumés avec la voix locale et bouton d’arrêt. Envoi du texte à la synthèse et arrêt vérifiés dans Edge.

Résumé lu en continu jusqu’à la limite de synthèse, avec débit ralenti et citations de page conservées seulement à l’écran. Requête vérifiée dans Edge.

Le résumé affiche la préparation audio, puis son lecteur. Si le navigateur bloque le démarrage automatique, Lecture reste disponible. Parcours Edge vérifié.

## Voix française Estelle

- Pocket TTS utilise un environnement séparé et un cache local en mode hors ligne. La voix est sélectionnable en français. Le réglage de vitesse est appliqué dans le lecteur pour Estelle.
- Serveur Windows relancé sur le port 8000. La liste des voix contient Estelle et le service de synthèse a produit un WAV mono valide de 5,44 secondes à 24 kHz. Suite pytest standard sur la copie installée · 27 réussites, 5 essais optionnels ignorés. Syntaxe JavaScript vérifiée avec Node. L’écoute dans le navigateur et la conversation avec microphone physique restent à vérifier.

- Lecture d’Estelle réglée à 85 % du débit natif dans le navigateur. La page et le script mis à jour sont servis sur le port 8000. Syntaxe JavaScript vérifiée, 27 tests réussis et 5 essais optionnels ignorés. L’appréciation du débit reste à confirmer à l’écoute.

## Voix Supertonic M2 et M4

- Supertonic 3 local. Les deux voix figurent dans les réglages français et anglais aux côtés des voix existantes.
- Serveur Windows relancé sur le port 8000. Les quatre combinaisons voix et langue ont produit des WAV mono valides à 44,1 kHz via le serveur avec le téléchargement désactivé. Suite standard · 28 réussites, 5 essais optionnels ignorés, dont la recette navigateur et micro.

## Import Microsoft Learn

- Bibliothèque par lien, texte et sommaire conservés localement, préférence de langue, repli vers l’anglais et lien officiel par unité.
- Essai réseau en base isolée · 8 unités dans le module Azure Cloud Computing et 22 unités dans le parcours Azure Cloud Concepts. Texte français et lecture par unité vérifiés. Suite Windows avec Edge · 30 réussites, 4 tests optionnels ignorés. Interface et validation du consentement vérifiées sur le serveur redémarré sur le port 8000.

## Schémas d’architecture

- Le bouton Illustration utilise la page ou l’unité affichée. Les diagrammes prennent en charge les icônes et des flèches libellées. L’agrandissement et l’export PNG sont disponibles.
- Qwen3 8B local a produit un diagramme Azure Cloud Shell avec 5 composants et 4 liens à partir d’un court texte d’essai. Rendu PNG vérifié dans Edge. Suite Windows avec Edge · 30 réussites, 4 essais optionnels ignorés. Le contenu généré dépend du modèle et de la source.

- Correctif visuel : les deux commandes ciblent la page affichée. Le repli montre des extraits de cette page si elle contient au moins deux phrases exploitables. Déployé sur le serveur local. 30 tests réussis avec Edge, 4 essais optionnels ignorés. Cas de repli vérifié séparément.

- Explication visuelle : cartes avec pictogrammes et titres, un panneau de détail à la sélection et lien vers la source de la carte. Le modèle reçoit une consigne de vulgarisation. Serveur mis à jour et scénario Edge vérifié (sélection et changement du contenu) · 30 réussites, 4 essais optionnels ignorés. Le test navigateur utilise une réponse du modèle simulée.

- Agrandissement des cartes dans une fenêtre interactive. Edge a vérifié la reprise de la carte sélectionnée, le changement de carte, la fermeture par Échap et le retour au panneau initial. Suite · 30 réussites, 4 tests optionnels ignorés.

- Les titres des cartes et des diagrammes déterminent des pictogrammes pour l’authentification, la sécurité, la flexibilité et la ligne de commande. Correspondances françaises et anglaises vérifiées avec Node, script servi sur le port 8000, suite Edge · 30 réussites, 4 essais optionnels ignorés.

- Cartes illustrées avec 58 pictogrammes Lucide stockés localement, choisis selon le titre français ou anglais, avec repli générique. Licence incluse. Rendu SVG et choix sur six notions de plusieurs matières vérifiés dans Edge · 30 réussites, 4 essais optionnels ignorés.

- Conversation vocale : le micro écoute pendant la réponse avec annulation d’écho demandée au navigateur. Une relance détectée interrompt la lecture et passe à la transcription. Les réponses vocales visent un échange court et direct. Serveur relancé, 30 tests Edge réussis, 4 essais optionnels ignorés. Interruption et deuxième demande vérifiées avec un micro simulé. Le comportement avec un micro physique et le retour des haut-parleurs reste à vérifier.

- Conversation : synthèse de la première phrase en priorité et préparation de la suite pendant la lecture. Indication de préparation avant le démarrage du son. Découpage vérifié avec Node, mise à jour servie, 30 tests réussis avec Edge et 4 essais optionnels ignorés. Le délai de 50 à 60 secondes signalé n’a pas été reproduit.

- Régression de lecture vocale : une réponse de conversation est synthétisée en un seul WAV. Le micro reprend après la lecture ou après « Interrompre et parler », pour éviter les interruptions liées à l’écho. Parcours Edge avec signal simulé · 30 réussites, 4 essais optionnels ignorés. Réponse de trois phrases synthétisée en 0,67 s avec la voix par défaut sur le serveur. Le délai long rapporté reste non reproduit.

- Onglet Conversation après Professeur, avec bouton micro, préparation à deux étapes et échanges écrits ou oraux. Une courte génération locale vérifie Ollama avant ouverture du micro. Les relances demandant une reformulation invitent à changer d’exemple ou de vocabulaire. Vérification Ollama réelle positive après redémarrage, et suite Edge avec micro simulé · 30 réussites, 4 essais optionnels ignorés. La qualité des échanges reste à évaluer avec le micro physique.

- Démarrage audio en conversation : la demande de synthèse part dès la réponse du tuteur, en parallèle du rafraîchissement de l’historique. Réponse toujours synthétisée d’un seul tenant. Edge a reçu le WAV alors que le rafraîchissement était bloqué volontairement. Mise à jour servie, 30 tests réussis et 4 tests optionnels ignorés. Le délai perçu avec le micro physique reste à mesurer.

- Conversation : réponse directe demandée au modèle et filtre limité aux reprises de question en première phrase. Serveur relancé, 30 tests standard réussis et 5 ignorés. Deux réponses locales de Llama ont commencé directement par le contenu. Dans cet essai, la demande de reformulation a toutefois reçu la même explication.

- Gemini Flash-Lite et Mistral Small facultatifs, avec consentement par action. Gemini Live avec consentement audio par conversation, diffusion des blocs PCM au navigateur à chaque tour. Ollama par défaut. Serveur redémarré et options visibles, clés absentes sur le serveur. 34 tests réussis avec Edge, 4 essais optionnels ignorés. Transports en ligne et microphone simulés dans les tests, connexion réelle et latence non vérifiées.

- Choix du moteur d’étude par profil et lecture Gemini TTS pour les réponses, résumés et scripts. Consentement distinct pour la génération et la lecture. 35 tests réussis avec Edge, 4 essais optionnels ignorés. TTS et consentement vérifiés avec réponse simulée. Le serveur antérieur garde la clé en mémoire jusqu’au redémarrage par saisie masquée.

- Après la saisie masquée, le serveur a confirmé la lecture Gemini. Essai réel avec une phrase générique en français : WAV valide à 24 kHz, durée audio 3,57 s, temps de réponse HTTP 2,36 s.

- Recherche Web facultative. Requête réelle Wikipédia sur Azure Cloud Shell avec quatre sources et explication Ollama. Google Search avec Gemini derrière une activation explicite, car le modèle configuré peut être facturé. Consentement et citations Google vérifiés avec transport simulé. 37 tests réussis dans la suite avec Edge, 4 essais optionnels ignorés. Redémarrage avec la clé masquée requis pour activer la nouvelle route sur l’installation.

- Clé Gemini dans les paramètres et bouton Appliquer. Les tests ont vérifié le chiffrement DPAPI avec une valeur fictive, l’isolation des profils, la non-divulgation de la clé et le parcours d’interface Edge. 38 réussites et 4 essais optionnels ignorés.

- Validation du champ Gemini élargie aux clés à ponctuation sur une seule ligne. Stockage DPAPI vérifié avec une clé fictive contenant cette ponctuation. 37 tests réussis, 5 ignorés. Le serveur a été redémarré et renvoie le nouveau message en cas de format incorrect.

- Commencer une leçon demande une première explication simple et lance la lecture même si la case de lecture générale est décochée. Edge a confirmé le démarrage audio effectif. 38 tests réussis, 4 ignorés. Mise à jour servie par le serveur local.

- Parcours de leçon avec un mini-quiz de trois questions par chapitre après la lecture. Utilise les signets de premier niveau du PDF, les unités publiques Microsoft Learn, ou des sections de cinq pages sans signets. Le score rejoint la progression. 38 tests avec Edge réussis, 4 ignorés. Serveur relancé, découpage du PDF actif vérifié.

- Un clic sur Commencer une leçon pendant l’import ou l’analyse est mis en attente. Edge a vérifié la demande pendant une tâche, le démarrage vocal et le mini-quiz. Mise à jour servie, 38 tests réussis et 4 ignorés.

- Consentements Gemini distincts pour la génération et la lecture, mémorisés par profil de navigateur après Appliquer. L’option microphone Live et la recherche Web conservent leurs autorisations distinctes. Edge a vérifié la persistance et l’absence d’invites, 38 tests réussis, 4 ignorés. Mise à jour servie.

- Le parcours commence à la page choisie dans le lecteur. Depuis la couverture, les signets Introduction ou Avant-propos peuvent déterminer le départ. Le mini-quiz du premier chapitre utilise l’intervalle à partir de la page choisie. 38 tests réussis avec Edge, 4 ignorés, mise à jour servie.

## Suivi du cours en conversation
- La lecture page par page démarre sur la page sélectionnée et passe à la suivante après la fin de la lecture. Le suivi est interruptible. Le dernier échange devient visible dans Professeur et Conversation.
- Gemini Live reçoit la page affichée pour les questions vocales. Le suivi page par page utilise les moteurs configurés pour le cours et la lecture.
- Vérification dans Edge et suite pytest : 38 réussites, 4 tests ignorés. Le serveur local a été relancé et expose le paramètre de page de Gemini Live. Les essais navigateur simulent les services et l’audio.

## Quiz par chapitre
- Dans Quiz, le sélecteur reprend les chapitres du support et lance trois questions sur la partie choisie. Le bouton du chapitre suivant apparaît après correction. Le quiz général reste disponible.
- La suite locale passe avec 38 réussites et 4 tests ignorés, dont le parcours Edge avec chapitres simulés. Le serveur local sert la nouvelle interface. Les quiz restent dans l’historique et le rattachement du parcours aux chapitres vaut pour la session ouverte.

## Refonte visuelle futuriste (Neural Studio)
- Refonte complète de `app/index.html`, `app/assets/study.css` et `app/assets/study.js` (100 % hors ligne, sans dépendance externe) : verre dépoli avec halo interactif au curseur, en-tête holographique avec anneaux orbitaux animés, barre supérieure HUD avec indicateur dynamique du moteur IA et sélecteur de 3 thèmes futuristes persistants (Cyber Néon, Aurore Quantum, Plasma Nova), navigation enrichie d’icônes SVG locales (`course-icons.svg`), zone d’import glisser-déposer lumineuse, console vocale réacteur avec barres acoustiques animées, et cartes de quiz/progression modernisées.
- Copie installée (`outputs/professeur-ia-local-1.0-rc1/professeur-ia-local`) synchronisée et servie immédiatement sur `http://127.0.0.1:8000`.
- Vérification complète avec Edge (`PLAYWRIGHT_BROWSER=msedge`, `work/venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`) : **38 réussites, 4 tests optionnels ignorés**, zéro erreur console et rendu vérifié visuellement sur les 3 thèmes et l’onglet Conversation.

## Optimisation conversation vocale Ollama (streaming + latence GPU)
- Causes racines mesurées sur GTX 1070 : `num_ctx: 12288` provoquait un chargement long (26,9 s sur `qwen3:8b`, 16,3 s sur `llama3.2:3b`), le mode réflexion par défaut de `qwen3:8b` consommait ~9,5 s+ par réponse, la génération non-streaming attendait la réponse entière, et la synthèse complète en un seul bloc (surtout avec Pocket TTS Estelle à ~8,5 s/phrase) cumulait jusqu'à 40–60 s d'attente.
- Correctifs appliqués (`app/model.py`, `app/core.py`, `app/learning.py`, `app/media.py`, `app/assets/study.js`) : `num_ctx` adaptatif (4096 par défaut, 8192 sur très longs prompts), `think: false` par défaut (activable via `OLLAMA_THINK=1`), `keep_alive: 20m`, préchauffage Ollama + Whisper dans `/study/tutor/ready`, transcription rapide (`beam_size=2` + `initial_prompt` vocal), détection de fin de parole abaissée à 750 ms, streaming NDJSON (1re phrase immédiate puis regroupement fluide >= 380 car. pour éviter les coupures audio), `num_predict: 420` + `repeat_penalty: 1.18` sans `seed` fixe en conversation, consignes anti-boucle pour les relances (« continue », « développe ») et fusion page courante + recherche RAG sur tout le cours.

## Mise à niveau Whisper Large v3 Turbo (GPU CUDA) + Gemma 3 4B
- Téléchargement local de `mobiuslabsgmbh/faster-whisper-large-v3-turbo` (`turbo`) depuis Hugging Face et de `gemma3:4b` dans Ollama.
- `app/media.py` : sélection automatique de `turbo` quand disponible dans le cache Hugging Face, exécution CUDA `int8` sur GTX 1070 avec repli automatique CPU `int8` en cas d’erreur runtime, et amorçage lexical (`initial_prompt`) enrichi par le titre et le début du support de cours transmis par `/transcribe` (`app/main.py`, `app/assets/study.js`).
- `app/model.py` & `app/learning.py` : sélection automatique par défaut de `gemma3:4b` (puis `qwen3:8b`, puis `llama3.2:3b`) si installé, et consigne explicite d’interprétation contextuelle des erreurs phonétiques dans le thème du cours.

## Séparation IA locale / IA en ligne et correctif audio Gemini TTS 429
- Diagnostic audio : `Gemini TTS` renvoyait `HTTP 429` (quota atteint) alors que toutes les voix locales (`Piper Siwis`, `Piper Tom`, Windows) fonctionnaient en `HTTP 200`.
- `app/index.html`, `app/assets/study.css`, `app/assets/study.js`, `app/library.py` : séparation nette dans *Paramètres et données* avec sélecteur exclusif **IA locale / IA en ligne**, ligne de séparation lumineuse, badges Actif/Désactivé, désactivation automatique de l’autre mode lors du basculement, affichage explicite `Modèle par défaut (gemma3:4b)` (migration unique depuis `llama3.2:3b`), voyant HUD `Local · gemma3:4b`, et repli automatique sur la voix locale si Gemini TTS échoue (429/503).

## Fluidité conversationnelle et recherche Web (Wikipédia) pour l’IA locale
- `app/assets/study.js` & `app/learning.py` : suppression des marqueurs `[Page N]` et `[Web: ...]` dans le texte lu à voix haute (tout en gardant les citations cliquables à l’écran), regroupement fluide en 2 blocs audio maximum (1re phrase >= 45 car. puis suite continue) pour supprimer les coupures entre phrases, détection de silence ramenée à 600 ms et `cpu_threads=8` / `beam_size=1` sur `Whisper small` (`app/media.py`).
- `app/web_study.py`, `app/learning.py`, `app/index.html`, `app/assets/study.js` : case opt-in explicite dans *Conversation* permettant à l’IA locale (`gemma3:4b`) de consulter automatiquement Wikipédia (question seule, sans fuite du cours) lorsqu’une question sort du support de cours, avec affichage des badges de sources Web cliquables. Test unitaire dédié ajouté dans `tests/test_web_study.py`.

## Vue focalisée par échange (Précédent / Suivant) et démarrage audio 1re phrase
- `app/index.html`, `app/assets/study.css`, `app/assets/study.js` : affichage d’un seul échange à la fois par défaut dans *Professeur* et *Conversation* (pour éviter un long fil vertical) avec barre de navigation `◀ Précédent` / `Échange X / N` / `Suivant ▶` et bascule `Tout voir`.
- `app/assets/study.js` & `app/media.py` : 1er bloc audio de `speechClips` réduit à la première phrase complète (`>= 45` car.) pour un démarrage immédiat en mode Leçon et suivi page par page, tri des voix Piper rapides en tête de liste et indication de vitesse à côté de chaque voix dans les paramètres.

## Moteur d’illustrations pédagogiques HD et carte mentale visuelle
- `app/assets/study.js`, `app/assets/study.css`, `app/learning.py` : refonte complète de `drawArchitecture`, `drawChartIllustration` et ajout de `drawIllustratedMindmap` (canvas HD 1400 px en thème Neural Studio avec illustrations vectorielles colorées multi-couches pour cloud, serveurs, stockage, réseau, sécurité, terminal, utilisateur et flux, courbes de Bézier lumineuses, badges numérotés et export PNG direct dans *Carte mentale*).
- Déclenchement automatique des cartes illustrées sur les demandes *« dessine »*, *« image »*, *« carte »*, *« map »*, *« infographie »* et *« illustre »*.

## Illustrations fiabilisées dans Résumé et cours continu mains libres
- `app/learning.py` : schéma JSON structuré strict imposé à Ollama pour `lesson_visual` (y compris *Résumé + Inclure une illustration*) avec pages bornées aux extraits et repli de secours sur les extraits en mode `summary` — élimine le message *« Aucune illustration adaptée trouvée »*.
- `app/assets/study.js` & `app/media.py` : cours continu mains libres dans *Conversation* (après chaque page expliquée, fenêtre d’écoute de 2,2 s : silence ou *« non » / « continue »* enchaîne automatiquement la page suivante, une vraie question est traitée puis le cours reprend, *« stop / pause »* met en pause) et `without_timestamps=True` sur Whisper vocal pour réduire encore la latence.

## Catalogue Formation Microsoft Learn (100 % gratuit en français)
- `app/learn_import.py` & `app/library.py` : intégration de l’API officielle Microsoft Learn Catalog (`https://learn.microsoft.com/api/catalog/?locale=fr-fr&type=learningPaths,modules,products,roles,levels`) via `GET /learn/catalog` avec cache disque local (`mslearn_catalog_fr-fr.json`, TTL 24 h + repli hors ligne automatique), recherche insensible aux accents, filtres par type (parcours / modules), produit, niveau et rôle, vue des modules d’un parcours et détection des cours déjà importés dans le profil actif.
- `app/index.html`, `app/assets/study.css`, `app/assets/study.js`, `app/assets/course-icons.svg` : nouveau bouton/onglet **Formation Microsoft** (dans la navigation et la barre latérale), puces thématiques rapides (Azure, IA & Copilot, Microsoft 365, Power Platform, .NET, GitHub, Sécurité, Python), cartes détaillées et import en un clic vers *Professeur IA* en français.
- Validation : tests unitaires et parcours navigateur Edge (`tests/test_learn_import.py`, `tests/test_browser.py`) — **42 réussites, 4 tests optionnels ignorés** en 35,93 s.

## Refonte visuelle complète Emerald Studio & Suite pédagogique avancée
- **Design futuriste sombre vert émeraude & citron vert** (`app/assets/study.css`, `app/index.html`) : remplacement intégral de la palette, boutons capsules lumineux citron vert / verre émeraude, interface malléable avec barre latérale repliable (`#toggleSidebar`) et mode Vue large (`#toggleWideMode`).
- **Chat « Avec la source » / « Avec l’IA »** (`app/learning.py`, `app/assets/study.js`) : sélecteur segmenté dans *Professeur* permettant soit de rester strictement ancré dans le cours (`source_mode="source"`), soit de dialoguer librement avec l’IA (`source_mode="ai"`).
- **Onglet Notes complet** (`POST /study/notes`, `DELETE /study/{id}/notes/{key}`, `POST /study/{id}/notes/{key}/to-cards`) : éditeur de notes par document, 5 modèles en un clic (*Fiche de cours*, *Préparation d’examen*, *Compte rendu de TP*, *Lecture d’article*, *Méthode Cornell*), export Markdown et conversion automatique des notes en cartes de révision espacée.
- **Résumé structuré** : indicateur animé en 4 étapes + encart *« Le saviez-vous ? »* pendant la génération, vue **Table des matières** en accordéon avec badges de citations cliquables `[1]` `[2]`, bascule **Résumé détaillé** et historique des résumés précédents.
- **Podcast avancé** (`POST /study/podcasts`) : choix de durée (*Court ~3 min*, *Moyen ~7 min*, *Long ~12 min*) et sélection par cases à cocher des chapitres du support.
- **Cartes mémoire enrichies & Figures du PDF (Cartes à masques)** (`POST /study/cards/manual`, `DELETE /study/{id}/cards/{key}`, `GET /documents/{id}/figures`, `GET /documents/{id}/figures/{index}`) : barre de couverture globale %, anneau de progression, création manuelle de fiches, navigateur complet des fiches, extraction automatique des figures du PDF et éditeur interactif de masques (*Image Occlusion*).
- Validation : suite complète sous Edge (`tests/test_learning.py`, `tests/test_browser.py`) — **44 réussites, 4 tests optionnels ignorés** en 38,01 s.

## Accélération IA locale (`qwen2.5:1.5b`), option Groq gratuite et boutons capsules futuristes
- **Modèle local ultra-rapide par défaut** (`app/model.py`, `app/learning.py`, `app/assets/study.js`) : installation de **`qwen2.5:1.5b`** dans Ollama (mesuré sur GTX 1070 à **108,5 tok/s**, réponse en **0,52 s** contre 2,43 s / 45,3 tok/s pour `gemma3:4b`), passage en défaut prioritaire avec libellés de vitesse dans le sélecteur, réduction de `materials(limit=5)` et `num_predict` maîtrisé (`360`/`560`/`900`) pour éliminer les lenteurs hors streaming.
- **Option IA en ligne gratuite ultra-rapide (Groq)** (`app/credentials.py`, `app/model.py`, `app/library.py`, `app/index.html`, `app/assets/study.js`) : ajout du fournisseur **Groq (`llama-3.3-70b-versatile`)** avec stockage chiffré Windows DPAPI (`POST /settings/groq-key`) dans *Paramètres et données → IA en ligne*.
- **Boutons capsules futuristes Emerald Studio** (`app/assets/study.css`) : refonte complète des boutons en capsules pillules 3D en verre émeraude biseauté, boutons primaires citron vert lumineux à balayage spéculaire, pastilles LED lumineuses sur les actions d’étude clés et onglets pilules dans la barre de navigation (`?v=emerald-v2`).
- Validation : suite complète sous Edge — **44 réussites, 4 tests optionnels ignorés** en 38,58 s.

## Illumination active des sections, illustrations sous le cours & mode grand écran
- `app/index.html`, `app/assets/study.css`, `app/assets/study.js`, `app/assets/course-icons.svg` (`?v=emerald-v4`) :
  - **Surlignage / encadrement lumineux en direct** : découpage automatique des cours Microsoft Learn et supports texte en sections interactives (`.reader-section`), illumination + défilement automatique de la section expliquée avec badge `▶ SECTION EXPLIQUÉE` synchronisé sur la lecture audio (`onClip`), cadre lumineux autour des pages PDF et bandeau direct `#readerTeachingBanner` affichant l’explication en cours.
  - **Illustrations directement sous le cours (`#readerVisualDock`)** : affichage automatique des schémas et illustrations HD générés par le professeur juste en dessous de la page du cours + bouton dédié **Illustrer cette section** dans la barre du lecteur.
  - **Panneau droit rétractable & Mode grand écran** : icône `#toggleRightPanel` dans la barre supérieure et bouton **Mode grand écran** (`#focusCourseBtn`) repliant les deux menus latéraux pour centrer le cours en grand au milieu de l’écran.
- Validation : suite complète sous Edge (`tests/test_browser.py`) — **44 réussites, 4 tests optionnels ignorés** en 44,06 s.

## Nouvelles voix Piper françaises ultra-rapides & Quiz / Continuer sur l’écran principal
- **4 nouvelles voix Piper installées localement** (`.models/piper`, `app/media.py`, `app/assets/study.js`) :
  - **Piper Pierre** (`fr_FR-upmc-medium`, `speaker_id=1`, **masculine**, mesurée à **0,20 s** / 198 ms)
  - **Piper Gilles** (`fr_FR-gilles-low`, **masculine**, mesurée à **0,20 s** / 200 ms)
  - **Piper Jessica** (`fr_FR-upmc-medium`, `speaker_id=0`, féminine, mesurée à **0,19 s** / 192 ms)
  - **Piper MLS** (`fr_FR-mls_1840-low`, mesurée à **0,42 s** / 419 ms), aux côtés de **Piper Siwis** (0,20 s) et **Piper Tom** (0,39 s).
- **Parcours complet sur l’écran principal du milieu (`#reader`)** (`app/index.html`, `app/assets/study.css`, `app/assets/study.js`) : barre de cours intégrée (**Commencer la leçon**, **Continuer le cours ▶**, **Quiz du chapitre**, **Illustrer cette section**) et panneau **Quiz directement au centre** (`#readerQuizDock`) qui s’affiche automatiquement en mode grand écran / panneau droit replié, corrige sur place et propose immédiatement **Continuer le cours ▶** sans rouvrir le panneau droit.
- Validation : suite complète sous Edge — **44 réussites, 4 tests optionnels ignorés** en 46,65 s.

## Catalogue Formation Google & Formations Gratuites Open Source (32 cours multi-chapitres)
- `app/open_courses.py` & `app/library.py` : ajout du catalogue multi-plateformes (`GET /learn/open-courses`) et de l’importateur multi-chapitres parallèle (`POST /links` avec suivi de redirections HTTPS restreint aux domaines publics autorisés) couvrant **21 formations officielles gratuites Google en français** (*Google Developers ML Crash Course, Problem Framing, Data Prep, Clustering, Recommendation, Testing/Debugging, GANs, Technical Writing 1 & 2* et *Google Web.dev Learn AI, HTML, CSS, JavaScript, Responsive Design, Accessibility, Performance, PWA, Forms, Privacy, Testing, Images*) ainsi que **11 formations open-source officielles en français** (*Tutoriel officiel Python 3, MDN Web Docs HTML/CSS/JavaScript, Kubernetes officiel, Pro Git Book*).
- `app/index.html`, `app/assets/study.css`, `app/assets/study.js` (`?v=emerald-v6`) : nouveau bouton dédié **Formation Google & Open (gratuit)** dans la bibliothèque, barre d’onglets plateformes (**Microsoft Learn** · **Formation Google (21)** · **Python · MDN · K8s · Git (11)** · **Tout Google + Open (32)**), puces thématiques rapides, filtrage par type/niveau/mot-clé, détection des cours déjà importés et chapitres/quiz automatiques après import.
- Validation : import réel vérifié sur les 6 domaines (`web.dev` 13 chap., `developers.google.com` 14 chap., `docs.python.org` 17 chap., `developer.mozilla.org` 25 chap., `kubernetes.io` 14 chap., `git-scm.com` 25 chap.) et suite complète Edge (`tests/test_learn_import.py`, `tests/test_browser.py`) — **45 réussites, 4 tests optionnels ignorés** en 41,24 s.

## Module Mes cours Udemy, Vidéos YouTube (choix Vidéo ou IA) & Menu de droite enrichi
- **Module Mes cours Udemy** (`app/library.py`, `app/media.py`, `app/main.py`, `app/index.html`, `app/assets/study.js`) : nouvel onglet **Udemy** (`#udemyPane`) avec lien direct vers `udemy.com/home/my-courses/`, import de transcriptions copiées depuis le lecteur Udemy (`POST /udemy/import`, découpage automatique par chapitres `## …` + ajout incrémental de chapitres à un cours existant) et prise en charge des fichiers de sous-titres et notes (`.srt`, `.vtt`, `.md`, `.txt` côté Udemy) avec nettoyage automatique des horodatages VTT/SRT.
- **Cours vidéo YouTube liés + fenêtre de choix « Vidéo ou IA ? »** (`app/open_courses.py`, `app/library.py`, `app/local_access.py`, `app/index.html`, `app/assets/study.css`, `app/assets/study.js`) :
  - Ajout de 3 formations **Google Cloud Computing (GCP)** (`docs.cloud.google.com`, total **24 cours Google** + 11 open-source = **35 cours**) et d’un résolveur vidéo YouTube (`GET /learn/videos`, sélection curatée + recherche YouTube en direct avec cache 1 h et lecteur intégré `youtube-nocookie.com`).
  - Au clic sur une formation Microsoft, Google ou Open Source, une fenêtre modale `#courseModeDialog` demande **« Souhaitez-vous regarder la vidéo ou suivre le cours interactif avec Professeur IA ? »**, avec lecteur YouTube intégré, choix entre plusieurs vidéos et bascule en un clic vers le cours interactif avec l’IA.
- **Raccourcis sur le menu de droite (`.study-nav`)** : ajout des boutons **Formation Google** (`#navGoogleLearn`) et **Udemy** (`[data-panel="udemyPane"]`) à côté de **Formation Microsoft** (et miroir dans la bibliothèque à gauche, `?v=emerald-v7`).
- Validation : import réel GCP + recherche YouTube vérifiés en direct et suite complète Edge (`tests/test_learn_import.py`, `tests/test_browser.py`) — **46 réussites, 4 tests optionnels ignorés** en 41,72 s.

## Cours certifiants Microsoft Learn (`/training/courses/`, dont MD-102T00)
- `app/learn_import.py`, `app/library.py`, `app/index.html`, `app/assets/study.css`, `app/assets/study.js` (`?v=emerald-v8`) : ajout des **135 cours certifiants Microsoft Learn** (`type=courses`, ex. **MD-102T00**, AZ-900T00, AZ-104T00, MS-102T00) au catalogue **Formation Microsoft** avec filtre *Cours certifiants*, badge dédié, vue **Parcours (N)** pour explorer chaque parcours du syllabus et import direct depuis n’importe quelle URL `https://learn.microsoft.com/…/training/courses/…` via `POST /links` (résolution automatique du `study_guide` en parcours/modules/unités).
- Validation : import direct de `MD-102T00` vérifié en test unitaire (`tests/test_learn_import.py`) et en réel sur le serveur local.

## Lexique de prononciation informatique & débit ralenti pour Piper Siwis
- `app/media.py` : ajout du lexique phonétique français `prepare_french_tts` (95+ termes informatiques et cloud : *Intune → Inntioune, Cloud → Claoude, Windows → Ouine-doze, Autopilot, Copilot, Defender, Endpoint, PowerShell, Active Directory, BitLocker, Zero Trust, Kubernetes, Docker, GitHub, Machine Learning, Firewall, Dashboard, Workflow, Prompt, Token, DevOps*, codes certif. `MD-102` → `M D 102`, etc.) sans modifier le texte affiché à l’écran.
- `app/media.py` : ajout de `PIPER_PACE` (`Piper Siwis` à `1.20` de `length_scale`, soit ~17 % plus posé et clair à suivre sans altérer le timbre naturel).
- Validation : vérification IPA sur `fr_FR-siwis-medium.onnx`, synthèse WAV réelle et suite complète Edge + API.

## Téléprompteur synchronisé mot-à-mot & soulignement de ligne en direct
- `app/index.html`, `app/assets/study.css`, `app/assets/study.js` (`?v=emerald-v9`) :
  - **Panneau d’explication épinglé en haut du cours (`#readerTeachingBanner`, `position: sticky`)** : affiche l’intégralité de l’explication du professeur (sans coupure à 2 lignes) avec compteur d’étape (`Étape X / N`), bouton **Réduire / Agrandir**, barre de progression audio et **soulignement mot-à-mot synchronisé en temps réel (`timeupdate`)** — les mots déjà lus se soulignent en citron vert lumineux et le mot actif s’illumine au fur et à mesure de la voix.
  - **Synchronisation stricte du texte source (`#pdfText`)** : suppression du saut aléatoire vers des sections hors sujet lorsque le professeur donne un exemple ou une question ; découpage en phrases `.reader-sentence` avec **soulignement en direct de la ligne exacte** (`.is-matching-line`) correspondant au passage expliqué.
- Validation : suite complète Edge + API et synchronisation RC1.

## Thème lecture de nuit (Nuit OLED anti-lumière bleue) & sélecteur de thèmes
- `app/index.html`, `app/assets/study.css`, `app/assets/study.js` (`?v=emerald-v10`) :
  - Ajout du bouton rapide **🌙 Nuit** (`#quickNightToggle`) et du sélecteur **Thème** (`#themeSelect`) dans la barre supérieure avec mémorisation dans `localStorage` (`studyTheme`).
  - **4 thèmes intégrés** : *Emerald Studio* (défaut), **🌙 Nuit sombre (OLED)** (noir profond `#050507`, texte crème chaud, accents ambre sans lumière bleue + filtre automatique sombre sur les pages PDF `#pdfImage` pour éviter l’éblouissement nocturne), **🌌 Bleu minuit** et **☀️ Jour / Papier**.
- Validation : suite complète Edge desktop + mobile 390 px (`48 passed, 4 skipped`) et synchronisation RC1 en direct.

## Connecteur API REST ServiceNow & boutons ultra-compacts / rail d’icônes
- **Connecteur ServiceNow (`app/servicenow.py`, `app/credentials.py`, `app/library.py`, `app/open_courses.py`, `app/media.py`)** :
  - Stockage chiffré Windows DPAPI (`*.servicenow.dpapi`), validation stricte des domaines `*.service-now.com` + `PinnedHTTPS` anti-SSRF, prise en charge Basic Auth et OAuth2 Bearer (`GET /servicenow/status`, `POST/DELETE /servicenow/config`).
  - Recherche dans la base de connaissances (`GET /servicenow/kb` via Table API `kb_knowledge`) et import en 1 clic ou multi-articles (`POST /servicenow/import`) en support chapitré avec quiz et lien KB officiel.
  - Nouvel onglet **ServiceNow** dans le menu de droite et la bibliothèque avec accès direct vers *ServiceNow University*, *Developer Portal (PDI)* et 6 parcours vidéo YouTube (CSA, ITSM, CAD, REST API, CMDB, PDI), plus prononciation Piper FR pour *ServiceNow / Now Learning / GlideRecord / Flow Designer*.
- **Boutons du milieu ultra-compacts & rail d’icônes à droite (`app/index.html`, `app/assets/study.css`, `app/assets/study.js`, `?v=emerald-v11`)** :
  - Police et dimensions réduites pour tous les boutons du lecteur central (`.reader-toolbar`, `#readerCourseBar`, `#readerFind`) et des actions d’étude afin de maximiser la surface visible du cours.
  - Menu de droite (`.study-nav`) aminci avec police plus fine + bouton rapide **⊟ Icônes** (`#toggleNavIcons`, mémorisé en `localStorage`) pour basculer en mode **icônes seules (`54 px`)** avec infobulles au survol.
- Validation : suite complète Edge + API (`tests/test_learn_import.py`, `tests/test_browser.py`), synchronisation RC1 et redémarrage serveur.

## Harmonie compacte du menu de gauche & uniformisation globale des boutons
- `app/assets/study.css`, `app/index.html` (`?v=emerald-v13`) : affinage symétrique de la colonne de gauche (`186–216 px`), regroupement des 4 raccourcis plateformes (*Microsoft, Google, Udemy, ServiceNow*) en mini-grille compacte 2×2 avec icônes réduites (`0,80 rem`), et uniformisation de tous les boutons de l’application à une même échelle fine et compacte (`0,72 rem`, `min-height: 1,72 rem`).
- Validation : suite complète Edge + API (`49 passed, 4 skipped`) et synchronisation en direct sur RC1.

## Thème OriginKit Academy, boutons cinétiques & avatar professeur animé parlant
- **Thème *OriginKit Academy* (`app/index.html`, `app/assets/study.css`, `app/assets/study.js`, `?v=originkit-v1`)** : nouveau thème d’apprentissage inspiré d’`originkit.dev` (surfaces graphite-obsidienne `#0d0e11`/`#16171d`, grille fine de fond, accents indigo-violet `#818cf8` → cyan-menthe `#2dd4bf`, halo directionnel au survol, boutons primaires à balayage lumineux spéculaire et transitions ressorts compactes), activé par défaut tout en conservant *Emerald Studio*, *Nuit sombre (OLED)*, *Bleu minuit* et *Jour / Papier*.
- **Avatar professeur animé synchronisé sur la voix (`#professorAvatarDock`)** : personnage professeur vectoriel SVG (lunettes, veste, baguette lumineuse) qui **apparaît automatiquement** dès que le professeur commence à expliquer, **gesticule** (bras, baguette, hochements de tête, clignements d’yeux, ondes vocales) avec **synchronisation labiale en temps réel (`Web Audio AnalyserNode`)**, se **fige en mode pause** dès la mise en pause (`⏸ / ▶`) et **disparaît automatiquement** à l’arrêt ou en fin d’explication (`⏹`).
- Validation : vérification syntaxe JS + suite complète Edge (`49 passed, 4 skipped`), synchronisation RC1 et redémarrage serveur.

## Intégration API OriginKit — Particle Drift WebGL & Light Glass (2026-12-04)

- Connexion à l'API MCP officielle OriginKit (`https://mcp.originkit.dev/vellumai`) et extraction des composants **`Particle Drift`** (constellation WebGL interactive à 60 FPS réagissant au curseur) et **`Light Glass Button`** (verre dépoli + halo lumineux directionnel au survol).
- Portage 100 % hors-ligne sans dépendance externe dans `app/assets/particle-drift.js` (harmonie chromatique automatique par thème, pause automatique en arrière-plan, respect de `prefers-reduced-motion` et bouton rapide `✦ Particules` dans la barre supérieure).
- Panneaux en verre obsidienne légèrement translucides (`backdrop-filter: blur(14px)`) sur le thème **✨ OriginKit Academy** pour laisser transparaître subtilement les particules tout en préservant un contraste élevé pour la lecture.

## Synchronisation audio-texte temps réel du téléprompteur (2026-12-04)

- Remplacement de l'estimation linéaire naïve (`currentTime / duration` sur la longueur brute en caractères) par une **analyse directe de l'enveloppe PCM du WAV** (`analyzeSpeechTiming`, `buildSpeechProfile`, `buildAudioWordTimings`) dans `app/assets/study.js` : détection du début/fin réel de la parole (suppression du décalage dû aux silences d'attaque et de fin), détection des pauses internes (`>= 180 ms`) ancrées aux ponctuations (`. ! ? ; : ,`), pondération phonétique syllabique (français + acronymes/nombres) et courbe d'énergie vocale cumulée.
- Pilotage de la surbrillance à **60 FPS** via `requestAnimationFrame` (`startKaraokeLoop` / `stopKaraokeLoop`) avec compensation perceptuelle de `+35 ms` et découpage en clips courts (`260` car., réancrés à chaque 1–2 phrases avec préchargement parallèle).

## Intégration OriginKit `Lattice Flight` & Verre translucide haute lisibilité (2026-12-04)

- Extraction du composant WebGL raymarché 3D **`Lattice Flight`** via l'API MCP OriginKit et portage 100 % hors-ligne dans `app/assets/particle-drift.js` avec parallaxe douce au curseur et sélecteur rapide dans la barre supérieure (`#bgEffectSelect` : `✦ Lattice Flight`, `✦ Particle Drift`, `Fond fixe`).
- Mode verre fumé translucide (`html.has-live-bg` dans `app/assets/study.css`) calibré pour laisser voir clairement la structure 3D de `Lattice Flight` à travers les panneaux tout en maintenant un contraste élevé (`#f4f8ff` + légère ombre de lisibilité) sur le contenu du cours.

## Avatar Professeure Temi (Photo / Vidéo MP4) + Bascule Dessin Animé (2026-12-04)

- Intégration du portrait de **Temi** (`app/assets/professor-temi.jpg`, recadré 512×512 sans filigrane) comme avatar par défaut dans `#professorAvatarDock`, avec halo vocal réactif (`Web Audio API`), égaliseur 5 barres synchronisé à la voix, léger mouvement vivant pendant l'explication, gel en pause (`⏸`) et disparition à l'arrêt (`⏹`).
- Ajout du support natif **vidéo avatar `.mp4` / `.webm`** via le bouton **`🎬`** (`#avatarUploadBtn` / `#profAvatarVideo`, lecture synchronisée à la voix + pause/arrêt automatiques) et du bouton **`🎭`** (`#avatarStyleBtn`) pour basculer librement entre **Temi** et le **professeur dessin animé SVG**.

## Sélecteur d'avatar dédié dans la barre supérieure (2026-12-04)

- Ajout du bouton **`🎭 Temi`** (`#openAvatarPicker`) dans la barre supérieure ouvrant le sélecteur visuel `#avatarPickerDialog` : **Temi (Professeure)**, **Professeur dessin animé**, **Photo / Vidéo `.mp4` personnalisée** (prêt pour un avatar masculin ou la vidéo Synthesia) et **Masqué**, plus un bouton **`▶ Aperçu (4 s)`**.

## Avatar Professeur Masculin & Association Automatique à la Voix (2026-12-04)

- Ajout du portrait du professeur masculin (`app/assets/professor-male.jpg`, recadré 512×512) comme carte dédiée dans `#avatarPickerDialog` aux côtés de **Temi**.
- Mode **`Auto (selon la voix)`** par défaut : bascule automatiquement vers le **Professeur (Homme)** pour les voix masculines (`Piper Gilles`, `Piper Pierre`, `Piper Tom`, `Paul`, `Henri`, `David`, `Charon`, etc.) et vers **Temi (Professeure)** pour les voix féminines (`Piper Siwis`, `Piper Jessica`, `Hortense`, `Denise`, `Estelle`, etc.), tout en permettant de verrouiller manuellement n'importe quel avatar en 1 clic.

## Verrouillage strict Français, Timings Mots Serveur (`X-Word-Timings`) & Avatars Animés Gesticulants Temi / Professeur (2026-12-04)

- **Verrouillage strict de la langue française** : renforcement des prompts tuteur dans `app/learning.py` (interdiction de basculer en anglais même face à des extraits anglais) et ajout du paramètre explicite `language` dans `app/gemini_live.py` (`read_aloud`) + `app/library.py` pour empêcher Gemini TTS de basculer vers un accent/une lecture anglaise.
- **Synchronisation mot-à-mot exacte depuis le backend** : ajout de `media.compute_word_timings` (phonémiseur IPA réel de Piper + courbe d'énergie vocale PCM avec `bisect_right` sautant exactement chaque silence interne) renvoyé via l'en-tête HTTP `X-Word-Timings` sur `POST /speech`, combiné au découpage phrase par phrase (1 phrase par clip dans `speechClips`) pour supprimer toute dérive cumulée.
- **Avatars illustrés animés gesticulants (`Temi Animée` & `Professeur Animé`)** : création de deux avatars SVG détaillés à l'image de **Temi** (chignon tressé haut, créoles dorées, chemisier blanc, bibliothèque) et du **Professeur masculin** (barbe poivre et sel, chemise bleu clair + pull gris noué aux épaules, tableau noir), animés avec bras gesticulants, baguette lumineuse, clignement des yeux, hochements de tête et synchronisation labiale temps réel, actifs par défaut en mode **`Auto (Animés · selon voix)`**.

## Avatars Photoréalistes Multi-Poses Gesticulants — Temi & Professeur (2026-12-04)

- Génération de **3 poses photoréalistes gesticulantes** fidèles à 100 % aux visages originaux de **Temi** (`professor-temi-1/2/3.jpg`) et du **Professeur masculin** (`professor-male-1/2/3.jpg`) : bouche ouverte en train de parler, main droite levée pour expliquer, deux mains expressives, et index pointant vers le cours.
- Moteur d'animation multi-poses en fondu enchaîné doux (`180 ms`) piloté en direct par l'analyseur audio (`Web Audio API`) : revient au sourire calme bouche fermée pendant les pauses ou sur `⏸`, enchaîne les gestes des mains pendant la parole et disparaît à l'arrêt (`⏹`), actif par défaut en mode **`Auto (Photoréalistes)`**.

## Intégration complète NovaSavo (Cours Gratuits, Login DPAPI & Certificats) (2026-12-04)

- Création du module `app/novasavo.py` + stockage chiffré Windows DPAPI dans `app/credentials.py` (`novasavo_config_file`) et routes API dans `app/library.py` (`/novasavo/status`, `/novasavo/catalog`, `/novasavo/config`, `/novasavo/certificates`, `/novasavo/import`, + détection automatique dans `POST /links`).
- Recherche en direct sur le catalogue français NovaSavo (`https://novasavo.com/courses?q=...`) avec repli hors-ligne sur 16 formations phares, import structuré multi-sections avec lien direct vers l'examen officiel (`/course/<slug>/quiz/...`), connexion sécurisée au compte NovaSavo (CSRF Laravel) et synchronisation/téléchargement des certificats depuis `/dashboard/certificates`.
- Ajout de l'onglet **`NovaSavo`** (`#novasavoPane`) et du raccourci dans la barre latérale (`#openNovaSavo`).
