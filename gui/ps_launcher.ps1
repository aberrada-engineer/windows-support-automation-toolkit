﻿#Requires -Version 5.1
Set-StrictMode -Version Latest

$scriptPath = $env:ESN_GUI_SCRIPT
$paramsJson = $env:ESN_GUI_PARAMS_JSON
if ([string]::IsNullOrWhiteSpace($scriptPath) -or -not (Test-Path -LiteralPath $scriptPath -PathType Leaf)) {
    throw "Script cible introuvable : $scriptPath"
}

$splat = @{}
if (-not [string]::IsNullOrWhiteSpace($paramsJson)) {
    $parsed = $paramsJson | ConvertFrom-Json
    foreach ($prop in $parsed.PSObject.Properties) {
        $splat[$prop.Name] = $prop.Value
    }
}

& $scriptPath @splat
