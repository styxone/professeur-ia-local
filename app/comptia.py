"""Structured official-objective CompTIA certification curriculum (12 complete courses, 100% free & offline-ready)."""

COMPTIA_COURSES = [
    {
        "uid": "comptia.itf.tech-plus",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "path",
        "title": "CompTIA Tech+ / ITF+ (FC0-U71) — Fondamentaux de l’Informatique",
        "summary": "Certification d’entrée idéale pour débuter en informatique : concepts IT, infrastructure matérielle, applications logicielles, bases de données, développement et cybersécurité.",
        "url": "https://www.comptia.org/certifications/tech",
        "duration": 240,
        "levels": ["Débutant"],
        "products": ["CompTIA", "Tech+", "ITF+"],
        "roles": ["Débutant", "Support IT"],
        "modules": [
            (
                "Domaine 1 (17 %) — Concepts informatiques et terminologie",
                "Comprendre le traitement de l’information (entrée, traitement, sortie, stockage), les systèmes de numération (binaire, décimal, hexadécimal), les unités de mesure (bit, octet, Ko, Mo, Go, To, MHz, GHz, Mbps, Gbps) et la méthodologie de dépannage en 6 étapes de CompTIA : identifier le problème, établir une théorie, tester la théorie, établir un plan d’action, vérifier le fonctionnement complet et documenter les résultats.",
            ),
            (
                "Domaine 2 (22 %) — Infrastructure matérielle et réseaux de base",
                "Identifier les composants internes d’un ordinateur : processeur (CPU), mémoire vive (RAM volatile), stockage persistant (SSD NVMe, HDD), carte mère, alimentation et périphériques (USB-C, HDMI, DisplayPort, Thunderbolt). Maîtriser les types de réseaux (LAN, WAN, WLAN, PAN), les équipements de base (routeur, commutateur/switch, point d’accès Wi-Fi, modem) et les services clés (DHCP pour l’attribution d’adresses IP, DNS pour la résolution de noms).",
            ),
            (
                "Domaine 3 (18 %) — Applications, systèmes d’exploitation et Cloud",
                "Rôle d’un système d’exploitation (Windows, macOS, Linux, iOS, Android) : gestion des processus, mémoire, pilotes, système de fichiers (NTFS, APFS, ext4) et interfaces (GUI vs CLI). Différencier les logiciels locaux, les applications Web et les modèles Cloud (SaaS, PaaS, IaaS) ainsi que les licences logicielles (propriétaire, open source, abonnement).",
            ),
            (
                "Domaine 4 (12 %) — Concepts de développement logiciel",
                "Découvrir la logique de programmation : variables, constantes, tableaux, structures conditionnelles (if/else), boucles (for/while), fonctions et objets. Comparer les langages compilés (C, C++, Go), interprétés (Python, JavaScript), de balisage (HTML, XML) et de requête (SQL).",
            ),
            (
                "Domaine 5 (11 %) — Fondamentaux des bases de données",
                "Distinction entre données structurées (bases relationnelles SQL : tables, lignes, colonnes, clés primaires et étrangères) et non structurées (NoSQL, documents JSON, fichiers multimédias). Opérations CRUD fondamentales (CREATE, SELECT/READ, UPDATE, DELETE) et importance des sauvegardes et contrôles d’accès.",
            ),
            (
                "Domaine 6 (20 %) — Principes essentiels de sécurité informatique",
                "Triade CIA : Confidentialité (chiffrement, contrôle d’accès), Intégrité (hachage, signatures numériques), Disponibilité (redondance, sauvegardes 3-2-1). Authentification multifactorielle (MFA), gestionnaires de mots de passe, phishing, ingénierie sociale, logiciels malveillants (ransomware, cheval de Troie, spyware) et bonnes pratiques de navigation sécurisée (HTTPS/TLS, VPN).",
            ),
        ],
    },
    {
        "uid": "comptia.a-plus.core1",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "path",
        "title": "CompTIA A+ Core 1 (220-1101 / 220-1201) — Matériel, Réseaux & Dépannage",
        "summary": "Première moitié de la certification CompTIA A+ : appareils mobiles, réseaux TCP/IP et ports essentiels, composants PC, virtualisation/cloud et dépannage matériel.",
        "url": "https://www.comptia.org/certifications/a",
        "duration": 360,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["CompTIA", "A+", "Hardware"],
        "roles": ["Technicien support", "Administrateur"],
        "modules": [
            (
                "Domaine 1 (15 %) — Appareils mobiles et connectivité",
                "Remplacement matériel sur ordinateurs portables (batterie, clavier, RAM SO-DIMM, SSD M.2, carte Wi-Fi/antennes), types d’écrans (LCD IPS, OLED, Mini-LED, numériseur tactile). Connectivité mobile : Bluetooth, NFC, 5G/LTE, eSIM, USB-C/Lightning, stations d’accueil et gestion MDM (Mobile Device Management) pour appareils d’entreprise.",
            ),
            (
                "Domaine 2 (20 %) — Réseaux, ports TCP/UDP et Wi-Fi",
                "Mémoriser les ports incontournables de l’examen A+ : FTP (20/21), SSH (22), Telnet (23), SMTP (25), DNS (53), DHCP (67/68), HTTP (80), POP3 (110), IMAP (143), HTTPS (443), SMB (445), RDP (3389). Normes Wi-Fi (802.11ac/Wi-Fi 5, 802.11ax/Wi-Fi 6/6E, 2,4 GHz vs 5 GHz vs 6 GHz), câblage Ethernet (Cat 5e, Cat 6, Cat 6a, T568A/T568B), fibre optique (monomode vs multimode), VLAN, VPN, IPv4/IPv6, APIPA (169.254.x.x) et outils (ping, tracert, ipconfig, nslookup).",
            ),
            (
                "Domaine 3 (25 %) — Matériel PC, stockage RAID et imprimantes",
                "Cartes mères (ATX, micro-ATX, Mini-ITX), BIOS/UEFI, TPM 2.0, Secure Boot, RAM (DDR4/DDR5, ECC, double canal), alimentations modulaires (80 PLUS). Niveaux RAID essentiels : RAID 0 (striping, vitesse, 0 tolérance), RAID 1 (miroir, tolérance 1 disque), RAID 5 (parité répartie, min 3 disques), RAID 10 (miroir + striping, min 4 disques). Imprimantes laser (les 7 étapes : traitement, charge, exposition, développement, transfert, fusion, nettoyage), jet d’encre et thermiques.",
            ),
            (
                "Domaine 4 (11 %) — Virtualisation et Cloud Computing",
                "Hyperviseurs de Type 1 (bare-metal : ESXi, Hyper-V, KVM) vs Type 2 (hébergé : VirtualBox, VMware Workstation). Ressources virtuelles (vCPU, vRAM, vNIC, snapshots, sécurité VM escape). Caractéristiques du Cloud selon le NIST : libre-service à la demande, élasticité rapide, mutualisation des ressources, service mesuré, modèles IaaS / PaaS / SaaS et Cloud public, privé ou hybride.",
            ),
            (
                "Domaine 5 (29 %) — Dépannage matériel et réseau",
                "Appliquer rigoureusement la méthodologie CompTIA face aux pannes courantes : POST / codes sonores, surchauffe CPU, alimentation défaillante, BSOD, cliquetis disque dur / alertes S.M.A.R.T., défauts d’affichage, perte de connectivité réseau (câble, IP APIPA, passerelle, DNS), bourrages papier et traces sur imprimantes laser.",
            ),
        ],
    },
    {
        "uid": "comptia.a-plus.core2",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "path",
        "title": "CompTIA A+ Core 2 (220-1102 / 220-1202) — OS, Sécurité & Procédures IT",
        "summary": "Seconde moitié de CompTIA A+ : administration Windows, Linux et macOS, sécurité des postes, suppression de malwares, dépannage logiciel et procédures professionnelles.",
        "url": "https://www.comptia.org/certifications/a",
        "duration": 360,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["CompTIA", "A+", "Windows", "Linux"],
        "roles": ["Technicien support", "Administrateur"],
        "modules": [
            (
                "Domaine 1 (31 %) — Systèmes d’exploitation Windows, macOS et Linux",
                "Éditions Windows 10/11 (Home, Pro, Enterprise : BitLocker, jonction Active Directory / Entra ID, stratégies de groupe gpedit.msc). Ligne de commande Windows : dir, cd, robocopy, xcopy, sfc /scannow, dism, chkdsk, netstat, taskkill, gpupdate /force. Outils d’administration : Gestionnaire des tâches, Observateur d’événements, Gestion des disques, services.msc, regedit. Commandes Linux clés : ls, cd, grep, chmod, chown, sudo, apt/dnf, ps, top, df, ip, systemctl. Spécificités macOS : Time Machine, Spotlight, FileVault, Terminal.",
            ),
            (
                "Domaine 2 (25 %) — Sécurité des postes, réseaux domestiques et malwares",
                "Sécurité physique (badges, caméras, verrous Kensington) et logique (Active Directory, ACL NTFS, principe du moindre privilège, BitLocker/EFS). Sécurisation Wi-Fi (WPA3-SAE, WPA2-AES, désactivation WPS, changement identifiants admin). Procédure CompTIA de suppression de malwares en 7 étapes : détecter, mettre en quarantaine, désactiver la restauration système, analyser/nettoyer en mode sans échec, planifier mises à jour, réactiver la restauration et sensibiliser l’utilisateur.",
            ),
            (
                "Domaine 3 (22 %) — Dépannage logiciel et systèmes mobiles",
                "Résoudre les écrans bleus (BSOD), échecs de démarrage (WinRE, bootrec, mode sans échec), lenteurs système, crashs applicatifs, profils corrompus et erreurs de mise à jour Windows. Dépannage iOS/Android : consommation excessive batterie, surchauffe, blocage d’applications, réinitialisation usine et sécurité contre applications malveillantes.",
            ),
            (
                "Domaine 4 (22 %) — Procédures opérationnelles, scripting et sécurité électrique",
                "Documentation, gestion des tickets, gestion du changement (planification, analyse d’impact, plan de retour arrière/rollback), plans de sauvegarde (complète, incrémentielle, différentielle) et onduleurs (UPS). Sécurité électrostatique (ESD : bracelet antistatique, tapis), fiches de données de sécurité (SDS). Bases des scripts (.ps1 PowerShell, .bat, .sh Bash, .py Python), accès à distance sécurisé (RDP, SSH, VPN) et communication professionnelle avec les utilisateurs.",
            ),
        ],
    },
    {
        "uid": "comptia.network-plus",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "path",
        "title": "CompTIA Network+ (N10-009) — Réseaux, Routage, Subnetting & Sécurité",
        "summary": "Certification réseau de référence : modèle OSI, TCP/IP, découpage en sous-réseaux (CIDR), VLAN, routage dynamique, Wi-Fi d’entreprise, sécurité réseau et diagnostic.",
        "url": "https://www.comptia.org/certifications/network",
        "duration": 420,
        "levels": ["Intermédiaire"],
        "products": ["CompTIA", "Network+", "Réseau"],
        "roles": ["Administrateur réseau", "Architecte cloud"],
        "modules": [
            (
                "Domaine 1 (23 %) — Concepts réseau, modèle OSI et adressage IP / Subnetting",
                "Les 7 couches du modèle OSI (Physique, Liaison de données, Réseau, Transport, Session, Présentation, Application) et correspondance TCP/IP. Encapsulation (bits, trames, paquets, segments). Adressage IPv4 privé RFC 1918 (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16), masques CIDR (/24 = 254 hôtes, /25 = 126, /26 = 62, /27 = 30, /28 = 14, /30 = 2), VLSM, NAT/PAT et IPv6 (unicast global 2000::/3, link-local fe80::/10, SLAAC). Architecture Cloud réseau (VPC, transit gateway, SD-WAN, SASE).",
            ),
            (
                "Domaine 2 (20 %) — Implémentation réseau, commutation (Switching) et routage",
                "Commutation couche 2 : tables MAC, VLAN (802.1Q trunking), Spanning Tree Protocol (STP/RSTP) contre les boucles, agrégation de liens (LACP). Routage couche 3 : routes statiques, route par défaut (0.0.0.0/0), protocoles dynamiques OSPF (état de liens, coût/bande passante), BGP (routage Internet AS), FHRP (HSRP/VRRP) pour la redondance de passerelle. Réseaux sans fil d’entreprise : canaux non chevauchants (1, 6, 11 en 2,4 GHz), 802.1X/RADIUS, WPA3-Enterprise.",
            ),
            (
                "Domaine 3 (19 %) — Opérations réseau, supervision et haute disponibilité",
                "Services réseau critiques : DNS (enregistrements A, AAAA, CNAME, MX, TXT, PTR, SPF/DKIM/DMARC), DHCP (processus DORA, relais IP helper), NTP (synchronisation horaire). Supervision : SNMPv3, Syslog, NetFlow/sFlow, sondes SIEM. Haute disponibilité : équilibrage de charge (Load Balancer), active-active vs active-passive, SLA, RTO (Recovery Time Objective) et RPO (Recovery Point Objective).",
            ),
            (
                "Domaine 4 (14 %) — Sécurité réseau et architecture Zero Trust",
                "Segmentation réseau (DMZ, VLAN isolés, micro-segmentation), pare-feu stateful et NGFW, listes de contrôle d’accès (ACL), IDS/IPS, contrôle d’accès réseau (NAC 802.1X), sécurité des ports (Port Security, DHCP Snooping, Dynamic ARP Inspection). Attaques réseau courantes : ARP spoofing, DNS poisoning, DDoS, VLAN hopping, Evil Twin, Man-in-the-Middle, et protection via IPSec/WireGuard VPN.",
            ),
            (
                "Domaine 5 (24 %) — Dépannage réseau avancé et outils CLI",
                "Diagnostic couche par couche (approche bottom-up ou top-down). Maîtrise des outils logiciels : ping, traceroute/tracert, ipconfig/ip addr, nslookup/dig, arp -a, netstat/ss, route, tcpdump et Wireshark. Outils matériels : testeur de câbles, générateur de tonalité, OTDR fibre optique, analyseur Wi-Fi. Résolution de duplex mismatch, boucles STP, erreurs MTU, conflits IP, pannes DNS/DHCP et interférences radio.",
            ),
        ],
    },
    {
        "uid": "comptia.security-plus",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "path",
        "title": "CompTIA Security+ (SY0-701) — Cybersécurité, SOC, Architecture & GRC",
        "summary": "La certification mondiale n°1 en cybersécurité : cryptographie, Zero Trust, menaces et vulnérabilités, architecture sécurisée, opérations SOC/SIEM et gouvernance/conformité.",
        "url": "https://www.comptia.org/certifications/security",
        "duration": 480,
        "levels": ["Intermédiaire"],
        "products": ["CompTIA", "Security+", "Cybersécurité"],
        "roles": ["Analyste sécurité", "Administrateur", "Architecte cloud"],
        "modules": [
            (
                "Domaine 1 (12 %) — Concepts généraux de sécurité, Zero Trust et Cryptographie",
                "Contrôles de sécurité par catégorie (technique, managérial, opérationnel, physique) et par fonction (préventif, dissuasif, détectif, correctif, compensatoire). Triade CIA + Non-répudiation + AAA (Authentification, Autorisation, Traçabilité). Architecture Zero Trust (plan de contrôle vs plan de données, vérification continue, moindre privilège). Cryptographie : chiffrement symétrique (AES-256), asymétrique (RSA, ECC), hachage (SHA-256), PKI, certificats X.509, OCSP/CRL, HSM et TPM.",
            ),
            (
                "Domaine 2 (22 %) — Acteurs de menaces, vulnérabilités et techniques d’attaque",
                "Acteurs (États-nations/APT, cybercriminels, hacktivistes, menaces internes, shadow IT). Ingénierie sociale (phishing, spear phishing, vishing, smishing, BEC, typosquatting). Vulnérabilités applicatives OWASP : injection SQL, XSS, CSRF, débordement de tampon, conditions de concurrence, mauvaise configuration cloud, vulnérabilités de la chaîne logistique et Zero-Day. Malwares : ransomware, rootkit, keylogger, botnet, vers, bombes logiques. Indicateurs de compromission (IoC).",
            ),
            (
                "Domaine 3 (18 %) — Architecture de sécurité, Cloud et résilience",
                "Modèles Cloud (responsabilité partagée IaaS/PaaS/SaaS), Infrastructure as Code (IaC), conteneurs, microservices et serverless. Sécurisation réseau : pare-feu NGFW, WAF, proxy inverse, bastion/jump server, VPN, SD-WAN, zones isolées (air-gap, OT/ICS/SCADA). Protection des données : classification, DLP (Data Loss Prevention), chiffrement au repos/en transit/en cours d’utilisation, tokenisation et masquage. Résilience : haute disponibilité, sites chauds/tièdes/froids, sauvegardes immuables, tests de reprise.",
            ),
            (
                "Domaine 4 (28 %) — Opérations de sécurité, IAM, SIEM et Réponse à incident",
                "Durcissement des systèmes (baselines CIS, désactivation services inutiles, gestion des correctifs, EDR/XDR). Gestion des identités et accès (IAM) : SSO, fédération SAML 2.0, OAuth 2.0, OpenID Connect, MFA, PAM (gestion des accès privilégiés), RBAC/ABAC. Gestion des vulnérabilités : scans authentifiés vs non authentifiés, scores CVSS, CVE, remédiation et tests d’intrusion. Opérations SOC : SIEM, SOAR, corrélation de journaux, analyse forensique (ordre de volatilité, chaîne de conservation) et cycle de réponse à incident NIST (Préparation, Détection/Analyse, Confinement, Éradication, Récupération, Retour d’expérience).",
            ),
            (
                "Domaine 5 (20 %) — Gouvernance, gestion des risques et conformité (GRC)",
                "Politiques, standards, procédures et lignes directrices (AUP, SLA, NDA, MOU, MSA). Gestion des risques : analyse qualitative vs quantitative (SLE = AV × EF, ALE = SLE × ARO), stratégies (éviter, transférer/assurance, atténuer, accepter). Conformité réglementaire et vie privée : RGPD, ISO 27001, NIST CSF, PCI-DSS, HIPAA, SOC 2. Audits internes/externes, sensibilisation sécurité et évaluation des risques fournisseurs.",
            ),
        ],
    },
    {
        "uid": "comptia.cloud-plus",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "path",
        "title": "CompTIA Cloud+ (CV0-004) — Architecture, Sécurité & Opérations Multi-Cloud",
        "summary": "Certification multi-cloud neutre (AWS, Azure, GCP) : architecture cloud, déploiement automatisé IaC, sécurité cloud, DevOps/CI-CD, opérations et dépannage.",
        "url": "https://www.comptia.org/certifications/cloud",
        "duration": 360,
        "levels": ["Intermédiaire"],
        "products": ["CompTIA", "Cloud+", "Multi-Cloud"],
        "roles": ["Architecte cloud", "DevOps"],
        "modules": [
            (
                "Domaine 1 (23 %) — Architecture Cloud et conception haute disponibilité",
                "Comparaison des modèles IaaS, PaaS, SaaS, FaaS/Serverless et déploiements public, privé, hybride et multi-cloud. Conception résiliente : zones de disponibilité (AZ), régions, auto-scaling horizontal vs vertical, équilibrage de charge, CDN, stockage objet/bloc/fichier et optimisation FinOps des coûts cloud.",
            ),
            (
                "Domaine 2 (19 %) — Déploiement, Infrastructure as Code (IaC) et Conteneurs",
                "Déploiement automatisé avec Terraform, CloudFormation, Bicep et Ansible. Conteneurisation Docker, orchestration Kubernetes (Pods, Services, Ingress, Helm), registres d’images sécurisés et stratégies de mise en production sans interruption : Blue/Green, Canary et Rolling Update.",
            ),
            (
                "Domaine 3 (19 %) — Opérations Cloud, sauvegardes et reprise après sinistre",
                "Gestion des ressources, étiquetage (tagging), quotas, surveillance des métriques/logs/traces (observabilité), gestion des correctifs sans coupure, réplication inter-régions et tests réguliers des plans PRA/PCA (RTO/RPO).",
            ),
            (
                "Domaine 4 (19 %) — Sécurité Cloud, IAM et conformité",
                "Modèle de responsabilité partagée, gestion des identités fédérées et rôles temporaires (IAM), gestion des secrets (Vault/KMS), chiffrement des volumes/buckets, sécurité réseau VPC (Security Groups, NACLs, Private Endpoints), CSPM (Cloud Security Posture Management) et scan d’images de conteneurs.",
            ),
            (
                "Domaine 5 (10 %) — Fondamentaux DevOps et pipelines CI/CD",
                "Intégration et déploiement continus (GitHub Actions, GitLab CI, Jenkins), gestion de versions Git, tests automatisés, DevSecOps (SAST, DAST, analyse de dépendances) et webhooks d’automatisation.",
            ),
            (
                "Domaine 6 (10 %) — Dépannage Cloud",
                "Résolution des pannes de connectivité VPC/DNS/pare-feu, erreurs de permissions IAM, saturation de ressources (CPU, mémoire, IOPS), échecs de déploiement IaC/conteneurs et dérives de configuration.",
            ),
        ],
    },
    {
        "uid": "comptia.linux-plus",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "path",
        "title": "CompTIA Linux+ (XK0-005) — Administration Système, Sécurité & Scripting",
        "summary": "Maîtriser l’administration Linux professionnelle : gestion système, systemd, stockage LVM, réseau, pare-feu, SELinux/AppArmor, conteneurs et automatisation Bash/Git.",
        "url": "https://www.comptia.org/certifications/linux",
        "duration": 360,
        "levels": ["Intermédiaire"],
        "products": ["CompTIA", "Linux+", "Linux"],
        "roles": ["Administrateur système", "DevOps"],
        "modules": [
            (
                "Domaine 1 (32 %) — Gestion du système, démarrage, stockage et paquets",
                "Hiérarchie FHS (/etc, /var, /usr, /opt, /proc, /sys), séquence de démarrage (UEFI → GRUB2 → noyau → systemd). Gestion des services (systemctl, journalctl), processus (ps, top, htop, nice, kill), gestionnaires de paquets (apt/dpkg, dnf/rpm), stockage avancé (lsblk, fdisk/parted, ext4/XFS, montage /etc/fstab, LVM : pvcreate, vgcreate, lvextend, RAID mdadm).",
            ),
            (
                "Domaine 2 (21 %) — Sécurité Linux, permissions, pare-feu et MAC",
                "Utilisateurs et groupes (/etc/passwd, /etc/shadow, useradd, usermod, visudo), permissions standard (chmod, chown, umask), bits spéciaux (SUID, SGID, Sticky Bit) et ACL (setfacl/getfacl). Durcissement SSH (clés Ed25519, Disable Root Login, Fail2ban), pare-feu (firewalld, ufw, nftables/iptables) et contrôle d’accès obligatoire (SELinux en mode Enforcing, contextes chcon/restorecon, AppArmor).",
            ),
            (
                "Domaine 3 (20 %) — Scripting Bash, Conteneurs et Automatisation",
                "Écriture de scripts shell Bash : shebang #!/usr/bin/env bash, variables, conditions [[ ]], boucles for/while, redirections (>, >>, 2>&1, pipes |), outils texte (grep, sed, awk, cut, sort, uniq, xargs). Planification (cron, systemd timers). Conteneurs (Docker/Podman, images, volumes, réseaux) et automatisation (Git, Ansible playbooks, YAML).",
            ),
            (
                "Domaine 4 (27 %) — Dépannage Linux (Stockage, Réseau, CPU & Services)",
                "Analyser la saturation disque/inodes (df -h, df -i, du -sh), charge CPU/mémoire (uptime, vmstat, iostat, free -h, OOM killer), connectivité réseau (ip a, ip r, ss -tulnp, dig, curl, tcpdump, /etc/resolv.conf, NetworkManager nmcli) et journaux système (/var/log, journalctl -xeu).",
            ),
        ],
    },
    {
        "uid": "comptia.cysa-plus",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "path",
        "title": "CompTIA CySA+ (CS0-003) — Analyste Cybersécurité, SOC & Threat Hunting",
        "summary": "Certification défensive avancée pour analystes SOC : opérations de sécurité, gestion des vulnérabilités, analyse SIEM/journaux, réponse à incident et reporting.",
        "url": "https://www.comptia.org/certifications/cybersecurity-analyst",
        "duration": 360,
        "levels": ["Intermédiaire", "Avancé"],
        "products": ["CompTIA", "CySA+", "SOC"],
        "roles": ["Analyste SOC", "Ingénieur sécurité"],
        "modules": [
            (
                "Domaine 1 (33 %) — Opérations de sécurité, SIEM et Threat Hunting",
                "Architecture SOC, corrélation d’événements dans un SIEM (Splunk, Microsoft Sentinel, Elastic), analyse de paquets réseau (Wireshark, Zeek), détection d’activité malveillante sur postes (Sysmon, EDR, processus suspects, persistance registre/cron), Threat Intelligence (STIX/TAXII, MITRE ATT&CK, Diamond Model, Cyber Kill Chain) et hypothèses de Threat Hunting.",
            ),
            (
                "Domaine 2 (30 %) — Gestion des vulnérabilités et priorisation",
                "Cycle complet de gestion des vulnérabilités : découverte d’actifs, scans authentifiés/agents (Nessus, OpenVAS, Qualys), interprétation CVSS v3.1/v4.0, EPSS et catalogue KEV (CISA), élimination des faux positifs, vulnérabilités Web/API (OWASP Top 10) et contrôles compensatoires lorsqu’un correctif est impossible.",
            ),
            (
                "Domaine 3 (20 %) — Gestion et réponse aux incidents",
                "Préparation de playbooks SOAR, triage et classification d’incidents, confinement réseau/identité (isolation EDR, révocation de jetons), éradication de la persistance, récupération validée, analyse forensique mémoire/disque et rapport post-incident (Root Cause Analysis).",
            ),
            (
                "Domaine 4 (17 %) — Reporting, métriques et communication",
                "Indicateurs clés SOC : MTTD (Mean Time to Detect), MTTR (Mean Time to Respond), taux de faux positifs, couverture SLA. Rédaction de rapports adaptés à la direction (risque métier) vs aux équipes techniques (remédiation précise) et gestion de la conformité.",
            ),
        ],
    },
    {
        "uid": "comptia.pentest-plus",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "path",
        "title": "CompTIA PenTest+ (PT0-003) — Tests d’Intrusion & Sécurité Offensive Éthique",
        "summary": "Méthodologie complète de pentest éthique : cadrage légal, reconnaissance, analyse de vulnérabilités, exploitation contrôlée, post-exploitation et rapport professionnel.",
        "url": "https://www.comptia.org/certifications/pentest",
        "duration": 360,
        "levels": ["Avancé"],
        "products": ["CompTIA", "PenTest+", "Offensive"],
        "roles": ["Pentester", "Ingénieur sécurité"],
        "modules": [
            (
                "Domaine 1 (14 %) — Cadrage, aspects légaux et règles d’engagement (RoE)",
                "Autorisation écrite obligatoire, Statement of Work (SOW), Master Services Agreement (MSA), NDA, règles d’engagement (périmètre IP/domaines, plages horaires, méthodes autorisées ou interdites, contacts d’urgence). Différence boîte noire (Black Box), boîte grise (Gray Box) et boîte blanche (White Box).",
            ),
            (
                "Domaine 2 (22 %) — Reconnaissance et scan de vulnérabilités",
                "OSINT passif (WHOIS, DNS, Shodan, certificats CT, dépôts publics) et reconnaissance active (Nmap : scans SYN -sS, versions -sV, scripts NSE, découverte d’hôtes). Énumération de services (SMB, SNMP, LDAP, HTTP) et cartographie de la surface d’attaque.",
            ),
            (
                "Domaine 3 (30 %) — Attaques et exploitation contrôlée",
                "Exploitation réseau (MITM, relais SMB/NTLM, attaques Active Directory Kerberoasting / BloodHound), applications Web (OWASP : SQLi, XSS, SSRF, IDOR, désérialisation avec Burp Suite / OWASP ZAP), tests Wi-Fi, cloud (IAM mal configuré, buckets exposés) et ingénierie sociale encadrée.",
            ),
            (
                "Domaine 4 (18 %) — Post-exploitation, mouvement latéral et nettoyage",
                "Élévation de privilèges Linux/Windows, analyse de permissions, tunneling et pivoting sécurisé, persistance temporaire documentée, nettoyage complet des artefacts de test (comptes créés, fichiers, shells) en fin de mission.",
            ),
            (
                "Domaine 5 (16 %) — Rapport d’audit, remédiation et outils de scripting",
                "Rédaction d’un rapport exécutif et technique avec preuves reproductibles, scores CVSS et recommandations priorisées. Lecture et adaptation de scripts d’automatisation Python, Bash et PowerShell.",
            ),
        ],
    },
    {
        "uid": "comptia.securityx-casp",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "path",
        "title": "CompTIA SecurityX / CASP+ (CAS-005) — Architecture & Ingénierie Sécurité Avancée",
        "summary": "Certification expert en cybersécurité d’entreprise : gouvernance avancée, architecture Zero Trust complexe, ingénierie sécurité cloud/hybride et opérations de crise.",
        "url": "https://www.comptia.org/certifications/securityx",
        "duration": 420,
        "levels": ["Avancé"],
        "products": ["CompTIA", "SecurityX", "CASP+"],
        "roles": ["Architecte sécurité", "CISO / Expert"],
        "modules": [
            (
                "Domaine 1 (20 %) — Gouvernance, risque et conformité à l’échelle entreprise",
                "Alignement de la stratégie sécurité avec les objectifs métier, cadres SABSA / TOGAF / NIST RMF, gestion des risques tiers complexes, continuité d’activité mondiale et conformité multi-juridictions.",
            ),
            (
                "Domaine 2 (27 %) — Architecture de sécurité d’entreprise",
                "Conception Zero Trust bout-en-bout, architecture hybride/multi-cloud résiliente, segmentation avancée IT/OT, ingénierie IAM fédérée à grande échelle et sécurité dès la conception (Secure by Design).",
            ),
            (
                "Domaine 3 (31 %) — Ingénierie de sécurité et cryptographie avancée",
                "PKI d’entreprise, HSM, chiffrement homomorphe/post-quantique, durcissement avancé des systèmes/conteneurs/Kubernetes, sécurité des pipelines DevSecOps, SBOM et contrôle matériel sécurisé.",
            ),
            (
                "Domaine 4 (22 %) — Opérations de sécurité avancées et gestion de crise",
                "Détection comportementale avancée, rétro-ingénierie de base, chasse aux menaces APT, automatisation SOAR à grande échelle et coordination technique lors de crises cyber majeures.",
            ),
        ],
    },
    {
        "uid": "comptia.server-plus",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "module",
        "title": "CompTIA Server+ (SK0-005) — Infrastructure Serveur, Stockage & Haute Disponibilité",
        "summary": "Maîtriser le déploiement, l’administration, la sécurisation et le dépannage des serveurs physiques et virtualisés en datacenter.",
        "url": "https://www.comptia.org/certifications/server",
        "duration": 300,
        "levels": ["Intermédiaire"],
        "products": ["CompTIA", "Server+", "Infrastructure"],
        "roles": ["Administrateur système", "Ingénieur infrastructure"],
        "modules": [
            (
                "Domaine 1 (18 %) — Matériel serveur et stockage datacenter",
                "Formats rack (1U, 2U, 4U), serveurs lames, alimentations redondantes, gestion hors bande (iDRAC, iLO, IPMI/BMC), refroidissement allée chaude/froide, stockage DAS, NAS, SAN (iSCSI, Fibre Channel) et RAID matériel.",
            ),
            (
                "Domaine 2 (30 %) — Administration serveur, virtualisation et haute disponibilité",
                "Déploiement Windows Server & Linux Server, rôles réseau (AD DS, DNS, DHCP, certificats), clustering de basculement (Failover Cluster), répartition de charge, gestion de licences et mise à jour centralisée.",
            ),
            (
                "Domaine 3 (24 %) — Sécurité serveur et reprise après sinistre",
                "Sécurité physique datacenter (sas, contrôle d’accès, caméras), durcissement OS serveur, chiffrement des données, sauvegardes 3-2-1 immuables, réplication et plans de reprise (DRP).",
            ),
            (
                "Domaine 4 (28 %) — Dépannage matériel, OS, stockage et réseau serveur",
                "Diagnostic des pannes matérielles serveur (LED santé, journaux BMC, mémoire ECC, reconstruction RAID), goulots d’étranglement I/O, pannes de démarrage et conflits réseau.",
            ),
        ],
    },
    {
        "uid": "comptia.data-plus",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "module",
        "title": "CompTIA Data+ (DA0-001) — Analyse de Données, Statistiques & Visualisation",
        "summary": "Transformer les données brutes en décisions métier : modélisation, nettoyage ETL, statistiques descriptives/inférentielles, tableaux de bord BI et gouvernance.",
        "url": "https://www.comptia.org/certifications/data",
        "duration": 240,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["CompTIA", "Data+", "Data"],
        "roles": ["Data Analyst", "Business Analyst"],
        "modules": [
            (
                "Domaine 1 (15 %) — Concepts de données et environnements analytiques",
                "Schémas en étoile et en flocon, entrepôts de données (Data Warehouse), lacs de données (Data Lake), types de données, qualité des données et formats d’échange (CSV, JSON, Parquet, XML).",
            ),
            (
                "Domaine 2 (25 %) — Extraction, nettoyage et manipulation (ETL/ELT & SQL)",
                "Collecte via SQL/API, gestion des valeurs manquantes, déduplication, normalisation, jointures (INNER, LEFT, RIGHT, FULL), agrégations et préparation de jeux de données fiables.",
            ),
            (
                "Domaine 3 (23 %) — Analyse statistique et interprétation",
                "Moyenne, médiane, mode, écart-type, percentiles, corrélation vs causalité, tests d’hypothèses (p-value, tests t, chi-carré), régression linéaire et détection d’anomalies.",
            ),
            (
                "Domaine 4 (23 %) — Visualisation de données et tableaux de bord BI",
                "Choix du graphique adapté (barres, courbes, nuage de points, heatmap, jauge), KPI métier, narration visuelle (storytelling), accessibilité des couleurs et rapports Power BI / Tableau.",
            ),
            (
                "Domaine 5 (14 %) — Gouvernance, qualité et confidentialité des données",
                "Catalogue et lignage des données (data lineage), classification, anonymisation/pseudonymisation PII, conformité RGPD et gestion du cycle de vie des données.",
            ),
        ],
    },
    {
        "uid": "comptia.project-plus",
        "provider": "comptia",
        "provider_name": "CompTIA (Programme officiel)",
        "kind": "module",
        "title": "CompTIA Project+ (PK0-005) — Gestion de Projets IT (Agile & Cycle en V)",
        "summary": "Piloter efficacement des projets informatiques de petite à grande envergure : cadrage, planification, méthodes Agile/Scrum et Waterfall, gestion des risques et gouvernance.",
        "url": "https://www.comptia.org/certifications/project",
        "duration": 210,
        "levels": ["Débutant", "Intermédiaire"],
        "products": ["CompTIA", "Project+", "Gestion de projet"],
        "roles": ["Chef de projet IT", "Administrateur"],
        "modules": [
            (
                "Domaine 1 (33 %) — Concepts de gestion de projet (Waterfall vs Agile / Scrum)",
                "Cycle de vie d’un projet (Initialisation, Planification, Exécution, Suivi/Contrôle, Clôture). Contraintes périmètre-coût-délai-qualité. Méthodes prédictives (WBS, diagramme de Gantt, chemin critique) vs Agile (Scrum, sprints, backlog, Kanban, stand-ups, rétrospectives).",
            ),
            (
                "Domaine 2 (30 %) — Contraintes, risques, changements et parties prenantes",
                "Registre des risques, matrice probabilité/impact, gestion formelle des demandes de changement (CCB), lutte contre la dérive du périmètre (scope creep), matrice RACI et plan de communication.",
            ),
            (
                "Domaine 3 (20 %) — Outils, documentation et indicateurs de suivi",
                "Charte projet, cahier des charges, KPI d’avancement (EVM : SPI, CPI, burndown chart), outils collaboratifs (Jira, Azure Boards, Trello) et gestion budgétaire.",
            ),
            (
                "Domaine 4 (17 %) — Gouvernance IT, conformité et clôture de projet",
                "Sécurité opérationnelle des déploiements IT, environnements Dev/Test/Prod, validation recette utilisateur (UAT), transfert vers les opérations, bilan post-mortem et archivage.",
            ),
        ],
    },
]


def comptia_catalog_entries() -> list[dict]:
    """Return catalog metadata entries compatible with open_courses.OPEN_COURSES."""
    entries = []
    for item in COMPTIA_COURSES:
        entries.append({
            "uid": item["uid"],
            "provider": "comptia",
            "provider_name": item["provider_name"],
            "kind": item["kind"],
            "title": item["title"],
            "summary": item["summary"],
            "url": f"https://www.comptia.org/certifications/{item['uid'].replace('.', '-')}",
            "official_url": item["url"],
            "duration": item["duration"],
            "children": len(item["modules"]),
            "levels": item["levels"],
            "products": item["products"],
            "roles": item["roles"],
        })
    return entries


def find_comptia_course(url_or_uid: str) -> dict | None:
    needle = (url_or_uid or "").strip().lower()
    for item in COMPTIA_COURSES:
        canonical = f"https://www.comptia.org/certifications/{item['uid'].replace('.', '-')}"
        if needle in {item["uid"].lower(), canonical.lower(), item["url"].lower()}:
            return item
    return None


def import_comptia_course(url_or_uid: str, language: str, save) -> dict:
    """Import a complete multi-module CompTIA course immediately into Professeur IA."""
    course = find_comptia_course(url_or_uid)
    if not course:
        return {}
    canonical_url = f"https://www.comptia.org/certifications/{course['uid'].replace('.', '-')}"
    official_url = course["url"]

    pages: list[str] = []
    units: list[dict] = []

    # Page 1: Course Overview & Exam Blueprint
    domains_bullet = "\n".join(f"- {title}" for title, _ in course["modules"])
    intro_text = (
        f"{course['title']}\n\n"
        f"{course['summary']}\n\n"
        f"Objectifs officiels et domaines couverts ({len(course['modules'])} domaines clés) :\n"
        f"{domains_bullet}\n\n"
        f"Portail officiel CompTIA : {official_url}"
    )
    pages.append(intro_text)
    units.append({"title": "Présentation et plan d’examen", "url": official_url, "language": "fr"})

    for idx, (mod_title, mod_body) in enumerate(course["modules"], 1):
        full_page = (
            f"{mod_title}\n\n"
            f"{mod_body}\n\n"
            f"Conseil de préparation CompTIA : maîtrisez les acronymes, cas pratiques et scénarios de dépannage de ce domaine, "
            f"puis validez vos acquis avec le quiz du chapitre et les fiches mémoire dans Professeur IA."
        )
        pages.append(full_page)
        units.append({"title": mod_title, "url": official_url, "language": "fr"})

    # Final page: Official exam & Credly badge guide
    exam_page = (
        f"Validation officielle et badge Credly — {course['title']}\n\n"
        f"Une fois tous les domaines maîtrisés avec Professeur IA (leçons, quiz et fiches de révision), "
        f"consultez les objectifs officiels et planifiez votre examen Pearson VUE sur le portail CompTIA : {official_url}\n\n"
        f"Après réussite à l’examen, votre badge numérique officiel CompTIA est délivré sur Credly : "
        f"connectez votre profil public Credly dans l’onglet Formation CompTIA pour afficher votre certification dans Professeur IA."
    )
    pages.append(exam_page)
    units.append({"title": "Examen officiel CompTIA & Badge Credly", "url": official_url, "language": "fr"})

    attachment = (
        "source",
        {
            "provider": "comptia",
            "provider_name": "CompTIA",
            "url": canonical_url,
            "official_url": official_url,
            "units": units,
        },
    )
    return save(
        course["title"],
        pages,
        ["Programme structuré aligné sur les objectifs officiels CompTIA (avec liens officiels et vidéos gratuites)."],
        attachment,
    )
