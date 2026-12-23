# AI Battery를 이 사용자 계정에 설치하거나 지운다 (관리자 권한 필요 없음).
#   powershell -ExecutionPolicy Bypass -File packaging\install.ps1
#   powershell -ExecutionPolicy Bypass -File packaging\install.ps1 -Uninstall
param([string]$Source, [switch]$Uninstall)   # Source: 설치 파일이 앱을 풀어 둔 폴더
$ErrorActionPreference = 'Stop'

$name = 'AI Battery'
$dir = Join-Path $env:LOCALAPPDATA "Programs\$name"
$exe = Join-Path $dir "$name.exe"
$link = Join-Path ([Environment]::GetFolderPath('Programs')) "$name.lnk"
$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$name"
$startup = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run',
           'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run'

function Remove-Files {
    Get-Process -Name $name -ErrorAction SilentlyContinue | Where-Object Path -eq $exe | ForEach-Object {
        Stop-Process -InputObject $_ -Force
        $_.WaitForExit(5000) | Out-Null
    }
    if (Test-Path -LiteralPath $dir) { Remove-Item -LiteralPath $dir -Recurse -Force }
}

if ($Uninstall) {
    Set-Location $env:TEMP   # 지울 폴더 안에서 실행됐어도 지울 수 있게
    Remove-Files
    foreach ($key in $startup) { Remove-ItemProperty -Path $key -Name $name -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }
    if (Test-Path $uninstallKey) { Remove-Item $uninstallKey }
    Write-Host "$name 을(를) 지웠어요. 설정과 기록(~\.claude\ai-battery*)은 남겨 뒀어요."
    return
}

$built = if ($Source) { $Source } else { Join-Path (Split-Path $PSScriptRoot) "dist\$name" }
if (-not (Test-Path -LiteralPath "$built\$name.exe")) { throw "먼저 packaging\build.py로 빌드하세요: $built" }

Remove-Files
New-Item -ItemType Directory -Force (Split-Path $dir) | Out-Null
Copy-Item -LiteralPath $built -Destination $dir -Recurse
Copy-Item -LiteralPath $PSCommandPath -Destination "$dir\install.ps1"

$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$s.TargetPath = $exe
$s.WorkingDirectory = $dir
$s.Description = 'Gemini와 Claude의 남은 사용량 위젯'
$s.Save()

# 로그인할 때 켜지게. ai_battery\autostart.py의 set(True)와 같은 값을 쓴다 (트레이 메뉴에서 끌 수 있다)
$run, $approved = $startup
Remove-ItemProperty -Path $approved -Name $name -ErrorAction SilentlyContinue   # 작업 관리자에서 꺼 둔 표시가 남으면 안 켜진다
if (-not (Test-Path $run)) { New-Item $run -Force | Out-Null }
Set-ItemProperty $run $name "`"$exe`" --autostart"

# Windows 설정 > 앱 > 설치된 앱에 나오고 거기서 지울 수 있게
New-Item $uninstallKey -Force | Out-Null
$version = (Get-Item -LiteralPath $exe).VersionInfo.ProductVersion
$size = [int]((Get-ChildItem -LiteralPath $dir -Recurse -File | Measure-Object Length -Sum).Sum / 1KB)
$ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
Set-ItemProperty $uninstallKey DisplayName $name
Set-ItemProperty $uninstallKey DisplayVersion $version
Set-ItemProperty $uninstallKey DisplayIcon $exe
Set-ItemProperty $uninstallKey InstallLocation $dir
Set-ItemProperty $uninstallKey UninstallString "`"$ps`" -NoProfile -ExecutionPolicy Bypass -File `"$dir\install.ps1`" -Uninstall"
Set-ItemProperty $uninstallKey EstimatedSize $size -Type DWord
Set-ItemProperty $uninstallKey NoModify 1 -Type DWord
Set-ItemProperty $uninstallKey NoRepair 1 -Type DWord

Write-Host "$name $version 설치 끝: $dir"
Write-Host '시작 메뉴에서 "AI Battery"로 검색해 켜세요. 다음 로그인부터는 저절로 켜져요.'
