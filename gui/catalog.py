"""Catalogue synchronisé des 41 scripts PowerShell d'ESN-Toolkit.

Module 100 % stdlib (sans dépendance GUI) pour être testable sur macOS/Linux/Windows.
Chaque script, drapeau CLI et exigence Admin correspond exactement au dépôt.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

EXCLUDED_LAUNCHERS: frozenset[str] = frozenset(
    {"ESN-Console.ps1", "ESN-GUI.ps1", "Install-ESNToolkit.ps1"}
)

CATEGORIES: list[dict[str, str]] = [
    {"id": "diagnostic", "label": "Diagnostic & Urgence P1", "icon": "🔍"},
    {"id": "system", "label": "Système, Patch & MCO", "icon": "💻"},
    {"id": "network", "label": "Réseau, Parc & Supervision", "icon": "🌐"},
    {"id": "security", "label": "Sécurité, AD & Cyber", "icon": "🔒"},
    {"id": "cloud_infra", "label": "Infra, Cloud & PRA", "icon": "📦"},
    {"id": "migration", "label": "Migration & Provisioning", "icon": "🔄"},
    {"id": "governance", "label": "Gouvernance, COPIL & ITSM", "icon": "📊"},
]


def _p(
    name: str,
    label: str,
    kind: str = "str",
    default: Any = "",
    required: bool = False,
) -> dict[str, Any]:
    return {
        "name": name,
        "flag": f"-{name}",
        "label": label,
        "kind": kind,
        "default": default,
        "required": required,
    }


ACTIONS: list[dict[str, Any]] = [
    # ── 1. Diagnostic & Urgence P1 (5) ──────────────────────────────────────
    {
        "id": "incident_analysis",
        "category": "diagnostic",
        "label": "Analyse d'incident complète",
        "desc": "Orchestrateur principal : diagnostic multi-couches, rapport HTML et auto-fix optionnel.",
        "script": "Invoke-IncidentAnalysis.ps1",
        "default_args": [],
        "params": [
            _p("ComputerName", "Poste cible (vide = local)", "str", ""),
            _p("IncidentId", "N° de ticket (ex. INC-2026-001)", "str", ""),
            _p("Modules", "Modules ciblés (ex. Network,Windows)", "str", ""),
            _p("Fix", "Remédiation ciblée (ex. DNS,TempFiles)", "str", ""),
            _p("AutoFix", "Appliquer les corrections automatiques", "switch", False),
            _p("Simulation", "Mode simulation (lecture seule)", "switch", True),
            _p("ExportZip", "Exporter un ZIP d'incident", "switch", False),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
            # Ajouté par l'interface uniquement après confirmation forte (AutoFix/Fix hors Simulation).
            {**_p("Force", "Confirmation GUI accordée", "switch", False), "hidden": True},
        ],
        "admin": False,
        "mode": "modify",
        "risk": "medium",
        "confirm": True,
    },
    {
        "id": "p1_emergency_triage",
        "category": "diagnostic",
        "label": "Triage flash urgence P1/P2",
        "desc": "Diagnostic rapide d'astreinte 24/7 sur les dernières heures d'événements critiques.",
        "script": "Invoke-P1EmergencyTriage.ps1",
        "default_args": [],
        "params": [
            _p("HoursBack", "Fenêtre d'analyse (heures)", "int", "4"),
            _p("ExternalTestHost", "Hôte externe à tester", "str", "8.8.8.8"),
            _p("Simulate", "Mode simulation", "switch", False),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "incident_lab_simulator",
        "category": "diagnostic",
        "label": "Simulateur d'incidents (Lab)",
        "desc": "Rejoue un scénario d'incident contrôlé pour valider les procédures de diagnostic.",
        "script": "Invoke-IncidentLabSimulator.ps1",
        "default_args": [],
        "params": [
            _p("Scenario", "Scénario (ex. N1-Workstation)", "str", "N1-Workstation"),
            _p("Simulate", "Mode simulation", "switch", True),
            _p("CleanUp", "Nettoyer après simulation", "switch", False),
        ],
        "admin": False,
        "mode": "modify",
        "risk": "medium",
        "confirm": True,
    },
    {
        "id": "high_speed_parallel_auditor",
        "category": "diagnostic",
        "label": "Audit parallèle haute vitesse",
        "desc": "Scan multi-thread (RunspacePool) de dizaines ou centaines de serveurs Windows.",
        "script": "Invoke-HighSpeedParallelAuditor.ps1",
        "default_args": [],
        "params": [
            _p("MaxConcurrency", "Concurrence max", "int", "64"),
            _p("TimeoutSeconds", "Timeout par hôte (s)", "int", "8"),
            _p("SimulateCount", "Nombre d'hôtes simulés", "int", "500"),
            _p("Simulate", "Mode simulation", "switch", True),
        ],
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
        "pipeline_script": True,
    },
    {
        "id": "predictive_health_analysis",
        "category": "diagnostic",
        "label": "Analyse prédictive (AIOps)",
        "desc": "Projection de saturation disque et anticipation des anomalies avant panne.",
        "script": "Invoke-PredictiveHealthAnalysis.ps1",
        "default_args": [],
        "params": [
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    # ── 2. Système, Patch & MCO (6) ─────────────────────────────────────────
    {
        "id": "core_services_audit",
        "category": "system",
        "label": "Audit services critiques (DNS/DHCP/PKI/WSUS)",
        "desc": "Vérifie l'état des services cœur d'infrastructure et l'expiration des certificats.",
        "script": "Invoke-CoreServicesAudit.ps1",
        "default_args": [],
        "params": [
            _p("CertExpiringDays", "Seuil alerte certificats (jours)", "int", "30"),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "wsus_compliance_manager",
        "category": "system",
        "label": "Conformité & forçage WSUS",
        "desc": "Contrôle le client Windows Update/WSUS avec synchro ou reset cache optionnels.",
        "script": "Invoke-WSUSComplianceManager.ps1",
        "default_args": [],
        "params": [
            _p("WsusServerUrl", "URL serveur WSUS (optionnel)", "str", ""),
            _p("ForceSync", "Forcer la synchronisation", "switch", False),
            _p("ResetWuCache", "Réinitialiser le cache WU", "switch", False),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": False,
        "mode": "modify",
        "risk": "medium",
        "confirm": True,
    },
    {
        "id": "self_healing_service",
        "category": "system",
        "label": "Moteur d'auto-réparation (Self-Healing)",
        "desc": "Surveillance et remédiation autonome (seuils disque, sonde DNS, tâche planifiée).",
        "script": "Invoke-SelfHealingService.ps1",
        "default_args": [],
        "params": [
            _p("DiskWarningPercent", "Seuil avertissement disque (%)", "int", "85"),
            _p("DiskCriticalPercent", "Seuil critique disque (%)", "int", "92"),
            _p("SingleRun", "Exécution unique", "switch", True),
            _p("Simulate", "Mode simulation", "switch", True),
        ],
        "admin": False,
        "mode": "modify",
        "risk": "medium",
        "confirm": True,
    },
    {
        "id": "glpi_inventory_agent",
        "category": "system",
        "label": "Agent d'inventaire GLPI / OCS",
        "desc": "Collecte matériel et logiciel locale avec export rapport ou envoi API GLPI.",
        "script": "Invoke-GLPIInventoryAgent.ps1",
        "default_args": [],
        "params": [
            _p("GLPIApiUrl", "URL API GLPI (optionnel)", "str", ""),
            _p("OutputDir", "Dossier d'export (optionnel)", "str", ""),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "exchange_health_check",
        "category": "system",
        "label": "Audit santé Microsoft Exchange",
        "desc": "Contrôle MCO des services, files d'attente et connectivité Exchange hybride/on-prem.",
        "script": "Invoke-ExchangeHealthCheck.ps1",
        "default_args": [],
        "params": [
            _p("DomainName", "Domaine messagerie", "str", "entreprise.com"),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "linux_heterogeneous_audit",
        "category": "system",
        "label": "Audit serveurs Linux distant (SSH)",
        "desc": "Audit Ubuntu/Debian à distance via SSH (services, disques, sécurité) ou simulation.",
        "script": "Invoke-LinuxHeterogeneousAudit.ps1",
        "default_args": [],
        "params": [
            _p("TargetHost", "Hôte Linux cible", "str", "127.0.0.1"),
            _p("Username", "Utilisateur SSH", "str", "sysadmin"),
            _p("SshPort", "Port SSH", "int", "22"),
            _p("SimulationMode", "Mode simulation", "switch", True),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    # ── 3. Réseau, Parc & Supervision (5) ───────────────────────────────────
    {
        "id": "fleet_discovery",
        "category": "network",
        "label": "Découverte & cartographie réseau",
        "desc": "Scanne le sous-réseau local pour dresser l'inventaire des équipements actifs.",
        "script": "Invoke-FleetDiscovery.ps1",
        "default_args": [],
        "params": [
            _p("Subnet", "Sous-réseau CIDR (vide = auto)", "str", ""),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "network_appliance_audit",
        "category": "network",
        "label": "Audit équipements réseau & pare-feux",
        "desc": "Contrôle passerelle, VPN et équipements Fortinet/Stormshield/Aruba/Cisco.",
        "script": "Invoke-NetworkApplianceAudit.ps1",
        "default_args": [],
        "params": [
            _p("GatewayIP", "IP passerelle (optionnel)", "str", ""),
            _p("RemoteVpnIP", "IP VPN distant (optionnel)", "str", ""),
            _p("ApplianceType", "Type (FortiGate, Stormshield...)", "str", "FortiGate"),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "prtg_sensor_deployer",
        "category": "network",
        "label": "Générateur de sondes PRTG",
        "desc": "Génère des sondes personnalisées PRTG (XML/JSON) avec déploiement local optionnel.",
        "script": "Invoke-PRTGSensorDeployer.ps1",
        "default_args": [],
        "params": [
            _p("TargetSensor", "Sonde cible (ex. All)", "str", "All"),
            _p("OutputDirectory", "Dossier de sortie (optionnel)", "str", ""),
            _p("DeployLocally", "Déployer en local", "switch", False),
        ],
        "admin": False,
        "mode": "modify",
        "risk": "medium",
        "confirm": True,
    },
    {
        "id": "aruba_switch_config",
        "category": "network",
        "label": "Générateur config switches Aruba",
        "desc": "Produit une configuration standardisée Aruba (VLANs, SNMPv3, management).",
        "script": "Projects/Network-Aruba/New-ArubaSwitchConfig.ps1",
        "default_args": [],
        "params": [
            _p("Hostname", "Nom du switch", "str", "SW-ETAGE1-01"),
            _p("ManagementIP", "IP management", "str", "192.168.99.10"),
            _p("DefaultGateway", "Passerelle", "str", "192.168.99.254"),
            _p("SwitchOS", "OS switch (ProCurve / ArubaOS-CX)", "str", "ProCurve"),
            _p("OutputDir", "Dossier de sortie (optionnel)", "str", ""),
        ],
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "wan_migration_plan",
        "category": "network",
        "label": "Validation refonte WAN (MPLS / SD-WAN)",
        "desc": "Audit et simulation de bascule WAN multi-sites avec contrôle du flux Veeam.",
        "script": "Projects/WAN-MPLS-Refonte/Invoke-WANMigrationPlan.ps1",
        "default_args": [],
        "params": [
            _p("PrimaryGateway", "Passerelle principale", "str", "10.0.0.1"),
            _p("BackupGateway", "Passerelle secours", "str", "10.0.1.1"),
            _p("VeeamWanPort", "Port WAN Veeam", "int", "6162"),
            _p("SimulateFailover", "Simuler la bascule", "switch", True),
            _p("ReportOnly", "Rapport seul", "switch", False),
        ],
        "admin": False,
        "mode": "modify",
        "risk": "medium",
        "confirm": True,
    },
    # ── 4. Sécurité, AD & Cyber (7) ─────────────────────────────────────────
    {
        "id": "ad_hygiene_check",
        "category": "security",
        "label": "Audit d'hygiène Active Directory",
        "desc": "Détecte comptes/ordinateurs inactifs, anomalies de privilèges et dérives AD.",
        "script": "Invoke-ADHygieneCheck.ps1",
        "default_args": [],
        "params": [
            _p("InactiveUserDays", "Seuil utilisateurs inactifs (j)", "int", "90"),
            _p("InactiveComputerDays", "Seuil postes inactifs (j)", "int", "180"),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "ad_threat_hunter",
        "category": "security",
        "label": "Threat Hunter Active Directory",
        "desc": "Détection heuristique sans agent : Kerberoasting, AS-REP Roasting, AdminSDHolder.",
        "script": "Invoke-ActiveDirectoryThreatHunter.ps1",
        "default_args": [],
        "params": [
            _p("DomainController", "Contrôleur de domaine (optionnel)", "str", ""),
            _p("LookbackHours", "Historique analysé (heures)", "int", "24"),
            _p("Simulate", "Mode simulation", "switch", True),
            _p("AutoRemediate", "Auto-remédiation", "switch", False),
        ],
        "output_path_flag": "-OutputPath",
        "admin": False,
        "mode": "modify",
        "risk": "medium",
        "confirm": True,
        "pipeline_script": True,
    },
    {
        "id": "security_hardening",
        "category": "security",
        "label": "Audit & durcissement ANSSI / CIS",
        "desc": "Contrôle la conformité sécurité Windows ; option Enforce applique les correctifs.",
        "script": "Invoke-SecurityHardening.ps1",
        "default_args": [],
        "params": [
            _p("Enforce", "Appliquer le durcissement (modifier le poste)", "switch", False),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "modify",
        "risk": "high",
        "confirm": True,
    },
    {
        "id": "zero_trust_audit",
        "category": "security",
        "label": "Audit posture Zero-Trust",
        "desc": "Évalue les prérequis Zero-Trust et Accès Conditionnel (ANSSI / Microsoft).",
        "script": "Invoke-ZeroTrustAudit.ps1",
        "default_args": [],
        "params": [
            _p("Simulate", "Mode simulation", "switch", True),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "ransomware_shield",
        "category": "security",
        "label": "KillSwitch anti-ransomware",
        "desc": "Isolement réseau d'urgence, collecte forensique ou restauration réseau (SIMULATION par défaut).",
        "script": "Invoke-RansomwareShield.ps1",
        "default_args": [],
        "params": [
            _p("CollectForensics", "Collecter les preuves forensiques", "switch", True),
            _p("IsolateHost", "ISOLER LE POSTE DU RÉSEAU", "switch", False),
            _p("RestoreNetwork", "Restaurer le réseau", "switch", False),
            _p("Simulate", "Mode simulation (recommandé)", "switch", True),
        ],
        "admin": False,
        "mode": "modify",
        "risk": "high",
        "confirm": True,
    },
    {
        "id": "edr_mass_rollout",
        "category": "security",
        "label": "Déploiement EDR de masse",
        "desc": "Industrialise l'installation ou le remplacement d'EDR sur un parc Windows.",
        "script": "Projects/EDR-Deployment/Invoke-EDRMassRollout.ps1",
        "default_args": [],
        "params": [
            _p("TargetEDR", "EDR cible (ex. SentinelOne)", "str", "SentinelOne"),
            _p("InstallerPath", "Chemin de l'installateur", "str", ""),
            _p("Simulation", "Mode simulation", "switch", True),
        ],
        "admin": True,
        "mode": "modify",
        "risk": "high",
        "confirm": True,
    },
    {
        "id": "deploy_windows_laps",
        "category": "security",
        "label": "Audit & déploiement Windows LAPS",
        "desc": "Contrôle ou déploie la rotation des mots de passe administrateurs locaux.",
        "script": "Projects/Windows-LAPS/Deploy-WindowsLAPS.ps1",
        "default_args": [],
        "params": [
            _p("CustomAdminAccountName", "Compte admin local", "str", "AdmLocal_ESN"),
            _p("PasswordAgeDays", "Rotation (jours)", "int", "30"),
            _p("PasswordLength", "Longueur mot de passe", "int", "16"),
            _p("AuditOnly", "Audit seul (sans modification)", "switch", True),
        ],
        "admin": True,
        "mode": "modify",
        "risk": "medium",
        "confirm": True,
    },
    {
        "id": "m365_secops_audit",
        "category": "security",
        "label": "Audit M365, Entra ID & Outils SecOps",
        "desc": "Audit tenant M365/Entra ID (Graph) + détection Maester, ScubaGear, HardeningKitty et PingCastle.",
        "script": "Invoke-M365SecOpsAudit.ps1",
        "default_args": [],
        "params": [
            _p("Simulate", "Mode simulation (démo sans tenant M365)", "switch", True),
            _p("RunExternalTools", "Lancer outils externes installés (lecture seule)", "switch", False),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", False),
        ],
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
        "output_path_flag": "-OutputPath",
    },
    # ── 5. Infra, Cloud & PRA (8) ───────────────────────────────────────────
    {
        "id": "cloud_hybrid_audit",
        "category": "cloud_infra",
        "label": "Audit Cloud hybride (Entra ID / Intune)",
        "desc": "Vérifie l'alignement hybride Microsoft Entra ID, Intune et postes joints.",
        "script": "Invoke-CloudHybridAudit.ps1",
        "default_args": [],
        "params": [
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "hypervisor_audit",
        "category": "cloud_infra",
        "label": "Audit hyperviseurs (VMware / Nutanix)",
        "desc": "Analyse santé cluster et snapshots anciens sur VMware vSphere ou Nutanix.",
        "script": "Invoke-HypervisorAudit.ps1",
        "default_args": [],
        "params": [
            _p("HypervisorPlatform", "Plateforme (Auto/VMware/Nutanix)", "str", "Auto"),
            _p("ClusterEndpoint", "Endpoint cluster (optionnel)", "str", ""),
            _p("SnapshotMaxAgeHours", "Âge max snapshot (h)", "int", "72"),
            _p("Simulate", "Mode simulation", "switch", True),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "nutanix_prism_health_ai",
        "category": "cloud_infra",
        "label": "Télémétrie HCI Nutanix Prism",
        "desc": "Surveille latence, IOPS CVM et autonomie de capacité sur cluster Nutanix.",
        "script": "Invoke-NutanixPrismHealthAI.ps1",
        "default_args": [],
        "params": [
            _p("PrismEndpoint", "Endpoint Prism", "str", "prism-cluster01.corp.local:9440"),
            _p("RunwayWarningDays", "Seuil alerte capacité (jours)", "int", "45"),
            _p("Simulate", "Mode simulation", "switch", True),
        ],
        "output_path_flag": "-OutputPath",
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
        "pipeline_script": True,
    },
    {
        "id": "veeam_immutable_audit",
        "category": "cloud_infra",
        "label": "Audit dépôt immuable Veeam (Linux XFS)",
        "desc": "Vérifie l'immuabilité (chattr +i) et la conformité d'un repository durci Veeam.",
        "script": "Invoke-VeeamImmutableAudit.ps1",
        "default_args": [],
        "params": [
            _p("RepositoryHost", "Hôte repository", "str", "veeam-immutable-01.corp.local"),
            _p("RepositoryPath", "Chemin dépôt Linux", "str", "/mnt/veeam_immutable01"),
            _p("ImmutabilityDays", "Durée immuabilité attendue (j)", "int", "30"),
            _p("Simulate", "Mode simulation", "switch", True),
        ],
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
        "pipeline_script": True,
    },
    {
        "id": "drp_generator",
        "category": "cloud_infra",
        "label": "Générateur de dossier PRA / PCA",
        "desc": "Produit un document PRA/DRP structuré prêt pour audit et direction.",
        "script": "Invoke-DRPGenerator.ps1",
        "default_args": [],
        "params": [
            _p("CompanyName", "Nom de l'entreprise", "str", "Entreprise & Infrastructure Critique"),
            _p("PrimarySite", "Site principal", "str", "Datacenter Principal (Prod)"),
            _p("DisasterSite", "Site de secours", "str", "Datacenter Secours (PRA)"),
            _p("MaxRtoHours", "RTO max (heures)", "int", "4"),
            _p("MaxRpoMinutes", "RPO max (minutes)", "int", "15"),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "dr_test",
        "category": "cloud_infra",
        "label": "Test & validation PRA / PCA",
        "desc": "Vérifie les objectifs RPO/RTO et la joignabilité du site secondaire.",
        "script": "Invoke-DRTest.ps1",
        "default_args": [],
        "params": [
            _p("TargetRPOHours", "RPO cible (heures)", "int", "24"),
            _p("TargetRTOHours", "RTO cible (heures)", "int", "4"),
            _p("SecondarySiteIP", "IP site secondaire (optionnel)", "str", ""),
            _p("Simulate", "Mode simulation", "switch", True),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "infrastructure_sizing",
        "category": "cloud_infra",
        "label": "Dimensionnement infra & chiffrage",
        "desc": "Estime CPU/RAM/stockage selon le nombre de VM et la croissance annuelle.",
        "script": "Invoke-InfrastructureSizing.ps1",
        "default_args": [],
        "params": [
            _p("EstimatedVMCount", "Nombre de VM estimé", "int", "10"),
            _p("AnnualGrowthPercent", "Croissance annuelle (%)", "int", "20"),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "veeam_failover_plan",
        "category": "cloud_infra",
        "label": "Plan de bascule Datacenter Veeam",
        "desc": "Orchestre et valide une bascule DC1 → DC2 via Veeam (simulation par défaut).",
        "script": "Projects/Datacenter-Migration/Invoke-VeeamFailoverPlan.ps1",
        "default_args": [],
        "params": [
            _p("PlanName", "Nom du plan", "str", "MIGRATION-DC1-VERS-DC2"),
            _p("TargetDatacenterIP", "IP datacenter cible", "str", "10.200.0.1"),
            _p("Simulation", "Mode simulation", "switch", True),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "modify",
        "risk": "high",
        "confirm": True,
    },
    # ── 6. Migration & Provisioning (6) ─────────────────────────────────────
    {
        "id": "full_station_migration",
        "category": "migration",
        "label": "Assistant interactif migration poste",
        "desc": "Ouvre un terminal PowerShell dédié (wizard pas-à-pas profil, Outlook, navigateurs, réseau).",
        "script": "Invoke-FullStationMigration.ps1",
        "default_args": [],
        "params": [
            _p("DefaultBackupPath", "Dossier sauvegarde par défaut (optionnel)", "str", ""),
        ],
        "admin": True,
        "mode": "modify",
        "risk": "medium",
        "confirm": True,
        "interactive": True,
    },
    {
        "id": "migration_cli",
        "category": "migration",
        "label": "Capture / Restauration profil utilisateur",
        "desc": "Exécute la capture ou restauration ciblée d'un profil (sans BackupDir : console interactive).",
        "script": "Invoke-Migration.ps1",
        "default_args": [],
        "params": [
            _p("Action", "Action (Capture ou Restore)", "str", "Capture", required=True),
            _p("Username", "Utilisateur (optionnel)", "str", ""),
            _p("BackupDir", "Dossier capture (vide si Restore → interactif)", "str", ""),
            _p("All", "Inclure tous les éléments", "switch", True),
            _p("Simulation", "Mode simulation", "switch", True),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": False,
        "mode": "modify",
        "risk": "medium",
        "confirm": True,
    },
    {
        "id": "zero_touch_provisioning",
        "category": "migration",
        "label": "Provisioning Zero-Touch poste neuf",
        "desc": "Prépare un poste neuf (nommage, BitLocker, jonction domaine, logiciels).",
        "script": "Invoke-ZeroTouchProvisioning.ps1",
        "default_args": [],
        "params": [
            _p("Prefix", "Préfixe nom de poste", "str", "CLI-W11"),
            _p("DomainName", "Domaine AD (optionnel)", "str", ""),
            _p("EnableBitLocker", "Activer BitLocker", "switch", False),
            _p("Simulation", "Mode simulation", "switch", True),
        ],
        "admin": True,
        "mode": "modify",
        "risk": "high",
        "confirm": True,
    },
    {
        "id": "user_offboarding",
        "category": "migration",
        "label": "Offboarding collaborateur AD",
        "desc": "Sauvegarde les groupes et clôture un compte AD (mode Simulation activé par défaut).",
        "script": "Invoke-UserOffboarding.ps1",
        "default_args": [],
        "params": [
            _p("Username", "SAMAccountName du compte", "str", "", required=True),
            _p("ManagerName", "Responsable / RH", "str", "Direction / RH"),
            _p("Simulation", "Mode simulation (recommandé)", "switch", True),
            _p("Force", "Exécuter sans confirmation PowerShell", "switch", False),
            _p("OpenReport", "Ouvrir le rapport HTML", "switch", True),
        ],
        "admin": True,
        "mode": "modify",
        "risk": "high",
        "confirm": True,
    },
    {
        "id": "ad_domain_migration",
        "category": "migration",
        "label": "Migration inter-domaines AD",
        "desc": "Prépare la migration AD et l'export des ACL partages entre domaines.",
        "script": "Projects/AD-Migration/Invoke-ADDomainMigration.ps1",
        "default_args": [],
        "params": [
            _p("SourceDomain", "Domaine source", "str", "source.local"),
            _p("TargetDomain", "Domaine cible", "str", "target.local"),
            _p("SharePathToMigrate", "Partage à migrer (optionnel)", "str", ""),
            _p("ExportAclOnly", "Export ACL seul", "switch", True),
        ],
        "admin": True,
        "mode": "modify",
        "risk": "high",
        "confirm": True,
    },
    {
        "id": "mdt_industrialization",
        "category": "migration",
        "label": "Industrialisation déploiement MDT / WDS",
        "desc": "Génère la configuration MDT/WDS standardisée et un rapport d'industrialisation.",
        "script": "Projects/MDT-Deployment/Invoke-MDTIndustrialization.ps1",
        "default_args": [],
        "params": [
            _p("DeploymentSharePath", "Chemin DeploymentShare", "str", r"C:\DeploymentShare"),
            _p("DomainName", "Domaine AD", "str", "corp.lan"),
            _p("TargetOS", "OS cible", "str", "Windows 11 Enterprise"),
            _p("GenerateConfigsOnly", "Générer configs uniquement", "switch", True),
        ],
        "admin": False,
        "mode": "modify",
        "risk": "medium",
        "confirm": True,
    },
    # ── 7. Gouvernance, COPIL & ITSM (4) ────────────────────────────────────
    {
        "id": "central_dashboard",
        "category": "governance",
        "label": "Tableau de bord web central",
        "desc": "Copie et ouvre l'interface web exécutive locale (Single Pane of Glass).",
        "script": "Invoke-CentralDashboard.ps1",
        "default_args": [],
        "params": [
            _p("OpenBrowser", "Ouvrir dans le navigateur", "switch", True),
        ],
        "admin": True,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "copil_report_generator",
        "category": "governance",
        "label": "Rapport mensuel COPIL / COTECH",
        "desc": "Génère un rapport exécutif mensuel de pilotage SLA et faits marquants.",
        "script": "Invoke-COPILReportGenerator.ps1",
        "default_args": [],
        "params": [
            _p("ClientName", "Nom du client", "str", "Compte Entreprise Clé"),
            _p("ReportingMonth", "Mois (vide = mois courant)", "str", ""),
            _p("Simulate", "Mode simulation", "switch", True),
            _p("OpenInBrowser", "Ouvrir dans le navigateur", "switch", True),
        ],
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
    },
    {
        "id": "copil_dashboard_generator",
        "category": "governance",
        "label": "Dashboard HTML5 COPIL (air-gapped)",
        "desc": "Génère un tableau de bord HTML5 autonome avec graphiques SVG natifs.",
        "script": "Invoke-CopilDashboardGenerator.ps1",
        "default_args": [],
        "params": [
            _p("ClientName", "Portefeuille / Client", "str", "Enterprise Multi-Client Portfolio"),
            _p("PeriodLabel", "Libellé de période", "str", "Executive COPIL & COTECH Review"),
            _p("Simulate", "Mode simulation", "switch", True),
        ],
        "admin": False,
        "mode": "readonly",
        "risk": "low",
        "confirm": False,
        "pipeline_script": True,
    },
    {
        "id": "itsm_connector",
        "category": "governance",
        "label": "Connecteur d'alertes ITSM",
        "desc": "Envoie ou simule une alerte vers GLPI, ServiceNow ou webhook Teams.",
        "script": "Invoke-ITSMConnector.ps1",
        "default_args": [],
        "params": [
            _p("Target", "Cible (Simulation/Teams/GLPI/ServiceNow)", "str", "Simulation"),
            _p("Title", "Titre de l'alerte", "str", "ESN-Toolkit Incident Alert"),
            _p("Severity", "Sévérité (ex. P2-Majeur)", "str", "P2-Majeur"),
            _p("WebhookUrl", "Webhook URL (optionnel)", "str", ""),
        ],
        "admin": False,
        "mode": "modify",
        "risk": "low",
        "confirm": False,
    },
]


def get_action(action_id: str) -> dict[str, Any] | None:
    """Retourne une action par son identifiant unique."""
    for action in ACTIONS:
        if action["id"] == action_id:
            return action
    return None


def filter_actions(
    query: str = "",
    category_id: str | None = None,
    mode: str | None = None,
) -> list[dict[str, Any]]:
    """Filtre les actions par catégorie, mode (readonly/modify) et recherche texte."""
    q = query.strip().lower()
    results: list[dict[str, Any]] = []
    for action in ACTIONS:
        if category_id and action["category"] != category_id:
            continue
        if mode in ("readonly", "modify") and action.get("mode") != mode:
            continue
        if q:
            haystack = " ".join(
                (action["label"], action["desc"], action["script"], action["category"])
            ).lower()
            if q not in haystack:
                continue
        results.append(action)
    return results


def discover_disk_scripts(toolkit_dir: Path) -> set[str]:
    """Découvre tous les scripts racine Invoke-*.ps1 et Projects/*/*.ps1."""
    root = Path(toolkit_dir)
    found = {p.relative_to(root).as_posix() for p in root.glob("Invoke-*.ps1")}
    found.update(p.relative_to(root).as_posix() for p in root.glob("Projects/*/*.ps1"))
    return found


def validate_catalog(toolkit_dir: Path) -> list[str]:
    """Vérifie la correspondance exacte entre le catalogue et les scripts sur disque."""
    errors: list[str] = []
    disk = discover_disk_scripts(toolkit_dir)
    seen_ids: set[str] = set()
    catalog_scripts: set[str] = set()
    category_ids = {c["id"] for c in CATEGORIES}

    for action in ACTIONS:
        aid = action["id"]
        if aid in seen_ids:
            errors.append(f"ID dupliqué : {aid}")
        seen_ids.add(aid)
        if action["category"] not in category_ids:
            errors.append(f"Catégorie inconnue pour {aid} : {action['category']}")
        script = action["script"]
        if script in EXCLUDED_LAUNCHERS:
            errors.append(f"Lanceur/installeur interdit dans le catalogue : {script}")
        catalog_scripts.add(script)
        if not (Path(toolkit_dir) / script).is_file():
            errors.append(f"Script absent du disque : {script}")

    for missing in sorted(disk - catalog_scripts):
        errors.append(f"Script présent sur disque non référencé : {missing}")
    for extra in sorted(catalog_scripts - disk):
        errors.append(f"Script référencé hors périmètre : {extra}")
    return errors
