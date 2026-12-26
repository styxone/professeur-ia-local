import{a5 as z,a7 as O,a8 as Y,u as A,g as f,j as t,P,i as Z,T as p,ax as w,e as K,d as V,a as k,r as y,S as H,s as F,D as W,h as C,b,az as D,bb as M,at as Q,B as L,t as _,L as J,n as X}from"./index-DEdYFOVU.js";import{a as N}from"./azure-form-DbzBvZiC.js";import"./azure-french-CB5VEDtQ.js";import{u as T}from"./use-create-dialog-BSFWPHzH.js";import{R as ee}from"./refresh-cw-8MOkCqkM.js";import"./textarea-CHGLi2ak.js";import"./circle-x-D9oJ1j8L.js";import"./trash-2-C9bIlJiF.js";const E=`
## Project details = Détails du projet
> Choose the subscription that pays and the folder that keeps the resource. = Choisissez l’abonnement qui paie et le dossier qui range la ressource.
subscription | Subscription = Abonnement | fixed:CloudBench Learning
resourceGroup | *Resource group = Groupe de ressources | rg`,j="location | *Region = Région | s:Canada Central;Canada East;East US;West Europe;France Central;UK South",G=`
# Tags = Étiquettes
> A tag is a name and a value. It helps you sort resources and costs, for example Department and Finance. = Une étiquette est un nom et une valeur. Elle aide à trier les ressources et les coûts, par exemple Service et Finance.
tags | Tags = Étiquettes | tags`,$="Premium SSD (locally-redundant storage) = SSD Premium (stockage localement redondant);Standard SSD (locally-redundant storage) = SSD Standard (stockage localement redondant);Standard HDD (locally-redundant storage) = HDD Standard (stockage localement redondant);Premium SSD (zone-redundant storage) = SSD Premium (stockage redondant interzone);Standard SSD (zone-redundant storage) = SSD Standard (stockage redondant interzone)",te=z(`
# Basics = Informations de base
> Create a virtual machine that runs Windows or Linux. Fill in this tab, then go straight to Review + create, or open each tab to change the default choices. = Créez une machine virtuelle Windows ou Linux. Remplissez cet onglet, puis passez à Vérifier + créer, ou ouvrez chaque onglet pour changer les choix par défaut.
${E}
## Instance details = Détails de l’instance
name | *Virtual machine name = Nom de la machine virtuelle | text
${j}
availability | Availability options = Options de disponibilité | s:No infrastructure redundancy required = Aucune redondance d’infrastructure requise;Availability zone = Zone de disponibilité;Virtual machine scale set = Groupe de machines virtuelles identiques;Availability set = Groupe à haute disponibilité | Protects the machine against a failure in the datacenter. = Protège la machine contre une panne du centre de données.
zoneChoice | Zone options = Options de zone | r:Self-selected zone = Zone choisie par vous;Azure-selected zone (Preview) = Zone choisie par Azure (aperçu) | | availability~Availability zone
zone | *Availability zone = Zone de disponibilité | s:Zone 1;Zone 2;Zone 3 | | availability~Availability zone & zoneChoice~Self
availabilitySet | *Availability set = Groupe à haute disponibilité | text:avset-lab | Spreads the machines over several racks. = Répartit les machines sur plusieurs baies. | availability~Availability set
scaleSet | *Virtual machine scale set = Groupe de machines virtuelles identiques | text:vmss-lab | | availability~scale set
securityType | Security type = Type de sécurité | s:Trusted launch virtual machines = Machines virtuelles à lancement fiable;Standard;Confidential virtual machines = Machines virtuelles confidentielles
secureBoot | Enable secure boot = Activer le démarrage sécurisé | c:on | Only signed software can start the machine. = Seuls les logiciels signés peuvent démarrer la machine. | securityType!~Standard
vtpm | Enable vTPM = Activer vTPM | c:on | A virtual security chip that keeps keys. = Une puce de sécurité virtuelle qui garde les clés. | securityType!~Standard
integrity | Integrity monitoring = Surveillance de l’intégrité | c | | securityType!~Standard
os | *Image | s:Windows Server 2025 Datacenter: Azure Edition - x64 Gen2;Windows Server 2022 Datacenter: Azure Edition - x64 Gen2;Windows Server 2019 Datacenter - x64 Gen2;Windows 11 Enterprise, version 25H2 - x64 Gen2;Ubuntu Server 24.04 LTS - x64 Gen2;Debian 12 "Bookworm" - x64 Gen2;Red Hat Enterprise Linux 9 - x64 Gen2 | The operating system already installed on the disk. = Le système déjà installé sur le disque.
architecture | VM architecture = Architecture de machine virtuelle | r:x64;Arm64
spot | Run with Azure Spot discount = Exécuter avec la remise Azure Spot | c | Cheaper, but Azure can take the machine back at any time. = Moins cher, mais Azure peut reprendre la machine à tout moment.
evictionType | Eviction type = Type d’éviction | r:Capacity only = Capacité uniquement;Price or capacity = Prix ou capacité | | spot~Yes
evictionPolicy | Eviction policy = Stratégie d’éviction | r:Stop / Deallocate = Arrêter / Libérer;Delete = Supprimer | | spot~Yes
size | *Size = Taille | size | The size sets the power and the price. Azure shows the monthly price here. = La taille fixe la puissance et le prix. Azure affiche ici le prix par mois.
hibernation | Enable hibernation = Activer la mise en veille prolongée | c | Keeps the memory on the disk while the machine is off. = Garde la mémoire sur le disque pendant l’arrêt.
## Administrator account = Compte d’administrateur
authentication | Authentication type = Type d’authentification | r:SSH public key = Clé publique SSH;Password = Mot de passe | | os!~Windows
admin | *Username = Nom d’utilisateur | text:azureuser
keySource | SSH public key source = Source de la clé publique SSH | s:Generate new key pair = Générer une nouvelle paire de clés;Use existing key stored in Azure = Utiliser une clé existante stockée dans Azure;Use existing public key = Utiliser une clé publique existante | | os!~Windows & authentication~SSH
keyName | *Key pair name = Nom de la paire de clés | text:vm-lab_key | | os!~Windows & authentication~SSH
passwordNote | Azure asks for a password here. The lab never asks for one. = Azure demande un mot de passe ici. Le laboratoire n’en demande jamais. | n | | os~Windows
passwordNote2 | Azure asks for a password here. The lab never asks for one. = Azure demande un mot de passe ici. Le laboratoire n’en demande jamais. | n | | os!~Windows & authentication~Password
## Inbound port rules = Règles des ports d’entrée
> Choose which ports can be reached from the internet. The Networking tab gives finer control. = Choisissez les ports accessibles depuis Internet. L’onglet Réseau permet un réglage plus fin.
inbound | *Public inbound ports = Ports d’entrée publics | r:None = Aucun;Allow selected ports = Autoriser les ports sélectionnés
ports | *Select inbound ports = Sélectionner des ports d’entrée | s:RDP (3389);SSH (22);HTTP (80);HTTPS (443);HTTP (80), HTTPS (443) | | inbound~Allow
portWarning | Any address on the internet can then try to connect. Keep this for tests, and use Azure Bastion for real work. = N’importe quelle adresse d’Internet peut alors tenter de se connecter. Gardez cela pour des essais, et utilisez Azure Bastion pour le travail réel. | w | | inbound~Allow
portNote | No port is open. You can change this later on the machine. = Aucun port n’est ouvert. Vous pourrez changer ce choix plus tard sur la machine. | n | | inbound~None
## Licensing = Licences
hybrid | Would you like to use an existing Windows Server license? = Voulez-vous utiliser une licence Windows Server existante ? | c | Azure Hybrid Benefit lowers the price when your company already owns the license. = Azure Hybrid Benefit réduit le prix si l’entreprise possède déjà la licence. | os~Windows Server
clientLicense | I confirm I have an eligible Windows license with multi-tenant hosting rights. = Je confirme avoir une licence Windows éligible avec droits d’hébergement mutualisé. | c | | os~Windows 11
# Disks = Disques
> A virtual machine has one disk for its operating system and a temporary disk. You can add data disks. = Une machine virtuelle a un disque pour son système et un disque temporaire. Vous pouvez ajouter des disques de données.
## VM disk encryption = Chiffrement du disque de machine virtuelle
hostEncryption | Encryption at host = Chiffrement sur l’hôte | c | Also protects the temporary disk and the caches. = Protège aussi le disque temporaire et les caches.
## OS disk = Disque du système d’exploitation
osDiskSize | OS disk size = Taille du disque de système d’exploitation | s:Image default = Valeur par défaut de l’image;64 GiB (P6) = 64 Gio (P6);128 GiB (P10) = 128 Gio (P10);256 GiB (P15) = 256 Gio (P15);512 GiB (P20) = 512 Gio (P20)
osDiskType | *OS disk type = Type du disque de système d’exploitation | s:${$}
deleteDisk | Delete with VM = Supprimer avec la machine virtuelle | c:on | The disk goes away with the machine. = Le disque disparaît avec la machine.
keyManagement | Key management = Gestion des clés | s:Platform-managed key = Clé gérée par la plateforme;Customer-managed key = Clé gérée par le client;Platform-managed and customer-managed keys = Clés gérées par la plateforme et le client
ultra | Enable Ultra Disk compatibility = Activer la compatibilité avec les disques Ultra | c
## Data disks = Disques de données
dataDisk | Data disk = Disque de données | s:None = Aucun;Create and attach a new disk = Créer et attacher un disque;Attach an existing disk = Attacher un disque existant
dataDiskName | *Disk name = Nom du disque | text:disk-data-01 | | dataDisk!~None
dataDiskSize | Disk size = Taille du disque | s:32 GiB = 32 Gio;64 GiB = 64 Gio;128 GiB = 128 Gio;256 GiB = 256 Gio;1024 GiB = 1024 Gio | | dataDisk~Create
dataDiskType | Disk type = Type de disque | s:${$} | | dataDisk~Create
hostCaching | Host caching = Mise en cache de l’hôte | s:None = Aucun;Read-only = Lecture seule;Read/write = Lecture/écriture | | dataDisk!~None
## Advanced = Avancé
ephemeral | Ephemeral OS disk = Disque de système d’exploitation éphémère | r:None = Aucun;OS cache placement = Placement dans le cache du système;Temp disk placement = Placement sur le disque temporaire
# Networking = Réseau
> The network card links the machine to a virtual network. = La carte réseau relie la machine à un réseau virtuel.
## Network interface = Interface réseau
network | *Virtual network = Réseau virtuel | net
subnet | *Subnet = Sous-réseau | subnet
publicIp | Public IP = Adresse IP publique | s:(new) Create a public IP = (nouvelle) Créer une adresse IP publique;None = Aucune | Without a public address, the machine is reached through Bastion or a private link. = Sans adresse publique, la machine se joint par Bastion ou par une liaison privée.
nsg | NIC network security group = Groupe de sécurité réseau de la carte | r:None = Aucun;Basic = De base;Advanced = Avancé
inbound | *Public inbound ports = Ports d’entrée publics | r:None = Aucun;Allow selected ports = Autoriser les ports sélectionnés | | nsg~Basic
ports | *Select inbound ports = Sélectionner des ports d’entrée | s:RDP (3389);SSH (22);HTTP (80);HTTPS (443);HTTP (80), HTTPS (443) | | nsg~Basic & inbound~Allow
nsgName | *Configure network security group = Configurer le groupe de sécurité réseau | text:nsg-lab | | nsg~Advanced
deleteNic | Delete public IP and NIC when VM is deleted = Supprimer l’adresse IP publique et la carte réseau avec la machine | c
accelerated | Enable accelerated networking = Activer les performances réseau accélérées | c:on
## Load balancing = Équilibrage de charge
> Shares the traffic between several machines. = Partage le trafic entre plusieurs machines.
balancing | Load balancing options = Options d’équilibrage de charge | s:None = Aucun;Azure load balancer = Équilibreur de charge Azure;Application gateway = Passerelle applicative
balancer | *Select a load balancer = Sélectionner un équilibreur de charge | text:lb-lab | | balancing!~None
# Management = Gestion
## Microsoft Defender for Cloud
defenderNote | Your subscription is protected by the basic plan of Microsoft Defender for Cloud. = Votre abonnement est protégé par le plan de base de Microsoft Defender pour le cloud. | n
## Identity = Identité
identity | Enable system assigned managed identity = Activer l’identité managée affectée par le système | c | The machine gets its own account in Entra ID, without a password. = La machine reçoit son propre compte dans Entra ID, sans mot de passe.
## Microsoft Entra ID
entraLogin | Login with Microsoft Entra ID = Se connecter avec Microsoft Entra ID | c | Requires the Virtual Machine Administrator Login or User Login role. = Demande le rôle de connexion administrateur ou utilisateur aux machines virtuelles.
## Auto-shutdown = Arrêt automatique
autoShutdown | Enable auto-shutdown = Activer l’arrêt automatique | c | Avoids paying for a machine left on. = Évite de payer une machine oubliée allumée.
shutdownTime | *Shutdown time = Heure d’arrêt | text:19:00 | | autoShutdown~Yes
timeZone | Time zone = Fuseau horaire | s:(UTC-05:00) Eastern Time (US & Canada) = (UTC-05:00) Heure de l’Est (États-Unis et Canada);(UTC) Coordinated Universal Time = (UTC) Temps universel coordonné;(UTC+01:00) Brussels, Copenhagen, Madrid, Paris = (UTC+01:00) Bruxelles, Copenhague, Madrid, Paris | | autoShutdown~Yes
notify | Notification before shutdown = Notification avant l’arrêt | c | | autoShutdown~Yes
notifyEmail | *Email = E-mail | text:alex@contoso.local | | autoShutdown~Yes & notify~Yes
## Backup = Sauvegarde
backup | Enable backup = Activer la sauvegarde | c
vault | *Recovery Services vault = Coffre Recovery Services | text:vault-lab | | backup~Yes
policySubType | Policy subtype = Sous-type de stratégie | r:Enhanced = Améliorée;Standard | | backup~Yes
backupPolicy | Backup policy = Stratégie de sauvegarde | s:EnhancedPolicy;DefaultPolicy | | backup~Yes
## Guest OS updates = Mises à jour du système invité
hotpatch | Enable hotpatch = Activer les correctifs à chaud | c | Installs security updates without a restart. = Installe les mises à jour de sécurité sans redémarrage. | os~Azure Edition
patching | Patch orchestration options = Options d’orchestration des correctifs | s:Azure-orchestrated = Orchestré par Azure;Automatic by OS (Windows Automatic Updates) = Automatique par le système (mises à jour Windows);Manual updates = Mises à jour manuelles;Image default = Valeur par défaut de l’image
reboot | Reboot setting = Paramètre de redémarrage | s:Reboot if required = Redémarrer si nécessaire;Never reboot = Ne jamais redémarrer;Always reboot = Toujours redémarrer | | patching~Azure
# Monitoring = Supervision
## Alerts = Alertes
alerts | Enable recommended alert rules = Activer les règles d’alerte recommandées | c | Warns you when the processor, the memory or the disk is too busy. = Vous prévient quand le processeur, la mémoire ou le disque est trop chargé.
## Diagnostics
bootDiagnostics | Boot diagnostics = Diagnostics de démarrage | s:Enable with managed storage account (recommended) = Activer avec un compte de stockage géré (recommandé);Enable with custom storage account = Activer avec un compte de stockage personnalisé;Disable = Désactiver | Keeps a picture of the screen while the machine starts. = Garde une image de l’écran pendant le démarrage.
guestDiagnostics | Enable OS guest diagnostics = Activer les diagnostics du système invité | c
## Health = Intégrité
appHealth | Enable application health monitoring = Activer la surveillance de l’intégrité des applications | c
healthProtocol | Protocol = Protocole | s:HTTP;HTTPS;TCP | | appHealth~Yes
healthPort | *Port number = Numéro de port | text:80 | | appHealth~Yes
# Advanced = Avancé
## Extensions
extension | Extensions | s:None = Aucune;Azure Monitor Agent;Custom Script Extension;Microsoft Antimalware;Network Watcher Agent | Small programs that Azure installs after the creation. = Petits programmes qu’Azure installe après la création.
## VM applications = Applications de machine virtuelle
vmApplication | VM application = Application de machine virtuelle | s:None = Aucune;Select an application to install = Sélectionner une application à installer
## Custom data and cloud init = Données personnalisées et cloud-init
customData | Custom data = Données personnalisées | area | A script or a file given to the machine at its first start. = Un script ou un fichier remis à la machine au premier démarrage.
## User data = Données utilisateur
userData | Enable user data = Activer les données utilisateur | c
## Host = Hôte
hostGroup | Host group = Groupe d’hôtes | s:No host group found = Aucun groupe d’hôtes trouvé
## Capacity reservations = Réservations de capacité
capacity | Capacity reservation group = Groupe de réservations de capacité | s:None = Aucun
## Proximity placement group = Groupe de placement de proximité
proximity | Proximity placement group = Groupe de placement de proximité | s:No proximity placement groups found = Aucun groupe de placement de proximité trouvé
${G}
`),se=z(`
# Basics = Informations de base
> A virtual network is your private network in Azure. Machines on it can talk to each other. = Un réseau virtuel est votre réseau privé dans Azure. Les machines qui s’y trouvent peuvent se parler.
${E}
## Instance details = Détails de l’instance
name | *Virtual network name = Nom du réseau virtuel | text
${j}
# Security = Sécurité
## Virtual network encryption = Chiffrement du réseau virtuel
encryption | Enable virtual network encryption = Activer le chiffrement de réseau virtuel | c | Protects the traffic between the machines of the network. = Protège le trafic entre les machines du réseau.
## Azure Bastion
bastion | Enable Azure Bastion = Activer Azure Bastion | c | Opens RDP and SSH in the browser, without a public address on the machines. = Ouvre RDP et SSH dans le navigateur, sans adresse publique sur les machines.
bastionName | *Azure Bastion host name = Nom d’hôte Azure Bastion | text:vnet-bastion | | bastion~Yes
bastionIp | *Azure Bastion public IP address = Adresse IP publique d’Azure Bastion | text:(new) vnet-bastion-ip | | bastion~Yes
## Azure Firewall = Pare-feu Azure
firewall | Enable Azure Firewall = Activer le pare-feu Azure | c | Filters the traffic of the whole network. = Filtre le trafic de tout le réseau.
firewallName | *Azure Firewall name = Nom du pare-feu Azure | text:vnet-firewall | | firewall~Yes
firewallTier | Tier = Niveau | r:Standard;Premium;Basic = De base | | firewall~Yes
firewallPolicy | *Policy = Stratégie | text:(new) vnet-firewall-policy | | firewall~Yes
## Azure DDoS Network Protection = Protection réseau Azure DDoS
ddos | Enable Azure DDoS Network Protection = Activer la protection réseau Azure DDoS | c | Paid protection against attacks that flood a service. = Protection payante contre les attaques qui saturent un service.
ddosPlan | *DDoS protection plan = Plan de protection DDoS | text:ddos-plan-lab | | ddos~Yes
# IP addresses = Adresses IP
> Give the network a private range, then cut it into subnets. = Donnez une plage privée au réseau, puis découpez-la en sous-réseaux.
## Address space = Espace d’adressage
addressSpace | *IPv4 address space = Espace d’adressage IPv4 | text:10.0.0.0/16 | Example: 10.20.0.0/16 = Exemple : 10.20.0.0/16
ipv6 | Add an IPv6 address space = Ajouter un espace d’adressage IPv6 | c
ipv6Space | *IPv6 address space = Espace d’adressage IPv6 | text:fd00:db8:deca::/48 | | ipv6~Yes
## Subnet = Sous-réseau
subnetPurpose | Subnet purpose = Objectif du sous-réseau | s:Default = Par défaut;Azure Bastion;Azure Firewall = Pare-feu Azure;Virtual Network Gateway = Passerelle de réseau virtuel
subnetName | *Subnet name = Nom du sous-réseau | text:default
subnet | *Subnet address range = Plage d’adresses du sous-réseau | text:10.0.0.0/24 | Example: 10.20.1.0/24 = Exemple : 10.20.1.0/24
privateSubnet | Enable private subnet (no default outbound access) = Activer le sous-réseau privé (aucun accès sortant par défaut) | c
natGateway | NAT gateway = Passerelle NAT | s:None = Aucune;Create new = Créer
subnetNsg | Network security group = Groupe de sécurité réseau | s:None = Aucun;Create new = Créer
routeTable | Route table = Table de routage | s:None = Aucune;Create new = Créer
serviceEndpoint | Service endpoints = Points de terminaison de service | s:None = Aucun;Microsoft.Storage;Microsoft.KeyVault;Microsoft.Sql
delegation | Subnet delegation = Délégation de sous-réseau | s:None = Aucune;Microsoft.Web/serverFarms;Microsoft.ContainerInstance/containerGroups
${G}
`),S=(a,i,n)=>`${a} | Enable soft delete for ${i} = Activer la suppression réversible pour ${n} | c:on
${a}Days | Days to retain deleted ${i} = Jours de conservation pour ${n} | text:7 | | ${a}~Yes`,ae=z(`
# Basics = Informations de base
> A storage account keeps files, blobs, queues and tables, and makes them reachable from anywhere. = Un compte de stockage garde des fichiers, des blobs, des files d’attente et des tables, accessibles de partout.
${E}
## Instance details = Détails de l’instance
name | *Storage account name = Nom du compte de stockage | text | 3–24 lowercase letters and numbers = 3 à 24 lettres minuscules et chiffres
${j}
storageType | Preferred storage type = Type de stockage préféré | s:Azure Blob Storage or Azure Data Lake Storage Gen 2 = Stockage Blob Azure ou Azure Data Lake Storage Gen2;Azure Files;Tables;Queues = Files d’attente | Only used to guide you. = Sert seulement à vous guider.
performance | *Performance = Performances | r:Standard;Premium | Standard suits most needs. Premium answers faster. = Standard convient à la plupart des besoins. Premium répond plus vite.
premiumType | *Premium account type = Type de compte Premium | s:Block blobs = Objets blob de blocs;File shares = Partages de fichiers;Page blobs = Objets blob de pages | | performance~Premium
redundancy | *Redundancy = Redondance | s:Geo-redundant storage (GRS) = Stockage géoredondant (GRS);Locally-redundant storage (LRS) = Stockage localement redondant (LRS);Zone-redundant storage (ZRS) = Stockage redondant interzone (ZRS);Geo-zone-redundant storage (GZRS) = Stockage géoredondant interzone (GZRS) | LRS: one datacenter. ZRS: three zones. GRS: a second region. = LRS : un centre de données. ZRS : trois zones. GRS : une seconde région.
readAccess | Make read access to data available in the event of regional unavailability = Permettre la lecture des données si la région est indisponible | c:on | | redundancy~Geo
# Advanced = Avancé
## Hierarchical namespace = Espace de noms hiérarchique
hierarchical | Enable hierarchical namespace = Activer l’espace de noms hiérarchique | c | Real folders, for big data. = De vrais dossiers, pour les grands volumes de données.
## Blob storage = Stockage Blob
sftp | Enable SFTP = Activer SFTP | c | Needs the hierarchical namespace. = Demande l’espace de noms hiérarchique. | hierarchical~Yes
nfs | Enable network file system v3 = Activer le système de fichiers réseau v3 | c | | hierarchical~Yes
crossTenant | Allow cross-tenant replication = Autoriser la réplication entre locataires | c
accessTier | Access tier = Niveau d’accès | r:Hot = Chaud;Cool = Froid;Cold = Très froid | Hot for data read every day, cool or cold for data rarely read. = Chaud pour les données lues chaque jour, froid pour celles lues rarement.
## Azure Files
smbIdentity | Enable Managed Identity for SMB = Activer l’identité managée pour SMB | c
smbEncryption | Require Encryption in Transit for SMB = Exiger le chiffrement en transit pour SMB | c:on
# Networking = Réseau
## Public access = Accès public
publicAccess | Public network access = Accès réseau public | r:Enable = Activer;Disable = Désactiver;Secured by perimeter = Sécurisé par périmètre
scope | Public network access scope = Étendue de l’accès réseau public | s:Enable from all networks = Activer à partir de tous les réseaux;Enable from selected virtual networks and IP addresses = Activer depuis des réseaux virtuels et adresses IP sélectionnés | | publicAccess~Enable
network | Virtual network = Réseau virtuel | net | | publicAccess~Enable & scope~selected
ipRange | IPv4 addresses = Adresses IPv4 | text | | publicAccess~Enable & scope~selected
## Private endpoint = Point de terminaison privé
privateEndpoint | Create a private endpoint = Créer un point de terminaison privé | c | Gives the account an address inside your own network. = Donne au compte une adresse dans votre propre réseau.
privateEndpointName | *Private endpoint name = Nom du point de terminaison privé | text:pe-storage | | privateEndpoint~Yes
## Network routing = Routage réseau
routing | Routing preference = Préférence de routage | r:Microsoft network routing = Routage réseau Microsoft;Internet routing = Routage Internet
# Data protection = Protection des données
## Recovery = Récupération
pointInTime | Enable point-in-time restore for containers = Activer la restauration à un instant donné pour les conteneurs | c
${S("softBlobs","blobs","les objets blob")}
${S("softContainers","containers","les conteneurs")}
${S("softFiles","file shares","les partages de fichiers")}
## Tracking = Suivi
versioning | Enable versioning for blobs = Activer le contrôle de version pour les objets blob | c | Keeps the earlier versions of each file. = Garde les anciennes versions de chaque fichier.
changeFeed | Enable blob change feed = Activer le flux de modification des objets blob | c
## Access control = Contrôle d’accès
immutability | Enable version-level immutability support = Activer l’immuabilité au niveau de la version | c
# Security = Sécurité
secureTransfer | Require secure transfer for REST API operations = Exiger un transfert sécurisé pour les opérations d’API REST | c:on | Refuses connections without HTTPS. = Refuse les connexions sans HTTPS.
anonymous | Allow enabling anonymous access on individual containers = Autoriser l’accès anonyme sur des conteneurs individuels | c
keyAccess | Enable storage account key access = Activer l’accès par clé de compte de stockage | c:on
entraDefault | Default to Microsoft Entra authorization in the Azure portal = Utiliser par défaut l’autorisation Microsoft Entra dans le portail Azure | c
tls | *Minimum TLS version = Version TLS minimale | s:Version 1.2;Version 1.3
copyScope | Permitted scope for copy operations (preview) = Étendue autorisée pour les opérations de copie (aperçu) | s:From any storage account = À partir de n’importe quel compte de stockage;From storage accounts in the same Microsoft Entra tenant = À partir de comptes du même locataire Microsoft Entra;From storage accounts that have a private endpoint to the same virtual network = À partir de comptes reliés au même réseau virtuel par un point de terminaison privé
defender | Enable Defender for Storage = Activer Defender pour le stockage | c
# Encryption = Chiffrement
encryptionType | *Encryption type = Type de chiffrement | r:Microsoft-managed keys (MMK) = Clés gérées par Microsoft (MMK);Customer-managed keys (CMK) = Clés gérées par le client (CMK)
cmkScope | Enable support for customer-managed keys = Activer la prise en charge des clés gérées par le client | r:Blobs and files only = Objets blob et fichiers uniquement;All service types (blobs, files, tables, and queues) = Tous les types de service (blobs, fichiers, tables et files d’attente)
keyVault | *Key vault and key = Coffre de clés et clé | text:kv-lab / key-storage | | encryptionType~Customer
userIdentity | *User-assigned identity = Identité affectée par l’utilisateur | text:id-storage | | encryptionType~Customer
infrastructureEncryption | Enable infrastructure encryption = Activer le chiffrement de l’infrastructure | c | Encrypts the data twice. This choice is made only at creation. = Chiffre les données deux fois. Ce choix se fait seulement à la création.
${G}
`);O(Y);function pe(){const{lab:a}=A(),i=f(),n=a.vms.length+a.storageAccounts.length+a.networks.length,u=[{name:"Resource groups",detail:`${a.resourceGroups.length} local groups`,path:"/azure/resource-groups",icon:"resource-groups.svg"},{name:"Virtual machines",detail:"Deploy Windows or Linux",path:"/azure/vms",icon:"virtual-machine.svg"},{name:"Storage accounts",detail:"Blobs and containers",path:"/azure/storage",icon:"storage-accounts.svg"},{name:"Virtual networks",detail:"Address spaces and subnets",path:"/azure/networks",icon:"virtual-networks.svg"},{name:"Access control (IAM)",detail:`${a.roleAssignments.length} role assignments`,path:"/azure/iam",icon:"managed-identities.svg"},{name:"Monitor",detail:`${a.alertRules.length} alert rules`,path:"/azure/monitor",icon:"monitor.svg"},{name:"All resources",detail:`${n} resources in the lab`,path:"/azure/resources",icon:"all-resources.svg"}];return t.jsxs(t.Fragment,{children:[t.jsx(P,{"code-path":"src\\pages\\AzurePages.tsx:30:5",eyebrow:"Azure portal simulator",title:"Welcome to Azure",description:"Build and manage simulated compute, storage, networking, identity and monitoring resources without a subscription or billing."}),t.jsx("section",{"code-path":"src\\pages\\AzurePages.tsx:31:5",className:"mb-6 border border-sky-200 bg-sky-50 p-6",children:t.jsxs("div",{"code-path":"src\\pages\\AzurePages.tsx:31:67",className:"max-w-3xl",children:[t.jsxs("div",{"code-path":"src\\pages\\AzurePages.tsx:31:94",className:"flex items-center gap-2 text-sm font-semibold text-sky-900",children:[t.jsx(Z,{"code-path":"src\\pages\\AzurePages.tsx:31:170",className:"h-5 w-5"}),t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:31:199",children:"CloudBench subscription"})]}),t.jsx("h2",{"code-path":"src\\pages\\AzurePages.tsx:31:235",className:"mt-2 text-xl font-semibold text-sky-950",children:t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:31:291",children:"Your isolated Azure practice environment"})}),t.jsx("p",{"code-path":"src\\pages\\AzurePages.tsx:31:343",className:"mt-2 text-sm leading-6 text-sky-900",children:t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:31:394",children:"Resource operations update browser-local state only. No cloud resources are provisioned and no charges can occur."})})]})}),t.jsx(w,{"code-path":"src\\pages\\AzurePages.tsx:32:5",title:"Azure services",description:"Open a service or start a common deployment.",children:t.jsx("div",{"code-path":"src\\pages\\AzurePages.tsx:32:96",className:"grid gap-3 sm:grid-cols-2 lg:grid-cols-4",children:u.map(o=>t.jsxs("button",{"code-path":"src\\pages\\AzurePages.tsx:32:179",onClick:()=>i(o.path),className:"border border-[#d1d1d1] bg-white p-5 text-left transition-colors hover:border-[#0078d4] hover:bg-[#f3f2f1] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",children:[t.jsx("img",{"code-path":"src\\pages\\AzurePages.tsx:32:436",src:`./icons/azure/${o.icon}`,alt:"",className:"mb-4 h-9 w-9"}),t.jsx("div",{"code-path":"src\\pages\\AzurePages.tsx:32:513",className:"text-sm font-semibold",children:t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:32:552",children:o.name})}),t.jsx("div",{"code-path":"src\\pages\\AzurePages.tsx:32:579",className:"mt-1 text-xs text-[#616161]",children:t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:32:624",children:o.detail})})]},o.name))})}),t.jsxs("div",{"code-path":"src\\pages\\AzurePages.tsx:33:5",className:"grid gap-6 lg:grid-cols-2",children:[t.jsx(w,{"code-path":"src\\pages\\AzurePages.tsx:33:48",title:"Subscription summary",children:t.jsx(K,{"code-path":"src\\pages\\AzurePages.tsx:33:86",items:[["Subscription","CloudBench Learning"],["Subscription ID","local-subscription-0001"],["Resource groups",a.resourceGroups.length],["Resource count",n],["Default location","Canada Central"],["Cost","Always free · local only"],["State",t.jsx(V,{"code-path":"src\\pages\\AzurePages.tsx:33:362",value:"Active"},"active")]]})}),t.jsx(w,{"code-path":"src\\pages\\AzurePages.tsx:33:421",title:"Start practising",children:t.jsxs("div",{"code-path":"src\\pages\\AzurePages.tsx:33:455",className:"space-y-3",children:[t.jsxs("button",{"code-path":"src\\pages\\AzurePages.tsx:33:482",onClick:()=>i("/azure/vms?create=true"),className:"flex w-full items-center gap-3 border border-[#d1d1d1] p-4 text-left text-sm hover:bg-[#f3f2f1] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",children:[t.jsx(k,{"code-path":"src\\pages\\AzurePages.tsx:33:721",className:"h-4 w-4 text-[#0078d4]"}),t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:33:764",children:"Create a virtual machine"})]}),t.jsxs("button",{"code-path":"src\\pages\\AzurePages.tsx:33:804",onClick:()=>i("/azure/resource-groups?create=true"),className:"flex w-full items-center gap-3 border border-[#d1d1d1] p-4 text-left text-sm hover:bg-[#f3f2f1] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",children:[t.jsx(k,{"code-path":"src\\pages\\AzurePages.tsx:33:1055",className:"h-4 w-4 text-[#0078d4]"}),t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:33:1098",children:"Create a resource group"})]})]})})]})]})}function me(){const{lab:a}=A(),i=f(),[n,u]=y.useState(""),[o,m]=y.useState("All"),l=y.useMemo(()=>[...a.vms.map(e=>({id:e.id,name:e.name,type:"Virtual machine",resourceGroup:e.resourceGroup,location:e.location,path:`/azure/vms/${e.id}`})),...a.storageAccounts.map(e=>({id:e.id,name:e.name,type:"Storage account",resourceGroup:e.resourceGroup,location:e.location,path:`/azure/storage/${e.id}`})),...a.networks.map(e=>({id:e.id,name:e.name,type:"Virtual network",resourceGroup:e.resourceGroup,location:e.location,path:`/azure/networks/${e.id}`}))],[a.vms,a.storageAccounts,a.networks]).filter(e=>(o==="All"||e.type===o)&&`${e.name} ${e.resourceGroup} ${e.type}`.toLowerCase().includes(n.toLowerCase()));return t.jsxs(t.Fragment,{children:[t.jsx(P,{"code-path":"src\\pages\\AzurePages.tsx:50:5",eyebrow:"Azure · CloudBench Learning",title:"All resources",description:"A unified inventory of your locally simulated Azure resources."}),t.jsxs("div",{"code-path":"src\\pages\\AzurePages.tsx:51:5",className:"mb-4 flex flex-col gap-3 sm:flex-row",children:[t.jsx(H,{"code-path":"src\\pages\\AzurePages.tsx:51:59",value:n,onChange:u,placeholder:"Filter resources by name",className:"w-full sm:max-w-sm"}),t.jsxs("select",{"code-path":"src\\pages\\AzurePages.tsx:51:176","aria-label":"Filter resource type",className:`${F} sm:w-56`,value:o,onChange:e=>m(e.target.value),children:[t.jsx("option",{"code-path":"src\\pages\\AzurePages.tsx:51:316",value:"All",children:t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:51:336",children:"All"})}),t.jsx("option",{"code-path":"src\\pages\\AzurePages.tsx:51:355",value:"Virtual machine",children:t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:51:387",children:"Virtual machine"})}),t.jsx("option",{"code-path":"src\\pages\\AzurePages.tsx:51:418",value:"Storage account",children:t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:51:450",children:"Storage account"})}),t.jsx("option",{"code-path":"src\\pages\\AzurePages.tsx:51:481",value:"Virtual network",children:t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:51:513",children:"Virtual network"})})]})]}),t.jsx("div",{"code-path":"src\\pages\\AzurePages.tsx:52:5","data-guide":"resources-table",children:t.jsx(W,{"code-path":"src\\pages\\AzurePages.tsx:52:39",rows:l,onRowClick:e=>i(e.path),columns:[{key:"name",header:"Name",render:e=>t.jsx("span",{"code-path":"src\\pages\\AzurePages.tsx:52:157",className:"font-medium text-[#0078d4]",children:e.name})},{key:"type",header:"Type",render:e=>e.type},{key:"group",header:"Resource group",render:e=>e.resourceGroup},{key:"location",header:"Location",render:e=>e.location}]})})]})}const R=a=>a&&!/^[\w().-]{1,90}$/.test(a)?{resourceGroup:"Use letters, numbers, hyphens or underscores for the group name."}:{};function q(a,i,n,u={}){a.azureDetails={...a.azureDetails,[i]:{settings:n,lists:u}},a.resourceGroups.some(o=>o.name===n.resourceGroup)||a.resourceGroups.push({id:b("rg"),name:n.resourceGroup,location:n.location,description:"Created with a resource",subscriptionId:"local-subscription-0001",created:X()})}function I({title:a,type:i,guide:n,rows:u,columns:o,onCreate:m}){const{lab:v}=A(),{t:l}=C(),e=f(),[s,r]=y.useState(""),[d,h]=y.useState(""),x=u.filter(c=>(!d||c.resourceGroup===d)&&c.name.toLowerCase().includes(s.trim().toLowerCase()));return t.jsxs(t.Fragment,{children:[t.jsx(P,{"code-path":"src\\pages\\AzurePages.tsx:71:5",title:a}),t.jsxs(Q,{"code-path":"src\\pages\\AzurePages.tsx:72:5",children:[t.jsxs(L,{"code-path":"src\\pages\\AzurePages.tsx:72:17",variant:"ghost","data-guide":n,onClick:m,children:[t.jsx(k,{"code-path":"src\\pages\\AzurePages.tsx:72:79",className:"mr-1 h-4 w-4"}),t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:72:112",children:"Create"})]}),t.jsxs(L,{"code-path":"src\\pages\\AzurePages.tsx:72:134",variant:"ghost",onClick:()=>_.success(l("List refreshed")),children:[t.jsx(ee,{"code-path":"src\\pages\\AzurePages.tsx:72:209",className:"mr-1 h-4 w-4"}),t.jsx(p,{"code-path":"src\\pages\\AzurePages.tsx:72:247",children:"Refresh"})]})]}),t.jsxs("div",{"code-path":"src\\pages\\AzurePages.tsx:73:5",className:"my-3 flex flex-wrap items-center gap-3",children:[t.jsx(H,{"code-path":"src\\pages\\AzurePages.tsx:73:61",value:s,onChange:r,placeholder:"Filter for any field...",className:"w-full sm:w-64"}),t.jsxs("select",{"code-path":"src\\pages\\AzurePages.tsx:74:7","aria-label":l("Resource group"),className:`${F} sm:w-64`,value:d,onChange:c=>h(c.target.value),children:[t.jsxs("option",{"code-path":"src\\pages\\AzurePages.tsx:74:148",value:"",children:[l("Resource group")," : ",l("All")]}),v.resourceGroups.map(c=>t.jsx("option",{"code-path":"src\\pages\\AzurePages.tsx:74:240",children:c.name},c.id))]}),t.jsxs("span",{"code-path":"src\\pages\\AzurePages.tsx:75:7",className:"text-[13px]",children:[x.length," ",l("item(s)")]})]}),t.jsx(W,{"code-path":"src\\pages\\AzurePages.tsx:76:5",rows:x,onRowClick:c=>e(`/azure/${i}/${c.id}`),columns:[{key:"name",header:"Name",render:c=>t.jsx(J,{"code-path":"src\\pages\\AzurePages.tsx:77:53",className:"text-[#0078d4] hover:underline",onClick:B=>B.stopPropagation(),to:`/azure/${i}/${c.id}`,children:c.name})},...o,{key:"group",header:"Resource group",render:c=>c.resourceGroup},{key:"location",header:"Location",render:c=>c.location},{key:"subscription",header:"Subscription",render:()=>"CloudBench Learning"}]})]})}function ge(){const{lab:a,update:i}=A(),{t:n}=C(),u=f(),[o,m]=T(),v=s=>{const r=s.name.trim(),d=/windows/i.test(s.os);return{...R(s.resourceGroup),...r&&!(d?/^(?!\d+$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,13}[A-Za-z0-9])?$/:/^[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}[A-Za-z0-9])?$/).test(r)&&{name:d?"For Windows, use 1–15 letters, numbers or hyphens, and not only numbers.":"Use 1–64 letters, numbers or hyphens."},...a.vms.some(h=>h.name.toLowerCase()===r.toLowerCase())&&{name:"A virtual machine with this name already exists."},.../^(administrator|admin|root|guest|user|test)$/i.test(s.admin.trim())&&{admin:"Azure refuses this name because it is too common."},...s.network==="Not connected"&&{network:"Create a virtual network first, then choose it here."},...s.architecture==="Arm64"&&d&&{size:"This image does not exist for Arm64. Choose x64 or a Linux image."}}};async function l(s){const r={...s,name:s.name.trim()},d=b("vm"),x=`${(a.networks.find(g=>g.name===r.network)?.subnets.find(g=>g.startsWith(`${r.subnet} `))?.split(" ")[1]??"10.10.1.0/24").split(".").slice(0,3).join(".")}.${4+a.vms.filter(g=>g.network===r.network).length}`,c=r.nsg==="None"||r.inbound==="None"?[]:r.ports.split(", ").map((g,U)=>({id:b("rule"),priority:String(300+U*20),name:g.split(" ")[0],port:g.replace(/\D/g,""),protocol:"TCP",source:"Any",action:"Allow"}));return await D({loading:`Creating ${r.name}…`,success:`${r.name} ${n("is running in the simulator")}`,error:`Failed to create ${r.name}`,action:()=>i(g=>{g.vms.push({id:d,name:r.name,resourceGroup:r.resourceGroup,location:r.location,size:r.size,os:r.os,status:"Running",privateIp:x,network:r.network}),q(g,d,r,{"Inbound port rules":c,"Data disks":r.dataDisk==="None"?[]:[{id:b("disk"),lun:"0",name:r.dataDiskName,type:r.dataDiskType,size:r.dataDisk.startsWith("Create")?r.dataDiskSize:"-",caching:r.hostCaching}],Extensions:r.extension==="None"?[]:[{id:b("extension"),name:r.extension,status:"Provisioning succeeded",autoUpgrade:"Yes"}],...r.balancing!=="None"&&{"Load balancing":[{id:b("balancer"),name:r.balancer,kind:r.balancing,pool:"pool-lab"}]}})},"Create virtual machine",r.name)})?d:null}const e=a.networks[0];return o?t.jsx(N,{"code-path":"src\\pages\\AzurePages.tsx:115:26",wizard:te,parent:"Virtual machines",title:"Create a virtual machine",guide:"vm",initial:{network:e?.name??"Not connected",subnet:e?.subnets[0]?.split(" ")[0]??"",inbound:"Allow selected ports",nsg:"Basic",size:"Standard_D2s_v5"},check:v,onCreate:l,onClose:()=>m(!1),onOpen:s=>u(`/azure/vms/${s}`)}):t.jsx(I,{"code-path":"src\\pages\\AzurePages.tsx:117:10",title:"Virtual machines",type:"vms",guide:"vm-new",rows:a.vms,onCreate:()=>m(!0),columns:[{key:"status",header:"Status",render:s=>t.jsx(V,{"code-path":"src\\pages\\AzurePages.tsx:118:54",value:s.status==="Deallocated"?"Stopped (deallocated)":s.status})},{key:"os",header:"Operating system",render:s=>/windows/i.test(s.os)?"Windows":"Linux"},{key:"size",header:"Size",render:s=>s.size},{key:"ip",header:"Private IP address",render:s=>s.privateIp||n("None")}]})}function he(){const{lab:a,update:i}=A(),{t:n}=C(),u=f(),[o,m]=T(),v=e=>({...R(e.resourceGroup),...e.name&&!/^[a-z0-9]{3,24}$/.test(e.name)&&{name:"Use 3–24 lowercase letters and numbers only."},...a.storageAccounts.some(s=>s.name===e.name)&&{name:"This storage account name is already in use."},...e.performance==="Premium"&&/Geo/.test(e.redundancy)&&{redundancy:"Premium accounts keep their copies in one region. Choose LRS or ZRS."}});async function l(e){const s=b("storage"),r=e.performance!=="Premium"||e.premiumType==="Page blobs"?"StorageV2":e.premiumType==="File shares"?"FileStorage":"BlockBlobStorage";return await D({loading:`Creating ${e.name}…`,success:"Storage account created",error:"Failed to create storage account",action:()=>i(h=>{h.storageAccounts.push({id:s,name:e.name,resourceGroup:e.resourceGroup,location:e.location,kind:r,redundancy:e.redundancy,containers:[]}),q(h,s,e,e.privateEndpoint==="Yes"?{"Private endpoint connections":[{id:b("endpoint"),name:e.privateEndpointName,target:"blob",network:a.networks[0]?.name??"-"}]}:{})},"Create storage account",e.name)})?s:null}return o?t.jsx(N,{"code-path":"src\\pages\\AzurePages.tsx:141:26",wizard:ae,parent:"Storage accounts",title:"Create a storage account",guide:"storage",initial:{network:a.networks[0]?.name??"Not connected"},check:v,onCreate:l,onClose:()=>m(!1),onOpen:e=>u(`/azure/storage/${e}`)}):t.jsx(I,{"code-path":"src\\pages\\AzurePages.tsx:142:10",title:"Storage accounts",type:"storage",guide:"storage-new",rows:a.storageAccounts,onCreate:()=>m(!0),columns:[{key:"kind",header:"Kind",render:e=>e.kind},{key:"redundancy",header:"Redundancy",render:e=>n(e.redundancy)}]})}function be(){const{lab:a,update:i}=A(),n=f(),[u,o]=T(),m="Enter a valid IPv4 range, for example 10.20.0.0/16.",v=e=>({...R(e.resourceGroup),...e.name&&!/^[A-Za-z0-9](?:[\w.-]{0,62}\w)?$/.test(e.name.trim())&&{name:"Use letters, numbers, hyphens, periods or underscores."},...a.networks.some(s=>s.name.toLowerCase()===e.name.trim().toLowerCase())&&{name:"A virtual network with this name already exists."},...e.addressSpace&&!M(e.addressSpace)&&{addressSpace:m},...e.subnet&&!M(e.subnet)&&{subnet:m}});async function l(e){const s={...e,name:e.name.trim()},r=b("vnet");return await D({loading:`Creating ${s.name}…`,success:"Virtual network created",error:"Failed to create virtual network",action:()=>i(h=>{h.networks.push({id:r,name:s.name,resourceGroup:s.resourceGroup,location:s.location,addressSpace:s.addressSpace.trim(),subnets:[`${s.subnetName.trim().replace(/\s+/g,"-")} ${s.subnet.trim()}`]}),q(h,r,s,s.serviceEndpoint==="None"?{}:{"Service endpoints":[{id:b("endpoint"),name:s.serviceEndpoint,subnet:s.subnetName}]})},"Create virtual network",s.name)})?r:null}return u?t.jsx(N,{"code-path":"src\\pages\\AzurePages.tsx:164:26",wizard:se,parent:"Virtual networks",title:"Create virtual network",guide:"net",check:v,onCreate:l,onClose:()=>o(!1),onOpen:e=>n(`/azure/networks/${e}`)}):t.jsx(I,{"code-path":"src\\pages\\AzurePages.tsx:165:10",title:"Virtual networks",type:"networks",guide:"net-new",rows:a.networks,onCreate:()=>o(!0),columns:[{key:"address",header:"Address space",render:e=>e.addressSpace},{key:"subnets",header:"Subnets",render:e=>e.subnets.length}]})}export{pe as AzureOverview,be as NetworksPage,me as ResourcesPage,he as StoragePage,ge as VirtualMachinesPage};
