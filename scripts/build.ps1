<#
.SYNOPSIS
    Builds the application for this computer. Everything made goes in dist\.
.DESCRIPTION
    Python: $env:PYTHON, else the active virtual environment, else python on PATH.
.PARAMETER Deps
    Install what building needs first.
.PARAMETER Check
    Run the tests first.
.PARAMETER Clean
    Remove build\ and dist\ first.
.PARAMETER NoArchive
    Leave out the archive and its checksum.
.PARAMETER Install
    And install it, in %LOCALAPPDATA%\Programs or the folder given to -Prefix.
#>
[CmdletBinding()]
param([switch]$Deps, [switch]$Check, [switch]$Clean, [switch]$NoArchive, [switch]$Install, [string]$Prefix = '')

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if ($env:PYTHON) { $py = $env:PYTHON }
elseif ($env:VIRTUAL_ENV) { $py = Join-Path $env:VIRTUAL_ENV 'Scripts\python.exe' }
else { $py = (Get-Command python -ErrorAction Stop).Source }
$given = @()
if ($Deps) { $given += '--deps' }
if ($Check) { $given += '--check' }
if ($Clean) { $given += '--clean' }
if ($NoArchive) { $given += '--no-archive' }
if ($Install) { $given += '--install' }
if ($Prefix) { $given += @('--prefix', $Prefix) }
& $py (Join-Path $root 'scripts\build.py') @given
exit $LASTEXITCODE
