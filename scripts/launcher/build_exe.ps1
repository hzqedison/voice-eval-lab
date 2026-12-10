<#
.SYNOPSIS
  Build native Windows GUI launchers:
    - VoiceEvalLab.exe   (Main workstation)
    - VoiceTestWizard.exe (Opens straight into the 4-step beginner Testing Wizard)
  Uses built-in .NET Framework csc.exe so no Visual Studio / extra compiler is needed.
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$csFile = Join-Path $PSScriptRoot "VoiceEvalLabLauncher.cs"
$icoFile = Join-Path $root "assets\voice_eval_lab.ico"

$csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $csc)) {
    $csc = "C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe"
}
if (-not (Test-Path $csc)) {
    throw "csc.exe (.NET Framework 4.x) not found on this machine."
}

function Build-Launcher([string]$exeName, [string]$defineSymbol) {
    $outExe = Join-Path $root $exeName
    $argsList = @(
        "/nologo",
        "/target:winexe",
        "/optimize+",
        "/r:System.Windows.Forms.dll",
        "/out:$outExe"
    )
    if ($defineSymbol) {
        $argsList += "/define:$defineSymbol"
    }
    if (Test-Path $icoFile) {
        $argsList += "/win32icon:$icoFile"
    }
    $argsList += $csFile

    & $csc @argsList
    if ($LASTEXITCODE -ne 0) {
        throw "csc.exe build failed for $exeName with exit code $LASTEXITCODE"
    }
    $lenKb = [math]::Round((Get-Item $outExe).Length / 1KB, 1)
    Write-Host "Built $outExe ($lenKb KB)" -ForegroundColor Green
}

Build-Launcher -exeName "VoiceEvalLab.exe" -defineSymbol ""
Build-Launcher -exeName "VoiceTestWizard.exe" -defineSymbol "WIZARD_ENTRY"
