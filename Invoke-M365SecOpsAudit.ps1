#Requires -Version 5.1
<#
.SYNOPSIS
    Invoke-M365SecOpsAudit v1.0 - Audit Microsoft 365 / Entra ID & Écosystème SecOps GitHub.
.DESCRIPTION
    Volet A : Contrôle M365 / Entra ID (mode -Simulate pour démo, ou lecture réelle Graph/dsregcmd sans faux vert).
    Volet B : Détection et exécution optionnelle en lecture seule des outils SecOps (Maester, ScubaGear,
              Microsoft365DSC, HardeningKitty, PingCastle).
    Sorties : Rapport HTML autonome + télémétrie JSONL SIEM (compatible Wazuh).
#>
[CmdletBinding()]
param(
    [switch]$Simulate,
    [string]$OutputPath = "",
    [switch]$RunExternalTools,
    [switch]$OpenReport
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$coreModule = Join-Path $PSScriptRoot "Core\ESN-Core.psm1"
if (Test-Path -LiteralPath $coreModule) {
    Import-Module $coreModule -Force -ErrorAction SilentlyContinue
}
$outputSchema = Join-Path $PSScriptRoot "Core\ESN-OutputSchema.ps1"
if (Test-Path -LiteralPath $outputSchema) {
    . $outputSchema
}

function Resolve-ReportDir {
    param([string]$Requested)
    if (-not [string]::IsNullOrWhiteSpace($Requested)) {
        return $Requested
    }
    if (Get-Command Get-ESNReportRoot -ErrorAction SilentlyContinue) {
        return (Join-Path (Get-ESNReportRoot) "Reports\M365SecOps")
    }
    $root = if ($env:ESN_TOOLKIT_ROOT) { $env:ESN_TOOLKIT_ROOT } else { Join-Path $env:USERPROFILE "Documents\ESN-Toolkit" }
    return (Join-Path $root "Reports\M365SecOps")
}

function Test-TcpEndpoint {
    param([string]$TargetHost, [int]$Port = 443, [int]$TimeoutMs = 1500)
    $tcp = $null
    try {
        $tcp = [System.Net.Sockets.TcpClient]::new()
        $ar = $tcp.BeginConnect($TargetHost, $Port, $null, $null)
        $ok = $ar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)
        if ($ok -and $tcp.Connected) {
            $tcp.EndConnect($ar)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        if ($null -ne $tcp) { $tcp.Dispose() }
    }
}

$reportDir = Resolve-ReportDir -Requested $OutputPath
if (-not (Test-Path -LiteralPath $reportDir)) {
    New-Item -ItemType Directory -Path $reportDir -Force | Out-Null
}
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$htmlReport = Join-Path $reportDir "M365-SecOps-Audit-$stamp.html"
$siemLog = Join-Path $reportDir "M365-SecOps-SIEM.jsonl"
$hostLabel = if ($env:COMPUTERNAME) { $env:COMPUTERNAME } else { "LOCAL" }

$tenantChecks = [System.Collections.Generic.List[PSCustomObject]]::new()
$toolChecks = [System.Collections.Generic.List[PSCustomObject]]::new()

Write-Host "==========================================================================" -ForegroundColor Cyan
Write-Host "   AUDIT M365 / ENTRA ID & ECOSYSTEME SECOPS — ESN-TOOLKIT" -ForegroundColor White
Write-Host "   Hote : $hostLabel | Mode : $(if ($Simulate) { 'SIMULATION' } else { 'REEL (lecture seule)' })" -ForegroundColor Gray
Write-Host "==========================================================================" -ForegroundColor Cyan

# Volet A : Audit M365 / Entra ID
if ($Simulate) {
    $simItems = @(
        @{ Check = "MFA Administrateurs"; Status = "CONFORME"; Detail = "100 % des comptes privilégies protégés par MFA (Simulé)" },
        @{ Check = "Legacy Auth bloqué"; Status = "CONFORME"; Detail = "Protocoles hérités SMTP/IMAP/POP bloqués (Simulé)" },
        @{ Check = "Accès Conditionnel"; Status = "WARN"; Detail = "1 exclusion temporaire détectée sur CA-02 (Simulé)" },
        @{ Check = "Global Admins <= 5"; Status = "CONFORME"; Detail = "3 comptes Global Admin actifs (Simulé)" },
        @{ Check = "Partage externe SharePoint"; Status = "WARN"; Detail = "Liens anonymes autorisés sur 2 sites (Simulé)" },
        @{ Check = "Conformité Intune / Defender"; Status = "CONFORME"; Detail = "95 % du parc conforme au baseline XDR (Simulé)" }
    )
    foreach ($item in $simItems) {
        $tenantChecks.Add([PSCustomObject]$item)
        Write-Host " [$($item.Status)] $($item.Check) — $($item.Detail)" -ForegroundColor Cyan
    }
} else {
    $dsReg = if (Get-Command dsregcmd.exe -ErrorAction SilentlyContinue) { (dsregcmd.exe /status 2>&1 | Out-String) } else { "" }
    $joined = ($dsReg -match "AzureAdJoined\s*:\s*YES") -or ($dsReg -match "DomainJoined\s*:\s*YES")
    $tenantChecks.Add([PSCustomObject]@{
        Check  = "Jonction locale Entra ID / AD"
        Status = if ($joined) { "CONFORME" } else { "INFO" }
        Detail = if ($joined) { "Poste joint Entra ID ou domaine AD" } else { "Poste autonome (Workgroup)" }
    })

    $graphReachable = Test-TcpEndpoint -TargetHost "graph.microsoft.com" -Port 443 -TimeoutMs 1500
    $tenantChecks.Add([PSCustomObject]@{
        Check  = "Connectivité TCP graph.microsoft.com:443"
        Status = if ($graphReachable) { "CONFORME" } else { "WARN" }
        Detail = if ($graphReachable) { "Endpoint Microsoft Graph joignable" } else { "Timeout vers graph.microsoft.com:443" }
    })

    $mgCtx = $null
    if (Get-Module -ListAvailable -Name "Microsoft.Graph.Authentication") {
        try {
            $mgCtx = Get-MgContext -ErrorAction Stop
        } catch {
            $mgCtx = $null
        }
    }

    if ($null -ne $mgCtx -and $mgCtx.PSObject.Properties['TenantId'] -and $mgCtx.TenantId) {
        $scopesTxt = if ($mgCtx.PSObject.Properties['Scopes']) { ($mgCtx.Scopes -join ", ") } else { "N/A" }
        $tenantChecks.Add([PSCustomObject]@{
            Check  = "Session Microsoft Graph active"
            Status = "CONFORME"
            Detail = "TenantId : $($mgCtx.TenantId) | Scopes : $scopesTxt"
        })
    } else {
        foreach ($lbl in @("MFA Administrateurs", "Legacy Auth bloqué", "Accès Conditionnel", "Global Admins <= 5", "Partage externe SharePoint", "Conformité Intune / Defender")) {
            $tenantChecks.Add([PSCustomObject]@{
                Check  = $lbl
                Status = "SKIP"
                Detail = "Non connecté à Microsoft Graph — exécuter Connect-MgGraph"
            })
        }
    }
    foreach ($c in $tenantChecks) {
        $col = switch ($c.Status) { "CONFORME" { "Green" } "WARN" { "Yellow" } "SKIP" { "Gray" } default { "Cyan" } }
        Write-Host " [$($c.Status)] $($c.Check) — $($c.Detail)" -ForegroundColor $col
    }
}

# Volet B : Écosystème SecOps GitHub
$externalCatalog = @(
    @{ Name = "Maester"; Type = "module"; Install = "Install-Module Maester -Scope CurrentUser"; Url = "https://github.com/maester365/maester" },
    @{ Name = "ScubaGear"; Type = "module"; Install = "Install-Module ScubaGear -Scope CurrentUser"; Url = "https://github.com/cisagov/ScubaGear" },
    @{ Name = "Microsoft365DSC"; Type = "module"; Install = "Install-Module Microsoft365DSC -Scope CurrentUser"; Url = "https://github.com/Microsoft365DSC/Microsoft365DSC" },
    @{ Name = "HardeningKitty"; Type = "module"; Install = "Install-Module HardeningKitty -Scope CurrentUser"; Url = "https://github.com/scipag/HardeningKitty" },
    @{ Name = "PingCastle"; Type = "exe"; Install = "Déposer PingCastle.exe dans C:\Tools\PingCastle\"; Url = "https://github.com/netwrix/pingcastle" }
)

foreach ($tool in $externalCatalog) {
    $installed = $false
    if ($tool.Type -eq "module") {
        $installed = $null -ne (Get-Module -ListAvailable -Name $tool.Name | Select-Object -First 1)
    } else {
        $cmd = Get-Command "PingCastle.exe" -ErrorAction SilentlyContinue
        $installed = ($null -ne $cmd) -or (Test-Path -LiteralPath "C:\Tools\PingCastle\PingCastle.exe")
    }

    $status = if ($installed) { "INSTALLE" } else { "SKIP" }
    $detail = if ($installed) { "Disponible localement" } else { "$($tool.Install) | $($tool.Url)" }

    if ($installed -and $RunExternalTools -and -not $Simulate) {
        if ($tool.Name -eq "HardeningKitty" -and (Get-Command Invoke-HardeningKitty -ErrorAction SilentlyContinue)) {
            try {
                Invoke-HardeningKitty -Mode Audit -Report -ErrorAction Stop | Out-Null
                $detail = "Exécuté (Audit lecture seule)"
            } catch {
                $status = "WARN"
                $detail = "Erreur exécution HardeningKitty : $($_.Exception.Message)"
            }
        } elseif ($tool.Name -eq "Maester" -and (Get-Command Invoke-Maester -ErrorAction SilentlyContinue)) {
            try {
                Invoke-Maester -OutputFolder $reportDir -ErrorAction Stop | Out-Null
                $detail = "Exécuté (Rapport Maester généré)"
            } catch {
                $status = "WARN"
                $detail = "Erreur exécution Maester : $($_.Exception.Message)"
            }
        }
    }

    $toolChecks.Add([PSCustomObject]@{
        Tool   = $tool.Name
        Status = $status
        Detail = $detail
        Url    = $tool.Url
    })
    Write-Host " [$status] $($tool.Name) — $detail" -ForegroundColor $(if ($installed) { "Green" } else { "Gray" })
}

# Génération HTML (encodage strict anti-XSS)
$tenantRows = ($tenantChecks | ForEach-Object {
    $cls = switch ($_.Status) { "CONFORME" { "ok" } "WARN" { "warn" } "SKIP" { "skip" } default { "info" } }
    "<tr><td><strong>$([System.Net.WebUtility]::HtmlEncode([string]$_.Check))</strong></td><td class='$cls'>$([System.Net.WebUtility]::HtmlEncode([string]$_.Status))</td><td>$([System.Net.WebUtility]::HtmlEncode([string]$_.Detail))</td></tr>"
}) -join "`n"

$toolRows = ($toolChecks | ForEach-Object {
    $cls = if ($_.Status -eq "INSTALLE") { "ok" } elseif ($_.Status -eq "WARN") { "warn" } else { "skip" }
    $encUrl = [System.Net.WebUtility]::HtmlEncode([string]$_.Url)
    "<tr><td><strong>$([System.Net.WebUtility]::HtmlEncode([string]$_.Tool))</strong></td><td class='$cls'>$([System.Net.WebUtility]::HtmlEncode([string]$_.Status))</td><td>$([System.Net.WebUtility]::HtmlEncode([string]$_.Detail))</td><td><a href='$encUrl'>$encUrl</a></td></tr>"
}) -join "`n"

$encHost = [System.Net.WebUtility]::HtmlEncode([string]$hostLabel)
$modeLabel = if ($Simulate) { "Simulation (démo)" } else { "Réel (lecture seule)" }
$html = @"
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<title>Audit M365 / Entra ID &amp; SecOps — $encHost</title>
<style>
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #0d1117; color: #e6edf3; padding: 28px; margin: 0; }
  .wrap { max-width: 1050px; margin: auto; background: #161b22; border: 1px solid #30363d; border-radius: 10px; padding: 28px; }
  h1 { color: #00d4ff; margin: 0 0 6px 0; font-size: 22px; }
  h2 { color: #79c0ff; font-size: 16px; margin-top: 24px; }
  .meta { color: #8b949e; font-size: 13px; margin-bottom: 18px; }
  table { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 13px; }
  th, td { border: 1px solid #30363d; padding: 9px 12px; text-align: left; }
  th { background: #21262d; color: #c9d1d9; }
  .ok { color: #3fb950; font-weight: bold; }
  .warn { color: #d29922; font-weight: bold; }
  .skip { color: #8b949e; font-weight: bold; }
  .info { color: #58a6ff; font-weight: bold; }
  a { color: #58a6ff; text-decoration: none; }
</style>
</head>
<body>
<div class="wrap">
  <h1>Audit M365 / Entra ID &amp; Écosystème SecOps GitHub</h1>
  <div class="meta">Hôte : <strong>$encHost</strong> • Mode : <strong>$modeLabel</strong> • Date : $(Get-Date -Format 'dd/MM/yyyy HH:mm')</div>
  <h2>Volet A — Contrôles M365 / Entra ID</h2>
  <table><thead><tr><th>Contrôle</th><th>Statut</th><th>Détail</th></tr></thead><tbody>$tenantRows</tbody></table>
  <h2>Volet B — Outils SecOps GitHub détectés</h2>
  <table><thead><tr><th>Outil</th><th>Statut</th><th>Détail / Installation</th><th>Dépôt</th></tr></thead><tbody>$toolRows</tbody></table>
</div>
</body>
</html>
"@
Set-Content -Path $htmlReport -Value $html -Encoding UTF8

# Télémétrie JSONL SIEM (compatible Wazuh)
$installedCount = @($toolChecks | Where-Object { $_.Status -eq "INSTALLE" }).Count
$skipCount = @($tenantChecks | Where-Object { $_.Status -eq "SKIP" }).Count
$evt = [ordered]@{
    schema_version = "1.0"
    timestamp      = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    host           = $hostLabel
    script         = "Invoke-M365SecOpsAudit.ps1"
    category       = "M365SecOpsAudit"
    severity       = "INFO"
    simulated      = [bool]$Simulate
    tools_found    = $installedCount
    tenant_skipped = $skipCount
    html_report    = $htmlReport
} | ConvertTo-Json -Compress
Add-Content -Path $siemLog -Value $evt -Encoding UTF8

Write-Host "[+] Rapport HTML : $htmlReport" -ForegroundColor Green
Write-Host "[+] Log SIEM     : $siemLog" -ForegroundColor Green

if ($OpenReport -and (Test-Path -LiteralPath $htmlReport)) {
    Start-Process $htmlReport
}

return [PSCustomObject]@{
    HostName       = $hostLabel
    Simulated      = [bool]$Simulate
    TenantChecks   = $tenantChecks
    ToolChecks     = $toolChecks
    InstalledTools = $installedCount
    HtmlReport     = $htmlReport
    SiemLog        = $siemLog
}
