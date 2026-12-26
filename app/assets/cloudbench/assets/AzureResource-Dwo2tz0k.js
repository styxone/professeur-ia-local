import{l as re,a6 as O,a5 as ie,a7 as Se,a8 as je,a9 as Ce,u as E,h as L,g as le,bc as Ne,bd as H,j as e,be as ce,L as B,ah as Pe,s as Y,r as k,b1 as de,b0 as pe,d as Z,at as $,B as y,T as z,t as T,ad as me,C as ue,a0 as he,a1 as Te,az as F,a2 as X,bb as ge,D,f as xe,e as V,a as _,F as q,S as De,I as K,y as fe,b as Q,n as be}from"./index-DEdYFOVU.js";import{A as ee,L as Le}from"./azure-form-DbzBvZiC.js";import{S as J}from"./reference-ui-BlF38Fw5.js";import"./azure-french-CB5VEDtQ.js";import{P as Ee}from"./play-CSTHIkaA.js";import{U as ve}from"./upload-rYVa8qFU.js";import{F as Me}from"./folder-ISdrullF.js";import{T as ae}from"./trash-2-C9bIlJiF.js";import{R as Ae}from"./refresh-cw-8MOkCqkM.js";import"./textarea-CHGLi2ak.js";import"./circle-x-D9oJ1j8L.js";import"./device-targeting-1oNwoz4U.js";import"./licenses-CCJ_Bjem.js";const qe=[["rect",{width:"20",height:"14",x:"2",y:"3",rx:"2",key:"48i651"}],["line",{x1:"8",x2:"16",y1:"21",y2:"21",key:"1svkeh"}],["line",{x1:"12",x2:"12",y1:"17",y2:"21",key:"vw1qmm"}]],Ie=re("monitor",qe);const Ue=[["path",{d:"M12 2v10",key:"mnfbl"}],["path",{d:"M18.4 6.6a9 9 0 1 1-12.77.04",key:"obofu9"}]],$e=re("power",Ue);const Oe=[["path",{d:"M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8",key:"1p45f6"}],["path",{d:"M21 3v5h-5",key:"1q7to0"}]],Be=re("rotate-cw",Oe);function W(s){return Object.fromEntries(s.trim().split(/^@ /m).filter(Boolean).map(a=>{const[d,...h]=a.trim().split(`
`),c=[],r=[],u=[];let m="";for(const i of h.map(p=>p.trim()).filter(Boolean))if(i.startsWith("+ "))u.push({head:i.slice(2).split(" :: "),lines:[],rows:[]});else if(i.startsWith("* "))u[u.length-1].rows.push(i.slice(2).split(" ; ").map(O));else if(i.startsWith("! ")){const[p,x]=i.slice(2).split(" :: ").map(O);r.push([p,x])}else i.startsWith("% ")?m=i.slice(2):(u.length?u[u.length-1].lines:c).push(i);const g=ie(c.join(`
`));return[d.trim(),{form:g,actions:r,view:m,saves:g.some(i=>i.groups.some(p=>p.fields.some(x=>!["n","w","fixed"].includes(x.kind)))),lists:u.map(({head:[i,p,x,A],lines:b,rows:v})=>{const t=ie(b.join(`
`));return{id:i.split(" = ")[0],title:O(i),command:O(p),columns:x.split(","),empty:O(A),form:t,fields:t.flatMap(l=>l.groups.flatMap(w=>w.fields)),rows:v}})}]}))}const G=W(`
@ activity-log
% activity
@ access-control-iam
% iam
@ tags
> A tag is a name and a value. It helps you sort resources and costs, for example Department and Finance. = Une étiquette est un nom et une valeur. Elle aide à trier les ressources et les coûts, par exemple Service et Finance.
tags | Tags = Étiquettes | tags
@ diagnose-and-solve-problems
> Choose the kind of problem. Azure then runs checks and proposes a solution. = Choisissez le type de problème. Azure lance alors des vérifications et propose une solution.
problem | Problem = Problème | s:I cannot connect = Je n’arrive pas à me connecter;The resource is slow = La ressource est lente;An operation failed = Une opération a échoué;Something else = Autre chose
! Run the checks = Lancer les vérifications :: No problem was found in the lab = Aucun problème trouvé dans le laboratoire
@ properties
% properties
@ locks
> A lock stops people from deleting or changing the resource by mistake, even an owner. = Un verrou empêche de supprimer ou de modifier la ressource par erreur, même pour un propriétaire.
+ Locks = Verrous :: Add = Ajouter :: name,lockType,notes :: This resource has no locks. = Cette ressource n’a pas de verrou.
name | *Lock name = Nom du verrou | text
lockType | Lock type = Type de verrou | s:Delete = Suppression;Read-only = Lecture seule | Delete: changes stay possible. Read-only: nothing can change. = Suppression : les changements restent possibles. Lecture seule : rien ne peut changer.
notes | Notes | text
@ advisor-recommendations
> Advisor reads how the resource is used and proposes improvements for cost, security, reliability and performance. = Advisor observe l’utilisation de la ressource et propose des améliorations de coût, de sécurité, de fiabilité et de performance.
+ Recommendations = Recommandations ::  :: name,impact,category :: You are following all of our recommendations. = Vous suivez toutes nos recommandations.
name | Description | text
impact | Impact | text
category | Category = Catégorie | text
* Turn on backup for this resource = Activer la sauvegarde de cette ressource ; Medium = Moyen ; Reliability = Fiabilité
* Limit access from the internet = Limiter l’accès depuis Internet ; High = Élevé ; Security = Sécurité
@ microsoft-defender-for-cloud
> Defender for Cloud checks the settings of the resource and warns about attacks. = Defender pour le cloud vérifie les réglages de la ressource et signale les attaques.
defenderPlan | Defender plan = Plan Defender | r:Off = Désactivé;On = Activé | The paid plan adds threat detection. = Le plan payant ajoute la détection des menaces.
+ Recommendations = Recommandations ::  :: name,severity,status :: No recommendations to display = Aucune recommandation à afficher
name | Description | text
severity | Severity = Gravité | text
status | Status = État | text
* Close management ports that are open to the internet = Fermer les ports de gestion ouverts sur Internet ; High = Élevé ; Healthy = Sain
* Turn on diagnostic logs = Activer les journaux de diagnostic ; Low = Faible ; Unassigned = Non attribué
@ insights
> Insights gathers the performance, the connections and the health of the resource on one page. = Insights réunit les performances, les connexions et l’état de la ressource sur une page.
insights | Monitoring agent = Agent de supervision | r:Not enabled = Non activé;Enabled = Activé | Installs the Azure Monitor agent. = Installe l’agent Azure Monitor.
workspace | Log Analytics workspace = Espace de travail Log Analytics | text:law-lab | | insights!~Not
@ alerts
> An alert rule watches one measure and warns a person when it goes over a limit. = Une règle d’alerte surveille une mesure et prévient une personne quand elle dépasse une limite.
+ Alert rules = Règles d’alerte :: Create = Créer :: name,signal,severity :: No alert rules = Aucune règle d’alerte
name | *Alert rule name = Nom de la règle d’alerte | text
signal | Signal name = Nom du signal | s:Percentage CPU = Pourcentage de processeur;Available Memory Bytes = Mémoire disponible;Network In Total = Total réseau entrant;Availability = Disponibilité;Resource health = Intégrité des ressources
threshold | *Threshold value = Valeur de seuil | text:80
operator | Operator = Opérateur | s:Greater than = Supérieur à;Less than = Inférieur à
severity | Severity = Gravité | s:3 - Informational = 3 - Information;0 - Critical = 0 - Critique;1 - Error = 1 - Erreur;2 - Warning = 2 - Avertissement;4 - Verbose = 4 - Détaillé
actionGroup | Action group = Groupe d’actions | text:ag-lab | The people to warn. = Les personnes à prévenir.
@ metrics
> A chart shows one measure over time. Choose what you want to see. = Un graphique montre une mesure dans le temps. Choisissez ce que vous voulez voir.
metric | Metric = Métrique | s:Percentage CPU = Pourcentage de processeur;Network In Total = Total réseau entrant;Network Out Total = Total réseau sortant;Transactions;Used capacity = Capacité utilisée
aggregation | Aggregation = Agrégation | s:Avg = Moyenne;Max;Min;Sum = Somme
timeRange | Time range = Intervalle de temps | s:Last 24 hours = Dernières 24 heures;Last hour = Dernière heure;Last 7 days = 7 derniers jours;Last 30 days = 30 derniers jours
% metrics
@ diagnostic-settings
> A diagnostic setting sends the logs and measures of the resource to a place where you can keep and read them. = Un paramètre de diagnostic envoie les journaux et les mesures vers un endroit où les garder et les lire.
+ Diagnostic settings = Paramètres de diagnostic :: Add diagnostic setting = Ajouter un paramètre de diagnostic :: name,logs,destination :: No diagnostic settings defined = Aucun paramètre de diagnostic défini
name | *Diagnostic setting name = Nom du paramètre de diagnostic | text
logs | Logs = Journaux | s:allLogs;audit | allLogs keeps everything, audit keeps only access. = allLogs garde tout, audit garde seulement les accès.
allMetrics | AllMetrics | c:on
destination | Destination details = Détails de la destination | s:Send to Log Analytics workspace = Envoyer à l’espace de travail Log Analytics;Archive to a storage account = Archiver dans un compte de stockage;Stream to an event hub = Transmettre à un hub d’événements
@ logs
> Logs are read with a query written in KQL. = Les journaux se lisent avec une requête écrite en KQL.
query | Query = Requête | area | Example: Heartbeat, take 10 = Exemple : Heartbeat, take 10
! Run = Exécuter :: The query is saved. The lab holds no logs. = La requête est enregistrée. Le laboratoire ne contient aucun journal.
@ tasks
> A task repeats an action for you, for example start the resource each morning or send its cost each month. = Une tâche répète une action pour vous, par exemple démarrer la ressource chaque matin ou envoyer son coût chaque mois.
+ Tasks = Tâches :: Add a task = Ajouter une tâche :: name,template,frequency :: No tasks = Aucune tâche
name | *Task name = Nom de la tâche | text
template | Task template = Modèle de tâche | s:Send monthly cost for resource = Envoyer le coût mensuel de la ressource;Power off Virtual Machine = Éteindre la machine virtuelle;Start Virtual Machine = Démarrer la machine virtuelle;Delete old blobs = Supprimer les anciens objets blob
frequency | Frequency = Fréquence | s:Day = Jour;Week = Semaine;Month = Mois
@ export-template
> The template describes the resource as text. It lets you create the same one again. = Le modèle décrit la ressource sous forme de texte. Il permet de recréer la même.
% template
@ resource-health
> Says whether Azure itself has a problem with this resource. = Indique si Azure a lui-même un problème avec cette ressource.
+ Health history = Historique d’intégrité ::  :: name,detail :: No event = Aucun événement
name | Status = État | text
detail | Description | text
* Available = Disponible ; No known Azure problem touches this resource. = Aucun problème Azure connu ne touche cette ressource.
@ bastion
> Bastion opens a session in the browser, through the private network. The machine needs no public address. = Bastion ouvre une session dans le navigateur, par le réseau privé. La machine n’a pas besoin d’adresse publique.
bastion | Enable Azure Bastion = Activer Azure Bastion | c
bastionTier | Tier = Niveau | s:Developer = Développeur;Basic = De base;Standard;Premium | | bastion~Yes
bastionName | *Azure Bastion host name = Nom d’hôte Azure Bastion | text:vnet-bastion | | bastion~Yes
@ run-command
> Sends a script to the machine without opening a session. Choose a ready-made script or write your own. = Envoie un script à la machine sans ouvrir de session. Choisissez un script prêt à l’emploi ou écrivez le vôtre.
+ Run commands = Commandes exécutées :: Run command = Exécuter la commande :: name,script,runAs :: No command has been run. = Aucune commande n’a été exécutée.
name | *Name = Nom | text
script | Command = Commande | s:RunPowerShellScript = Exécuter un script PowerShell;RunShellScript = Exécuter un script shell;IPConfig = Afficher la configuration IP;EnableRemotePS = Activer PowerShell à distance;RDPSettings = Vérifier les paramètres RDP
content | Script | area | The lab records the text and runs nothing. = Le laboratoire enregistre le texte et n’exécute rien.
runAs | Run as = Exécuter en tant que | s:System = Système;Signed-in user = Utilisateur connecté
@ updates
> Azure Update Manager checks which updates are missing, then installs them now or on a schedule. = Azure Update Manager vérifie les mises à jour manquantes, puis les installe maintenant ou selon un calendrier.
periodic | Periodic assessment = Évaluation périodique | r:Disable = Désactiver;Enable = Activer | Checks for missing updates every 24 hours. = Vérifie les mises à jour manquantes toutes les 24 heures.
patching | Patch orchestration = Orchestration des correctifs | s:Azure-orchestrated = Orchestré par Azure;Automatic by OS (Windows Automatic Updates) = Automatique par le système (mises à jour Windows);Manual updates = Mises à jour manuelles;Image default = Valeur par défaut de l’image;Customer Managed Schedules = Calendriers gérés par le client
hotpatch | Enable hotpatch = Activer les correctifs à chaud | c
! Check for updates = Rechercher les mises à jour :: The assessment is complete: no real machine was contacted = L’évaluation est terminée : aucune vraie machine n’a été contactée
+ One-time updates = Mises à jour ponctuelles :: One-time update = Mise à jour ponctuelle :: name,classification,rebootOption :: No update history = Aucun historique de mise à jour
name | *Name = Nom | text
classification | Update classification = Classification des mises à jour | s:Critical and security updates = Mises à jour critiques et de sécurité;All updates = Toutes les mises à jour;Definition updates = Mises à jour de définitions
rebootOption | Reboot option = Option de redémarrage | s:Reboot if required = Redémarrer si nécessaire;Never reboot = Ne jamais redémarrer;Always reboot = Toujours redémarrer
window | Maintenance window (in minutes) = Fenêtre de maintenance (en minutes) | text:120
@ inventory
> Lists the software, files and services found on the machine. = Liste les logiciels, les fichiers et les services trouvés sur la machine.
tracking | Change tracking and inventory = Suivi des modifications et inventaire | r:Not enabled = Non activé;Enabled = Activé
@ change-tracking
> Shows what changed on the machine, and when. Useful after a failure. = Montre ce qui a changé sur la machine, et quand. Utile après une panne.
tracking | Change tracking and inventory = Suivi des modifications et inventaire | r:Not enabled = Non activé;Enabled = Activé
trackFiles | Track Windows files = Suivre les fichiers Windows | c | | tracking!~Not
trackRegistry | Track the Windows registry = Suivre le Registre Windows | c | | tracking!~Not
@ policies
> A policy checks a rule on the machine, for example a required tag or a protected disk. = Une stratégie vérifie une règle sur la machine, par exemple une étiquette obligatoire ou un disque protégé.
+ Policy assignments = Attributions de stratégie :: Assign policy = Attribuer une stratégie :: name,effect :: No policy is assigned to this machine. = Aucune stratégie n’est attribuée à cette machine.
name | Policy definition = Définition de stratégie | s:Windows machines should meet the security baseline = Les machines Windows doivent respecter la base de sécurité;Require a tag on resources = Exiger une étiquette sur les ressources;Machines should have the monitoring agent = Les machines doivent avoir l’agent de supervision
effect | Effect = Effet | s:Audit;Deny = Refuser;AuditIfNotExists;DeployIfNotExists
`),Fe=W(`
@ overview
% overview
@ connect
> Choose how to open a session on the machine. = Choisissez comment ouvrir une session sur la machine.
connectWith | Connection method = Méthode de connexion | r:Native RDP = RDP natif;Bastion;Native SSH = SSH natif;SSH using Azure CLI = SSH avec Azure CLI;Windows Admin Center
connectIp | Connect using = Se connecter avec | s:Private IP address = Adresse IP privée;Public IP address = Adresse IP publique | A private address works only from the same network or through a VPN. = Une adresse privée fonctionne seulement depuis le même réseau ou par un VPN. | connectWith~Native
connectPort | *Port | text:3389 | RDP uses 3389, SSH uses 22. = RDP utilise 3389, SSH utilise 22. | connectWith~Native
jit | Request just-in-time access = Demander un accès juste-à-temps | c | The port opens for a few hours only, for your address. = Le port s’ouvre pour quelques heures seulement, pour votre adresse.
! Check access = Vérifier l’accès :: The port can be reached in the simulation = Le port est accessible dans la simulation
@ network-settings
% network
> The rules are read from the smallest number to the largest. The first one that matches decides. = Les règles se lisent du plus petit numéro au plus grand. La première qui correspond décide.
accelerated | Accelerated networking = Performances réseau accélérées | c:on
ipForwarding | Enable IP forwarding = Activer le transfert IP | c
+ Inbound port rules = Règles des ports d’entrée :: Create port rule = Créer une règle de port :: priority,name,port,protocol,source,action :: No rules = Aucune règle
source | Source | s:Any = Tout;IP Addresses = Adresses IP;My IP address = Mon adresse IP;Service Tag = Balise de service
port | *Destination port ranges = Plages de ports de destination | text:443
protocol | Protocol = Protocole | s:TCP;UDP;ICMP;Any = Tout
action | Action | s:Allow = Autoriser;Deny = Refuser
priority | *Priority = Priorité | text:310 | From 100 to 4096. The smallest number wins. = De 100 à 4096. Le plus petit numéro gagne.
name | *Name = Nom | text
* 65000 ; AllowVnetInBound ; Any = Tout ; Any = Tout ; VirtualNetwork ; Allow = Autoriser
* 65001 ; AllowAzureLoadBalancerInBound ; Any = Tout ; Any = Tout ; AzureLoadBalancer ; Allow = Autoriser
* 65500 ; DenyAllInBound ; Any = Tout ; Any = Tout ; Any = Tout ; Deny = Refuser
+ Outbound port rules = Règles des ports de sortie :: Create outbound rule = Créer une règle de sortie :: priority,name,port,protocol,destination,action :: No rules = Aucune règle
destination | Destination | s:Any = Tout;IP Addresses = Adresses IP;Service Tag = Balise de service
port | *Destination port ranges = Plages de ports de destination | text:443
protocol | Protocol = Protocole | s:TCP;UDP;ICMP;Any = Tout
action | Action | s:Allow = Autoriser;Deny = Refuser
priority | *Priority = Priorité | text:310
name | *Name = Nom | text
* 65000 ; AllowVnetOutBound ; Any = Tout ; Any = Tout ; VirtualNetwork ; Allow = Autoriser
* 65001 ; AllowInternetOutBound ; Any = Tout ; Any = Tout ; Internet ; Allow = Autoriser
* 65500 ; DenyAllOutBound ; Any = Tout ; Any = Tout ; Any = Tout ; Deny = Refuser
@ load-balancing
> Place the machine behind a service that shares the traffic. = Placez la machine derrière un service qui partage le trafic.
+ Load balancing = Équilibrage de charge :: Add load balancing = Ajouter un équilibrage de charge :: name,kind,pool :: This machine is not behind a load balancer. = Cette machine n’est pas derrière un équilibreur de charge.
name | *Name = Nom | text:lb-lab
kind | Type | s:Azure load balancer = Équilibreur de charge Azure;Application gateway = Passerelle applicative
pool | *Backend pool = Pool principal | text:pool-lab
@ application-security-groups
> Groups the machines that play the same part, for example web servers, so that one rule covers them all. = Regroupe les machines qui jouent le même rôle, par exemple les serveurs web, pour qu’une seule règle les couvre toutes.
+ Application security groups = Groupes de sécurité d’application :: Add application security groups = Ajouter des groupes de sécurité d’application :: name :: No application security groups = Aucun groupe de sécurité d’application
name | *Name = Nom | text:asg-web
@ disks
% disks
deleteDisk | Delete OS disk with VM = Supprimer le disque système avec la machine virtuelle | c:on
hostEncryption | Encryption at host = Chiffrement sur l’hôte | c
ultra | Enable Ultra Disk compatibility = Activer la compatibilité avec les disques Ultra | c
+ Data disks = Disques de données :: Create and attach a new disk = Créer et attacher un nouveau disque :: lun,name,type,size,caching :: No data disks attached = Aucun disque de données attaché
lun | *LUN | text:0 | A different number for each disk. = Un numéro différent pour chaque disque.
name | *Disk name = Nom du disque | text
type | Storage type = Type de stockage | s:Premium SSD LRS = SSD Premium LRS;Standard SSD LRS = SSD Standard LRS;Standard HDD LRS = HDD Standard LRS;Ultra Disk LRS = Disque Ultra LRS;Premium SSD v2 LRS = SSD Premium v2 LRS
size | *Size (GiB) = Taille (Gio) | text:128
caching | Host caching = Mise en cache de l’hôte | s:None = Aucun;Read-only = Lecture seule;Read/write = Lecture/écriture
@ extensions-applications
> An extension is a small program that Azure installs on the machine. = Une extension est un petit programme qu’Azure installe sur la machine.
+ Extensions :: Add = Ajouter :: name,status,autoUpgrade :: No extensions installed = Aucune extension installée
name | Extension | s:Azure Monitor Agent;Custom Script Extension;Microsoft Antimalware;Network Watcher Agent;Azure AD based Windows Login;PowerShell Desired State Configuration
autoUpgrade | Enable automatic upgrade = Activer la mise à niveau automatique | c:on
status | Status = État | fixed:Provisioning succeeded = Approvisionnement réussi
+ VM applications = Applications de machine virtuelle :: Add application = Ajouter une application :: name,version :: No VM applications = Aucune application de machine virtuelle
name | *Application | text
version | Version | text:1.0.0
@ operating-system
> Settings of Windows or Linux itself. = Réglages de Windows ou de Linux lui-même.
hybrid | Azure Hybrid Benefit for Windows = Azure Hybrid Benefit pour Windows | c | Use a license that your company already owns. = Utiliser une licence que l’entreprise possède déjà.
patching | Patch orchestration = Orchestration des correctifs | s:Azure-orchestrated = Orchestré par Azure;Automatic by OS (Windows Automatic Updates) = Automatique par le système (mises à jour Windows);Manual updates = Mises à jour manuelles;Image default = Valeur par défaut de l’image
hotpatch | Enable hotpatch = Activer les correctifs à chaud | c
@ configuration
> Security and placement of the machine. = Sécurité et placement de la machine.
securityType | Security type = Type de sécurité | s:Trusted launch virtual machines = Machines virtuelles à lancement fiable;Standard;Confidential virtual machines = Machines virtuelles confidentielles
secureBoot | Enable secure boot = Activer le démarrage sécurisé | c:on | | securityType!~Standard
vtpm | Enable vTPM = Activer vTPM | c:on | | securityType!~Standard
integrity | Integrity monitoring = Surveillance de l’intégrité | c | | securityType!~Standard
hibernation | Enable hibernation = Activer la mise en veille prolongée | c | The machine must be stopped first. = La machine doit d’abord être arrêtée.
proximity | Proximity placement group = Groupe de placement de proximité | s:None = Aucun
capacity | Capacity reservation group = Groupe de réservations de capacité | s:None = Aucun
@ size
% size
@ availability-scaling
> Shows how the machine is protected against a failure. This choice is made at creation. = Montre comment la machine est protégée contre une panne. Ce choix se fait à la création.
% availability
@ identity
> The machine can have its own account, so that its programs reach Azure without a password. = La machine peut avoir son propre compte, pour que ses programmes joignent Azure sans mot de passe.
identity | System assigned managed identity = Identité managée affectée par le système | c
+ User assigned = Affectée par l’utilisateur :: Add = Ajouter :: name,group :: No user assigned managed identities found = Aucune identité managée affectée par l’utilisateur
name | *User assigned managed identity = Identité managée affectée par l’utilisateur | text:id-lab
group | *Resource group = Groupe de ressources | text:rg-identity-lab
@ backup
> Azure Backup keeps copies of the machine in a vault. You can restore the whole machine or a file. = Sauvegarde Azure garde des copies de la machine dans un coffre. Vous pouvez restaurer toute la machine ou un fichier.
backup | Enable backup = Activer la sauvegarde | c
vault | *Recovery Services vault = Coffre Recovery Services | text:vault-lab | | backup~Yes
policySubType | Policy subtype = Sous-type de stratégie | r:Enhanced = Améliorée;Standard | | backup~Yes
backupPolicy | Backup policy = Stratégie de sauvegarde | s:EnhancedPolicy;DefaultPolicy | | backup~Yes
+ Restore points = Points de restauration :: Backup now = Sauvegarder maintenant :: name,consistency,retain :: No restore points = Aucun point de restauration
name | *Name = Nom | text:manual-backup
consistency | Consistency = Cohérence | s:Application-consistent = Cohérent pour les applications;File-system consistent = Cohérent pour le système de fichiers;Crash-consistent = Cohérent en cas d’incident
retain | Retain backup till (days) = Conserver la sauvegarde (jours) | text:30
@ disaster-recovery
> Site Recovery copies the machine to another region, to restart it there after a disaster. = Site Recovery copie la machine dans une autre région, pour la redémarrer là-bas après un sinistre.
replication | Enable replication = Activer la réplication | c
targetRegion | Target region = Région cible | s:Canada East;East US;West Europe;UK South | | replication~Yes
replicationPolicy | Replication policy = Stratégie de réplication | s:24-hour-retention-policy | | replication~Yes
! Test failover = Tester le basculement :: The failover test is complete in the simulation = Le test de basculement est terminé dans la simulation
@ auto-shutdown
> Turns the machine off every day at the same time, to save money. It does not turn it back on. = Éteint la machine chaque jour à la même heure, pour économiser. Elle ne se rallume pas toute seule.
autoShutdown | Enabled = Activé | c
shutdownTime | *Scheduled shutdown = Heure d’arrêt prévue | text:19:00 | | autoShutdown~Yes
timeZone | Time zone = Fuseau horaire | s:(UTC-05:00) Eastern Time (US & Canada) = (UTC-05:00) Heure de l’Est (États-Unis et Canada);(UTC) Coordinated Universal Time = (UTC) Temps universel coordonné;(UTC+01:00) Brussels, Copenhagen, Madrid, Paris = (UTC+01:00) Bruxelles, Copenhague, Madrid, Paris | | autoShutdown~Yes
notify | Send notification before auto-shutdown? = Envoyer une notification avant l’arrêt automatique ? | c | | autoShutdown~Yes
notifyEmail | *Email address = Adresse e-mail | text:alex@contoso.local | | autoShutdown~Yes & notify~Yes
webhook | Webhook URL = URL du webhook | text | | autoShutdown~Yes & notify~Yes
@ boot-diagnostics
> Shows the screen of the machine while it starts. Useful when it no longer answers. = Montre l’écran de la machine pendant son démarrage. Utile quand elle ne répond plus.
bootDiagnostics | Status = État | s:Enable with managed storage account (recommended) = Activer avec un compte de stockage géré (recommandé);Enable with custom storage account = Activer avec un compte de stockage personnalisé;Disable = Désactiver
% screen
@ reset-password
> Changes the password of an administrator, or repairs the remote desktop settings, without opening a session. = Change le mot de passe d’un administrateur, ou répare les réglages du bureau à distance, sans ouvrir de session.
resetMode | Mode | r:Reset password = Réinitialiser le mot de passe;Reset configuration only = Réinitialiser la configuration uniquement
admin | *Username = Nom d’utilisateur | text:azureuser | | resetMode~password
resetNote | Azure asks for the new password here. The lab never asks for one. = Azure demande ici le nouveau mot de passe. Le laboratoire n’en demande jamais. | n | | resetMode~password
! Update = Mettre à jour :: The reset is recorded in the simulation = La réinitialisation est enregistrée dans la simulation
@ redeploy-reapply
> Redeploy moves the machine to another Azure server and restarts it. The temporary disk is lost. Reapply sends the settings again. = Redéployer déplace la machine vers un autre serveur Azure et la redémarre. Le disque temporaire est perdu. Réappliquer renvoie les réglages.
! Redeploy = Redéployer :: The machine was redeployed in the simulation = La machine a été redéployée dans la simulation
! Reapply = Réappliquer :: The settings were applied again in the simulation = Les réglages ont été réappliqués dans la simulation
@ serial-console
> A text window that reaches the machine even when the network no longer answers. It needs boot diagnostics. = Une fenêtre de texte qui atteint la machine même quand le réseau ne répond plus. Elle demande les diagnostics de démarrage.
% screen
`),We=W(`
@ overview
% overview
@ storage-browser
> All the data of the account, in one place. = Toutes les données du compte, au même endroit.
% containers
@ containers
> A container is a folder for blobs. A blob is a file of any kind. = Un conteneur est un dossier pour les blobs. Un blob est un fichier de n’importe quel type.
% containers
@ file-shares
> A shared folder that Windows, Linux and macOS open like a network drive. = Un dossier partagé que Windows, Linux et macOS ouvrent comme un lecteur réseau.
+ File shares = Partages de fichiers :: File share = Partage de fichiers :: name,tier,quota,protocol :: You do not have any file shares yet. = Vous n’avez encore aucun partage de fichiers.
name | *Name = Nom | text
tier | Access tier = Niveau d’accès | s:Transaction optimized = Optimisé pour les transactions;Hot = Chaud;Cool = Froid
quota | Quota (GiB) = Quota (Gio) | text:100
protocol | Protocol = Protocole | s:SMB;NFS
shareBackup | Enable backup = Activer la sauvegarde | c:on
@ queues
> A queue keeps messages until a program reads them. = Une file garde des messages jusqu’à ce qu’un programme les lise.
+ Queues = Files d’attente :: Queue = File d’attente :: name :: You do not have any queues yet. = Vous n’avez encore aucune file d’attente.
name | *Queue name = Nom de la file d’attente | text
@ tables
> A table keeps simple lines of data, without the rules of a real database. = Une table garde des lignes de données simples, sans les règles d’une vraie base de données.
+ Tables :: Table :: name :: You do not have any tables yet. = Vous n’avez encore aucune table.
name | *Table name = Nom de la table | text
@ networking
> Decide who can reach the account: everyone, some networks, or private links only. = Décidez qui peut joindre le compte : tout le monde, certains réseaux, ou seulement des liaisons privées.
publicAccess | Public network access = Accès réseau public | r:Enable = Activer;Disable = Désactiver;Secured by perimeter = Sécurisé par périmètre
scope | Public network access scope = Étendue de l’accès réseau public | s:Enable from all networks = Activer à partir de tous les réseaux;Enable from selected virtual networks and IP addresses = Activer depuis des réseaux virtuels et adresses IP sélectionnés | | publicAccess~Enable
network | Virtual network = Réseau virtuel | net | | publicAccess~Enable & scope~selected
ipRange | IPv4 addresses = Adresses IPv4 | text | | publicAccess~Enable & scope~selected
trusted | Allow trusted Microsoft services to access this resource = Autoriser les services Microsoft approuvés à accéder à cette ressource | c:on
routing | Routing preference = Préférence de routage | r:Microsoft network routing = Routage réseau Microsoft;Internet routing = Routage Internet
+ Private endpoint connections = Connexions de point de terminaison privé :: Private endpoint = Point de terminaison privé :: name,target,network :: No private endpoint connections = Aucune connexion de point de terminaison privé
name | *Name = Nom | text:pe-storage
target | Target sub-resource = Sous-ressource cible | s:blob;file;queue;table;web;dfs
network | Virtual network = Réseau virtuel | net
@ access-keys
> A key opens the whole account. Change it regularly, and prefer Microsoft Entra ID. = Une clé ouvre tout le compte. Changez-la régulièrement, et préférez Microsoft Entra ID.
keyNote | The lab holds no key, so none is shown here. = Le laboratoire ne contient aucune clé, donc rien n’est affiché ici. | n
reminder | Key rotation reminder (days) = Rappel de rotation des clés (jours) | s:None = Aucun;30;60;90
! Rotate key1 = Faire pivoter key1 :: key1 was changed in the simulation = key1 a été changée dans la simulation
! Rotate key2 = Faire pivoter key2 :: key2 was changed in the simulation = key2 a été changée dans la simulation
@ shared-access-signature
> A link that gives limited rights for a limited time, without giving the key. = Un lien qui donne des droits limités pour un temps limité, sans donner la clé.
sasServices | Allowed services = Services autorisés | s:Blob;File;Queue;Table;All = Tous
sasTypes | Allowed resource types = Types de ressources autorisés | s:Object = Objet;Container = Conteneur;Service
sasPermissions | Allowed permissions = Autorisations accordées | s:Read = Lecture;Read, List = Lecture, liste;Read, Write, List = Lecture, écriture, liste
sasHours | Expires after (hours) = Expire après (heures) | text:8
sasHttps | HTTPS only = HTTPS uniquement | c:on
sasIp | Allowed IP addresses = Adresses IP autorisées | text
! Generate SAS and connection string = Générer la SAP et la chaîne de connexion :: Choices recorded. The lab creates no real link. = Choix enregistrés. Le laboratoire ne crée aucun vrai lien.
@ encryption
> Azure always encrypts the data it keeps. You choose who manages the key. = Azure chiffre toujours les données qu’il garde. Vous choisissez qui gère la clé.
encryptionType | Encryption type = Type de chiffrement | r:Microsoft-managed keys (MMK) = Clés gérées par Microsoft (MMK);Customer-managed keys (CMK) = Clés gérées par le client (CMK)
keyVault | *Key vault and key = Coffre de clés et clé | text:kv-lab / key-storage | | encryptionType~Customer
+ Encryption scopes = Étendues de chiffrement :: Add = Ajouter :: name,scopeKey :: No encryption scopes = Aucune étendue de chiffrement
name | *Encryption scope name = Nom de l’étendue de chiffrement | text
scopeKey | Encryption type = Type de chiffrement | s:Microsoft-managed keys = Clés gérées par Microsoft;Customer-managed keys = Clés gérées par le client
@ redundancy
> The number of copies and where they are kept. More copies cost more. = Le nombre de copies et l’endroit où elles sont gardées. Plus de copies coûtent plus cher.
redundancy | Redundancy = Redondance | s:Locally-redundant storage (LRS) = Stockage localement redondant (LRS);Zone-redundant storage (ZRS) = Stockage redondant interzone (ZRS);Geo-redundant storage (GRS) = Stockage géoredondant (GRS);Read-access geo-redundant storage (RA-GRS) = Stockage géoredondant avec accès en lecture (RA-GRS);Geo-zone-redundant storage (GZRS) = Stockage géoredondant interzone (GZRS)
@ data-protection
> Keeps deleted or changed data for a while, so that a mistake can be repaired. = Garde un moment les données supprimées ou modifiées, pour réparer une erreur.
pointInTime | Enable point-in-time restore for containers = Activer la restauration à un instant donné pour les conteneurs | c
softBlobs | Enable soft delete for blobs = Activer la suppression réversible pour les objets blob | c:on
softBlobsDays | *Days to retain deleted blobs = Jours de conservation pour les objets blob | text:7 | | softBlobs~Yes
softContainers | Enable soft delete for containers = Activer la suppression réversible pour les conteneurs | c:on
softContainersDays | *Days to retain deleted containers = Jours de conservation pour les conteneurs | text:7 | | softContainers~Yes
versioning | Enable versioning for blobs = Activer le contrôle de version pour les objets blob | c
changeFeed | Enable blob change feed = Activer le flux de modification des objets blob | c
@ object-replication
> Copies the blobs of one container to another account. = Copie les blobs d’un conteneur vers un autre compte.
+ Replication rules = Règles de réplication :: Create replication rules = Créer des règles de réplication :: name,source,target :: No object replication = Aucune réplication d’objets
name | *Destination storage account = Compte de stockage de destination | text
source | *Source container = Conteneur source | text:documents
target | *Destination container = Conteneur de destination | text:documents-copy
crossTenant | Allow cross-tenant replication = Autoriser la réplication entre locataires | c
@ blob-inventory
> Writes a list of all the blobs every day or every week. = Écrit la liste de tous les blobs chaque jour ou chaque semaine.
+ Inventory rules = Règles d’inventaire :: Add your first inventory rule = Ajouter votre première règle d’inventaire :: name,container,frequency,format :: No inventory rules = Aucune règle d’inventaire
name | *Rule name = Nom de la règle | text
container | *Container = Conteneur | text:documents
frequency | Inventory frequency = Fréquence de l’inventaire | s:Daily = Tous les jours;Weekly = Toutes les semaines
format | Export format = Format d’exportation | s:CSV;Apache Parquet
@ static-website
> Shows a simple website from the files of the $web container. = Affiche un site simple à partir des fichiers du conteneur $web.
website | Static website = Site web statique | r:Disabled = Désactivé;Enabled = Activé
indexPage | *Index document name = Nom du document d’index | text:index.html | | website~Enabled
errorPage | Error document path = Chemin du document d’erreur | text:404.html | | website~Enabled
@ lifecycle-management
> Moves old data to a cheaper tier, then deletes it, without any work from you. = Déplace les anciennes données vers un niveau moins cher, puis les supprime, sans travail de votre part.
+ Lifecycle rules = Règles de cycle de vie :: Add a rule = Ajouter une règle :: name,ruleScope,days,ruleAction :: No lifecycle rules = Aucune règle de cycle de vie
name | *Rule name = Nom de la règle | text
ruleScope | Rule scope = Étendue de la règle | s:Apply rule to all blobs in your storage account = Appliquer à tous les objets blob du compte;Limit blobs with filters = Limiter avec des filtres
basis | Base blobs were = Les objets blob ont été | s:Last modified = Modifiés pour la dernière fois;Created = Créés
days | *More than (days ago) = Il y a plus de (jours) | text:30
ruleAction | Then = Alors | s:Move to cool storage = Déplacer vers le stockage froid;Move to cold storage = Déplacer vers le stockage très froid;Move to archive storage = Déplacer vers le stockage archive;Delete the blob = Supprimer l’objet blob
@ configuration
secureTransfer | Secure transfer required = Transfert sécurisé requis | c:on
anonymous | Allow Blob anonymous access = Autoriser l’accès anonyme aux objets blob | c
keyAccess | Allow storage account key access = Autoriser l’accès par clé de compte de stockage | c:on
entraDefault | Default to Microsoft Entra authorization in the Azure portal = Utiliser par défaut l’autorisation Microsoft Entra dans le portail Azure | c
tls | Minimum TLS version = Version TLS minimale | s:Version 1.2;Version 1.3
copyScope | Permitted scope for copy operations (preview) = Étendue autorisée pour les opérations de copie (aperçu) | s:From any storage account = À partir de n’importe quel compte de stockage;From storage accounts in the same Microsoft Entra tenant = À partir de comptes du même locataire Microsoft Entra
accessTier | Blob access tier (default) = Niveau d’accès blob (par défaut) | r:Hot = Chaud;Cool = Froid;Cold = Très froid
largeShares | Large file shares = Partages de fichiers volumineux | c:on
@ resource-sharing-cors
> Lets a website of another address read the data of the account. = Permet à un site d’une autre adresse de lire les données du compte.
+ CORS rules = Règles CORS :: Add rule = Ajouter une règle :: name,methods,age :: No CORS rules = Aucune règle CORS
name | *Allowed origins = Origines autorisées | text:https://www.contoso.local
methods | Allowed methods = Méthodes autorisées | s:GET;GET, HEAD;GET, POST, PUT
age | Max age (seconds) = Âge maximal (secondes) | text:3600
@ endpoints
> The addresses that programs use to reach the account. = Les adresses que les programmes utilisent pour joindre le compte.
% endpoints
`),Ve=W(`
@ overview
% overview
@ address-space
> The private range that belongs to this network. Two connected networks must not use the same range. = La plage privée de ce réseau. Deux réseaux reliés ne doivent pas utiliser la même plage.
addressSpace | *Address space = Espace d’adressage | text | Example: 10.20.0.0/16 = Exemple : 10.20.0.0/16
@ connected-devices
> The network cards that use an address of this network. = Les cartes réseau qui utilisent une adresse de ce réseau.
% devices
@ subnets
> A subnet is a part of the network. Each one can have its own rules. = Un sous-réseau est une partie du réseau. Chacun peut avoir ses propres règles.
% subnets
@ ddos-protection
> Protects the public addresses of the network against attacks that flood a service. = Protège les adresses publiques du réseau contre les attaques qui saturent un service.
ddos | DDoS network protection = Protection réseau DDoS | c
ddosPlan | *DDoS protection plan = Plan de protection DDoS | text:ddos-plan-lab | | ddos~Yes
@ firewall
> A firewall filters the traffic of the whole network. = Un pare-feu filtre le trafic de tout le réseau.
firewall | Enable Azure Firewall = Activer le pare-feu Azure | c
firewallName | *Azure Firewall name = Nom du pare-feu Azure | text:vnet-firewall | | firewall~Yes
firewallTier | Tier = Niveau | r:Standard;Premium;Basic = De base | | firewall~Yes
@ dns-servers
> A DNS server turns a name into an address. Choose Custom when your domain has its own servers. = Un serveur DNS transforme un nom en adresse. Choisissez Personnalisé quand votre domaine a ses propres serveurs.
dns | DNS servers = Serveurs DNS | r:Default (Azure-provided) = Par défaut (fourni par Azure);Custom = Personnalisé
dnsAddress | *IP address = Adresse IP | text:10.10.1.4 | | dns~Custom
dnsNote | Restart the machines of this network to apply a change. = Redémarrez les machines de ce réseau pour appliquer un changement. | w | | dns~Custom
@ peerings
> A peering links two networks as if they were one. It is not passed on to a third network. = Un appairage relie deux réseaux comme s’ils n’en formaient qu’un. Il ne se transmet pas à un troisième réseau.
+ Peerings = Appairages :: Add = Ajouter :: name,network,peerStatus,gateway :: Add a peering to get started = Ajoutez un appairage pour commencer
name | *Peering link name = Nom du lien d’appairage | text
network | *Remote virtual network = Réseau virtuel distant | net
peerStatus | Peering status = État de l’appairage | fixed:Connected = Connecté
allowAccess | Allow access to the remote virtual network = Autoriser l’accès au réseau virtuel distant | c:on
forwarded | Allow forwarded traffic from the remote virtual network = Autoriser le trafic transféré depuis le réseau virtuel distant | c
gateway | Virtual network gateway = Passerelle de réseau virtuel | s:None = Aucune;Use the remote gateway = Utiliser la passerelle distante;Share this gateway = Partager cette passerelle
@ service-endpoints
> Keeps the traffic to an Azure service on the Microsoft network. = Garde le trafic vers un service Azure sur le réseau Microsoft.
+ Service endpoints = Points de terminaison de service :: Add = Ajouter :: name,subnet :: Add service endpoints to get started = Ajoutez des points de terminaison de service pour commencer
name | Service | s:Microsoft.Storage;Microsoft.KeyVault;Microsoft.Sql;Microsoft.Web;Microsoft.EventHub
subnet | *Subnet = Sous-réseau | text:default
@ private-endpoints
> A private address of this network that leads to an Azure service. = Une adresse privée de ce réseau qui mène à un service Azure.
+ Private endpoints = Points de terminaison privés :: Create = Créer :: name,target :: No private endpoints = Aucun point de terminaison privé
name | *Name = Nom | text:pe-lab
target | Target sub-resource = Sous-ressource cible | s:blob;file;vault;sqlServer
`),Ge=W(`
@ overview
% overview
@ connect
> Open a session through Azure, even when the machine has no public address. = Ouvrez une session par Azure, même quand la machine n’a pas d’adresse publique.
arcConnect | Connection method = Méthode de connexion | r:SSH;Windows Admin Center;RDP over SSH = RDP par SSH
arcAuth | Authentication type = Type d’authentification | s:Microsoft Entra ID;Local user = Utilisateur local
arcPort | Port | text:22
! Prepare the connection = Préparer la connexion :: The connection is ready in the simulation = La connexion est prête dans la simulation
@ security
> Defender for Cloud also protects machines outside Azure. = Defender pour le cloud protège aussi les machines hors d’Azure.
defenderPlan | Defender for Servers = Defender pour serveurs | s:Off = Désactivé;Plan 1;Plan 2
@ extensions
> Azure installs these programs through the Connected Machine agent. = Azure installe ces programmes par l’agent Connected Machine.
+ Extensions :: Add = Ajouter :: name,status,autoUpgrade :: No extensions installed = Aucune extension installée
name | Extension | s:Azure Monitor Agent for Windows (Recommended) = Agent Azure Monitor pour Windows (recommandé);Azure Monitor Agent for Linux = Agent Azure Monitor pour Linux;Custom Script Extension;Azure Extension for SQL Server = Extension Azure pour SQL Server;Windows Admin Center in Azure;OpenSSH for Windows;Azure Key Vault for Windows
autoUpgrade | Enable automatic upgrade = Activer la mise à niveau automatique | c:on
status | Status = État | fixed:Succeeded = Réussi
@ windows-admin-center
> Manage the server from the browser: files, services, events, performance. = Gérez le serveur depuis le navigateur : fichiers, services, événements, performances.
wac | Windows Admin Center | r:Not installed = Non installé;Installed = Installé
wacPort | Port | text:6516 | | wac!~Not
@ best-practices-assessment
> Compares the settings of Windows Server with the advice of Microsoft. = Compare les réglages de Windows Server avec les conseils de Microsoft.
bpa | Assessment = Évaluation | r:Not enabled = Non activé;Enabled = Activé
! Run assessment = Lancer l’évaluation :: The assessment is complete in the simulation = L’évaluation est terminée dans la simulation
@ windows-server
> Choose how Windows Server is paid for on this machine. = Choisissez comment Windows Server est payé sur cette machine.
arcLicense | Windows Server license = Licence Windows Server | s:License with Software Assurance = Licence avec Software Assurance;Pay-as-you-go with Azure = Paiement à l’utilisation avec Azure;Other license = Autre licence
attest | I attest that I have the license chosen above = J’atteste posséder la licence choisie ci-dessus | c | It gives access to update management and other tools at no extra cost. = Elle donne accès à la gestion des mises à jour et à d’autres outils sans coût supplémentaire.
@ extended-security-updates
> Security updates for an old Windows Server that Microsoft no longer supports. = Mises à jour de sécurité pour un ancien Windows Server que Microsoft ne prend plus en charge.
esu | Extended Security Updates = Mises à jour de sécurité étendues | r:Not enabled = Non activé;Enabled = Activé
esuLicense | *License = Licence | text:esu-license-lab | | esu!~Not
esuCores | Core type = Type de cœur | s:Physical cores = Cœurs physiques;Virtual cores = Cœurs virtuels | | esu!~Not
@ machine-configuration
> Checks or applies settings inside the system, for example a password length. = Vérifie ou applique des réglages dans le système, par exemple la longueur des mots de passe.
+ Configurations :: Assign = Attribuer :: name,mode :: No configurations assigned = Aucune configuration attribuée
name | Configuration | s:Windows security baseline = Base de sécurité Windows;Linux security baseline = Base de sécurité Linux;Time zone = Fuseau horaire;Password rules = Règles de mot de passe
mode | Assignment type = Type d’attribution | s:Audit;Apply and monitor = Appliquer et surveiller;Apply and autocorrect = Appliquer et corriger automatiquement
`),He={vms:{...G,...Fe},storage:{...G,...We},networks:{...G,...Ve},"arc/machines":{...G,...Ge}};Se(je);const M={vms:{word:"Virtual machine",list:"Virtual machines",provider:"Microsoft.Compute/virtualMachines"},storage:{word:"Storage account",list:"Storage accounts",provider:"Microsoft.Storage/storageAccounts"},networks:{word:"Virtual network",list:"Virtual networks",provider:"Microsoft.Network/virtualNetworks"},"arc/machines":{word:"Machine - Azure Arc",list:"Azure Arc | Machines",provider:"Microsoft.HybridCompute/machines"}};function Ye(s,a,d){const h=a==="vms"?s.vms.find(g=>g.id===d):void 0,c=a==="storage"?s.storageAccounts.find(g=>g.id===d):void 0,r=a==="networks"?s.networks.find(g=>g.id===d):void 0,u=a==="arc/machines"?s.devicePolicies?.find(g=>g.id===d):void 0,m=h??c??r;return m?{id:d,type:a,name:m.name,resourceGroup:m.resourceGroup,location:m.location,vm:h,account:c,network:r}:u?{id:d,type:a,name:u.name,resourceGroup:u.values["Resource group"]||"rg-training",location:u.values.Region||"Canada Central",arc:u.values}:null}const U=(s,a)=>s.azureDetails?.[a]??{settings:{},lists:{}},se=(s,a)=>(s.azureDetails??={},s.azureDetails[a]??={settings:{},lists:{}}),Ke=s=>/windows/i.test(s.os),te=(s,a)=>a.publicIp?.startsWith("(new)")?`203.0.113.${10+[...s.id].reduce((d,h)=>d+h.charCodeAt(0),0)%200}`:"",I="text-[#0078d4] hover:underline",Qe=s=>({...s.account&&{redundancy:s.account.redundancy},...s.network&&{addressSpace:s.network.addressSpace},...s.vm&&!Ke(s.vm)&&{connectPort:"22",connectWith:"Native SSH"}});function _e({left:s,right:a}){const{t:d}=L(),h=c=>e.jsx("dl",{"code-path":"src\\pages\\AzureResource.tsx:56:50",className:"space-y-2",children:c.map(([r,u])=>e.jsxs("div",{"code-path":"src\\pages\\AzureResource.tsx:56:107",className:"grid grid-cols-[minmax(0,10rem)_minmax(0,1fr)] gap-3",children:[e.jsx("dt",{"code-path":"src\\pages\\AzureResource.tsx:56:189",className:"text-[#616161]",children:d(r)}),e.jsx("dd",{"code-path":"src\\pages\\AzureResource.tsx:56:235",className:"min-w-0 break-words",children:u})]},r))});return e.jsxs("section",{"code-path":"src\\pages\\AzureResource.tsx:57:10","aria-label":d("Essentials"),className:"mb-6 border-b border-[#edebe9] pb-5 text-[13px]",children:[e.jsx("h2",{"code-path":"src\\pages\\AzureResource.tsx:57:108",className:"mb-3 text-sm font-semibold",children:d("Essentials")}),e.jsxs("div",{"code-path":"src\\pages\\AzureResource.tsx:57:173",className:"grid max-w-5xl gap-x-12 gap-y-2 md:grid-cols-2",children:[h(s),h(a)]})]})}function Je({resource:s,settings:a,base:d}){const{lab:h,update:c}=E(),{t:r}=L(),u=le(),[m,g]=k.useState("Properties"),[i,p]=k.useState(!1),[x,A]=k.useState(!1),[b,v]=k.useState(!1),{vm:t,account:n,network:l,arc:w}=s,o=(R,N)=>e.jsx(B,{"code-path":"src\\pages\\AzureResource.tsx:69:50",className:I,to:`${d}/${H(R)}`,children:N});async function f(R){t&&(p(!0),await F({loading:`${r(R)} ${t.name}…`,success:`${r(R)} : ${t.name}`,error:`${R} failed for ${t.name}`,action:()=>c(N=>{const S=N.vms.find(C=>C.id===t.id);S&&(S.status=R==="Stop"?"Deallocated":"Running")},`${R} virtual machine`,t.name)}),p(!1))}async function j(){const R=M[s.type].word;p(!0);const N=await F({loading:`Deleting ${s.name}…`,success:`${R} deleted`,error:`Failed to delete ${R.toLowerCase()}`,action:()=>c(S=>{S.vms=S.vms.filter(C=>C.id!==s.id),S.storageAccounts=S.storageAccounts.filter(C=>C.id!==s.id),S.networks=S.networks.filter(C=>C.id!==s.id),l&&S.vms.forEach(C=>{C.network===l.name&&(C.network="Not connected")}),w?S.devicePolicies=S.devicePolicies?.filter(C=>C.id!==s.id):S.alertRules=S.alertRules.filter(C=>C.resourceName!==s.name),S.azureDetails&&delete S.azureDetails[s.id]},`Delete ${R.toLowerCase()}`,s.name)});p(!1),N?u(`/azure/${s.type}`):A(!1)}const P=de.find(([R])=>R===t?.size),ne=pe(a.tags??""),oe=[["Resource group",e.jsx(B,{"code-path":"src\\pages\\AzureResource.tsx:95:61",className:I,to:"/azure/resource-groups",children:s.resourceGroup})],["Location",s.location],["Subscription","CloudBench Learning"]],ye=t?[["Operating system",t.os],["Size",o("Size",`${t.size}${P?` (${P[2]} vCPU, ${P[3]} ${r("GiB memory")})`:""}`)],["Public IP address",te(t,a)||r("None")],["Virtual network/subnet",`${r(t.network??"vnet-contoso-lab")}${a.subnet?`/${a.subnet}`:""}`],["Health state","-"]]:n?[["Performance",r(a.performance??"Standard")],["Redundancy",o("Redundancy",r(n.redundancy))],["Account kind",n.kind],["Provisioning state",r("Succeeded")]]:l?[["Address space",o("Address space",l.addressSpace)],["Subnets",o("Subnets",`${l.subnets.length} ${r("subnets")}`)],["DNS servers",o("DNS servers",a.dns?.startsWith("Custom")?a.dnsAddress:r("Azure provided DNS service"))],["Flow timeout",r("Configure")]]:[["Computer name",s.name],["Operating system",w?.["Operating system"]??"Windows"],["Connectivity method",r(w?.["Connectivity method"]??"Public endpoint")]],we=t?e.jsx(Z,{"code-path":"src\\pages\\AzureResource.tsx:100:34",value:t.status==="Deallocated"?"Stopped (deallocated)":t.status}):e.jsx(Z,{"code-path":"src\\pages\\AzureResource.tsx:100:126",value:w?"Connected":"Available"}),ze=t?[["Virtual machine",[["Computer name",t.name],["Operating system",t.os],["VM generation","V2"],["VM architecture",a.architecture??"x64"],["Hibernation",r(a.hibernation==="Yes"?"Enabled":"Disabled")]]],["Networking",[["Public IP address",te(t,a)||"-"],["Private IP address",t.privateIp],["Virtual network/subnet",r(t.network??"vnet-contoso-lab")]]],["Security type",[["Security type",o("Configuration",r(a.securityType??"Trusted launch virtual machines"))],["Enable secure boot",r(a.secureBoot??"Yes")],["Enable vTPM",r(a.vtpm??"Yes")]]],["Size",[["Size",t.size],["vCPUs",String(P?.[2]??"-")],["RAM",P?`${P[3]} ${r("GiB memory")}`:"-"]]],["Disk",[["OS disk",`${t.name}_OsDisk_1`],["Encryption at host",r(a.hostEncryption==="Yes"?"Enabled":"Disabled")]]],["Availability + scaling",[["Availability zone",r(a.availability==="Availability zone"?a.zone??"-":"-")],["Auto-shutdown",o("Auto-shutdown",r(a.autoShutdown==="Yes"?"Enabled":"Not enabled"))]]]]:n?[["Blob service",[["Hierarchical namespace",r(a.hierarchical==="Yes"?"Enabled":"Disabled")],["Default access tier",r(a.accessTier??"Hot")],["Soft delete for blobs",o("Data protection",r(a.softBlobs==="No"?"Disabled":"Enabled"))],["Versioning",r(a.versioning==="Yes"?"Enabled":"Disabled")]]],["Security",[["Secure transfer required",o("Configuration",r(a.secureTransfer==="No"?"Disabled":"Enabled"))],["Storage account key access",r(a.keyAccess==="No"?"Disabled":"Enabled")],["Minimum TLS version",r(a.tls??"Version 1.2")]]],["Networking",[["Public network access",o("Networking",r(a.publicAccess??"Enable"))],["Routing preference",r(a.routing??"Microsoft network routing")]]]]:l?[["Capabilities",[["DDoS protection",o("DDoS protection",r(a.ddos==="Yes"?"Enabled":"Not configured"))],["Azure Firewall",o("Firewall",r(a.firewall==="Yes"?"Enabled":"Not configured"))],["Peerings",o("Peerings",String(U(h,l.id).lists.Peerings?.length??0))],["Private endpoints",o("Private endpoints",r("Configure"))]]]]:[["Capabilities",[["Updates",o("Updates",r(a.periodic==="Enable"?"Enabled":"Not enabled"))],["Security",o("Security",r(a.defenderPlan&&a.defenderPlan!=="Off"?"Enabled":"Not enabled"))],["Policies",o("Policies",String(U(h,s.id).lists["Policy assignments"]?.length??0))],["Insights",o("Insights",r(a.insights??"Not enabled"))],["Windows Server",o("Windows Server",r(a.attest==="Yes"?"Attested":"Not attested"))]]]],Re=t?["Backup","Auto-shutdown","Updates","Alerts","Identity","Locks"]:n?["Containers","File shares","Lifecycle management","Data protection","Networking","Locks"]:l?["Subnets","Peerings","Bastion","DDoS protection","Firewall","DNS servers"]:["Updates","Extensions","Policies","Change tracking","Windows Admin Center","Run command"],ke=t?[["Open a session on the machine","Connect"],["Protect the machine with a backup","Backup"],["Close the ports that nobody uses","Network settings"]]:n?[["Create a container and add a file","Containers"],["Delete old files automatically","Lifecycle management"],["Limit who can reach the account","Networking"]]:l?[["Cut the network into subnets","Subnets"],["Link two networks","Peerings"],["Use your own DNS server","DNS servers"]]:[["Install an extension","Extensions"],["Check the missing updates","Updates"],["Attest a Windows Server license","Windows Server"]];return e.jsxs(e.Fragment,{children:[e.jsxs($,{"code-path":"src\\pages\\AzureResource.tsx:121:5",children:[t&&e.jsxs(e.Fragment,{children:[e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:123:9",variant:"ghost","data-guide":"vm-connect",onClick:()=>u(`${d}/connect`),children:[e.jsx(Ie,{"code-path":"src\\pages\\AzureResource.tsx:123:101",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:123:137",children:"Connect"})]}),e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:124:9",variant:"ghost",disabled:i||t.status==="Running",onClick:()=>f("Start"),children:[e.jsx(Ee,{"code-path":"src\\pages\\AzureResource.tsx:124:110",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:124:143",children:"Start"})]}),e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:125:9",variant:"ghost",disabled:i||t.status!=="Running",onClick:()=>f("Restart"),children:[e.jsx(Be,{"code-path":"src\\pages\\AzureResource.tsx:125:112",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:125:149",children:"Restart"})]}),e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:126:9",variant:"ghost",disabled:i||t.status==="Deallocated",onClick:()=>v(!0),children:[e.jsx($e,{"code-path":"src\\pages\\AzureResource.tsx:126:117",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:126:151",children:"Stop"})]})]}),n&&e.jsxs(e.Fragment,{children:[e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:128:21",variant:"ghost",onClick:()=>u(`${d}/containers`),children:[e.jsx(ve,{"code-path":"src\\pages\\AzureResource.tsx:128:92",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:128:127",children:"Upload"})]}),e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:128:149",variant:"ghost",onClick:()=>u(`${d}/storage-browser`),children:[e.jsx(Me,{"code-path":"src\\pages\\AzureResource.tsx:128:225",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:128:260",children:"Open in Storage browser"})]})]}),e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:129:7",variant:"ghost",disabled:i,onClick:()=>A(!0),children:[e.jsx(ae,{"code-path":"src\\pages\\AzureResource.tsx:129:84",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:129:119",children:"Delete"})]}),e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:130:7",variant:"ghost",onClick:()=>T.success(r("List refreshed")),children:[e.jsx(Ae,{"code-path":"src\\pages\\AzureResource.tsx:130:82",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:130:120",children:"Refresh"})]})]}),e.jsx(_e,{"code-path":"src\\pages\\AzureResource.tsx:132:5",left:[...oe.slice(0,1),["Status",we],...oe.slice(1),["Tags",ne.length?o("Tags",ne.map(([R,N])=>`${R} : ${N}`).join(", ")):o("Tags",r("Add tags"))]],right:ye}),e.jsx(me,{"code-path":"src\\pages\\AzureResource.tsx:133:5",label:"Resource views",items:["Properties","Capabilities","Tutorials"],value:m,onChange:g}),m==="Properties"&&e.jsx("div",{"code-path":"src\\pages\\AzureResource.tsx:134:30",className:"grid max-w-5xl gap-x-14 gap-y-7 md:grid-cols-2",children:ze.map(([R,N])=>e.jsxs("section",{"code-path":"src\\pages\\AzureResource.tsx:134:125",className:"text-[13px]",children:[e.jsx("h3",{"code-path":"src\\pages\\AzureResource.tsx:134:170",className:"mb-3 text-sm font-semibold",children:r(R)}),e.jsx("dl",{"code-path":"src\\pages\\AzureResource.tsx:134:228",className:"space-y-2",children:N.map(([S,C])=>e.jsxs("div",{"code-path":"src\\pages\\AzureResource.tsx:134:285",className:"grid grid-cols-[minmax(0,11rem)_minmax(0,1fr)] gap-3",children:[e.jsx("dt",{"code-path":"src\\pages\\AzureResource.tsx:134:367",className:"text-[#616161]",children:r(S)}),e.jsx("dd",{"code-path":"src\\pages\\AzureResource.tsx:134:413",className:"min-w-0 break-words",children:C})]},S))})]},R))}),m==="Capabilities"&&e.jsx("div",{"code-path":"src\\pages\\AzureResource.tsx:135:32",className:"grid max-w-4xl gap-3 sm:grid-cols-2 lg:grid-cols-3",children:Re.map(R=>e.jsx(B,{"code-path":"src\\pages\\AzureResource.tsx:135:124",to:`${d}/${H(R)}`,className:"border border-[#edebe9] p-4 text-[13px] font-semibold text-[#0078d4] shadow-sm hover:underline",children:r(R)},R))}),m==="Tutorials"&&e.jsx("ul",{"code-path":"src\\pages\\AzureResource.tsx:136:29",className:"max-w-2xl divide-y border-y text-[13px]",children:ke.map(([R,N])=>e.jsx("li",{"code-path":"src\\pages\\AzureResource.tsx:136:117",className:"py-3",children:o(N,r(R))},N))}),e.jsx(ue,{"code-path":"src\\pages\\AzureResource.tsx:137:5",open:b,onOpenChange:v,title:r("Stop this virtual machine"),description:r("Azure stops billing the machine, but still bills its disks. A dynamic public address can change."),confirmLabel:r("Stop"),onConfirm:()=>{v(!1),f("Stop")}}),e.jsx(ue,{"code-path":"src\\pages\\AzureResource.tsx:138:5",open:x,onOpenChange:A,title:`${r("Delete")} ${s.name}`,description:r("The resource is removed from the lab with its settings. In Azure, this cannot be undone."),confirmLabel:r("Delete"),onConfirm:j})]})}function Ze({resource:s}){const{lab:a,update:d}=E(),{t:h}=L(),[c,r]=k.useState("Check access"),[u,m]=k.useState(""),[g,i]=k.useState(!1),[p,x]=k.useState("Reader"),[A,b]=k.useState(""),v=[...a.users.map(o=>({id:o.id,name:o.displayName,type:"User"})),...a.groups.map(o=>({id:o.id,name:o.name,type:"Group"}))],t=a.roleAssignments.filter(o=>[s.name,s.resourceGroup,"CloudBench Learning"].includes(o.scope)),n=o=>e.jsx(D,{"code-path":"src\\pages\\AzureResource.tsx:153:45",rows:o,emptyTitle:"No role assignments",emptyDescription:"Nobody has a role here yet.",columns:[{key:"name",header:"Name",render:f=>f.principalName},{key:"type",header:"Type",render:f=>h(f.principalType)},{key:"role",header:"Role",render:f=>h(f.role)},{key:"scope",header:"Scope",render:f=>f.scope===s.name?h("This resource"):`${f.scope} (${h("Inherited")})`}]});function l(){const o=v.find(f=>f.id===u);if(!o)return b("Select a user or a group.");if(t.some(f=>f.principalId===u&&f.role===p&&f.scope===s.name))return b("This principal already has the same role at this scope.");d(f=>{f.roleAssignments.push({id:Q("role"),principalId:o.id,principalName:o.name,principalType:o.type,role:p,scope:s.name,created:be()})},"Add role assignment",`${o.name} · ${p} · ${s.name}`),T.success(h("Role assignment added")),i(!1),r("Role assignments")}const w=e.jsxs("select",{"code-path":"src\\pages\\AzureResource.tsx:163:18",className:Y,value:u,onChange:o=>{m(o.target.value),b("")},children:[e.jsx("option",{"code-path":"src\\pages\\AzureResource.tsx:163:133",value:"",children:h("Select a user or a group")}),v.map(o=>e.jsx("option",{"code-path":"src\\pages\\AzureResource.tsx:163:210",value:o.id,children:o.name},o.id))]});return e.jsxs(e.Fragment,{children:[e.jsx($,{"code-path":"src\\pages\\AzureResource.tsx:165:5",children:e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:165:17",variant:"ghost",onClick:()=>{b(""),i(!0)},children:[e.jsx(_,{"code-path":"src\\pages\\AzureResource.tsx:165:91",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:165:124",children:"Add role assignment"})]})}),e.jsx(me,{"code-path":"src\\pages\\AzureResource.tsx:166:5",label:"Access views",items:["Check access","Role assignments","Roles"],value:c,onChange:r}),c==="Check access"&&e.jsxs("div",{"code-path":"src\\pages\\AzureResource.tsx:167:32",className:"max-w-2xl space-y-4",children:[e.jsx("p",{"code-path":"src\\pages\\AzureResource.tsx:167:69",className:"text-[13px] leading-5",children:h("See which roles a person has on this resource, and where they come from.")}),e.jsx(q,{"code-path":"src\\pages\\AzureResource.tsx:167:189",label:"User or group",children:w}),u&&n(t.filter(o=>o.principalId===u))]}),c==="Role assignments"&&n(t),c==="Roles"&&e.jsx(D,{"code-path":"src\\pages\\AzureResource.tsx:169:25",rows:[["Owner","Manages everything, including access."],["Contributor","Manages the resource, but not the access."],["Reader","Sees everything, changes nothing."],["User Access Administrator","Manages the access only."]].map(([o,f])=>({id:o,text:f})),columns:[{key:"name",header:"Name",render:o=>h(o.id)},{key:"text",header:"Description",render:o=>h(o.text)}]}),e.jsx(J,{"code-path":"src\\pages\\AzureResource.tsx:170:5",open:g,onOpenChange:i,title:"Add role assignment",footer:e.jsxs(e.Fragment,{children:[e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:170:93",onClick:l,children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:170:116",children:"Save"})}),e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:170:136",variant:"outline",onClick:()=>i(!1),children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:170:195",children:"Cancel"})})]}),children:e.jsxs("div",{"code-path":"src\\pages\\AzureResource.tsx:171:7",className:"space-y-4",children:[e.jsx(q,{"code-path":"src\\pages\\AzureResource.tsx:171:34",label:"Role",children:e.jsx("select",{"code-path":"src\\pages\\AzureResource.tsx:171:54",className:Y,value:p,onChange:o=>x(o.target.value),children:["Reader","Contributor","Owner","User Access Administrator"].map(o=>e.jsx("option",{"code-path":"src\\pages\\AzureResource.tsx:171:250",value:o,children:h(o)},o))})}),e.jsx(q,{"code-path":"src\\pages\\AzureResource.tsx:171:319",label:"Members",error:A?h(A):void 0,children:w})]})})]})}function Xe({vm:s}){const{update:a}=E(),{t:d}=L(),[h,c]=k.useState(""),[r,u]=k.useState(s.size),[m,g]=k.useState(!1);async function i(){g(!0),await F({loading:`Resizing ${s.name}…`,success:"Virtual machine resized",error:"Failed to resize virtual machine",action:()=>a(p=>{const x=p.vms.find(A=>A.id===s.id);x&&(x.size=r)},"Resize virtual machine",s.name)}),g(!1)}return e.jsxs(e.Fragment,{children:[e.jsx("p",{"code-path":"src\\pages\\AzureResource.tsx:188:5",className:"mb-3 max-w-3xl text-[13px] leading-5",children:d("A larger size is faster and costs more. A running machine restarts when its size changes.")}),e.jsx(De,{"code-path":"src\\pages\\AzureResource.tsx:189:5",value:h,onChange:c,placeholder:"Search by VM size",className:"mb-3 w-full sm:max-w-sm"}),e.jsx(D,{"code-path":"src\\pages\\AzureResource.tsx:190:5",rows:de.map(([p,x,A,b,v])=>({id:p,family:x,cpu:A,memory:b,disks:v})).filter(p=>p.id.toLowerCase().includes(h.trim().toLowerCase())),onRowClick:p=>u(p.id),columns:[{key:"name",header:"VM Size",render:p=>e.jsxs("label",{"code-path":"src\\pages\\AzureResource.tsx:191:57",className:"flex items-center gap-2",children:[e.jsx("input",{"code-path":"src\\pages\\AzureResource.tsx:191:100",type:"radio",name:"size",className:"accent-[#0078d4]",value:p.id,checked:r===p.id,onChange:()=>u(p.id)}),p.id,p.id===s.size&&e.jsxs("span",{"code-path":"src\\pages\\AzureResource.tsx:191:277",className:"text-xs text-[#616161]",children:["(",d("current"),")"]})]})},{key:"family",header:"Family",render:p=>p.family},{key:"cpu",header:"vCPUs",render:p=>p.cpu},{key:"memory",header:"RAM (GiB)",render:p=>p.memory},{key:"disks",header:"Data disks",render:p=>p.disks}]}),e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:193:5",className:"mt-4",disabled:m||r===s.size,onClick:i,children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:193:88",children:"Resize"})})]})}function es({network:s}){const{lab:a,update:d}=E(),{t:h}=L(),[c,r]=k.useState(null),[u,m]=k.useState(""),[g,i]=k.useState(""),[p,x]=k.useState(""),A=t=>{const[n="",l=""]=t.split(" ");m(n),i(l),x(""),r(t)};function b(t=!1){if(!t&&!/^[A-Za-z0-9][\w.-]*$/.test(u.trim()))return x("Enter a name with letters, numbers, hyphens or underscores.");if(!t&&!ge(g))return x("Enter a valid IPv4 range, for example 10.20.0.0/16.");if(!t&&s.subnets.some(l=>l!==c&&l.split(" ")[0].toLowerCase()===u.trim().toLowerCase()))return x("A subnet with this name already exists.");const n=`${u.trim()} ${g.trim()}`;d(l=>{const w=l.networks.find(o=>o.id===s.id);w&&(w.subnets=t?w.subnets.filter(o=>o!==c):c?w.subnets.map(o=>o===c?n:o):[...w.subnets,n])},t?"Delete subnet":c?"Update subnet":"Add subnet",`${s.name}/${u.trim()}`),T.success(h(t?"Subnet deleted":"Subnet saved")),r(null)}const v=t=>a.vms.filter(n=>n.network===s.name&&(U(a,n.id).settings.subnet??s.subnets[0]?.split(" ")[0])===t).length;return e.jsxs(e.Fragment,{children:[e.jsx($,{"code-path":"src\\pages\\AzureResource.tsx:215:5",children:e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:215:17",variant:"ghost",onClick:()=>A(""),children:[e.jsx(_,{"code-path":"src\\pages\\AzureResource.tsx:215:66",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:215:99",children:"Subnet"})]})}),e.jsx(D,{"code-path":"src\\pages\\AzureResource.tsx:216:5",rows:s.subnets.map(t=>({id:t})),onRowClick:t=>A(t.id),emptyTitle:"No subnets",emptyDescription:"Add a subnet to place machines in this network.",columns:[{key:"name",header:"Name",render:t=>e.jsx("span",{"code-path":"src\\pages\\AzureResource.tsx:217:54",className:I,children:t.id.split(" ")[0]})},{key:"range",header:"IPv4",render:t=>t.id.split(" ")[1]},{key:"free",header:"Available IPs",render:t=>Math.max(0,2**(32-Number(t.id.split("/")[1]??32))-5-v(t.id.split(" ")[0]))},{key:"devices",header:"Connected devices",render:t=>v(t.id.split(" ")[0])}]}),e.jsx(J,{"code-path":"src\\pages\\AzureResource.tsx:219:5",open:c!==null,onOpenChange:t=>{t||r(null)},title:c?"Edit subnet":"Add a subnet",footer:e.jsxs(e.Fragment,{children:[e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:219:156",onClick:()=>b(),children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:219:187",children:"Save"})}),e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:219:207",variant:"outline",onClick:()=>r(null),children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:219:266",children:"Cancel"})}),c&&e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:219:300",variant:"outline",onClick:()=>b(!0),children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:219:353",children:"Delete"})})]}),children:e.jsxs("div",{"code-path":"src\\pages\\AzureResource.tsx:220:7",className:"space-y-4",children:[e.jsx(q,{"code-path":"src\\pages\\AzureResource.tsx:220:34",label:"Name",required:!0,children:e.jsx(K,{"code-path":"src\\pages\\AzureResource.tsx:220:63",name:"subnetName",value:u,onChange:t=>m(t.target.value)})}),e.jsx(q,{"code-path":"src\\pages\\AzureResource.tsx:220:159",label:"Subnet address range",required:!0,hint:"Azure keeps 5 addresses of each subnet for itself.",children:e.jsx(K,{"code-path":"src\\pages\\AzureResource.tsx:220:262",name:"subnetRange",value:g,onChange:t=>i(t.target.value)})}),p&&e.jsx(fe,{"code-path":"src\\pages\\AzureResource.tsx:220:371",tone:"error",children:h(p)})]})})]})}function ss({account:s}){const{update:a}=E(),{t:d}=L(),[h,c]=k.useState(null),[r,u]=k.useState(null),[m,g]=k.useState(""),[i,p]=k.useState(!1),x=s.containers.find(n=>n.id===h),A=n=>n.storageAccounts.find(l=>l.id===s.id);async function b(n){const l=String(n.get("name")||"").trim();if(r==="container"){if(!/^[a-z0-9](?:[a-z0-9]|-(?!-)){1,61}[a-z0-9]$/.test(l))return g("Use 3–63 lowercase letters, numbers or hyphens.");if(s.containers.some(o=>o.name===l))return g("This container already exists.")}else if(!l)return g("Blob name is required.");p(!0),g("");const w=r==="container"?await F({loading:`Creating container ${l}…`,success:"Container created",error:"Failed to create container",action:()=>a(o=>{A(o)?.containers.push({id:Q("container"),name:l,accessLevel:String(n.get("accessLevel")),blobs:[]})},"Create blob container",`${s.name}/${l}`)}):await F({loading:"Adding practice blob metadata…",success:"Practice blob metadata added; no file content was uploaded",error:"Failed to add practice blob",action:()=>a(o=>{const f={id:Q("blob"),name:l,size:`${Math.max(1,Number(n.get("size")||1))} KB`,modified:be()};A(o)?.containers.find(j=>j.id===h)?.blobs.push(f)},"Upload practice blob",`${s.name}/${l}`)});p(!1),w?u(null):g("The operation failed. Your lab was not changed; try again.")}const v=(n,l,w)=>{a(o=>{const f=A(o);if(f)if(n==="container")f.containers=f.containers.filter(j=>j.id!==l);else{const j=f.containers.find(P=>P.id===h);j&&(j.blobs=j.blobs.filter(P=>P.id!==l))}},n==="container"?"Delete blob container":"Delete practice blob",`${s.name}/${w}`),T.success(d(n==="container"?"Container deleted":"Practice blob deleted"))},t=(n,l,w)=>e.jsx("button",{"code-path":"src\\pages\\AzureResource.tsx:251:73",type:"button","aria-label":`${d("Delete")} ${w}`,onClick:o=>{o.stopPropagation(),v(n,l,w)},children:e.jsx(ae,{"code-path":"src\\pages\\AzureResource.tsx:251:204",className:"h-4 w-4 text-[#0078d4]"})});return e.jsxs(e.Fragment,{children:[x&&e.jsxs("p",{"code-path":"src\\pages\\AzureResource.tsx:253:19",className:"mb-2 flex items-center gap-2 text-[13px]",children:[e.jsx("button",{"code-path":"src\\pages\\AzureResource.tsx:253:75",type:"button",className:I,onClick:()=>c(null),children:d("Containers")}),e.jsx("span",{"code-path":"src\\pages\\AzureResource.tsx:253:177",children:"/"}),e.jsx("strong",{"code-path":"src\\pages\\AzureResource.tsx:253:191",children:x.name})]}),e.jsxs($,{"code-path":"src\\pages\\AzureResource.tsx:254:5",children:[e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:254:17",variant:"ghost",onClick:()=>{g(""),u(x?"blob":"container")},children:[x?e.jsx(ve,{"code-path":"src\\pages\\AzureResource.tsx:254:132",className:"mr-1 h-4 w-4"}):e.jsx(_,{"code-path":"src\\pages\\AzureResource.tsx:254:170",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:254:204",children:x?"Upload":"Add container"})]}),e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:254:260",variant:"ghost",onClick:()=>T.success(d("List refreshed")),children:[e.jsx(Ae,{"code-path":"src\\pages\\AzureResource.tsx:254:335",className:"mr-1 h-4 w-4"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:254:373",children:"Refresh"})]})]}),x?e.jsx(D,{"code-path":"src\\pages\\AzureResource.tsx:255:18",rows:x.blobs,emptyTitle:"No blobs",emptyDescription:"Upload a practice file: only its name and size are kept.",columns:[{key:"name",header:"Name",render:n=>n.name},{key:"modified",header:"Last modified",render:n=>xe(n.modified)},{key:"size",header:"Size",render:n=>n.size},{key:"delete",header:"",render:n=>t("blob",n.id,n.name)}]}):e.jsx(D,{"code-path":"src\\pages\\AzureResource.tsx:256:9",rows:s.containers,onRowClick:n=>c(n.id),emptyTitle:"No containers",emptyDescription:"Add a container to keep files.",columns:[{key:"name",header:"Name",render:n=>e.jsx("span",{"code-path":"src\\pages\\AzureResource.tsx:256:220",className:I,children:n.name})},{key:"level",header:"Anonymous access level",render:n=>d(n.accessLevel)},{key:"blobs",header:"Blobs",render:n=>n.blobs.length},{key:"lease",header:"Lease state",render:()=>d("Available")},{key:"delete",header:"",render:n=>t("container",n.id,n.name)}]}),e.jsx(J,{"code-path":"src\\pages\\AzureResource.tsx:257:5",open:!!r,onOpenChange:n=>{n||u(null)},title:r==="blob"?"Upload blob":"New container",footer:e.jsxs(e.Fragment,{children:[e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:257:158",type:"submit",form:"storage-item",disabled:i,children:[i&&e.jsx(Le,{"code-path":"src\\pages\\AzureResource.tsx:257:231",className:"mr-2 h-4 w-4 animate-spin"}),e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:257:286",children:r==="blob"?"Upload":"Create"})]}),e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:257:343",variant:"outline",onClick:()=>u(null),children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:257:401",children:"Cancel"})})]}),children:e.jsxs("form",{"code-path":"src\\pages\\AzureResource.tsx:258:7",id:"storage-item",className:"space-y-4",onSubmit:n=>{n.preventDefault(),b(new FormData(n.currentTarget))},children:[e.jsx(q,{"code-path":"src\\pages\\AzureResource.tsx:259:9",label:"Name",required:!0,children:e.jsx(K,{"code-path":"src\\pages\\AzureResource.tsx:259:38",name:"name",autoFocus:!0,autoComplete:"off"})}),r==="container"?e.jsx(q,{"code-path":"src\\pages\\AzureResource.tsx:260:35",label:"Anonymous access level",hint:"Private: nobody can read the files without a right.",children:e.jsx("select",{"code-path":"src\\pages\\AzureResource.tsx:260:132",name:"accessLevel",className:Y,children:["Private","Blob","Container"].map(n=>e.jsx("option",{"code-path":"src\\pages\\AzureResource.tsx:260:229",value:n,children:d(n)},n))})}):e.jsx(q,{"code-path":"src\\pages\\AzureResource.tsx:261:13",label:"Size (KB)",hint:"The lab never reads or keeps the content of a file.",children:e.jsx(K,{"code-path":"src\\pages\\AzureResource.tsx:261:97",name:"size",type:"number",min:"1",defaultValue:"4"})}),m&&e.jsx(fe,{"code-path":"src\\pages\\AzureResource.tsx:262:19",tone:"error",children:d(m)})]})})]})}const ts=[22,18,25,21,34,41,38,52,47,44,57,49,36,40,31,28,33,26,24,29];function rs({view:s,resource:a,settings:d}){const{lab:h}=E(),{t:c}=L(),{vm:r,account:u,network:m}=a;if(s==="activity")return e.jsx(D,{"code-path":"src\\pages\\AzureResource.tsx:273:35",rows:h.audit.filter(i=>i.resource.split(/[/ ]/).includes(a.name)||i.resource.endsWith(a.name)),emptyTitle:"No events to display",emptyDescription:"Each change made to this resource appears here.",columns:[{key:"name",header:"Operation name",render:i=>c(i.action)},{key:"status",header:"Status",render:i=>e.jsx(Z,{"code-path":"src\\pages\\AzureResource.tsx:273:409",value:i.result==="Success"?"Succeeded":i.result})},{key:"time",header:"Time",render:i=>xe(i.timestamp)},{key:"who",header:"Event initiated by",render:i=>i.actor}]});if(s==="iam")return e.jsx(Ze,{"code-path":"src\\pages\\AzureResource.tsx:274:30",resource:a});if(s==="size"&&r)return e.jsx(Xe,{"code-path":"src\\pages\\AzureResource.tsx:275:37",vm:r});if(s==="subnets"&&m)return e.jsx(es,{"code-path":"src\\pages\\AzureResource.tsx:276:45",network:m});if(s==="containers"&&u)return e.jsx(ss,{"code-path":"src\\pages\\AzureResource.tsx:277:48",account:u});if(s==="network"&&r)return e.jsx(V,{"code-path":"src\\pages\\AzureResource.tsx:278:40",items:[["Network interface",`${r.name}-nic`],["Virtual network/subnet",`${c(r.network??"vnet-contoso-lab")}${d.subnet?`/${d.subnet}`:""}`],["Public IP address",te(r,d)||c("None")],["Private IP address",r.privateIp],["Network security group",d.nsg==="None"?c("None"):d.nsg==="Advanced"?d.nsgName:`${r.name}-nsg`]]});if(s==="disks"&&r)return e.jsxs(e.Fragment,{children:[e.jsx("h2",{"code-path":"src\\pages\\AzureResource.tsx:279:40",className:"mb-2 text-sm font-semibold",children:c("OS disk")}),e.jsx(D,{"code-path":"src\\pages\\AzureResource.tsx:279:102",rows:[{id:`${r.name}_OsDisk_1`}],columns:[{key:"name",header:"Disk name",render:i=>i.id},{key:"type",header:"Storage type",render:()=>c(d.osDiskType??"Premium SSD (locally-redundant storage)")},{key:"size",header:"Size",render:()=>c(d.osDiskSize??"Image default")},{key:"keys",header:"Encryption",render:()=>c(d.keyManagement??"Platform-managed key")}]})]});if(s==="availability"&&r)return e.jsx(V,{"code-path":"src\\pages\\AzureResource.tsx:280:45",items:[["Availability options",c(d.availability??"No infrastructure redundancy required")],...d.availability==="Availability zone"?[["Availability zone",c(d.zone)]]:[],...d.availability==="Availability set"?[["Availability set",d.availabilitySet]]:[]]});if(s==="devices"&&m)return e.jsx(D,{"code-path":"src\\pages\\AzureResource.tsx:281:45",rows:h.vms.filter(i=>i.network===m.name),emptyTitle:"No connected devices",emptyDescription:"Create a virtual machine in this network to see it here.",columns:[{key:"device",header:"Device",render:i=>e.jsxs(B,{"code-path":"src\\pages\\AzureResource.tsx:281:288",className:I,to:`/azure/vms/${i.id}`,children:[i.name,e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:281:356",children:"-nic"})]})},{key:"type",header:"Type",render:()=>c("Network interface")},{key:"ip",header:"IP address",render:i=>i.privateIp},{key:"subnet",header:"Subnet",render:i=>U(h,i.id).settings.subnet??m.subnets[0]?.split(" ")[0]??"-"}]});if(s==="endpoints"&&u)return e.jsx(V,{"code-path":"src\\pages\\AzureResource.tsx:282:47",items:["blob","file","queue","table","web","dfs"].map(i=>[i,`https://${u.name}.${i}.core.example/`])});if(s==="screen"&&r)return e.jsx("div",{"code-path":"src\\pages\\AzureResource.tsx:283:39",className:"max-w-2xl",children:e.jsxs("div",{"code-path":"src\\pages\\AzureResource.tsx:283:66",className:"flex aspect-video flex-col items-center justify-center bg-[#1b1a19] px-4 text-center font-mono text-xs leading-6 text-[#d2d0ce]",children:[e.jsx("p",{"code-path":"src\\pages\\AzureResource.tsx:283:211",children:r.name}),e.jsx("p",{"code-path":"src\\pages\\AzureResource.tsx:283:227",children:c(r.status==="Running"?"The machine is started and waits for a session.":"The machine is stopped: there is nothing to show.")}),e.jsx("p",{"code-path":"src\\pages\\AzureResource.tsx:283:368",children:c("LOCAL SIMULATION")})]})});if(s==="metrics")return e.jsxs("figure",{"code-path":"src\\pages\\AzureResource.tsx:284:34",className:"max-w-3xl",children:[e.jsx("svg",{"code-path":"src\\pages\\AzureResource.tsx:284:64",viewBox:"0 0 400 120",role:"img","aria-label":c("Example curve"),className:"w-full border border-[#edebe9]",children:e.jsx("path",{"code-path":"src\\pages\\AzureResource.tsx:284:177",d:ts.map((i,p)=>`${p?"L":"M"}${10+p*20} ${110-i*1.6}`).join(" "),fill:"none",stroke:"#0078d4",strokeWidth:"2"})}),e.jsx("figcaption",{"code-path":"src\\pages\\AzureResource.tsx:284:341",className:"mt-1 text-xs text-[#616161]",children:c("Example curve: the lab measures nothing.")})]});const g=[["Name",a.name],["Type",M[a.type].provider],["Resource group",a.resourceGroup],["Location",a.location],["Subscription","CloudBench Learning"],["Provisioning state",c("Succeeded")]];return s==="properties"?e.jsx(V,{"code-path":"src\\pages\\AzureResource.tsx:286:37",items:g}):s==="template"?e.jsx("pre",{"code-path":"src\\pages\\AzureResource.tsx:287:35",className:"azure-scrollbar max-w-3xl overflow-x-auto border border-[#edebe9] bg-[#faf9f8] p-4 text-xs leading-5",children:JSON.stringify({contentVersion:"1.0.0.0",resources:[{type:M[a.type].provider,name:a.name,location:a.location,tags:Object.fromEntries(pe(d.tags??"")),properties:r?{hardwareProfile:{vmSize:r.size}}:u?{sku:u.redundancy,kind:u.kind}:m?{addressSpace:m.addressSpace,subnets:m.subnets}:{}}]},null,2)}):null}function as({list:s,resource:a,details:d}){const{update:h}=E(),{t:c}=L(),[r,u]=k.useState(null),[m,g]=k.useState(!1),i=d.lists[s.id]??[],p=Object.fromEntries(!m||!r?[]:s.fields.filter(t=>t.required&&X(t,r)&&!r[t.key]?.trim()).map(t=>[t.key,"This field is required."])),x=Object.fromEntries(s.fields.filter(t=>t.kind==="fixed").map(t=>[t.key,t.value]));function A(){r&&(g(!0),!s.fields.some(t=>t.required&&X(t,r)&&!r[t.key]?.trim())&&(h(t=>{(se(t,a.id).lists[s.id]??=[]).push({...x,...r,id:Q("item")})},s.command,a.name),T.success(`${c(r.name??s.title)}: ${c("created")}`),u(null)))}const b=t=>{h(n=>{const l=se(n,a.id);l.lists[s.id]=(l.lists[s.id]??[]).filter(w=>w.id!==t)},`Delete: ${s.title}`,a.name),T.success(c("Deleted"))},v=[...i.map(t=>({id:t.id,cells:s.columns.map(n=>t[n]??""),own:!0})),...s.rows.map(t=>({id:t.join(),cells:t,own:!1}))];return s.columns[0]==="priority"&&v.sort((t,n)=>Number(t.cells[0])-Number(n.cells[0])),e.jsxs("section",{"code-path":"src\\pages\\AzureResource.tsx:309:10",children:[e.jsx("h2",{"code-path":"src\\pages\\AzureResource.tsx:310:5",className:"text-sm font-semibold",children:c(s.title)}),s.command&&e.jsx($,{"code-path":"src\\pages\\AzureResource.tsx:311:22",children:e.jsxs(y,{"code-path":"src\\pages\\AzureResource.tsx:311:34",variant:"ghost","data-guide":`add-${H(s.title)}`,onClick:()=>{g(!1),u(he(s.form))},children:[e.jsx(_,{"code-path":"src\\pages\\AzureResource.tsx:311:175",className:"mr-1 h-4 w-4"}),c(s.command)]})}),e.jsx(D,{"code-path":"src\\pages\\AzureResource.tsx:312:5",rows:v,emptyTitle:s.empty,emptyDescription:s.command?"Use the button above to add the first one.":"",columns:[...s.columns.map((t,n)=>({key:t,header:s.fields.find(l=>l.key===t)?.label??t,render:l=>c(l.cells[n]||"-")})),...i.length?[{key:"delete",header:"",render:t=>t.own?e.jsx("button",{"code-path":"src\\pages\\AzureResource.tsx:314:106",type:"button","aria-label":`${c("Delete")} ${t.cells[0]}`,onClick:()=>b(t.id),children:e.jsx(ae,{"code-path":"src\\pages\\AzureResource.tsx:314:205",className:"h-4 w-4 text-[#0078d4]"})}):null}]:[]]}),e.jsx(J,{"code-path":"src\\pages\\AzureResource.tsx:316:5",open:!!r,onOpenChange:t=>{t||u(null)},title:s.command||s.title,footer:e.jsxs(e.Fragment,{children:[e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:316:131",onClick:A,children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:316:154",children:"Save"})}),e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:316:174",variant:"outline",onClick:()=>u(null),children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:316:232",children:"Cancel"})})]}),children:r&&e.jsx(ee,{"code-path":"src\\pages\\AzureResource.tsx:317:18",groups:s.form.flatMap(t=>t.groups),values:r,errors:p,onChange:(t,n)=>u({...r,[t]:n})})})]})}function ns({section:s,resource:a}){const{lab:d,update:h}=E(),{t:c}=L(),r=U(d,a.id),u={...he(s.form),...Qe(a),...r.settings,...a.account&&{redundancy:a.account.redundancy},...a.network&&{addressSpace:a.network.addressSpace}},[m,g]=k.useState(u),[i,p]=k.useState({}),x=Te(s.form),A=s.form.map(n=>({...n,groups:n.groups.map(l=>({...l,fields:[]}))})).flatMap(n=>n.groups),b=s.form.flatMap(n=>n.groups.map(l=>({...l,intro:[]}))),v=x.some(n=>m[n.key]!==void 0&&m[n.key]!==u[n.key]);function t(){const n=Object.fromEntries(x.filter(l=>l.required&&X(l,m)&&!m[l.key]?.trim()).map(l=>[l.key,"This field is required."]));return a.network&&x.some(l=>l.key==="addressSpace")&&!ge(m.addressSpace)&&(n.addressSpace="Enter a valid IPv4 range, for example 10.20.0.0/16."),p(n),Object.keys(n).length?!1:(h(l=>{const w=se(l,a.id).settings;for(const j of x)m[j.key]!==void 0&&!["n","w","fixed"].includes(j.kind)&&(w[j.key]=m[j.key]);const o=l.storageAccounts.find(j=>j.id===a.id),f=l.networks.find(j=>j.id===a.id);o&&m.redundancy&&(o.redundancy=m.redundancy),f&&m.addressSpace&&(f.addressSpace=m.addressSpace.trim())},`Update ${M[a.type].word.toLowerCase()}`,a.name),!0)}return e.jsxs("div",{"code-path":"src\\pages\\AzureResource.tsx:347:10",className:"max-w-5xl space-y-6",children:[s.saves&&!s.actions.length&&e.jsxs($,{"code-path":"src\\pages\\AzureResource.tsx:348:52",children:[e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:348:64",variant:"ghost","data-guide":"azure-save",disabled:!v,onClick:()=>{t()&&T.success(c("Settings saved"))},children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:348:199",children:"Save"})}),e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:348:219",variant:"ghost",disabled:!v,onClick:()=>{g(u),p({})},children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:348:315",children:"Discard"})})]}),A.some(n=>n.intro.length)&&e.jsx(ee,{"code-path":"src\\pages\\AzureResource.tsx:349:49",groups:A,values:m,onChange:()=>{}}),s.view&&e.jsx(rs,{"code-path":"src\\pages\\AzureResource.tsx:350:22",view:s.view,resource:a,settings:r.settings}),x.length>0&&e.jsx("div",{"code-path":"src\\pages\\AzureResource.tsx:351:27",className:"blade-form",children:e.jsx(ee,{"code-path":"src\\pages\\AzureResource.tsx:351:55",groups:b,values:m,errors:i,onChange:(n,l)=>g({...m,[n]:l})})}),s.actions.length>0&&e.jsxs("div",{"code-path":"src\\pages\\AzureResource.tsx:352:36",className:"flex flex-wrap gap-2",children:[s.saves&&s.lists.length>0&&e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:352:120",disabled:!v,onClick:()=>{t()&&T.success(c("Settings saved"))},children:e.jsx(z,{"code-path":"src\\pages\\AzureResource.tsx:352:215",children:"Save"})}),s.actions.map(([n,l])=>e.jsx(y,{"code-path":"src\\pages\\AzureResource.tsx:352:276",variant:"outline",onClick:()=>{t()&&(h(()=>{},n,a.name),T.success(c(l)))},children:c(n)},n))]}),s.lists.map(n=>e.jsx(as,{"code-path":"src\\pages\\AzureResource.tsx:353:32",list:n,resource:a,details:r},n.id))]})}function vs({type:s}){const{id:a="",section:d="overview"}=Ce(),{lab:h}=E(),{t:c}=L(),r=le(),u=Ye(h,s,a),m=`/azure/${s}/${a}`,g=Ne(m),i=g?.groups.flatMap(b=>b.items)??[],p=i.find(b=>b.path===(d==="overview"?m:`${m}/${d}`))??i[0],x=He[s][H(p.label)],A=()=>r(`/azure/${s}`);return u?e.jsxs(e.Fragment,{children:[e.jsx(ce,{"code-path":"src\\pages\\AzureResource.tsx:372:5",title:p.label==="Overview"?u.name:`${u.name} | ${p.label}`,subtitle:M[s].word,icon:e.jsx(Pe,{"code-path":"src\\pages\\AzureResource.tsx:372:146",name:g?.icon??"resources",className:"h-7 w-7"}),parent:M[s].list,onClose:A}),e.jsxs("label",{"code-path":"src\\pages\\AzureResource.tsx:373:5",className:"mb-4 mt-1 block text-[13px] lg:hidden",children:[e.jsx("span",{"code-path":"src\\pages\\AzureResource.tsx:373:62",className:"mb-1 block font-semibold",children:c("Resource menu")}),e.jsx("select",{"code-path":"src\\pages\\AzureResource.tsx:373:132",className:Y,value:p.path,onChange:b=>r(b.target.value),children:g?.groups.map(b=>b.label?e.jsx("optgroup",{"code-path":"src\\pages\\AzureResource.tsx:373:275",label:c(b.label),children:b.items.map(v=>e.jsx("option",{"code-path":"src\\pages\\AzureResource.tsx:373:351",value:v.path,children:c(v.label)},v.path))},b.label):b.items.map(v=>e.jsx("option",{"code-path":"src\\pages\\AzureResource.tsx:373:457",value:v.path,children:c(v.label)},v.path)))})]}),p.label==="Overview"?e.jsx(Je,{"code-path":"src\\pages\\AzureResource.tsx:374:37",resource:u,settings:U(h,a).settings,base:m},a):x&&e.jsx(ns,{"code-path":"src\\pages\\AzureResource.tsx:374:143",section:x,resource:u},`${a}-${d}`)]}):e.jsxs(e.Fragment,{children:[e.jsx(ce,{"code-path":"src\\pages\\AzureResource.tsx:370:27",title:M[s].word,onClose:A,parent:M[s].list}),e.jsxs("p",{"code-path":"src\\pages\\AzureResource.tsx:370:109",className:"py-6 text-[13px]",children:[c("This resource no longer exists in the lab.")," ",e.jsx(B,{"code-path":"src\\pages\\AzureResource.tsx:370:191",className:I,to:`/azure/${s}`,children:c("Return to the list")})]})]})}export{vs as AzureResourcePage};
