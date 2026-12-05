# Professeur IA local — mandat de reprise Codex

## Mission
Construire une application complète d'apprentissage inspirée des fonctionnalités publiques de https://graspr.ai/#pricing, avec code et identité originaux. Étudier les pages publiques et démonstrations accessibles, noter les fonctionnalités vérifiées et ne pas inventer de parité. Windows local, français par défaut, anglais possible. Ollama par défaut, API distante facultative avec consentement explicite avant envoi de documents. Aucun abonnement ni hébergement nécessaire en mode local.

## Point de départ vérifié
Archive originale v0.4 récupérée de la bibliothèque. FastAPI, interface HTML/JS, SQLite, pypdf, Ollama, transcription optionnelle faster-whisper, synthèse navigateur. Les 14 tests existants ont été relancés avec succès dans l'environnement de préparation; ils simulent Ollama. Pas de test matériel, ni de validation pédagogique réelle. Lire README.md, app/ et tests/ avant toute modification. Ne pas repartir de zéro. React/TypeScript était une proposition initiale, pas une obligation de réécriture.

## Feuille de route obligatoire
- 0.5 : professeur interactif, mémoire persistante par document/session, parcours de leçon, explications adaptées au niveau, exemples, questions de vérification, quiz structurés et correction automatique argumentée avec références. Ne pas révéler les réponses avant soumission. Distinguer évaluation déterministe et évaluation par modèle; ne pas présenter cette dernière comme infaillible.
- 0.6 : voix bidirectionnelle locale, microphone, Whisper, synthèse locale (p. ex. Piper après vérification de compatibilité/licences), interruption, répétition, réponse orale aux quiz, bascule écrit/voix, lecture progressive, latence et gestion des erreurs. Ne pas utiliser de voix distante silencieusement.
- 0.7 : flashcards persistantes et répétition espacée, examens, parcours personnalisés, historique et progression détaillée.
- 0.8 : PDF scannés/OCR, Word, audio/vidéo, transcription, cours audio et podcasts, recherche sémantique avec citations par page et traitement de documents volumineux; import de liens autorisés avec Internet si nécessaire.
- 0.9 : bibliothèque, tableau de bord, paramètres modèles/voix, interface moderne responsive bilingue, profils locaux isolés, export/suppression des données.
- 1.0 : installation/démarrage Windows PowerShell, documentation, tests unitaires, intégration et navigateur, migrations SQLite, sécurité, validation complète des parcours. Écouter sur loopback par défaut; contrôler tailles, fichiers, injections de prompt, secrets, accès et réseau. Aucun secret dans le dépôt.

## Règles d'exécution
1. Auditer l'existant, relancer `python -m pytest -q`, préserver les fonctionnalités et sauvegarder avant migration.
2. Implémenter par incréments; tester chaque changement, corriger les échecs et relancer la suite. Ajouter tests de régression et cas négatifs. Tester l'interface et les API, pas uniquement des fonctions isolées.
3. Tenir STATUS.md avec changements, commandes, résultats réels, limites et prochaine action. Ne jamais inventer un test ou déclarer un module terminé sans preuve.
4. Continuer jusqu'à couverture du cahier des charges dans les limites de l'environnement, sans demander à l'utilisateur de répéter ses exigences. Signaler les blocages réels; poursuivre les tâches indépendantes.
5. L'utilisateur n'est pas nécessairement devant son PC. Réaliser les tests disponibles maintenant; différer seulement les essais nécessitant son matériel ou des autorisations. Préparer un protocole reproductible pour Ollama réel, micro, voix hors ligne (réseau coupé après téléchargement), qualité pédagogique et performances. Ne pas déclarer la 1.0 validée avant ces essais.
6. Livrer le code complet, scripts d'installation, instructions de configuration et journal de tests. Aucun déploiement public sans demande.
