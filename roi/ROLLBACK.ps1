# ROLLBACK - undo the "consolidate ROI algorithm into roi/" cleanup.
#
# What that change did:
#   1. Added the roi/ directory (algorithm + selftest + repro + README).
#   2. Deleted tools/roi_algorithm.py (stale duplicate superseded by roi/roi_algorithm.py).
# This script rolls back step 2 only (restores the deleted file). Step 1 is pure addition;
# to revert everything, delete the whole roi/ directory (see the note at the end).
#
# NOTE: ASCII-only on purpose. Windows PowerShell 5.1 decodes BOM-less files as the
# system ANSI codepage (GBK here), which corrupts non-ASCII string literals and can
# swallow a closing quote into a parser error. Keep this file ASCII.
#
# Usage:
#   powershell -File roi/ROLLBACK.ps1
#   powershell -File roi/ROLLBACK.ps1 -Verify

param([switch]$Verify)

$ErrorActionPreference = 'Stop'
$roiDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$root     = Split-Path -Parent $roiDir
$backup   = Join-Path $roiDir '_rollback/tools_roi_algorithm.py.orig'
$target   = Join-Path $root   'tools/roi_algorithm.py'
$expected = '7E0F1A513E9DD424C0EFC011AA18DADB37D3BDFE877C9ECB2EE6432222723BDD'

if (-not (Test-Path $backup)) { throw "Backup missing: $backup" }

if (Test-Path $target) {
    Write-Host "Target already exists; saving it to $target.pre-rollback first"
    Copy-Item $target "$target.pre-rollback" -Force
}

Copy-Item $backup $target -Force
Write-Host "Restored: $target"

if ($Verify) {
    $h = (Get-FileHash $target -Algorithm SHA256).Hash
    Write-Host "SHA256 = $h"
    if ($h -eq $expected) {
        Write-Host "VERIFY OK: matches the original copy"
    } else {
        Write-Host "VERIFY FAILED: expected $expected"
        exit 1
    }
}

# Full revert (also removes the added directory):
#   Remove-Item -Recurse -Force (Join-Path (Split-Path -Parent $roiDir) 'roi')
