import{l as xe,h as H,r as b,a0 as ve,a1 as F,a2 as ne,j as e,M as ye,a3 as B,a4 as le,B as G,T as $,a5 as de,a6 as S,a7 as ue,a8 as Se,u as se,P as pe,y as _,n as be,g as we,a9 as Ae,a as Pe,_ as je,L as re,aa as Ne,S as ke,D as De,C as Me,b as me,t as ze,ab as Ie}from"./index-DEdYFOVU.js";import{A as Te,S as We}from"./azure-form-DbzBvZiC.js";import{R as Ee}from"./refresh-cw-8MOkCqkM.js";import{T as Re}from"./trash-2-C9bIlJiF.js";import{F as qe}from"./folder-ISdrullF.js";import{F as Le}from"./file-cog-H8QncULr.js";import"./textarea-CHGLi2ak.js";import"./circle-x-D9oJ1j8L.js";const Oe=[["path",{d:"M14 17H5",key:"gfn3mx"}],["path",{d:"M19 7h-9",key:"6i9tg"}],["circle",{cx:"17",cy:"17",r:"3",key:"18b49y"}],["circle",{cx:"7",cy:"7",r:"3",key:"dfmy0x"}]],Ue=xe("settings-2",Oe);function ge({title:s,steps:i,initial:a,properties:c=!1,finish:r="Next",check:h,onSave:d,onClose:n}){const{t:o}=H(),[C,w]=b.useState(()=>({...ve(i),...a})),[k,L]=b.useState(i[0].name),[z,I]=b.useState({}),[T,W]=b.useState(""),[v,J]=b.useState(!1),A=i.filter(m=>{const f=F([m]);return!f.length||f.some(y=>ne(y,C))}),j=c?A.map(m=>m.name):[...A.map(m=>m.name),"Summary"],p=Math.max(0,j.indexOf(k)),x=m=>Object.fromEntries(F(m).filter(f=>f.required&&ne(f,C)&&!C[f.key]?.trim()).map(f=>[f.key,"This field is required."])),O=m=>{I({}),W(""),L(j[m])};function V(){const m=A.find(y=>Object.keys(x([y])).length);if(m)return L(m.name),I(x([m]));const f=h?.(C)??"";W(f),!f&&(d(C),c?n():J(!0))}function K(){if(p===j.length-1)return V();const m=x([A[p]]);I(m),Object.keys(m).length||O(p+1)}const U=A[p];return e.jsx(ye,{"code-path":"src\\components\\ClassicWizard.tsx:52:10",wide:!0,open:!0,onOpenChange:m=>{m||n()},title:s,footer:v?e.jsx(G,{"code-path":"src\\components\\ClassicWizard.tsx:52:104","data-guide":"classic-close",onClick:n,children:o("Close")}):e.jsxs(e.Fragment,{children:[!c&&e.jsxs(e.Fragment,{children:[e.jsxs(G,{"code-path":"src\\components\\ClassicWizard.tsx:53:23",variant:"outline",disabled:p===0,onClick:()=>O(p-1),children:["< ",o("Previous")]}),e.jsxs(G,{"code-path":"src\\components\\ClassicWizard.tsx:53:136","data-guide":"classic-next",onClick:K,children:[o(p===j.length-1?r:"Next")," >"]})]}),c&&e.jsx(G,{"code-path":"src\\components\\ClassicWizard.tsx:54:20","data-guide":"classic-ok",onClick:V,children:e.jsx($,{"code-path":"src\\components\\ClassicWizard.tsx:54:68",children:"OK"})}),e.jsx(G,{"code-path":"src\\components\\ClassicWizard.tsx:55:5",variant:"outline",onClick:n,children:o("Cancel")})]}),children:e.jsxs("div",{"code-path":"src\\components\\ClassicWizard.tsx:56:5",className:"grid min-h-[20rem] border border-[#d1d1d1] sm:grid-cols-[12rem_minmax(0,1fr)]",children:[e.jsx("ol",{"code-path":"src\\components\\ClassicWizard.tsx:57:7",className:"flex gap-1 overflow-x-auto border-b border-[#d1d1d1] bg-[#f0f0f0] p-2 text-[13px] sm:block sm:border-b-0 sm:border-r",children:[...j,...c?[]:["Completion"]].map((m,f)=>{const y=v?m==="Completion":f===p;return e.jsx("li",{"code-path":"src\\components\\ClassicWizard.tsx:59:16",className:"shrink-0",children:c?e.jsx("button",{"code-path":"src\\components\\ClassicWizard.tsx:59:67",type:"button","data-guide":`classic-page-${f+1}`,"aria-current":y?"step":void 0,onClick:()=>O(f),className:B("w-full px-2 py-1.5 text-left hover:bg-[#e5f3ff]",y&&"bg-[#cce8ff] font-semibold"),children:o(m)}):e.jsx("span",{"code-path":"src\\components\\ClassicWizard.tsx:60:13","aria-current":y?"step":void 0,className:B("block px-2 py-1.5",y?"bg-[#cce8ff] font-semibold":v||f<p?"":"text-[#616161]"),children:o(m)})},m)})}),e.jsxs("div",{"code-path":"src\\components\\ClassicWizard.tsx:62:7",className:"min-w-0 p-4","data-guide":v?"classic-done":"classic-page",children:[v?e.jsxs("div",{"code-path":"src\\components\\ClassicWizard.tsx:63:17",className:"flex items-start gap-3 text-[13px]",children:[e.jsx(le,{"code-path":"src\\components\\ClassicWizard.tsx:63:69",className:"h-6 w-6 shrink-0 text-[#107c10]"}),e.jsxs("div",{"code-path":"src\\components\\ClassicWizard.tsx:63:129",children:[e.jsx("h2",{"code-path":"src\\components\\ClassicWizard.tsx:63:134",className:"text-base font-semibold",children:o("The task completed successfully")}),e.jsx("p",{"code-path":"src\\components\\ClassicWizard.tsx:63:217",className:"mt-2 leading-5",children:o("The lab keeps your choices in this browser. No server was changed.")})]})]}):U?e.jsxs(e.Fragment,{children:[e.jsx("h2",{"code-path":"src\\components\\ClassicWizard.tsx:64:22",className:"mb-4 text-base font-semibold",children:o(U.name)}),e.jsx(Te,{"code-path":"src\\components\\ClassicWizard.tsx:64:86",groups:U.groups,values:C,errors:z,onChange:(m,f)=>{I({}),W(""),w({...C,[m]:f})}})]}):e.jsxs(e.Fragment,{children:[e.jsx("h2",{"code-path":"src\\components\\ClassicWizard.tsx:65:17",className:"mb-2 text-base font-semibold",children:o("Confirm the settings")}),e.jsx(We,{"code-path":"src\\components\\ClassicWizard.tsx:65:94",steps:A,values:C})]}),T&&e.jsx("p",{"code-path":"src\\components\\ClassicWizard.tsx:66:21",role:"alert",className:"mt-4 text-[13px] text-[#a4262c]",children:o(T)})]})]})})}const Ge=`
=== assets | Assets and Compliance = Ressources et Conformité
* users | Users = Utilisateurs | People found by the discovery of Active Directory. = Personnes trouvées par la découverte d’Active Directory.
: Name ; Domain = Domaine ; Collections = Regroupements
- Alex Morgan ; CONTOSO ; All Users
- Priya Shah ; CONTOSO ; All Users
- Marco Silva ; CONTOSO ; All Users
* devices | Devices = Appareils | The computers known to the site. Client says whether the Configuration Manager agent is installed. = Les ordinateurs connus du site. Client indique si l’agent Configuration Manager est installé.
: Name ; Client ; Site code = Code de site ; Client activity = Activité du client ; Operating system = Système d’exploitation ; Co-managed = Cogéré
! Install Client = Installer le client | wizard:client
! Download Computer Policy = Télécharger la stratégie ordinateur | The computer was asked to download its policy. = L’ordinateur a reçu l’ordre de télécharger sa stratégie. | row
! Run Script = Exécuter un script | wizard:run-script
* user-collections | User Collections = Regroupements d’utilisateurs | A collection is a group of people who receive the same things. = Un regroupement réunit des personnes qui reçoivent les mêmes choses.
: Name ; Limiting collection = Regroupement de limitation ; Member count = Nombre de membres
- All Users = Tous les utilisateurs ; All Users and User Groups = Tous les utilisateurs et groupes ; 3
* device-collections | Device Collections = Regroupements d’appareils | A collection is a group of computers. Everything is deployed to a collection. = Un regroupement réunit des ordinateurs. Tout déploiement vise un regroupement.
: Name ; Limiting collection ; Member count
- All Systems = Tous les systèmes ; All Systems ; 5
- All Desktop and Server Clients = Tous les clients de bureau et serveurs ; All Systems ; 5
- All Mobile Devices = Tous les appareils mobiles ; All Systems ; 0
- All Unknown Computers = Tous les ordinateurs inconnus ; All Systems ; 0
- Co-management Eligible Devices = Appareils éligibles à la cogestion ; All Desktop and Server Clients ; 3
! Create Device Collection = Créer un regroupement d’appareils | wizard:collection
+ Compliance Settings = Paramètres de conformité
** configuration-items | Configuration Items = Éléments de configuration | One rule to check on a computer, such as a registry value. = Une règle à vérifier sur un ordinateur, par exemple une valeur du Registre.
: Name ; Type ; Severity = Gravité
! Create Configuration Item = Créer un élément de configuration | wizard:ci
** configuration-baselines | Configuration Baselines = Lignes de base de configuration | A baseline groups several items, then goes to a collection. = Une ligne de base réunit plusieurs éléments, puis se déploie sur un regroupement.
: Name ; Configuration item = Élément de configuration ; Always apply = Toujours appliquer
! Create Configuration Baseline = Créer une ligne de base de configuration | wizard:baseline
+ Endpoint Protection
** antimalware | Antimalware Policies = Stratégies de logiciel anti-programme malveillant | Settings of Microsoft Defender Antivirus on the clients. = Réglages de l’antivirus Microsoft Defender sur les clients.
: Name ; Scan type = Type d’analyse ; Real-time protection = Protection en temps réel
- Default Client Antimalware Policy = Stratégie par défaut du client ; Quick scan = Analyse rapide ; Yes
! Create Antimalware Policy = Créer une stratégie de logiciel anti-programme malveillant | wizard:antimalware
** bitlocker | BitLocker Management = Gestion BitLocker | Encrypts the drives and keeps the recovery keys in the site database. = Chiffre les lecteurs et garde les clés de récupération dans la base du site.
: Name ; Operating system drive = Lecteur du système ; Encryption method = Méthode de chiffrement
! Create BitLocker Management Control Policy = Créer une stratégie de contrôle BitLocker | wizard:bitlocker
=== library | Software Library = Bibliothèque de logiciels
+ Application Management = Gestion des applications
** applications | Applications | An application has one or more deployment types, which say how to install it. = Une application a un ou plusieurs types de déploiement, qui disent comment l’installer.
: Name ; Publisher = Éditeur ; Deployment type = Type de déploiement
- Microsoft Edge ; Microsoft ; Windows Installer (*.msi file) = Windows Installer (fichier *.msi)
! Create Application = Créer une application | wizard:application
! Deploy = Déployer | wizard:deploy-application
! Distribute Content = Distribuer le contenu | The content was sent to the distribution points. = Le contenu a été envoyé aux points de distribution. | row
** packages | Packages | The older way to deploy files and commands. = L’ancienne façon de déployer des fichiers et des commandes.
: Name ; Program = Programme ; Command line = Ligne de commande
! Create Package = Créer un package | wizard:package
+ Software Updates = Mises à jour logicielles
** all-updates | All Software Updates = Toutes les mises à jour logicielles | The list received from Microsoft after a synchronization. = La liste reçue de Microsoft après une synchronisation.
: Name = Titre ; Classification ; Required = Requise ; Released = Publiée
- 2026-12 Cumulative Update for Windows 11 ; Security Updates = Mises à jour de sécurité ; 3 ; Yes
- 2026-12 Cumulative Update for .NET Framework ; Security Updates ; 3 ; Yes
- Security Intelligence Update for Microsoft Defender Antivirus ; Definition Updates = Mises à jour de définitions ; 5 ; Yes
- Windows 11, version 25H2 ; Upgrades = Mises à niveau ; 2 ; Yes
! Synchronize Software Updates = Synchroniser les mises à jour logicielles | The synchronization has started. = La synchronisation a commencé.
! Create Software Update Group = Créer un groupe de mises à jour logicielles | wizard:update-group
** update-groups | Software Update Groups = Groupes de mises à jour logicielles | Gathers the updates that leave together. = Réunit les mises à jour qui partent ensemble.
: Name ; Updates = Mises à jour ; Description
! Create Software Update Group | wizard:update-group
! Deploy | wizard:deploy-updates
** adr | Automatic Deployment Rules = Règles de déploiement automatique | Approves and deploys the new updates of each month without an administrator. = Approuve et déploie les nouvelles mises à jour de chaque mois sans administrateur.
: Name ; Collection = Regroupement ; Evaluation schedule = Calendrier d’évaluation
! Create Automatic Deployment Rule = Créer une règle de déploiement automatique | wizard:adr
+ Operating Systems = Systèmes d’exploitation
** driver-packages | Driver Packages = Packages de pilotes | Drivers by computer model, used during an installation. = Pilotes par modèle d’ordinateur, utilisés pendant une installation.
: Name ; Manufacturer ; Model
! Create Driver Package = Créer un package de pilotes | wizard:drivers
** os-images | Operating System Images = Images du système d’exploitation | The WIM files that can be installed on a computer. = Les fichiers WIM que l’on peut installer sur un ordinateur.
: Name ; Image version = Version de l’image ; Architecture
- Windows 11 Enterprise 25H2 ; 10.0.26200 ; x64
! Add Operating System Image = Ajouter une image du système d’exploitation | wizard:os-image
** boot-images | Boot Images = Images de démarrage | A small Windows that starts the computer before the installation. = Un petit Windows qui démarre l’ordinateur avant l’installation.
: Name ; Image version ; Architecture
- Boot image (x64) = Image de démarrage (x64) ; 10.0.26100 ; x64
** task-sequences | Task Sequences = Séquences de tâches | The ordered steps that install Windows on a computer. = Les étapes ordonnées qui installent Windows sur un ordinateur.
: Name ; Type ; Operating system image = Image du système d’exploitation
! Create Task Sequence = Créer une séquence de tâches | wizard:task-sequence
! Deploy | wizard:deploy-sequence
* scripts | Scripts | A PowerShell script must be approved before it can run. = Un script PowerShell doit être approuvé avant de pouvoir s’exécuter.
: Name ; Script language = Langage ; Approval state = État d’approbation
! Create Script = Créer un script | wizard:script
! Approve/Deny = Approuver/Refuser | approve | row
=== monitoring | Monitoring = Surveillance
* alerts | Alerts = Alertes | Warnings of the site, such as a distribution point that is almost full. = Avertissements du site, par exemple un point de distribution presque plein.
: Name ; Severity ; Condition
- Low free space on a distribution point = Peu d’espace libre sur un point de distribution ; Warning = Avertissement ; Never triggered = Jamais déclenchée
* deployments | Deployments = Déploiements | What was sent, to which collection, and how many computers succeeded. = Ce qui a été envoyé, à quel regroupement, et combien d’ordinateurs ont réussi.
: Software = Logiciel ; Collection ; Purpose = Objet ; Compliance % = % de conformité
! Run Summarization = Exécuter le résumé | summarize
* cloud-attach-status | Cloud Attach = Attachement cloud | Progress of co-management. = Avancement de la cogestion.
+ System Status = État du système
** site-status | Site Status = État du site | Health of the servers of the site. = Santé des serveurs du site.
: Site system = Système de site ; Role ; Status
- SRV-SCCM-01.contoso.local ; Site server = Serveur de site ; OK
- SRV-SCCM-01.contoso.local ; Site database server = Serveur de base de données de site ; OK
- SRV-SCCM-01.contoso.local ; Management point = Point de gestion ; OK
- SRV-SCCM-01.contoso.local ; Distribution point = Point de distribution ; OK
** component-status | Component Status = État des composants | The services that make the site work. = Les services qui font fonctionner le site.
: Component = Composant ; Status
- SMS_CLOUD_SERVICES_MANAGER ; OK
- SMS_WSUS_SYNC_MANAGER ; OK
- SMS_DISTRIBUTION_MANAGER ; OK
* reports | Reports = Rapports | The real site has several hundred reports, opened in a browser. = Le vrai site a plusieurs centaines de rapports, ouverts dans un navigateur.
: Name ; Category = Catégorie
- Compliance 1 - Overall compliance = Conformité 1 - Conformité générale ; Software Updates
- All application deployments (basic) = Tous les déploiements d’applications (de base) ; Applications
- Hardware 01A - Summary of computers in a specific collection = Matériel 01A - Résumé des ordinateurs d’un regroupement ; Hardware = Matériel
=== administration | Administration
+ Hierarchy Configuration = Configuration de la hiérarchie
** discovery | Discovery Methods = Méthodes de découverte | How the site finds computers and people. = Comment le site trouve les ordinateurs et les personnes.
: Name ; Status ; Site
- Active Directory System Discovery = Découverte de systèmes Active Directory ; Enabled ; CTL
- Active Directory User Discovery = Découverte d’utilisateurs Active Directory ; Enabled ; CTL
- Active Directory Forest Discovery = Découverte de forêts Active Directory ; Disabled ; CTL
- Heartbeat Discovery = Découverte par pulsations d’inventaire ; Enabled ; CTL
- Network Discovery = Découverte du réseau ; Disabled ; CTL
** boundaries | Boundaries = Limites | A place on the network: an address range or an Active Directory site. = Un endroit du réseau : une plage d’adresses ou un site Active Directory.
: Name ; Type ; Value
! Create Boundary = Créer une limite | wizard:boundary
** boundary-groups | Boundary Groups = Groupes de limites | Tells the clients of one place which servers to use. = Indique aux clients d’un endroit quels serveurs utiliser.
: Name ; Boundary = Limite ; Site system
! Create Boundary Group = Créer un groupe de limites | wizard:boundary-group
+ Cloud Services = Services cloud
** cloud-attach | Cloud Attach = Attachement cloud | Links the site to Microsoft Intune. Co-management is set up here. = Relie le site à Microsoft Intune. C’est ici que l’on configure la cogestion.
: Name ; Automatic enrollment in Intune = Inscription automatique dans Intune ; Azure environment = Environnement Azure
! Configure Cloud Attach = Configurer l’attachement cloud | wizard:cloud-attach
** cmg | Cloud Management Gateway = Passerelle de gestion cloud | Manages computers that are on the internet, without a VPN. = Gère les ordinateurs qui sont sur Internet, sans VPN.
: Name ; Region = Région ; VM instances = Instances de machine virtuelle
! Create Cloud Management Gateway = Créer une passerelle de gestion cloud | wizard:cmg
+ Site Configuration = Configuration du site
** sites | Sites | A stand-alone primary site is enough for most companies. = Un seul site principal suffit à la plupart des entreprises.
: Name ; Site code ; Type ; Server = Serveur
- Contoso Learning ; CTL ; Primary = Principal ; SRV-SCCM-01.contoso.local
** servers | Servers and Site System Roles = Serveurs et rôles de système de site | Each role is a service of the site. = Chaque rôle est un service du site.
: Name ; Roles = Rôles
- SRV-SCCM-01.contoso.local ; Management point, Distribution point, Software update point = Point de gestion, point de distribution, point de mise à jour logicielle
* client-settings | Client Settings = Paramètres client | How the agent behaves on the computers. The settings with the smallest number win. = Le comportement de l’agent sur les ordinateurs. Les paramètres au plus petit numéro l’emportent.
: Name ; Priority = Priorité ; Register with Microsoft Entra ID = Inscrire dans Microsoft Entra ID
! Default Client Settings: Properties = Paramètres client par défaut : Propriétés | wizard:default-settings
! Create Custom Client Device Settings = Créer des paramètres d’appareil client personnalisés | wizard:client-settings
+ Security = Sécurité
** administrative-users | Administrative Users = Utilisateurs administratifs | Who can open this console, and with which role. = Qui peut ouvrir cette console, et avec quel rôle.
: Name ; Role ; Scope = Étendue
- CONTOSO\\alex ; Full Administrator = Administrateur complet ; All = Tous
! Add User or Group = Ajouter un utilisateur ou un groupe | wizard:admin
** security-roles | Security Roles = Rôles de sécurité | Ready-made sets of permissions. = Ensembles d’autorisations déjà prêts.
: Name ; Type
- Full Administrator ; Built-in = Intégré
- Application Administrator = Administrateur d’application ; Built-in
- Operating System Deployment Manager = Gestionnaire de déploiement de système d’exploitation ; Built-in
- Software Update Manager = Gestionnaire de mise à jour logicielle ; Built-in
- Remote Tools Operator = Opérateur des outils de contrôle à distance ; Built-in
- Read-only Analyst = Analyste en lecture seule ; Built-in
* distribution-points | Distribution Points = Points de distribution | The servers that keep the files to install. = Les serveurs qui gardent les fichiers à installer.
: Name ; Site code ; Type
- SRV-SCCM-01.contoso.local ; CTL ; On-premises = Local
`,Z=s=>s.split(" | ").map(i=>i.trim()),q=[];let ee="";for(const s of Ge.trim().split(`
`)){const i=q.at(-1)?.nodes??[],a=i.at(-1);if(s.startsWith("===")){const[c,r]=Z(s.slice(4));q.push({id:c,label:S(r),nodes:[]}),ee=""}else if(s.startsWith("+ "))ee=S(s.slice(2));else if(s.startsWith("*")){const[c,r,h]=Z(s.replace(/^\*+ /,""));i.push({id:c,label:S(r),folder:s.startsWith("**")?ee:"",text:S(h),columns:[],rows:[],commands:[]})}else if(s.startsWith(": "))a.columns=s.slice(2).split(" ; ").map(S);else if(s.startsWith("- "))a.rows.push(s.slice(2).split(" ; ").map(S));else if(s.startsWith("! ")){const[c,r,h]=Z(s.slice(2));a.commands.push(r.startsWith("wizard:")?{label:S(c),wizard:r.slice(7),row:!1}:{label:S(c),done:S(r),row:h==="row"})}}const he=q.flatMap(s=>s.nodes.map(i=>({...i,workspace:s.id}))),g=(s,i,a,c)=>{const r=S(s);return{title:r,node:i,cells:a.split(" "),steps:de(c),action:`SCCM: ${r}`}},Be=`
> A workload that stays on Configuration Manager does not change. Pilot Intune moves only the pilot collection. Intune moves every co-managed device. = Une charge de travail laissée sur Configuration Manager ne change pas. Intune pilote ne déplace que le regroupement pilote. Intune déplace tous les appareils cogérés.
compliance | Compliance policies = Stratégies de conformité | m
updates | Windows Update policies = Stratégies Windows Update | m
protection | Endpoint Protection | m
configuration | Device configuration = Configuration de l’appareil | m
office | Office Click-to-Run apps = Applications Office Démarrer en un clic | m
apps | Client apps = Applications clientes | m`,Fe=`
> Choose the collection that tests each workload set to Pilot Intune. = Choisissez le regroupement qui teste chaque charge de travail réglée sur Intune pilote.
complianceStage | Compliance policies | s:@collections | | compliance~Pilot
updatesStage | Windows Update policies | s:@collections | | updates~Pilot
protectionStage | Endpoint Protection | s:@collections | | protection~Pilot
configurationStage | Device configuration | s:@collections | | configuration~Pilot
officeStage | Office Click-to-Run apps | s:@collections | | office~Pilot
appsStage | Client apps | s:@collections | | apps~Pilot`,te=(s,i)=>`
# General = Général
name | *${s} | s:${i}
collection | *Collection | s:@collections | The computers that will receive it. = Les ordinateurs qui le recevront.
# Content = Contenu
> The files must be on a distribution point before the clients can download them. = Les fichiers doivent être sur un point de distribution avant que les clients puissent les télécharger.
point | Distribution point | s:SRV-SCCM-01.contoso.local
# Deployment Settings = Paramètres de déploiement
actionType | Action | s:Install = Installer;Uninstall = Désinstaller
purpose | Purpose = Objet | s:Available = Disponible;Required = Obligatoire | Available lets the person choose in Software Center. Required installs without asking. = Disponible laisse la personne choisir dans le Centre logiciel. Obligatoire installe sans demander.
# Scheduling = Planification
time | Time based on = Heure basée sur | s:Client local time = Heure locale du client;UTC
deadline | Installation deadline = Échéance d’installation | s:As soon as possible = Dès que possible;In 7 days = Dans 7 jours;In 14 days = Dans 14 jours | | purpose~Required
# User Experience = Expérience utilisateur
notify | User notifications = Notifications | s:Display in Software Center and show all notifications = Afficher dans le Centre logiciel avec toutes les notifications;Display in Software Center, and only show notifications for computer restarts = Afficher dans le Centre logiciel, seulement pour les redémarrages;Hide in Software Center and all notifications = Masquer dans le Centre logiciel, sans notification
window | Install outside the maintenance window = Installer en dehors de la fenêtre de maintenance | c
restart | Restart outside the maintenance window = Redémarrer en dehors de la fenêtre de maintenance | c
# Alerts = Alertes
alert | Create an alert when the compliance is below the threshold = Créer une alerte quand la conformité est sous le seuil | c`,D={"cloud-attach":g("Cloud Attach Configuration Wizard = Assistant Configuration de l’attachement cloud","cloud-attach","name enrollment environment",`
# Onboarding = Intégration
environment | Azure environment | s:Azure Public Cloud = Cloud public Azure;Azure US Government Cloud = Cloud Azure US Government;Azure China Cloud = Cloud Azure Chine
signin | *Sign In = Se connecter | b | Signed in as alex@contoso.local. The lab never asks for a password. = Connecté en tant que alex@contoso.local. Le laboratoire ne demande jamais de mot de passe.
mode | Settings = Paramètres | r:Use default settings (recommended) = Utiliser les paramètres par défaut (recommandé);Customize settings = Personnaliser les paramètres | The default enrolls every eligible device at once. Customize to start with a pilot. = Les paramètres par défaut inscrivent d’un coup tous les appareils éligibles. Personnalisez pour commencer par un pilote.
# Configure Upload = Configurer le chargement
upload | Select which devices to upload = Appareils à charger dans le centre d’administration Intune | s:All devices managed by Configuration Manager (recommended) = Tous les appareils gérés par Configuration Manager (recommandé);Specific collection = Regroupement spécifique | | mode~Customize
uploadCollection | Collection | s:@collections | | mode~Customize & upload~Specific
analytics | Enable Endpoint Analytics for uploaded devices = Activer l’analytique des points de terminaison pour ces appareils | c:on | | mode~Customize
rbac | Enforce Configuration Manager RBAC for cloud requests = Appliquer le contrôle d’accès de Configuration Manager aux demandes du cloud | c:on | | mode~Customize
defender | Upload Microsoft Defender for Endpoint data for reporting = Charger les données Microsoft Defender pour point de terminaison pour les rapports | c:on | | mode~Customize
# Enablement = Activation
enrollment | Automatic enrollment in Intune | s:All = Tous;Pilot = Pilote;None = Aucun | Pilot enrolls only the devices of one collection. = Pilote n’inscrit que les appareils d’un regroupement. | mode~Customize
pilotCollection | *Intune Auto Enrollment = Inscription automatique Intune | s:@collections | This collection must contain all the staging collections. = Ce regroupement doit contenir tous les regroupements de préproduction. | mode~Customize & enrollment~Pilot
note | Enrolling a device does not move any workload. = Inscrire un appareil ne déplace aucune charge de travail. | n | | mode~Customize`),"cloud-attach-edit":g("Cloud Attach: Properties = Attachement cloud : Propriétés","cloud-attach","name enrollment environment",`
# Enablement
enrollment | Automatic enrollment in Intune | s:All;Pilot;None | Pilot enrolls only the devices of one collection.
pilotCollection | *Intune Auto Enrollment | s:@collections | This collection must contain all the staging collections. | enrollment~Pilot
# Workloads = Charges de travail${Be}
# Staging = Préproduction${Fe}
# Configure Upload
upload | Select which devices to upload | s:All devices managed by Configuration Manager (recommended);Specific collection
analytics | Enable Endpoint Analytics for uploaded devices | c:on
defender | Upload Microsoft Defender for Endpoint data for reporting | c:on`),"default-settings":g("Default Settings = Paramètres par défaut","client-settings","name priority register",`
# Client Policy = Stratégie client
polling | Client policy polling interval (minutes) = Intervalle d’interrogation de la stratégie client (minutes) | text:60
# Cloud Services
register | Automatically register new Windows domain joined devices with Microsoft Entra ID = Inscrire automatiquement les nouveaux appareils Windows joints au domaine dans Microsoft Entra ID | s:Yes;No
gateway | Enable clients to use a cloud management gateway = Permettre aux clients d’utiliser une passerelle de gestion cloud | s:Yes;No
# Computer Restart = Redémarrage de l’ordinateur
countdown | Show the countdown before the restart (minutes) = Afficher le compte à rebours avant le redémarrage (minutes) | text:90
# Software Center = Centre logiciel
company | Company name = Nom de la société | text:Contoso Learning
# Software Updates = Mises à jour logicielles
updatesOn | Enable software updates on clients = Activer les mises à jour logicielles sur les clients | s:Yes;No
scan | Software update scan schedule = Calendrier d’analyse des mises à jour | s:Every 7 days = Tous les 7 jours;Every day = Tous les jours`),"client-settings":g("Create Custom Client Device Settings = Créer des paramètres d’appareil client personnalisés","client-settings","name priority register",`
# General
name | *Name
description | Description
priority | Priority | text:1
# Settings
register | Automatically register new Windows domain joined devices with Microsoft Entra ID | s:Yes;No
restart | Show the countdown before the restart (minutes) | text:90
hardware | Enable hardware inventory = Activer l’inventaire matériel | s:Yes;No
remote | Enable remote control on clients = Activer le contrôle à distance sur les clients | s:No;Yes`),collection:g("Create Device Collection Wizard = Assistant Création d’un regroupement d’appareils","device-collections","name limiting @members",`
# General
name | *Name
comment | Comment = Commentaire | area
limiting | *Limiting collection | s:@collections | The new collection can only contain members of this one. = Le nouveau regroupement ne peut contenir que des membres de celui-ci.
# Membership Rules = Règles d’adhésion
rule | *Add rule = Ajouter une règle | s:Direct rule = Règle directe;Query rule = Règle de requête;Include Collections = Inclure des regroupements;Exclude Collections = Exclure des regroupements | A direct rule names a computer. A query finds the computers by itself. = Une règle directe désigne un ordinateur. Une requête trouve les ordinateurs toute seule.
device | *Resource = Ressource | s:@devices | | rule~Direct
query | *Query = Requête | s:Windows 11 computers = Ordinateurs Windows 11;Windows 10 computers = Ordinateurs Windows 10;Windows servers = Serveurs Windows | | rule~Query
other | *Collection | s:@collections | | rule~Collections
incremental | Use incremental updates for this collection = Utiliser des mises à jour incrémentielles pour ce regroupement | c
full | Schedule a full update on this collection = Planifier une mise à jour complète de ce regroupement | c:on`),client:g("Install Configuration Manager Client Wizard = Assistant Installation du client Configuration Manager","devices","",`
# Before you begin = Avant de commencer
> The firewall must allow file sharing and WMI, and the installation account must be an administrator of the computer. = Le pare-feu doit autoriser le partage de fichiers et WMI, et le compte d’installation doit être administrateur de l’ordinateur.
target | *Computer = Ordinateur | s:@devices
# Installation options = Options d’installation
dc | Allow the client software to be installed on domain controllers = Autoriser l’installation sur les contrôleurs de domaine | c
always | Always install the client software = Toujours installer le logiciel client | c:on
site | Site | s:CTL - Contoso Learning`),"run-script":g("Run Script = Exécuter un script","devices","",`
# Script
target | *Computer | s:@devices
script | *Script | s:@approved | Only approved scripts are listed. = Seuls les scripts approuvés sont listés.`),ci:g("Create Configuration Item Wizard = Assistant Création d’un élément de configuration","configuration-items","name kind severity",`
# General
name | *Name
kind | Type | s:Windows Desktops and Servers (custom) = Bureaux et serveurs Windows (personnalisé);Windows 10 or later = Windows 10 ou version ultérieure
# Settings = Paramètres
setting | Setting type = Type de paramètre | s:Registry value = Valeur de Registre;File system = Système de fichiers;Script
path | *Path = Chemin | text | Example: HKLM\\SOFTWARE\\Contoso = Exemple : HKLM\\SOFTWARE\\Contoso
# Compliance Rules = Règles de conformité
rule | Rule | s:The value must exist = La valeur doit exister;The value equals = La valeur est égale à
expected | *Value | text | | rule~equals
remediate | Remediate noncompliant rules when supported = Corriger les règles non conformes si possible | c
severity | Severity | s:Warning;Critical = Critique;Information`),baseline:g("Create Configuration Baseline = Créer une ligne de base de configuration","configuration-baselines","name item always",`
# General
name | *Name
description | Description
item | *Configuration item | s:@items
always | Always apply this baseline even for co-managed clients = Toujours appliquer cette ligne de base, même aux clients cogérés | c`),antimalware:g("Create Antimalware Policy = Créer une stratégie de logiciel anti-programme malveillant","antimalware","name scanType realtime",`
# General
name | *Name
# Scheduled scans = Analyses planifiées
scanType | Scan type | s:Quick scan;Full scan = Analyse complète
day | Scan day = Jour d’analyse | s:Daily = Tous les jours;Sunday = Dimanche;Wednesday = Mercredi
# Real-time protection
realtime | Enable real-time protection = Activer la protection en temps réel | s:Yes;No
downloads | Scan all downloaded files = Analyser tous les fichiers téléchargés | s:Yes;No
# Exclusion settings = Paramètres d’exclusion
exclude | Excluded files and folders = Fichiers et dossiers exclus | area`),bitlocker:g("Create BitLocker Management Control Policy = Créer une stratégie de contrôle BitLocker","bitlocker","name os method",`
# General
name | *Name
# Setup = Installation
method | Drive encryption method and cipher strength = Méthode de chiffrement et niveau | s:XTS-AES 256-bit;XTS-AES 128-bit;AES-CBC 256-bit
# Operating System Drive = Lecteur du système d’exploitation
os | Operating system drive encryption settings = Chiffrement du lecteur du système | s:Enabled;Disabled;Not configured
protector | Protector = Protecteur | s:TPM only = TPM seul;TPM and PIN = TPM et code PIN | | os~Enabled
# Client Management = Gestion des clients
store | Store the recovery information = Stocker les informations de récupération | s:Enabled;Disabled
status | Client checking status frequency (minutes) = Fréquence de vérification du client (minutes) | text:90`),application:g("Create Application Wizard = Assistant Création d’une application","applications","name publisher type",`
# General
detect | Settings of this application = Paramètres de cette application | s:Automatically detect information about this application from installation files = Détecter automatiquement les informations à partir des fichiers d’installation;Manually specify the application information = Spécifier manuellement les informations
type | Type | s:Windows Installer (*.msi file);Windows app package (*.appx, *.msix) = Package d’application Windows (*.appx, *.msix);Script Installer = Programme d’installation de script
location | *Location = Emplacement | text | Network path of the file, for example \\\\SRV-SCCM-01\\Sources\\7zip.msi = Chemin réseau du fichier, par exemple \\\\SRV-SCCM-01\\Sources\\7zip.msi
# General Information = Informations générales
name | *Name
publisher | Publisher
version | Software version = Version du logiciel
program | *Installation program = Programme d’installation | text:msiexec /i "app.msi" /q
behavior | Install behavior = Comportement à l’installation | s:Install for system = Installer pour le système;Install for user = Installer pour l’utilisateur;Install for system if resource is device; otherwise install for user = Système pour un appareil, sinon utilisateur`.replace(/;Install for system if[^\n]*/,"")),package:g("Create Package and Program Wizard = Assistant Création d’un package et d’un programme","packages","name program command",`
# Package
name | *Name
source | Source folder = Dossier source
# Standard Program = Programme standard
program | *Program name = Nom du programme
command | *Command line
run | Program can run = Le programme peut s’exécuter | s:Whether or not a user is logged on = Qu’un utilisateur soit connecté ou non;Only when a user is logged on = Seulement quand un utilisateur est connecté`),"deploy-application":g("Deploy Software Wizard = Assistant Déploiement logiciel","deployments","name collection purpose compliancePercent",te("Software","@applications")),"deploy-updates":g("Deploy Software Updates Wizard = Assistant Déploiement des mises à jour logicielles","deployments","name collection purpose compliancePercent",te("Software Update Group = Groupe de mises à jour logicielles","@groups")),"deploy-sequence":g("Deploy Task Sequence = Déployer une séquence de tâches","deployments","name collection purpose compliancePercent",te("Task sequence = Séquence de tâches","@sequences")),"update-group":g("Create Software Update Group","update-groups","name updates description",`
# General
name | *Name
description | Description
updates | *Updates | s:@updates`),adr:g("Create Automatic Deployment Rule Wizard = Assistant Création d’une règle de déploiement automatique","adr","name collection schedule",`
# General
name | *Name
template | Template = Modèle | s:Patch Tuesday;Definition Updates;Office 365 Client Updates
collection | *Collection | s:@collections
group | Each time the rule runs = À chaque exécution | s:Create a new Software Update Group = Créer un groupe de mises à jour logicielles;Add to an existing Software Update Group = Ajouter à un groupe existant
# Software Updates
classification | Update classification = Classification | s:Security Updates;Critical Updates = Mises à jour critiques;Definition Updates
product | Product = Produit | s:Windows 11;Windows 10, version 1903 and later = Windows 10, version 1903 et ultérieures;Microsoft 365 Apps
# Evaluation Schedule = Calendrier d’évaluation
schedule | Run the rule = Exécuter la règle | s:After any software update point synchronization = Après chaque synchronisation;On the second Tuesday of the month = Le deuxième mardi du mois;Do not run automatically = Ne pas exécuter automatiquement
# Deployment Schedule = Calendrier de déploiement
available | Software available time = Heure de disponibilité | s:As soon as possible;In 4 hours = Dans 4 heures
deadline | Installation deadline | s:In 7 days;In 14 days;As soon as possible`),drivers:g("Create Driver Package","driver-packages","name maker model",`
# General
name | *Name
maker | Manufacturer
model | Model
path | *Path | text | Network path of the drivers. = Chemin réseau des pilotes.`),"os-image":g("Add Operating System Image Wizard = Assistant Ajout d’une image du système d’exploitation","os-images","name version architecture",`
# Data Source = Source de données
path | *Path | text | Network path of the .wim file. = Chemin réseau du fichier .wim.
architecture | Architecture | s:x64;Arm64
# General
name | *Name
version | Version`),"task-sequence":g("Create Task Sequence Wizard = Assistant Création d’une séquence de tâches","task-sequences","name kind image",`
# Create New Task Sequence = Créer une séquence de tâches
kind | Type | s:Install an existing image package = Installer un package d’images existant;Deploy Windows Autopilot for existing devices = Déployer Windows Autopilot pour les appareils existants;Upgrade an operating system from an upgrade package = Mettre à niveau un système d’exploitation;Create a new custom task sequence = Créer une séquence personnalisée
# Task Sequence Information = Informations sur la séquence de tâches
name | *Name
boot | *Boot image = Image de démarrage | s:Boot image (x64)
# Install Windows = Installer Windows
image | *Operating system image | s:@images
format | Partition and format the target computer = Partitionner et formater l’ordinateur cible | c:on
bitlocker | Configure task sequence for use with BitLocker = Préparer la séquence pour BitLocker | c:on
# Configure Network = Configurer le réseau
join | Join = Joindre | s:Join a domain = Joindre un domaine;Join a workgroup = Joindre un groupe de travail
domain | Domain | s:contoso.local | | join~domain
# Install Applications = Installer des applications
application | Application | s:None;@applications`),script:g("Create Script Wizard = Assistant Création d’un script","scripts","name language approval",`
# Script
name | *Name
language | Script language | s:PowerShell
script | *Script | area:Get-Service -Name BITS`),boundary:g("Create Boundary","boundaries","name kind value",`
# General
name | *Description
kind | Type | s:IP address range = Plage d’adresses IP;Active Directory site = Site Active Directory;IPv6 Prefix = Préfixe IPv6;VPN
value | *Value | text | Example: 10.20.1.1-10.20.1.254 = Exemple : 10.20.1.1-10.20.1.254`),"boundary-group":g("Create Boundary Group","boundary-groups","name boundary server",`
# General
name | *Name
boundary | *Boundary | s:@boundaries
# References = Références
assign | Use this boundary group for site assignment = Utiliser ce groupe pour l’attribution de site | c:on
server | Site system | s:SRV-SCCM-01.contoso.local`),cmg:g("Create Cloud Management Gateway Wizard = Assistant Création d’une passerelle de gestion cloud","cmg","name region instances",`
# General
environment | Azure environment | s:Azure Public Cloud;Azure US Government Cloud
signin | *Sign In | b | Signed in as alex@contoso.local. The lab never asks for a password.
# Settings
name | *Service name = Nom du service | text | Lowercase letters and numbers, unique in Azure. = Minuscules et chiffres, unique dans Azure.
region | Region | s:Canada Central;France Central;West Europe
group | Resource group = Groupe de ressources | text:rg-cmg
vm | VM size = Taille de machine virtuelle | s:Standard (A2_v2);Lab (B2s);Large (A4_v2)
instances | VM instances | s:1;2;3
# Alerts
alert | Turn on the 14-day threshold for outbound data transfer = Activer le seuil de 14 jours pour les données sortantes | c:on`),admin:g("Add User or Group","administrative-users","name role scope",`
# General
name | *User or group name = Nom de l’utilisateur ou du groupe | text | Example: CONTOSO\\priya = Exemple : CONTOSO\\priya
role | *Assigned security role = Rôle de sécurité attribué | s:Read-only Analyst;Application Administrator;Software Update Manager;Operating System Deployment Manager;Remote Tools Operator;Full Administrator
scope | Scope | s:All;Default = Par défaut`)},Ve=de(`
# Additional tasks = Tâches supplémentaires
task | Tasks = Tâches | s:Configure device options = Configurer les options de l’appareil;View or export current configuration = Afficher ou exporter la configuration actuelle;Customize synchronization options = Personnaliser les options de synchronisation;Refresh directory schema = Actualiser le schéma d’annuaire;Troubleshoot = Résoudre les problèmes
# Overview
> Microsoft Entra hybrid join registers in the cloud the computers that belong to the domain. Device writeback does the opposite. = La jonction hybride Microsoft Entra inscrit dans le cloud les ordinateurs du domaine. L’écriture différée des appareils fait l’inverse.
# Connect to Microsoft Entra ID = Se connecter à Microsoft Entra ID
signin | *Sign In | b | Signed in as alex@contoso.local. The lab never asks for a password.
# Device options = Options de l’appareil
option | Device options | s:Configure Microsoft Entra hybrid join = Configurer la jonction hybride Microsoft Entra;Configure device writeback = Configurer l’écriture différée des appareils
# Device operating systems = Systèmes d’exploitation des appareils
windows | Windows 10 or later domain-joined devices = Appareils Windows 10 ou ultérieur joints au domaine | c:on
older | Supported Windows downlevel domain-joined devices = Appareils Windows de niveau inférieur pris en charge | c
# SCP configuration = Configuration SCP
> The service connection point tells the computers of the forest which cloud tenant to use. = Le point de connexion de service indique aux ordinateurs de la forêt quel locataire du cloud utiliser.
forest | Forest = Forêt | s:contoso.local
service | *Authentication Service = Service d’authentification | s:Microsoft Entra ID;AD FS server = Serveur AD FS
admin | *Add = Ajouter | b | Enterprise administrator CONTOSO\\alex added. The lab never asks for a password. = Administrateur d’entreprise CONTOSO\\alex ajouté. Le laboratoire ne demande jamais de mot de passe.
`);ue(Se);ue(Object.fromEntries(`
Connected to = Connecté à
Ribbon = Ruban
Workspaces = Espaces de travail
Summary = Résumé
Completion = Achèvement
Confirm the settings = Confirmer les paramètres
The task completed successfully = La tâche s’est terminée correctement
The lab keeps your choices in this browser. No server was changed. = Le laboratoire garde vos choix dans ce navigateur. Aucun serveur n’a été modifié.
This is a drawing of the Configuration Manager console, on a server of the company. It is separate from Intune until you set up Cloud Attach. = Ceci est un dessin de la console Configuration Manager, installée sur un serveur de l’entreprise. Elle est séparée d’Intune tant que l’attachement cloud n’est pas configuré.
This is a drawing of the program installed on a server of the domain. In the lab, it only prepares the hybrid join: accounts are not copied. = Ceci est un dessin du programme installé sur un serveur du domaine. Dans le laboratoire, il prépare seulement la jonction hybride : les comptes ne sont pas copiés.
Co-management is not set up yet. Open Administration, Cloud Services, Cloud Attach. = La cogestion n’est pas encore configurée. Ouvrez Administration, Services cloud, Attachement cloud.
No device can enroll: the computers of the domain are not hybrid joined. Run Microsoft Entra Connect first. = Aucun appareil ne peut s’inscrire : les ordinateurs du domaine n’ont pas la jonction hybride. Lancez d’abord Microsoft Entra Connect.
Co-management status = État de la cogestion
Eligible devices = Appareils éligibles
Scheduled = Planifiés
Enrollment initiated = Inscription lancée
Enrolled = Inscrits
Co-management enrollment status = État d’inscription de la cogestion
Success, Microsoft Entra hybrid joined = Réussite, jonction hybride Microsoft Entra
Workload transition = Transition des charges de travail
Pilot Intune = Intune pilote
No items found = Aucun élément trouvé
Use the ribbon at the top to create one. = Utilisez le ruban en haut pour en créer un.
Default Client Settings = Paramètres client par défaut
Waiting for approval = En attente d’approbation
Approved = Approuvé
Denied = Refusé
Active = Actif
The approval state was changed. = L’état d’approbation a changé.
Summary updated. In the lab, every computer has answered. = Résumé mis à jour. Dans le laboratoire, tous les ordinateurs ont répondu.
Welcome to Microsoft Entra Connect = Bienvenue dans Microsoft Entra Connect
Synchronization = Synchronisation
Sign-in method = Méthode de connexion
Password hash synchronization = Synchronisation du hachage de mot de passe
Microsoft Entra hybrid join = Jonction hybride Microsoft Entra
Configured = Configuré
Not configured = Non configuré
In the lab, only Configure device options can be run. = Dans le laboratoire, seule la tâche Configurer les options de l’appareil fonctionne.
In the lab, only the hybrid join can be configured. = Dans le laboratoire, seule la jonction hybride peut être configurée.
Select Windows 10 or later domain-joined devices. = Cochez Appareils Windows 10 ou ultérieur joints au domaine.
This field is required. = Ce champ est obligatoire.
This name is already used. = Ce nom est déjà utilisé.`.trim().split(`
`).map(s=>{const i=s.indexOf(" = ");return[s.slice(0,i),s.slice(i+3)]})));const N=[["PC-SIEGE-01","Windows 11",!0,!0],["PC-SIEGE-02","Windows 11",!0,!0],["PC-ATELIER-01","Windows 10",!0,!0],["SRV-SCCM-01","Windows Server 2022",!0,!1],["SRV-DC-01","Windows Server 2022",!1,!1]],P=(s,i)=>s.adminRecords?.[`sccm-${i}`]??[],fe=s=>P(s,"cloud-attach")[0],ae=s=>s.portalSettings?.["entra-connect-hybrid"]==="Yes",ce=(s,i)=>N.some(a=>a[0]===i&&a[2])||P(s,"clients").some(a=>a.values.target===i);function M(s,i,a=0){const c=N.map(o=>o[0]);if(i==="All Systems"||i==="All Desktop and Server Clients")return c;if(i==="Co-management Eligible Devices")return N.filter(o=>o[3]).map(o=>o[0]);const r=P(s,"device-collections").find(o=>o.values.name===i)?.values;if(!r||a>5)return[];const h=M(s,r.limiting,a+1),d=r.rule.includes("Collections")?M(s,r.other,a+1):[],n=o=>r.rule==="Direct rule"?o===r.device:r.rule==="Query rule"?N.some(([C,w])=>C===o&&w.startsWith(r.query==="Windows servers"?"Windows Server":r.query.replace(" computers",""))):r.rule.startsWith("Include")?d.includes(o):!d.includes(o);return h.filter(n)}function Y(s){const i=fe(s)?.values;if(!i||i.enrollment==="None"||!ae(s))return[];const a=N.filter(c=>c[3]).map(c=>c[0]);return i.enrollment==="All"?a:a.filter(c=>M(s,i.pilotCollection).includes(c))}function Ce(s){for(const i of Y(s))s.devices.some(a=>a.name===i)||s.devices.push({id:me("dev"),name:i,platform:"Windows",osVersion:N.find(a=>a[0]===i)[1],owner:"Alex Morgan",compliance:"Compliant",enrollment:"Enrolled",lastCheckIn:"Just now",encryption:!0,entraJoinType:"Microsoft Entra hybrid joined",managedBy:"Co-managed"})}function $e(s,i){const a=r=>[...he.find(h=>h.id===r)?.rows.map(h=>h[0])??[],...P(i,r).map(h=>h.values.name)],c={"@collections":()=>a("device-collections"),"@devices":()=>N.map(r=>r[0]),"@applications":()=>a("applications"),"@groups":()=>a("update-groups"),"@sequences":()=>a("task-sequences"),"@updates":()=>a("all-updates"),"@items":()=>a("configuration-items"),"@images":()=>a("os-images"),"@boundaries":()=>a("boundaries"),"@approved":()=>P(i,"scripts").filter(r=>r.values.approval==="Approved").map(r=>r.values.name)};return s.map(r=>({...r,groups:r.groups.map(h=>({...h,fields:h.fields.map(d=>{if(!d.options.some(o=>o.startsWith("@")))return d;const n=d.options.flatMap(o=>c[o]?.()??[o]);return{...d,options:n,value:n[0]??""}})}))}))}function _e(){const{lab:s}=se(),{t:i}=H(),a=fe(s)?.values,c=Y(s).length,r=M(s,"Co-management Eligible Devices").length,h=F(D["cloud-attach-edit"].steps).filter(d=>d.kind==="m");return e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:74:10",className:"space-y-6","data-guide":"sccm-status",children:[!a&&e.jsx(_,{"code-path":"src\\pages\\SccmPages.tsx:75:17",children:i("Co-management is not set up yet. Open Administration, Cloud Services, Cloud Attach.")}),a&&!ae(s)&&e.jsx(_,{"code-path":"src\\pages\\SccmPages.tsx:76:37",tone:"warning",children:i("No device can enroll: the computers of the domain are not hybrid joined. Run Microsoft Entra Connect first.")}),e.jsxs("section",{"code-path":"src\\pages\\SccmPages.tsx:77:5",children:[e.jsx("h3",{"code-path":"src\\pages\\SccmPages.tsx:77:14",className:"mb-2 font-semibold",children:i("Co-management status")}),e.jsx("dl",{"code-path":"src\\pages\\SccmPages.tsx:77:81",className:"grid gap-2 sm:grid-cols-4",children:[["Eligible devices",r],["Scheduled",a?Math.max(c,0):0],["Enrollment initiated",c],["Enrolled",c]].map(([d,n])=>e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:77:291",className:"flex flex-col-reverse border border-[#d1d1d1] p-3",children:[e.jsx("dt",{"code-path":"src\\pages\\SccmPages.tsx:77:370",className:"text-xs",children:i(d)}),e.jsx("dd",{"code-path":"src\\pages\\SccmPages.tsx:77:409",className:"text-2xl font-semibold",children:n})]},d))})]}),e.jsxs("section",{"code-path":"src\\pages\\SccmPages.tsx:78:5",children:[e.jsx("h3",{"code-path":"src\\pages\\SccmPages.tsx:78:14",className:"mb-2 font-semibold",children:i("Co-management enrollment status")}),e.jsxs("p",{"code-path":"src\\pages\\SccmPages.tsx:78:92",className:"flex items-center gap-2 text-[13px]",children:[e.jsx(le,{"code-path":"src\\pages\\SccmPages.tsx:78:143",className:"h-4 w-4 text-[#107c10]"}),i("Success, Microsoft Entra hybrid joined")," : ",c]})]}),e.jsxs("section",{"code-path":"src\\pages\\SccmPages.tsx:79:5",children:[e.jsx("h3",{"code-path":"src\\pages\\SccmPages.tsx:79:14",className:"mb-2 font-semibold",children:i("Workload transition")}),e.jsx("div",{"code-path":"src\\pages\\SccmPages.tsx:79:80",className:"space-y-2",children:h.map(d=>{const n=a?.[d.key]??Ie[0],o=n==="Intune"?c:n==="Pilot Intune"?Y(s).filter(C=>M(s,a?.[`${d.key}Stage`]??"").includes(C)).length:0;return e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:82:14",className:"grid items-center gap-x-3 text-[13px] sm:grid-cols-[14rem_minmax(0,1fr)_10rem]",children:[e.jsx("span",{"code-path":"src\\pages\\SccmPages.tsx:82:125",children:i(d.label)}),e.jsx("span",{"code-path":"src\\pages\\SccmPages.tsx:82:153","aria-hidden":"true",className:"flex h-4 border border-[#8a8886]",children:e.jsx("span",{"code-path":"src\\pages\\SccmPages.tsx:82:223",className:"bg-[#0078d4]",style:{width:`${c?o/c*100:0}%`}})}),e.jsxs("span",{"code-path":"src\\pages\\SccmPages.tsx:82:318",children:[i(n)," : ",o]})]},d.key)})})]})]})}function tt(){const{lab:s,update:i}=se(),{t:a}=H(),c=we(),{workspace:r="",node:h=""}=Ae(),d=q.find(t=>t.id===r)??q[0],n=d.nodes.find(t=>t.id===h),[o,C]=b.useState(null),[w,k]=b.useState(""),[L,z]=b.useState(""),[I,T]=b.useState(!1),W=P(s,n?.id??""),v=t=>t==="cloud-attach"?"cloud-attach-edit":t==="deployments"?"":Object.keys(D).find(l=>D[l].node===t&&!["cloud-attach","default-settings"].includes(l))??"",J=(t,l)=>D[v(l)||"deploy-application"].cells.map(u=>u==="@members"?String(M(s,t.name).length):t[u]||"-"),A=n?n.id==="devices"?N.map(([t,l])=>({id:t,cells:[t,ce(s,t)?"Yes":"No","CTL",ce(s,t)?"Active":"-",l,Y(s).includes(t)?"Yes":"No"]})):[...n.id==="client-settings"?[{id:"default",cells:["Default Client Settings","10000",s.portalSettings?.["sccm-default-register"]??"No"]}]:[],...n.rows.map((t,l)=>({id:`built-in-${l}`,cells:t})),...W.map(t=>({id:t.id,cells:J(t.values,n.id),values:t.values}))]:[],j=A.filter(t=>t.cells.some(l=>`${l} ${a(l)}`.toLowerCase().includes(L.trim().toLowerCase()))),p=A.find(t=>t.id===w),x=o?D[o.wizard]:void 0;function O(t){k(""),z(""),c(t)}function V(t){if(!o||!x)return;const l=t.name||t.target||"CTL";i(u=>{const E={...u.adminRecords},Q=(R,oe)=>{E[`sccm-${R}`]=o.edit?(E[`sccm-${R}`]??[]).map(X=>X.id===o.edit.id?{...X,values:oe}:X):[...E[`sccm-${R}`]??[],{id:me("sccm"),values:oe}]};if(o.wizard==="default-settings")u.portalSettings={...u.portalSettings,"sccm-default-register":t.register};else if(o.wizard==="client")Q("clients",t);else{if(o.wizard==="run-script")return;o.wizard.startsWith("cloud-attach")?Q("cloud-attach",{...Object.fromEntries(F(D["cloud-attach-edit"].steps).map(R=>[R.key,R.value])),...t,name:"CoMgmtSettingsProd",enrollment:t.mode?.startsWith("Use default")?"All":t.enrollment}):Q(x.node,{...t,...o.wizard==="script"?{approval:o.edit?.values?.approval??"Waiting for approval"}:{},...o.wizard.startsWith("deploy-")?{compliancePercent:"0.0"}:{}})}u.adminRecords=E,Ce(u)},x.action,l)}function K(t){return!x||!t.name||o?.wizard.startsWith("deploy-")?"":[...he.find(u=>u.id===x.node)?.rows.map(u=>u[0])??[],...P(s,x.node).filter(u=>u.id!==o?.edit?.id).map(u=>u.values.name)].some(u=>u.toLowerCase()===t.name.trim().toLowerCase())?"This name is already used.":""}function U(t){if(t.wizard)return C({wizard:t.wizard});n&&(t.done==="approve"?i(l=>{const u=l.adminRecords?.["sccm-scripts"]?.find(E=>E.id===w);u&&(u.values.approval=u.values.approval==="Approved"?"Denied":"Approved")},"SCCM: approve script",p?.cells[0]??""):t.done==="summarize"?i(l=>{l.adminRecords?.["sccm-deployments"]?.forEach(u=>{u.values.compliancePercent="100.0"})},"SCCM: run summarization","CTL"):i(()=>{},`SCCM: ${t.label}`,p?.cells[0]??"CTL"),ze.success(a(t.done==="approve"?"The approval state was changed.":t.done==="summarize"?"Summary updated. In the lab, every computer has answered.":t.done??"")))}const m=t=>t.row&&!p||t.done==="approve"&&!p?.values||t.wizard==="cloud-attach"&&W.length>0||t.wizard==="deploy-updates"&&!P(s,"update-groups").length||t.wizard==="deploy-sequence"&&!P(s,"task-sequences").length,f="flex min-h-14 max-w-32 flex-col items-center justify-center gap-1 px-2 py-1 text-center text-xs leading-4 hover:bg-[#e5f3ff] disabled:opacity-40 [&_svg]:h-5 [&_svg]:w-5 [&_svg]:text-[#0078d4]",y=[...new Set(d.nodes.map(t=>t.folder))],ie=(t,l,u)=>e.jsxs(re,{"code-path":"src\\pages\\SccmPages.tsx:143:65",to:`/sccm/${d.id}${t?`/${t}`:""}`,onClick:()=>{k(""),z("")},"data-guide":`sccm-node-${t||"overview"}`,"aria-current":(n?.id??"")===t?"page":void 0,style:{paddingLeft:u*16+8},className:B("flex min-h-7 items-center gap-1.5 pr-2 text-[13px]",(n?.id??"")===t?"bg-[#cce8ff]":"hover:bg-[#e5f3ff]"),children:[e.jsx(Le,{"code-path":"src\\pages\\SccmPages.tsx:144:139",className:"h-4 w-4 shrink-0 text-[#0078d4]"}),a(l)]},t);return e.jsxs(e.Fragment,{children:[e.jsx(pe,{"code-path":"src\\pages\\SccmPages.tsx:147:5",title:"Configuration Manager console"}),e.jsx(_,{"code-path":"src\\pages\\SccmPages.tsx:148:5",children:a("This is a drawing of the Configuration Manager console, on a server of the company. It is separate from Intune until you set up Cloud Attach.")}),e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:149:5",className:"max-w-7xl border border-[#8a8886] bg-white shadow-md",children:[e.jsxs("p",{"code-path":"src\\pages\\SccmPages.tsx:150:7",className:"border-b border-[#d1d1d1] bg-[#1f3a5f] px-3 py-1.5 text-xs text-white",children:[e.jsx($,{"code-path":"src\\pages\\SccmPages.tsx:150:92",children:"Microsoft Configuration Manager ("}),a("Connected to")," ",e.jsx($,{"code-path":"src\\pages\\SccmPages.tsx:150:152",children:"CTL - Contoso Learning)"})]}),e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:151:7",className:"border-b border-[#d1d1d1] bg-[#fafafa]",children:[e.jsx("p",{"code-path":"src\\pages\\SccmPages.tsx:151:63",className:"px-3 pt-1 text-xs",children:e.jsx("span",{"code-path":"src\\pages\\SccmPages.tsx:151:96",className:"border-b-2 border-[#0078d4] pb-0.5 font-semibold",children:a("Home")})}),e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:152:9",role:"toolbar","aria-label":a("Ribbon"),className:"flex min-h-16 flex-wrap items-stretch gap-1 px-2 py-1",children:[n?.commands.map(t=>e.jsxs("button",{"code-path":"src\\pages\\SccmPages.tsx:153:42",type:"button",className:f,disabled:m(t),onClick:()=>U(t),children:[t.wizard?e.jsx(Pe,{"code-path":"src\\pages\\SccmPages.tsx:153:176"}):e.jsx(Ee,{"code-path":"src\\pages\\SccmPages.tsx:153:187"}),a(t.label)]},t.label)),n&&v(n.id)&&n.id!=="devices"&&e.jsxs("button",{"code-path":"src\\pages\\SccmPages.tsx:154:65",type:"button",className:f,disabled:!p?.values,onClick:()=>C({wizard:v(n.id),edit:p}),children:[e.jsx(Ue,{"code-path":"src\\pages\\SccmPages.tsx:154:193"}),a("Properties")]}),n&&(v(n.id)||n.id==="deployments")&&n.id!=="devices"&&e.jsxs("button",{"code-path":"src\\pages\\SccmPages.tsx:155:96",type:"button",className:f,disabled:!p?.values,onClick:()=>T(!0),children:[e.jsx(Re,{"code-path":"src\\pages\\SccmPages.tsx:155:193"}),a("Delete")]})]})]}),e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:157:7",className:"grid md:grid-cols-[17rem_minmax(0,1fr)]",children:[e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:158:9",className:"flex flex-col border-b border-[#d1d1d1] md:border-b-0 md:border-r",children:[e.jsxs("nav",{"code-path":"src\\pages\\SccmPages.tsx:159:11","aria-label":a(d.label),className:"flex-1 overflow-x-auto py-1",children:[ie("","Overview",0),y.map(t=>e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:159:135",children:[t&&e.jsxs("p",{"code-path":"src\\pages\\SccmPages.tsx:159:164",className:"flex min-h-7 items-center gap-1.5 pl-3 text-[13px]",children:[e.jsx(je,{"code-path":"src\\pages\\SccmPages.tsx:159:230","aria-hidden":"true",className:"h-3 w-3"}),e.jsx(qe,{"code-path":"src\\pages\\SccmPages.tsx:159:284",className:"h-4 w-4 shrink-0 fill-[#ffd76a] text-[#9d7b00]"}),a(t)]}),d.nodes.filter(l=>l.folder===t).map(l=>ie(l.id,l.label,t?2:1))]},t))]}),e.jsx("nav",{"code-path":"src\\pages\\SccmPages.tsx:160:11","aria-label":a("Workspaces"),className:"border-t border-[#d1d1d1]",children:q.map(t=>e.jsxs(re,{"code-path":"src\\pages\\SccmPages.tsx:160:111",to:`/sccm/${t.id}`,"data-guide":`sccm-${t.id}`,"aria-current":t===d?"page":void 0,onClick:()=>{k(""),z("")},className:B("flex min-h-9 items-center gap-2 border-b border-[#edebe9] px-3 text-[13px] last:border-0",t===d?"bg-[#cce8ff] font-semibold":"hover:bg-[#e5f3ff]"),children:[e.jsx(Ne,{"code-path":"src\\pages\\SccmPages.tsx:160:462",className:"h-4 w-4 text-[#0078d4]"}),a(t.label)]},t.id))})]}),e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:162:9",className:"min-w-0 p-3 text-[13px]",children:[e.jsx("h2",{"code-path":"src\\pages\\SccmPages.tsx:163:11",className:"mb-2 text-base font-semibold",children:a(n?.label??d.label)}),n?e.jsxs(e.Fragment,{children:[e.jsx("p",{"code-path":"src\\pages\\SccmPages.tsx:165:17",className:"mb-3 max-w-3xl leading-5",children:a(n.text)}),n.id==="cloud-attach-status"?e.jsx(_e,{"code-path":"src\\pages\\SccmPages.tsx:166:52"}):e.jsxs(e.Fragment,{children:[e.jsx(ke,{"code-path":"src\\pages\\SccmPages.tsx:167:17",value:L,onChange:z,placeholder:"Search",className:"mb-3 w-full sm:w-72"}),e.jsx("div",{"code-path":"src\\pages\\SccmPages.tsx:168:17","data-guide":"sccm-list",children:e.jsx(De,{"code-path":"src\\pages\\SccmPages.tsx:168:45",rows:j,onRowClick:t=>k(t.id),emptyTitle:"No items found",emptyDescription:"Use the ribbon at the top to create one.",columns:n.columns.map((t,l)=>({key:t,header:t,render:u=>l?a(u.cells[l]??""):e.jsx("span",{"code-path":"src\\pages\\SccmPages.tsx:168:326",className:B(u.id===w&&"font-semibold text-[#0067b8]"),children:a(u.cells[0])})}))})}),p&&e.jsxs("section",{"code-path":"src\\pages\\SccmPages.tsx:169:25","aria-label":a("Details"),className:"mt-4 border border-[#d1d1d1]",children:[e.jsx("h3",{"code-path":"src\\pages\\SccmPages.tsx:169:101",className:"border-b border-[#d1d1d1] bg-[#f0f0f0] px-3 py-1.5 font-semibold",children:a(p.cells[0])}),e.jsxs("dl",{"code-path":"src\\pages\\SccmPages.tsx:169:204",className:"grid gap-x-6 gap-y-1.5 p-3 sm:grid-cols-2",children:[(p.values&&v(n.id)?F(D[v(n.id)].steps).filter(t=>p.values[t.key]&&!["n","b"].includes(t.kind)).map(t=>[t.label,p.values[t.key]]):n.columns.map((t,l)=>[t,p.cells[l]])).map(([t,l])=>e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:169:557",className:"flex gap-2",children:[e.jsxs("dt",{"code-path":"src\\pages\\SccmPages.tsx:169:597",className:"text-[#616161]",children:[a(t)," :"]}),e.jsx("dd",{"code-path":"src\\pages\\SccmPages.tsx:169:645",className:"min-w-0 break-words",children:a(l)})]},t)),n.id==="device-collections"&&e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:170:56",className:"flex gap-2 sm:col-span-2",children:[e.jsxs("dt",{"code-path":"src\\pages\\SccmPages.tsx:170:98",className:"text-[#616161]",children:[a("Members")," :"]}),e.jsx("dd",{"code-path":"src\\pages\\SccmPages.tsx:170:150",children:M(s,p.cells[0]).join(", ")||"-"})]})]})]})]})]}):e.jsx("ul",{"code-path":"src\\pages\\SccmPages.tsx:164:20",className:"grid gap-2 sm:grid-cols-2",children:d.nodes.map(t=>e.jsx("li",{"code-path":"src\\pages\\SccmPages.tsx:164:87",children:e.jsxs("button",{"code-path":"src\\pages\\SccmPages.tsx:164:105",type:"button",onClick:()=>O(`/sccm/${d.id}/${t.id}`),className:"h-full w-full border border-[#d1d1d1] p-3 text-left hover:bg-[#e5f3ff]",children:[e.jsx("span",{"code-path":"src\\pages\\SccmPages.tsx:164:265",className:"block font-semibold text-[#0067b8]",children:a(t.label)}),e.jsx("span",{"code-path":"src\\pages\\SccmPages.tsx:164:340",className:"mt-1 block text-xs leading-4",children:a(t.text)})]})},t.id))}),e.jsx("p",{"code-path":"src\\pages\\SccmPages.tsx:172:11",className:"mt-4 text-xs text-[#616161]",children:n?`${j.length} ${a("item(s)")}`:""})]})]})]}),o&&x&&e.jsx(ge,{"code-path":"src\\pages\\SccmPages.tsx:176:22",title:x.title,steps:$e(x.steps,s),initial:o.wizard==="default-settings"?{register:s.portalSettings?.["sccm-default-register"]??"No",gateway:"No"}:{...w&&p&&o.wizard==="deploy-application"?{name:p.cells[0]}:{},...o.edit?.values},properties:!!o.edit||o.wizard==="default-settings",check:K,onSave:V,onClose:()=>C(null)},`${o.wizard}-${o.edit?.id??""}`),e.jsx(Me,{"code-path":"src\\pages\\SccmPages.tsx:177:5",open:I,onOpenChange:T,title:"Delete this item?",description:"It is removed from the lab.",onConfirm:()=>{i(t=>{const l=`sccm-${n.id}`;t.adminRecords={...t.adminRecords,[l]:(t.adminRecords?.[l]??[]).filter(u=>u.id!==w)}},"SCCM: delete",p?.cells[0]??""),k(""),T(!1)}})]})}function st(){const{lab:s,update:i}=se(),{t:a}=H(),[c,r]=b.useState(!1),h=ae(s),d=[["Synchronization","Enabled"],["Sign-in method","Password hash synchronization"],["Forest","contoso.local"],["Microsoft Entra hybrid join",h?"Configured":"Not configured"]];return e.jsxs(e.Fragment,{children:[e.jsx(pe,{"code-path":"src\\pages\\SccmPages.tsx:189:5",title:"Microsoft Entra Connect"}),e.jsx(_,{"code-path":"src\\pages\\SccmPages.tsx:190:5",children:a("This is a drawing of the program installed on a server of the domain. In the lab, it only prepares the hybrid join: accounts are not copied.")}),e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:191:5",className:"max-w-3xl border border-[#8a8886] bg-white shadow-md",children:[e.jsx("p",{"code-path":"src\\pages\\SccmPages.tsx:192:7",className:"border-b border-[#d1d1d1] bg-[#0067b8] px-3 py-2 text-[13px] text-white",children:e.jsx($,{"code-path":"src\\pages\\SccmPages.tsx:192:94",children:"Microsoft Entra Connect"})}),e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:193:7",className:"p-5 text-[13px]",children:[e.jsx("h2",{"code-path":"src\\pages\\SccmPages.tsx:193:40",className:"mb-4 text-lg font-semibold",children:a("Welcome to Microsoft Entra Connect")}),e.jsx("dl",{"code-path":"src\\pages\\SccmPages.tsx:194:9",className:"mb-5 space-y-2","data-guide":"connect-status",children:d.map(([n,o])=>e.jsxs("div",{"code-path":"src\\pages\\SccmPages.tsx:194:99",className:"grid grid-cols-[14rem_minmax(0,1fr)]",children:[e.jsx("dt",{"code-path":"src\\pages\\SccmPages.tsx:194:165",children:a(n)}),e.jsx("dd",{"code-path":"src\\pages\\SccmPages.tsx:194:184",className:"font-semibold",children:a(o)})]},n))}),e.jsx("button",{"code-path":"src\\pages\\SccmPages.tsx:195:9",type:"button","data-guide":"connect-configure",onClick:()=>r(!0),className:"min-h-8 bg-[#0067b8] px-6 text-white hover:bg-[#005a9e]",children:a("Configure")})]})]}),c&&e.jsx(ge,{"code-path":"src\\pages\\SccmPages.tsx:197:14",title:"Microsoft Entra Connect",steps:Ve,finish:"Configure",onClose:()=>r(!1),check:n=>n.task!=="Configure device options"?"In the lab, only Configure device options can be run.":n.option.includes("writeback")?"In the lab, only the hybrid join can be configured.":n.windows!=="Yes"?"Select Windows 10 or later domain-joined devices.":"",onSave:()=>i(n=>{n.portalSettings={...n.portalSettings,"entra-connect-hybrid":"Yes","entra-connect-date":be()},Ce(n)},"Configure hybrid join","contoso.local")})]})}export{st as EntraConnectPage,tt as SccmConsolePage};
