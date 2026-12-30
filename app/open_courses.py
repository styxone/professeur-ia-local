"""Curated catalog and multi-lesson importer for free public training platforms (Google, Python, MDN, Kubernetes, Git)."""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import json
import re
import time
import unicodedata
from urllib.parse import quote_plus, urljoin, urlsplit, urlunsplit

from fastapi import HTTPException

from . import comptia, learn_import

OPEN_COURSE_HOSTS = {
    "web.dev",
    "developers.google.com",
    "cloud.google.com",
    "docs.cloud.google.com",
    "docs.aws.amazon.com",
    "docs.python.org",
    "developer.mozilla.org",
    "kubernetes.io",
    "git-scm.com",
}
GOOGLE_HOSTS = {"web.dev", "developers.google.com", "cloud.google.com", "docs.cloud.google.com"}
AWS_HOSTS = {"docs.aws.amazon.com"}
YOUTUBE_HOST = "www.youtube.com"
MAX_LESSONS = 24
_VIDEO_CACHE = {}
_VIDEO_TTL = 3600

OPEN_COURSES = [
    # ───────────────────────── GOOGLE CLOUD COMPUTING (GCP) ─────────────────────────
    {
        "uid": "google.cloud.overview",
        "provider": "google",
        "provider_name": "Google Cloud",
        "kind": "path",
        "title": "Google Cloud Computing — Vue d’ensemble et Architecture GCP",
        "summary": "Découvrir Google Cloud Platform : infrastructure mondiale, calcul, stockage, réseau, sécurité IAM, BigQuery et bonnes pratiques d’architecture cloud.",
        "url": "https://docs.cloud.google.com/docs/overview",
        "child_prefix": "/docs/overview/",
        "duration": 240,
        "children": 8,
        "levels": ["Débutant"],
        "products": ["Google Cloud", "Cloud Computing"],
        "roles": ["Architecte cloud", "Développeur"],
    },
    {
        "uid": "google.cloud.get-started",
        "provider": "google",
        "provider_name": "Google Cloud",
        "kind": "path",
        "title": "Google Cloud Computing — Premiers pas et Services Cloud",
        "summary": "Guide officiel pour démarrer avec Google Cloud : projets, console Cloud, gcloud CLI, déploiement d’applications, bases de données et supervision.",
        "url": "https://docs.cloud.google.com/docs/get-started",
        "child_prefix": "/docs/get-started/",
        "duration": 180,
        "children": 7,
        "levels": ["Débutant"],
        "products": ["Google Cloud", "Cloud Computing"],
        "roles": ["Développeur", "Administrateur"],
    },
    {
        "uid": "google.cloud.compute",
        "provider": "google",
        "provider_name": "Google Cloud",
        "kind": "module",
        "title": "Google Cloud Compute Engine — Machines Virtuelles & Infrastructure",
        "summary": "Maîtriser les machines virtuelles Google Cloud Compute Engine : types d’instances, disques, réseaux VPC, sécurité et mise à l’échelle automatique.",
        "url": "https://docs.cloud.google.com/compute/docs/instances",
        "child_prefix": "/compute/docs/instances/",
        "duration": 180,
        "children": 10,
        "levels": ["Intermédiaire"],
        "products": ["Google Cloud", "Cloud Computing"],
        "roles": ["Architecte cloud", "Administrateur"],
    },
    # ───────────────────────── GOOGLE AI & MACHINE LEARNING ─────────────────────────
    {
        "uid": "google.ml.crash-course",
        "provider": "google",
        "provider_name": "Google Developers",
        "kind": "path",
        "title": "Google — Cours intensif de Machine Learning (ML Crash Course)",
        "summary": "La formation officielle gratuite de Google sur le Machine Learning : régression linéaire et logistique, classification, réseaux de neurones, embeddings, grands modèles de langage (LLM) et IA responsable.",
        "url": "https://developers.google.com/machine-learning/crash-course",
        "child_prefix": "/machine-learning/crash-course/",
        "duration": 900,
        "children": 13,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["Google AI", "Machine Learning"],
        "roles": ["Ingénieur IA", "Développeur"],
    },
    {
        "uid": "google.webdev.ai",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "path",
        "title": "Google — Apprendre l’IA pour le Web (Learn AI)",
        "summary": "Guide pratique officiel de Google pour concevoir et intégrer des fonctionnalités d’intelligence artificielle modernes dans vos applications web.",
        "url": "https://web.dev/learn/ai",
        "child_prefix": "/learn/ai/",
        "duration": 180,
        "children": 12,
        "levels": ["Débutant"],
        "products": ["Google AI", "Web"],
        "roles": ["Développeur", "Ingénieur IA"],
    },
    {
        "uid": "google.ml.problem-framing",
        "provider": "google",
        "provider_name": "Google Developers",
        "kind": "module",
        "title": "Google — Cadrage de problèmes en Machine Learning",
        "summary": "Apprenez à identifier si le Machine Learning est adapté à un problème, définir vos métriques de succès et concevoir la solution.",
        "url": "https://developers.google.com/machine-learning/problem-framing",
        "child_prefix": "/machine-learning/problem-framing/",
        "duration": 60,
        "children": 6,
        "levels": ["Débutant"],
        "products": ["Google AI", "Machine Learning"],
        "roles": ["Ingénieur IA", "Data Scientist"],
    },
    {
        "uid": "google.ml.data-prep",
        "provider": "google",
        "provider_name": "Google Developers",
        "kind": "module",
        "title": "Google — Préparation des données et Feature Engineering",
        "summary": "Collecter, nettoyer, transformer et équilibrer des jeux de données réels pour entraîner des modèles de Machine Learning fiables.",
        "url": "https://developers.google.com/machine-learning/data-prep",
        "child_prefix": "/machine-learning/data-prep/",
        "duration": 120,
        "children": 8,
        "levels": ["Intermédiaire"],
        "products": ["Google AI", "Machine Learning"],
        "roles": ["Data Scientist", "Ingénieur IA"],
    },
    {
        "uid": "google.ml.clustering",
        "provider": "google",
        "provider_name": "Google Developers",
        "kind": "module",
        "title": "Google — Clustering et apprentissage non supervisé",
        "summary": "Comprendre les algorithmes de clustering (k-means, mesures de similarité, évaluation de clusters) avec exercices pratiques.",
        "url": "https://developers.google.com/machine-learning/clustering",
        "child_prefix": "/machine-learning/clustering/",
        "duration": 180,
        "children": 8,
        "levels": ["Intermédiaire"],
        "products": ["Google AI", "Machine Learning"],
        "roles": ["Data Scientist", "Ingénieur IA"],
    },
    {
        "uid": "google.ml.recommendation",
        "provider": "google",
        "provider_name": "Google Developers",
        "kind": "module",
        "title": "Google — Systèmes de recommandation (Machine Learning)",
        "summary": "Concevoir un moteur de recommandation de A à Z : filtrage collaboratif, factorisation matricielle, réseaux profonds et ranking.",
        "url": "https://developers.google.com/machine-learning/recommendation",
        "child_prefix": "/machine-learning/recommendation/",
        "duration": 180,
        "children": 10,
        "levels": ["Intermédiaire"],
        "products": ["Google AI", "Machine Learning"],
        "roles": ["Ingénieur IA", "Data Scientist"],
    },
    {
        "uid": "google.ml.testing-debugging",
        "provider": "google",
        "provider_name": "Google Developers",
        "kind": "module",
        "title": "Google — Tests et débogage en Machine Learning",
        "summary": "Méthodologie Google pour diagnostiquer la dégradation des modèles, tester les pipelines de données et fiabiliser l’IA en production.",
        "url": "https://developers.google.com/machine-learning/testing-debugging",
        "child_prefix": "/machine-learning/testing-debugging/",
        "duration": 150,
        "children": 9,
        "levels": ["Avancé"],
        "products": ["Google AI", "Machine Learning"],
        "roles": ["Ingénieur IA", "Développeur"],
    },
    {
        "uid": "google.ml.gan",
        "provider": "google",
        "provider_name": "Google Developers",
        "kind": "module",
        "title": "Google — Réseaux antagonistes génératifs (GANs)",
        "summary": "Fonctionnement du générateur et du discriminateur, fonctions de perte, stabilité de l’entraînement et applications génératives.",
        "url": "https://developers.google.com/machine-learning/gan",
        "child_prefix": "/machine-learning/gan/",
        "duration": 150,
        "children": 8,
        "levels": ["Avancé"],
        "products": ["Google AI", "Machine Learning"],
        "roles": ["Ingénieur IA"],
    },
    # ───────────────────────── GOOGLE WEB.DEV COURSES ─────────────────────────
    {
        "uid": "google.webdev.html",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "path",
        "title": "Google — Apprendre HTML complet (Web.dev)",
        "summary": "Cours officiel gratuit de Google couvrant toute la sémantique HTML moderne : structure, formulaires, médias, tableaux, attributs et accessibilité.",
        "url": "https://web.dev/learn/html",
        "child_prefix": "/learn/html/",
        "duration": 360,
        "children": 22,
        "levels": ["Débutant"],
        "products": ["Google Web", "HTML"],
        "roles": ["Développeur"],
    },
    {
        "uid": "google.webdev.css",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "path",
        "title": "Google — Apprendre CSS complet (Web.dev)",
        "summary": "Maîtrisez le CSS moderne avec Google : modèle de boîte, Flexbox, Grid, cascade, animations, variables CSS, filtres et mise en page responsive.",
        "url": "https://web.dev/learn/css",
        "child_prefix": "/learn/css/",
        "duration": 420,
        "children": 24,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["Google Web", "CSS"],
        "roles": ["Développeur"],
    },
    {
        "uid": "google.webdev.javascript",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "path",
        "title": "Google — Apprendre JavaScript (Web.dev)",
        "summary": "Plongée complète dans JavaScript par l’équipe Chrome/Web.dev : types, fonctions, objets, prototypes, classes, collections et bonnes pratiques.",
        "url": "https://web.dev/learn/javascript",
        "child_prefix": "/learn/javascript/",
        "duration": 360,
        "children": 20,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["Google Web", "JavaScript"],
        "roles": ["Développeur"],
    },
    {
        "uid": "google.webdev.design",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "path",
        "title": "Google — Apprendre le Design Responsive",
        "summary": "Concevoir des interfaces fluides sur mobile, tablette et grand écran : media queries, container queries, typographie adaptative et grilles modernes.",
        "url": "https://web.dev/learn/design",
        "child_prefix": "/learn/design/",
        "duration": 240,
        "children": 16,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["Google Web", "Design"],
        "roles": ["Développeur"],
    },
    {
        "uid": "google.webdev.accessibility",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "path",
        "title": "Google — Apprendre l’Accessibilité Web",
        "summary": "Créer des sites et applications inclusifs : navigation clavier, ARIA, contrastes, lecteurs d’écran et audits d’accessibilité.",
        "url": "https://web.dev/learn/accessibility",
        "child_prefix": "/learn/accessibility/",
        "duration": 240,
        "children": 18,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["Google Web", "Accessibilité"],
        "roles": ["Développeur"],
    },
    {
        "uid": "google.webdev.performance",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "path",
        "title": "Google — Apprendre la Performance Web (Core Web Vitals)",
        "summary": "Optimisez le temps de chargement, LCP, INP, CLS, le chargement des ressources, le cache et le rendu critique selon les standards Google.",
        "url": "https://web.dev/learn/performance",
        "child_prefix": "/learn/performance/",
        "duration": 240,
        "children": 16,
        "levels": ["Intermédiaire"],
        "products": ["Google Web", "Performance"],
        "roles": ["Développeur"],
    },
    {
        "uid": "google.webdev.pwa",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "path",
        "title": "Google — Apprendre les Applications Web Progressives (PWA)",
        "summary": "Créez des applications web installables et fonctionnant hors ligne : Service Workers, manifeste, mise en cache et synchronisation en arrière-plan.",
        "url": "https://web.dev/learn/pwa",
        "child_prefix": "/learn/pwa/",
        "duration": 300,
        "children": 20,
        "levels": ["Intermédiaire"],
        "products": ["Google Web", "PWA"],
        "roles": ["Développeur"],
    },
    {
        "uid": "google.webdev.forms",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "module",
        "title": "Google — Apprendre les Formulaires Web",
        "summary": "Conception, validation, sécurité, autofill et ergonomie mobile des formulaires web modernes.",
        "url": "https://web.dev/learn/forms",
        "child_prefix": "/learn/forms/",
        "duration": 150,
        "children": 12,
        "levels": ["Débutant"],
        "products": ["Google Web"],
        "roles": ["Développeur"],
    },
    {
        "uid": "google.webdev.privacy",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "module",
        "title": "Google — Apprendre la Confidentialité et Sécurité Web",
        "summary": "Principes de protection des données utilisateurs, cookies, stockage sécurisé, consentement et architectures respectueuses de la vie privée.",
        "url": "https://web.dev/learn/privacy",
        "child_prefix": "/learn/privacy/",
        "duration": 150,
        "children": 12,
        "levels": ["Intermédiaire"],
        "products": ["Google Web", "Sécurité"],
        "roles": ["Développeur", "Ingénieur sécurité"],
    },
    {
        "uid": "google.webdev.testing",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "module",
        "title": "Google — Apprendre les Tests Automatisés Web",
        "summary": "Tests unitaires, tests d’intégration, tests de composants et automatisation fiable pour les projets web.",
        "url": "https://web.dev/learn/testing",
        "child_prefix": "/learn/testing/",
        "duration": 150,
        "children": 10,
        "levels": ["Intermédiaire"],
        "products": ["Google Web"],
        "roles": ["Développeur"],
    },
    {
        "uid": "google.webdev.images",
        "provider": "google",
        "provider_name": "Google Web.dev",
        "kind": "module",
        "title": "Google — Apprendre les Images et Médias Web",
        "summary": "Formats modernes (WebP, AVIF, SVG), images responsives, lazy loading et compression optimale.",
        "url": "https://web.dev/learn/images",
        "child_prefix": "/learn/images/",
        "duration": 150,
        "children": 14,
        "levels": ["Débutant"],
        "products": ["Google Web"],
        "roles": ["Développeur"],
    },
    # ───────────────────────── GOOGLE TECHNICAL WRITING ─────────────────────────
    {
        "uid": "google.techwriting.one",
        "provider": "google",
        "provider_name": "Google Developers",
        "kind": "module",
        "title": "Google — Rédaction Technique Niveau 1 (Technical Writing One)",
        "summary": "Cours officiel de Google pour écrire une documentation technique claire, concise et structurée pour les ingénieurs.",
        "url": "https://developers.google.com/tech-writing/one",
        "child_prefix": "/tech-writing/one/",
        "duration": 120,
        "children": 9,
        "levels": ["Débutant"],
        "products": ["Google Engineering"],
        "roles": ["Développeur", "Étudiant"],
    },
    {
        "uid": "google.techwriting.two",
        "provider": "google",
        "provider_name": "Google Developers",
        "kind": "module",
        "title": "Google — Rédaction Technique Niveau 2 (Technical Writing Two)",
        "summary": "Relecture autonome, organisation de longs documents techniques, tutoriels et schémas pédagogiques selon Google.",
        "url": "https://developers.google.com/tech-writing/two",
        "child_prefix": "/tech-writing/two/",
        "duration": 120,
        "children": 7,
        "levels": ["Intermédiaire"],
        "products": ["Google Engineering"],
        "roles": ["Développeur", "Étudiant"],
    },
    # ───────────────────────── PYTHON OFFICIEL (FR) ─────────────────────────
    {
        "uid": "python.official.tutorial",
        "provider": "open",
        "provider_name": "Python.org (Officiel FR)",
        "kind": "path",
        "title": "Python 3 — Le Tutoriel Officiel Complet en Français",
        "summary": "Le cours officiel complet Python 3 en français (16 chapitres) : interpréteur, flux de contrôle, structures de données, modules, fichiers, exceptions, classes et bibliothèque standard.",
        "url": "https://docs.python.org/fr/3/tutorial/index.html",
        "child_prefix": "/fr/3/tutorial/",
        "duration": 480,
        "children": 16,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["Python"],
        "roles": ["Développeur", "Data Scientist", "Étudiant"],
    },
    {
        "uid": "python.official.datastructures",
        "provider": "open",
        "provider_name": "Python.org (Officiel FR)",
        "kind": "module",
        "title": "Python 3 — Listes, Dictionnaires, Ensembles et Structures de données",
        "summary": "Maîtriser les listes, compréhensions, tuples, ensembles et dictionnaires en Python 3 avec exemples officiels en français.",
        "url": "https://docs.python.org/fr/3/tutorial/datastructures.html",
        "child_prefix": "",
        "duration": 60,
        "children": 1,
        "levels": ["Débutant"],
        "products": ["Python"],
        "roles": ["Développeur", "Étudiant"],
    },
    {
        "uid": "python.official.classes",
        "provider": "open",
        "provider_name": "Python.org (Officiel FR)",
        "kind": "module",
        "title": "Python 3 — Programmation Orientée Objet et Classes",
        "summary": "Portées, espaces de noms, classes, héritage, itérateurs et générateurs en Python 3.",
        "url": "https://docs.python.org/fr/3/tutorial/classes.html",
        "child_prefix": "",
        "duration": 75,
        "children": 1,
        "levels": ["Intermédiaire"],
        "products": ["Python"],
        "roles": ["Développeur", "Étudiant"],
    },
    # ───────────────────────── MDN WEB DOCS (MOZILLA FR) ─────────────────────────
    {
        "uid": "mdn.web.getting-started",
        "provider": "open",
        "provider_name": "MDN Web Docs (FR)",
        "kind": "path",
        "title": "MDN — Premiers pas en développement Web (Français)",
        "summary": "Le parcours débutant officiel de Mozilla en français : environnement de travail, premier site web, bases HTML, CSS et JavaScript.",
        "url": "https://developer.mozilla.org/fr/docs/Learn_web_development/Getting_started",
        "child_prefix": "/fr/docs/Learn_web_development/Getting_started/",
        "duration": 240,
        "children": 12,
        "levels": ["Débutant"],
        "products": ["Web", "HTML", "CSS"],
        "roles": ["Développeur", "Étudiant"],
    },
    {
        "uid": "mdn.web.html",
        "provider": "open",
        "provider_name": "MDN Web Docs (FR)",
        "kind": "path",
        "title": "MDN — Structurer le contenu avec HTML (Français)",
        "summary": "Formation complète Mozilla en français sur le langage HTML : sémantique, liens, multimédia, tableaux et formulaires.",
        "url": "https://developer.mozilla.org/fr/docs/Learn_web_development/Core/Structuring_content",
        "child_prefix": "/fr/docs/Learn_web_development/Core/Structuring_content/",
        "duration": 300,
        "children": 14,
        "levels": ["Débutant"],
        "products": ["Web", "HTML"],
        "roles": ["Développeur", "Étudiant"],
    },
    {
        "uid": "mdn.web.css",
        "provider": "open",
        "provider_name": "MDN Web Docs (FR)",
        "kind": "path",
        "title": "MDN — Les bases de CSS et la mise en page (Français)",
        "summary": "Sélecteurs, cascade, boîte CSS, Flexbox, CSS Grid et design adaptatif expliqués en français par MDN.",
        "url": "https://developer.mozilla.org/fr/docs/Learn_web_development/Core/Styling_basics",
        "child_prefix": "/fr/docs/Learn_web_development/Core/Styling_basics/",
        "duration": 300,
        "children": 16,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["Web", "CSS"],
        "roles": ["Développeur"],
    },
    {
        "uid": "mdn.web.javascript",
        "provider": "open",
        "provider_name": "MDN Web Docs (FR)",
        "kind": "path",
        "title": "MDN — Programmation dynamique en JavaScript (Français)",
        "summary": "Apprendre JavaScript de zéro en français : variables, DOM, événements, API Fetch, JSON, asynchrone et objets.",
        "url": "https://developer.mozilla.org/fr/docs/Learn_web_development/Core/Scripting",
        "child_prefix": "/fr/docs/Learn_web_development/Core/Scripting/",
        "duration": 420,
        "children": 22,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["Web", "JavaScript"],
        "roles": ["Développeur"],
    },
    # ───────────────────────── KUBERNETES OFFICIEL (FR) ─────────────────────────
    {
        "uid": "k8s.concepts.overview",
        "provider": "open",
        "provider_name": "Kubernetes.io (Officiel FR)",
        "kind": "path",
        "title": "Kubernetes — Concepts, Architecture et Composants (Français)",
        "summary": "Documentation pédagogique officielle Kubernetes en français : clusters, nœuds, plan de contrôle, objets API et conteneurs.",
        "url": "https://kubernetes.io/fr/docs/concepts/overview/",
        "child_prefix": "/fr/docs/concepts/overview/",
        "duration": 240,
        "children": 10,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["Kubernetes", "Cloud"],
        "roles": ["Administrateur", "Développeur"],
    },
    {
        "uid": "k8s.concepts.workloads",
        "provider": "open",
        "provider_name": "Kubernetes.io (Officiel FR)",
        "kind": "module",
        "title": "Kubernetes — Pods, Deployments et Charges de travail (Français)",
        "summary": "Gérer le cycle de vie des Pods, ReplicaSets, Deployments, StatefulSets et Jobs dans Kubernetes.",
        "url": "https://kubernetes.io/fr/docs/concepts/workloads/",
        "child_prefix": "/fr/docs/concepts/workloads/",
        "duration": 180,
        "children": 10,
        "levels": ["Intermédiaire"],
        "products": ["Kubernetes", "Cloud"],
        "roles": ["Administrateur", "Développeur"],
    },
    {
        "uid": "k8s.concepts.networking",
        "provider": "open",
        "provider_name": "Kubernetes.io (Officiel FR)",
        "kind": "module",
        "title": "Kubernetes — Services, Ingress et Réseau (Français)",
        "summary": "Exposer des applications, configurer DNS, Ingress et politiques réseau dans un cluster Kubernetes.",
        "url": "https://kubernetes.io/fr/docs/concepts/services-networking/",
        "child_prefix": "/fr/docs/concepts/services-networking/",
        "duration": 180,
        "children": 8,
        "levels": ["Intermédiaire"],
        "products": ["Kubernetes", "Réseau"],
        "roles": ["Administrateur", "Développeur"],
    },
    # ───────────────────────── AMAZON WEB SERVICES (AWS) — OFFICIEL GRATUIT ─────────────────────────
    {
        "uid": "aws.cloud.overview",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "path",
        "title": "AWS Cloud Practitioner — Vue d’ensemble d’Amazon Web Services",
        "summary": "Introduction officielle gratuite au cloud AWS : infrastructure mondiale, calcul, stockage, bases de données, réseau, sécurité et facturation cloud.",
        "url": "https://docs.aws.amazon.com/fr_fr/whitepapers/latest/aws-overview/introduction.html",
        "child_prefix": "/whitepapers/latest/aws-overview/",
        "duration": 240,
        "children": 12,
        "levels": ["Débutant"],
        "products": ["AWS", "Cloud Practitioner"],
        "roles": ["Architecte cloud", "Débutant"],
    },
    {
        "uid": "aws.wellarchitected.framework",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "path",
        "title": "AWS Well-Architected Framework — Les 6 piliers d’architecture Cloud",
        "summary": "Concevoir des systèmes cloud fiables, sécurisés, performants, durables et optimisés en coûts selon le cadre officiel AWS Solutions Architect.",
        "url": "https://docs.aws.amazon.com/fr_fr/wellarchitected/latest/framework/welcome.html",
        "child_prefix": "/wellarchitected/latest/framework/",
        "duration": 240,
        "children": 10,
        "levels": ["Intermédiaire"],
        "products": ["AWS", "Architecture"],
        "roles": ["Architecte cloud", "DevOps"],
    },
    {
        "uid": "aws.ec2.concepts",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "path",
        "title": "Amazon EC2 — Machines virtuelles, instances et calcul Cloud AWS",
        "summary": "Maîtriser Amazon Elastic Compute Cloud : familles d’instances, AMI, volumes EBS, groupes de sécurité, clés SSH et mise à l’échelle.",
        "url": "https://docs.aws.amazon.com/fr_fr/AWSEC2/latest/UserGuide/concepts.html",
        "child_prefix": "/AWSEC2/latest/UserGuide/",
        "duration": 180,
        "children": 10,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["AWS", "EC2", "Compute"],
        "roles": ["Administrateur", "Architecte cloud"],
    },
    {
        "uid": "aws.s3.guide",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "path",
        "title": "Amazon S3 — Stockage d’objets, classes de stockage et sécurité",
        "summary": "Apprendre à créer et sécuriser des compartiments S3, gérer les versions, le chiffrement, les politiques d’accès et le cycle de vie des données.",
        "url": "https://docs.aws.amazon.com/fr_fr/AmazonS3/latest/userguide/Welcome.html",
        "child_prefix": "/AmazonS3/latest/userguide/",
        "duration": 180,
        "children": 10,
        "levels": ["Débutant"],
        "products": ["AWS", "S3", "Stockage"],
        "roles": ["Administrateur", "Développeur"],
    },
    {
        "uid": "aws.iam.security",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "path",
        "title": "AWS IAM — Gestion des identités, rôles, politiques et sécurité",
        "summary": "Contrôler finement l’accès aux ressources AWS : utilisateurs, groupes, rôles temporaires, principe du moindre privilège et MFA.",
        "url": "https://docs.aws.amazon.com/fr_fr/IAM/latest/UserGuide/introduction.html",
        "child_prefix": "/IAM/latest/UserGuide/",
        "duration": 180,
        "children": 10,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["AWS", "IAM", "Sécurité"],
        "roles": ["Sécurité", "Administrateur"],
    },
    {
        "uid": "aws.vpc.networking",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "path",
        "title": "Amazon VPC — Réseaux virtuels privés, sous-réseaux et routage",
        "summary": "Construire une architecture réseau AWS isolée : plages CIDR, sous-réseaux publics/privés, passerelles NAT, tables de routage et peering.",
        "url": "https://docs.aws.amazon.com/fr_fr/vpc/latest/userguide/what-is-amazon-vpc.html",
        "child_prefix": "/vpc/latest/userguide/",
        "duration": 180,
        "children": 10,
        "levels": ["Intermédiaire"],
        "products": ["AWS", "VPC", "Réseau"],
        "roles": ["Architecte cloud", "Administrateur"],
    },
    {
        "uid": "aws.lambda.serverless",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "module",
        "title": "AWS Lambda — Architecture sans serveur (Serverless) et événements",
        "summary": "Exécuter du code sans gérer de serveurs : déclencheurs événementiels, runtimes Python/Node, permissions, scalabilité automatique et facturation à la milliseconde.",
        "url": "https://docs.aws.amazon.com/fr_fr/lambda/latest/dg/welcome.html",
        "child_prefix": "/lambda/latest/dg/",
        "duration": 150,
        "children": 9,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["AWS", "Lambda", "Serverless"],
        "roles": ["Développeur", "Architecte cloud"],
    },
    {
        "uid": "aws.apigateway.rest",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "module",
        "title": "Amazon API Gateway — Concevoir et sécuriser des API REST & WebSocket",
        "summary": "Publier, sécuriser, limiter et superviser des API HTTP, REST et WebSocket connectées à AWS Lambda et aux microservices.",
        "url": "https://docs.aws.amazon.com/fr_fr/apigateway/latest/developerguide/welcome.html",
        "child_prefix": "/apigateway/latest/developerguide/",
        "duration": 120,
        "children": 8,
        "levels": ["Intermédiaire"],
        "products": ["AWS", "API Gateway", "Serverless"],
        "roles": ["Développeur", "Architecte cloud"],
    },
    {
        "uid": "aws.rds.databases",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "module",
        "title": "Amazon RDS — Bases de données relationnelles managées (PostgreSQL, MySQL)",
        "summary": "Déployer et administrer des bases SQL hautement disponibles sur AWS : Multi-AZ, réplicas de lecture, sauvegardes automatiques et chiffrement.",
        "url": "https://docs.aws.amazon.com/fr_fr/AmazonRDS/latest/UserGuide/Welcome.html",
        "child_prefix": "/AmazonRDS/latest/UserGuide/",
        "duration": 150,
        "children": 9,
        "levels": ["Intermédiaire"],
        "products": ["AWS", "RDS", "Bases de données"],
        "roles": ["Administrateur", "Développeur"],
    },
    {
        "uid": "aws.dynamodb.nosql",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "module",
        "title": "Amazon DynamoDB — Bases de données NoSQL clé-valeur à très faible latence",
        "summary": "Modéliser des tables NoSQL scalables : clés de partition et de tri, index secondaires GSI/LSI, flux DynamoDB Streams et capacité à la demande.",
        "url": "https://docs.aws.amazon.com/fr_fr/amazondynamodb/latest/developerguide/Introduction.html",
        "child_prefix": "/amazondynamodb/latest/developerguide/",
        "duration": 150,
        "children": 9,
        "levels": ["Intermédiaire"],
        "products": ["AWS", "DynamoDB", "Bases de données"],
        "roles": ["Développeur", "Architecte cloud"],
    },
    {
        "uid": "aws.bedrock.genai",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "path",
        "title": "Amazon Bedrock — IA générative, LLM et Agents sur AWS",
        "summary": "Créer des applications d’intelligence artificielle générative sur AWS : modèles de fondation, RAG (Knowledge Bases), garde-fous et agents autonomes.",
        "url": "https://docs.aws.amazon.com/fr_fr/bedrock/latest/userguide/what-is-bedrock.html",
        "child_prefix": "/bedrock/latest/userguide/",
        "duration": 180,
        "children": 10,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["AWS", "IA générative", "Bedrock"],
        "roles": ["Ingénieur IA", "Développeur"],
    },
    {
        "uid": "aws.sagemaker.ml",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "path",
        "title": "Amazon SageMaker — Machine Learning de bout en bout sur AWS",
        "summary": "Préparer les données, entraîner, optimiser et déployer des modèles de Machine Learning en production avec Amazon SageMaker.",
        "url": "https://docs.aws.amazon.com/fr_fr/sagemaker/latest/dg/whatis.html",
        "child_prefix": "/sagemaker/latest/dg/",
        "duration": 210,
        "children": 10,
        "levels": ["Intermédiaire"],
        "products": ["AWS", "Machine Learning", "SageMaker"],
        "roles": ["Ingénieur IA", "Data Scientist"],
    },
    {
        "uid": "aws.eks.kubernetes",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "module",
        "title": "Amazon EKS — Orchestration Kubernetes managée sur AWS",
        "summary": "Déployer et exploiter des clusters Kubernetes sur AWS : nœuds managés, Fargate, réseau VPC CNI, sécurité IAM et mise à l’échelle.",
        "url": "https://docs.aws.amazon.com/fr_fr/eks/latest/userguide/what-is-eks.html",
        "child_prefix": "/eks/latest/userguide/",
        "duration": 180,
        "children": 9,
        "levels": ["Avancé"],
        "products": ["AWS", "Kubernetes", "DevOps"],
        "roles": ["DevOps", "Architecte cloud"],
    },
    {
        "uid": "aws.cloudformation.iac",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "module",
        "title": "AWS CloudFormation — Infrastructure as Code (IaC) automatisée",
        "summary": "Décrire et provisionner toute votre infrastructure AWS sous forme de modèles YAML/JSON reproductibles avec piles, paramètres et détection de dérive.",
        "url": "https://docs.aws.amazon.com/fr_fr/AWSCloudFormation/latest/UserGuide/Welcome.html",
        "child_prefix": "/AWSCloudFormation/latest/UserGuide/",
        "duration": 150,
        "children": 9,
        "levels": ["Intermédiaire"],
        "products": ["AWS", "CloudFormation", "DevOps"],
        "roles": ["DevOps", "Architecte cloud"],
    },
    {
        "uid": "aws.cloudwatch.monitoring",
        "provider": "aws",
        "provider_name": "Amazon AWS (Officiel FR)",
        "kind": "module",
        "title": "Amazon CloudWatch — Métriques, journaux, alarmes et observabilité",
        "summary": "Surveiller la santé et les performances de vos ressources AWS en temps réel : tableaux de bord, CloudWatch Logs, alarmes et automatisation.",
        "url": "https://docs.aws.amazon.com/fr_fr/AmazonCloudWatch/latest/monitoring/WhatIsCloudWatch.html",
        "child_prefix": "/AmazonCloudWatch/latest/monitoring/",
        "duration": 120,
        "children": 8,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["AWS", "CloudWatch", "DevOps"],
        "roles": ["Administrateur", "DevOps"],
    },
    # ───────────────────────── PRO GIT BOOK (FR) ─────────────────────────
    {
        "uid": "git.probook.fr",
        "provider": "open",
        "provider_name": "Pro Git Book (Officiel FR)",
        "kind": "path",
        "title": "Pro Git — Maîtriser Git et GitHub de A à Z (Français)",
        "summary": "Le livre officiel complet Pro Git en français : démarrage rapide, commits, branches, fusion, rebase, travail collaboratif et bonnes pratiques.",
        "url": "https://git-scm.com/book/fr/v2",
        "child_prefix": "/book/fr/v2/",
        "duration": 420,
        "children": 20,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["Git", "GitHub"],
        "roles": ["Développeur", "Étudiant"],
    },
    *comptia.comptia_catalog_entries(),
]


def _fold(text):
    normalized = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in normalized if not unicodedata.combining(ch)).casefold()


def is_open_course_url(url):
    try:
        parsed = urlsplit(str(url or ""))
        return parsed.scheme == "https" and (parsed.hostname or "").lower() in OPEN_COURSE_HOSTS
    except ValueError:
        return False


def _canonical_key(url):
    parsed = urlsplit(str(url or ""))
    return ((parsed.hostname or "").lower(), parsed.path.rstrip("/"))


def _with_locale(url, language):
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if host in GOOGLE_HOSTS:
        hl = "fr" if language == "fr" else "en"
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, f"hl={hl}", ""))
    if host in AWS_HOSTS:
        path = parsed.path
        if language == "en" and path.startswith("/fr_fr/"):
            path = path[len("/fr_fr"):]
        elif language == "fr" and not path.startswith("/fr_fr/"):
            path = "/fr_fr" + path
        return urlunsplit((parsed.scheme, parsed.netloc, path, parsed.query, ""))
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))


class OpenPageParser(HTMLParser):
    def __init__(self, data):
        super().__init__(convert_charrefs=True)
        self.title_parts = []
        self.h1_active = False
        self.main_parts = []
        self.fallback_parts = []
        self.links = []
        self.skip_stack = []
        self.main_depth = 0
        self.feed(data)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag in {"script", "style", "noscript", "iframe", "svg", "nav", "footer", "header"}:
            self.skip_stack.append(tag)
            return
        if self.skip_stack:
            return
        if tag == "h1" and not self.title_parts:
            self.h1_active = True
        if tag in {"main", "article"} or (tag == "div" and (a.get("role") == "main" or "body" in (a.get("class") or "").split())):
            self.main_depth += 1
        if tag == "br":
            (self.main_parts if self.main_depth else self.fallback_parts).append("\n")

    def handle_endtag(self, tag):
        if self.skip_stack:
            if tag == self.skip_stack[-1]:
                self.skip_stack.pop()
            return
        if tag == "h1":
            self.h1_active = False
        if tag in {"p", "li", "h1", "h2", "h3", "h4", "pre", "tr", "section", "div"}:
            (self.main_parts if self.main_depth else self.fallback_parts).append("\n")
        if self.main_depth and tag in {"main", "article", "div"}:
            if tag in {"main", "article"}:
                self.main_depth = max(0, self.main_depth - 1)

    def handle_data(self, data):
        if self.skip_stack:
            return
        if self.h1_active:
            self.title_parts.append(data)
        if data.strip():
            target = self.main_parts if self.main_depth else self.fallback_parts
            target.append(data)

    @property
    def name(self):
        raw = " ".join("".join(self.title_parts).split())
        raw = re.sub(r"\s*(?:Restez organis[eé].*|Stay organized with collections.*|¶)$", "", raw, flags=re.IGNORECASE)
        return raw.strip()[:200]

    @property
    def text(self):
        main_raw = "".join(self.main_parts)
        fb_raw = "".join(self.fallback_parts)
        raw = main_raw if (len(main_raw.strip()) >= 120 or len(main_raw.strip()) >= len(fb_raw.strip())) else fb_raw
        lines = []
        for line in raw.splitlines():
            clean = " ".join(line.split())
            if not clean:
                continue
            if re.match(r"^(?:Restez organis[eé]|Stay organized|Enregistrer et classer|Save and categorize|Send feedback|Envoyer des commentaires|Was this helpful)", clean, flags=re.IGNORECASE):
                continue
            lines.append(clean)
        return "\n".join(lines)


def query_open_courses(*, provider="all", q="", kind="all", level="", page=1, page_size=24, imported_keys=None):
    imported_keys = imported_keys or {}
    tokens = [tok for tok in _fold(q).split() if tok]
    filtered = []
    for item in OPEN_COURSES:
        if provider in {"google", "aws", "comptia", "open"} and item["provider"] != provider:
            continue
        if kind in {"path", "module"} and item["kind"] != kind:
            continue
        if level:
            lvl_aliases = {"beginner": "debutant", "intermediate": "intermediaire", "advanced": "avance"}
            lvl_fold = lvl_aliases.get(_fold(level), _fold(level))
            if not any(_fold(l) == lvl_fold for l in item["levels"]):
                continue
        if tokens:
            haystack = _fold(" ".join([
                item["title"], item["summary"], item["provider_name"],
                *item["products"], *item["roles"], *item["levels"],
            ]))
            if any(not learn_import.token_in(tok, haystack) for tok in tokens):
                continue
        filtered.append(item)

    total = len(filtered)
    page_size = max(1, min(60, int(page_size)))
    pages = max(1, (total + page_size - 1) // page_size)
    page = max(1, min(pages, int(page)))
    slice_items = filtered[(page - 1) * page_size: page * page_size]

    def present(item):
        key = _canonical_key(item["url"])
        return {
            "uid": item["uid"],
            "provider": item["provider"],
            "provider_name": item["provider_name"],
            "kind": item["kind"],
            "title": item["title"],
            "summary": item["summary"],
            "url": item["url"],
            "official_url": item.get("official_url", item["url"]),
            "duration": item["duration"],
            "children": item["children"],
            "levels": item["levels"],
            "products": item["products"],
            "roles": item["roles"],
            "module_count": 0,
            "imported_id": imported_keys.get(key, ""),
        }

    google_total = sum(1 for c in OPEN_COURSES if c["provider"] == "google")
    aws_total = sum(1 for c in OPEN_COURSES if c["provider"] == "aws")
    comptia_total = sum(1 for c in OPEN_COURSES if c["provider"] == "comptia")
    open_total = sum(1 for c in OPEN_COURSES if c["provider"] == "open")
    return {
        "catalog_total": len(OPEN_COURSES),
        "google_total": google_total,
        "aws_total": aws_total,
        "comptia_total": comptia_total,
        "open_total": open_total,
        "paths_total": sum(1 for c in OPEN_COURSES if c["kind"] == "path"),
        "modules_total": sum(1 for c in OPEN_COURSES if c["kind"] == "module"),
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "items": [present(item) for item in slice_items],
    }


def _catalog_entry_for(url):
    key = _canonical_key(url)
    for item in OPEN_COURSES:
        if _canonical_key(item["url"]) == key:
            return item
    return None


def import_open_course(url, language, fetch, save):
    if not is_open_course_url(url):
        raise HTTPException(422, "Domaine de formation gratuite non pris en charge.")
    entry = _catalog_entry_for(url)
    root_url = _with_locale(entry["url"] if entry else url, language)
    overview_html = fetch(root_url)
    overview = OpenPageParser(overview_html)
    course_title = (entry["title"] if entry else "") or overview.name or urlsplit(root_url).path.strip("/").split("/")[-1]

    child_prefix = entry.get("child_prefix", "") if entry else ""
    base_host = (urlsplit(root_url).hostname or "").lower()
    child_urls = []
    if child_prefix:
        seen = {_canonical_key(root_url)}
        for href in overview.links:
            joined = urljoin(root_url, href)
            parsed = urlsplit(joined)
            if (parsed.hostname or "").lower() != base_host:
                continue
            if child_prefix not in parsed.path:
                continue
            clean = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
            key = _canonical_key(clean)
            if key in seen or clean.endswith((".png", ".jpg", ".svg", ".pdf", ".zip")):
                continue
            seen.add(key)
            child_urls.append(_with_locale(clean, language))
            if len(child_urls) >= MAX_LESSONS:
                break

    pages = []
    units = []
    if overview.text and len(overview.text) >= 160:
        intro_title = overview.name or course_title
        pages.append(f"{intro_title}\n\n{overview.text}")
        units.append({"title": intro_title, "url": root_url, "language": "fr-fr" if language == "fr" else "en-us", "text_available": True})

    if child_urls:
        def load_child(target):
            try:
                parsed_page = OpenPageParser(fetch(target))
                return target, parsed_page
            except HTTPException:
                return target, None

        with ThreadPoolExecutor(max_workers=6) as pool:
            for target, parsed_page in pool.map(load_child, child_urls):
                if not parsed_page or len(parsed_page.text) < 120:
                    continue
                unit_title = parsed_page.name or target.rstrip("/").split("/")[-1].replace("-", " ").title()
                pages.append(f"{unit_title}\n\n{parsed_page.text}")
                units.append({"title": unit_title, "url": target, "language": "fr-fr" if language == "fr" else "en-us", "text_available": True})

    if not pages:
        raise HTTPException(422, "Aucun contenu pédagogique exploitable trouvé pour cette formation.")

    source = {
        "url": entry["url"] if entry else url.split("?", 1)[0],
        "provider": "open-course",
        "provider_name": entry["provider_name"] if entry else base_host,
        "units": units,
    }
    return save(course_title, pages, [], ("source", source), preserve_layout=True)


# ───────────────────────── YOUTUBE COURSE VIDEO RESOLVER ─────────────────────────
CURATED_VIDEOS = [
    {
        "keywords": ("azure", "az-900", "az900", "microsoft cloud", "cloud computing"),
        "providers": ("microsoft", "all", ""),
        "videos": [
            {
                "id": "RcpqVTR9uQ8",
                "title": "Débutez avec le Cloud Azure et passez votre certification AZ-900 (Formation complète)",
                "channel": "eazytraining",
                "duration": "5:21:27",
            },
            {
                "id": "5abffC-K40c",
                "title": "Microsoft Azure Fundamentals (AZ-900) — Cours complet de certification",
                "channel": "freeCodeCamp.org",
                "duration": "8:21:49",
            },
        ],
    },
    {
        "keywords": ("google cloud", "gcp", "compute engine", "cloud computing"),
        "providers": ("google", "all", ""),
        "videos": [
            {
                "id": "UNjXIylykrs",
                "title": "Formation Complète Google Cloud (GCP) — 4h de Cours Gratuit + Pratique",
                "channel": "eazytraining",
                "duration": "3:42:36",
            },
            {
                "id": "DxRT-Z2E_x8",
                "title": "Bien débuter sur Google Cloud Platform (GCP) — Formation OnBoard complète",
                "channel": "SFEIR TV",
                "duration": "5:02:26",
            },
            {
                "id": "oImaX6ixD1g",
                "title": "Formation Google Cloud Platform (GCP) — Le Guide Complet pour Débutants",
                "channel": "Celesto Master",
                "duration": "56:59",
            },
        ],
    },
    {
        "keywords": ("machine learning", "crash course", "ml", "ia", "intelligence artificielle", "clustering", "gans"),
        "providers": ("google", "all", ""),
        "videos": [
            {
                "id": "SAUeGtyLsrk",
                "title": "Google Machine Learning Crash Course — Introduction officielle",
                "channel": "Google for Developers",
                "duration": "1:55",
            },
        ],
    },
    {
        "keywords": ("python",),
        "providers": ("open", "microsoft", "google", "all", ""),
        "videos": [
            {
                "id": "oUJolR5bX6g",
                "title": "Apprendre Python — Cours complet de programmation pour débutants",
                "channel": "CodeAvecJonathan",
                "duration": "2:16:13",
            },
            {
                "id": "1js3tX7Pw7c",
                "title": "Apprenez Python de Zéro : La Formation Complète Pour Débutants",
                "channel": "LeCoinStat",
                "duration": "2:08:48",
            },
        ],
    },
    {
        "keywords": ("servicenow", "csa", "itsm", "cmdb", "gliderecord", "pdi"),
        "providers": ("servicenow", "all", ""),
        "videos": [
            {
                "id": "SWnulBomY-8",
                "title": "Tout ce qu’il faut savoir pour débuter sur ServiceNow efficacement",
                "channel": "Code Café & Agilité",
                "duration": "28:40",
            },
            {
                "id": "VVpUR8lb5aU",
                "title": "Intégration ServiceNow de A à Z : Guide complet (API & REST)",
                "channel": "The Glide Script",
                "duration": "44:51",
            },
            {
                "id": "OsrChT77aeQ",
                "title": "ServiceNow — Tutoriel sur l’API REST scriptée étape par étape",
                "channel": "Servicenow Training & Placement",
                "duration": "14:10",
            },
            {
                "id": "eNTBEmNRT2c",
                "title": "Certification ServiceNow CSA : l’examen et ses 6 domaines",
                "channel": "Snow Training",
                "duration": "4:24",
            },
        ],
    },
]


def _format_video(entry):
    vid = entry["id"]
    return {
        "id": vid,
        "title": entry["title"][:160],
        "channel": entry.get("channel", "")[:80],
        "duration": entry.get("duration", "")[:24],
        "url": f"https://www.youtube.com/watch?v={vid}",
        "embed_url": f"https://www.youtube-nocookie.com/embed/{vid}?rel=0",
        "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
    }


def _curated_videos_for(query, provider=""):
    folded = _fold(query)
    prov = (provider or "").lower()
    seen = set()
    matches = []
    for group in CURATED_VIDEOS:
        if prov and prov not in group["providers"]:
            continue
        if any(kw in folded for kw in group["keywords"]):
            for v in group["videos"]:
                if v["id"] not in seen:
                    seen.add(v["id"])
                    matches.append(_format_video(v))
    return matches


def parse_youtube_search_html(html, limit=4):
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html)
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return []
    found = []
    seen = set()

    def walk(obj):
        if len(found) >= limit:
            return
        if isinstance(obj, dict):
            vr = obj.get("videoRenderer")
            if isinstance(vr, dict):
                vid = vr.get("videoId", "")
                if vid and re.fullmatch(r"[A-Za-z0-9_-]{11}", vid) and vid not in seen:
                    title = "".join(r.get("text", "") for r in vr.get("title", {}).get("runs", []))
                    channel = "".join(r.get("text", "") for r in vr.get("ownerText", {}).get("runs", []))
                    duration = (vr.get("lengthText") or {}).get("simpleText", "")
                    if title:
                        seen.add(vid)
                        found.append(_format_video({
                            "id": vid, "title": title, "channel": channel, "duration": duration
                        }))
                return
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(data)
    return found


def find_course_videos(query, language="fr", provider="", fetch_html=None, limit=4):
    clean_q = " ".join((query or "").split())[:140]
    if not clean_q:
        return []
    cache_key = (_fold(clean_q), language, (provider or "").lower())
    cached = _VIDEO_CACHE.get(cache_key)
    if cached and (time.monotonic() - cached[0]) < _VIDEO_TTL:
        return cached[1][:limit]

    curated = _curated_videos_for(clean_q, provider)
    live = []
    if fetch_html is not None:
        suffix = "formation cours francais" if language == "fr" else "full course tutorial"
        search_q = f"{clean_q} {suffix}"
        url = f"https://{YOUTUBE_HOST}/results?search_query={quote_plus(search_q)}"
        try:
            html = fetch_html(url)
            live = parse_youtube_search_html(html, limit=limit)
        except Exception:
            live = []

    merged = []
    seen = set()
    for item in [*live, *curated]:
        if item["id"] not in seen:
            seen.add(item["id"])
            merged.append(item)
        if len(merged) >= limit:
            break
    _VIDEO_CACHE[cache_key] = (time.monotonic(), merged)
    return merged
