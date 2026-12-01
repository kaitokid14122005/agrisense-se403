<#
.SYNOPSIS
    Kịch bản kiểm thử ngoại tuyến (Offline Resilience & Store-and-Forward) cho môi trường Windows PowerShell.
    Tương đương với lệnh `make demo-offline-full` trên Linux/WSL2.
.PARAMETER Duration
    Thời gian ngắt kết nối mạng giả lập (giây). Mặc định: 300 giây (5 phút).
.PARAMETER Sensors
    Số lượng cảm biến mô phỏng. Mặc định: 50 cảm biến.
.EXAMPLE
    .\scripts\demo_offline.ps1 -Duration 300 -Sensors 50
#>
param (
    [int]$Duration = 300,
    [int]$Sensors = 50
)

$PSScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Definition
$PrototypeRoot = Split-Path -Parent $PSScriptRoot

Write-Host "=======================================================================" -ForegroundColor Cyan
Write-Host " [AgriSense] Chạy Demo Khả Năng Ngoại Tuyến (Offline Resilience Demo)" -ForegroundColor Green
Write-Host " - Thời gian ngắt mạng: $Duration giây" -ForegroundColor Yellow
Write-Host " - Số lượng cảm biến:  $Sensors" -ForegroundColor Yellow
Write-Host "=======================================================================" -ForegroundColor Cyan

Set-Location $PrototypeRoot
python scripts/demo_offline.py --duration $Duration --sensors $Sensors
