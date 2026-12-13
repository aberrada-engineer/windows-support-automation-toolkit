# Playbook SecOps — Microsoft Defender XDR & KQL Hunting

> Référentiel opérationnel N3 (onboarding, réduction de surface d'attaque, détection personnalisée KQL, réponse en direct et confinement).

## 1. Onboarding & Groupes d'appareils
- **Groupe de remédiation (`Group1`)** : OS `Windows 10` / `Windows 11`, niveau d'automatisation `Full - remediate threats automatically`.
- **Connectivité simplifiée (`Streamlined`)** : privilégier les domaines `*.endpoint.security.microsoft.com` pour les parcs distribués / ESN.

## 2. Réduction de la surface d'attaque (ASR / Intune)
- **Règle critique JavaScript/VBScript** : *Block JavaScript or VBScript from launching downloaded executable content* (`Block`) sur le groupe cible (ex. `sg-Executive`).
- **Couplage GPO / LAPS** : compléter avec `Invoke-SecurityHardening.ps1` et Windows LAPS pour bloquer les mouvements latéraux.

## 3. Chasse avancée (KQL) & Détection personnalisée
### Détection d'injection / lancement suspect via PowerShell
```kql
DeviceProcessEvents
| where InitiatingProcessFileName =~ "powershell.exe" and FileName =~ "notepad.exe"
```
- **Fréquence** : `Every hour` | **Étendue** : `All devices`.
- **Actions automatisées** : `Collect investigation package` + `Mark user as compromised` (`InitiatingProcessAccountObjectId`).

### Corrélation connexions réseau sortantes suspectes
```kql
DeviceNetworkEvents
| where InitiatingProcessFileName in~ ("powershell.exe", "notepad.exe")
| project Timestamp, DeviceName, InitiatingProcessFileName, RemoteIP, RemoteUrl, RemotePort
```

## 4. Indicateurs personnalisés (IOC) & Confinement
1. **Blocage IP malveillante** : *Settings > Endpoints > Indicators > IP addresses* → `Block execution`, sévérité `High`, catégorie `Execution`, étendue organisationnelle.
2. **Réponse en direct (Live Response)** : `connections` pour lister les sessions réseau actives avant isolation.
3. **Paquet d'investigation & Isolation** : `Collect investigation package` (extraction `Summary.csv`), puis `Isolate device` pour confinement immédiat tout en conservant le canal Defender.
