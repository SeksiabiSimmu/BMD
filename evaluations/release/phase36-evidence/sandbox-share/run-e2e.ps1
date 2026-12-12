# BMD Phase 37 (DRAFT - not yet executed) Windows Sandbox E2E driver.
# Runs INSIDE Sandbox via LogonCommand (see ..\bmd-sandbox.wsb).
# Mapped: C:\BMD = host dist-rc (read-only, verified release artifacts)
#         C:\Evidence = host evaluations/release/phase36-evidence (writable)
# The installer supports /VERYSILENT (launcher_core.c) -> Setup.ps1 -Mode Silent
# -> installer_core --registry winreg (REAL registry, unlike the test suite).

$ErrorActionPreference = 'Continue'
$LogDir = 'C:\Evidence\sandbox-share\logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$Transcript = Join-Path $LogDir "sandbox-e2e-$Stamp.log"
Start-Transcript -Path $Transcript -Append

function Step([string]$Name) { Write-Output "`n===== $Name =====" }

Step "Environment"
(Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber | Format-List | Out-String) | Write-Output
Write-Output ("Sandbox user: " + $env:USERNAME + "  Computer: " + $env:COMPUTERNAME)
Write-Output ("Extensions/native-host pre-state (expect none):")
reg query "HKCU\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts" 2>&1 | Write-Output
reg query "HKCU\Software\Google\Chrome\NativeMessagingHosts" 2>&1 | Write-Output

Step "Artifact hash verification (mapped C:\BMD)"
$Expected = @{
  'BraveMusicDownloader-Setup.exe'            = '2967562eb212bb1f65b9cbde06667b902693866f77030937bfaab903b10b1db3'
  'BraveMusicDownloader-Setup-offline.exe'    = '922496f8a759ba21adf1f8931c80800b061e4d029534cdcf0819914f605a359b'
  'BraveMusicDownloader-extension-2.7.1.zip'  = '325a47f8f304c67790b1895c1b603a8c779525b17e4494ac9db55f46af990de5'
  'Application.zip'                           = 'ba06a454c10fddb56b59a4968b85735bf6578a45d0b5d3ac2603f4cae7c4e385'
  'Setup.ps1'                                 = 'bf74236b481e7b0f2b65ee0dc28ab183f964dda1085d995e340577308222149f'
}
foreach ($name in $Expected.Keys) {
    $p = Join-Path 'C:\BMD' $name
    $h = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower()
    Write-Output ("{0} match={1} {2}" -f $name, ($h -eq $Expected[$name]), $h)
}

Step "SELFTEST online + offline"
& 'C:\BMD\BraveMusicDownloader-Setup.exe' //SELFTEST
Write-Output ("online SELFTEST exit: " + $LASTEXITCODE)
& 'C:\BMD\BraveMusicDownloader-Setup-offline.exe' //SELFTEST
Write-Output ("offline SELFTEST exit: " + $LASTEXITCODE)

Step "ONLINE installer E2E (/VERYSILENT, real network)"
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$p = Start-Process 'C:\BMD\BraveMusicDownloader-Setup.exe' -ArgumentList '/VERYSILENT' -Wait -PassThru
$sw.Stop()
Write-Output ("exit code: " + $p.ExitCode + "  duration_s: " + [math]::Round($sw.Elapsed.TotalSeconds,1))

Step "Post-install filesystem + registry assertions"
$InstallRoot = Join-Path $env:LOCALAPPDATA 'BraveMusicDownloader'
Write-Output ("InstallRoot exists: " + (Test-Path $InstallRoot) + "  ($InstallRoot)")
if (Test-Path $InstallRoot) {
    Get-ChildItem $InstallRoot -Recurse -File -ErrorAction SilentlyContinue |
      Select-Object -First 200 FullName, Length | Format-Table -AutoSize | Out-String | Write-Output
    foreach ($rel in @('tools\licenses\FFmpeg-LICENSE.txt','tools\licenses\FFmpeg-README.txt','tools\ffmpeg.exe')) {
        Write-Output ("{0} exists={1}" -f $rel, (Test-Path (Join-Path $InstallRoot $rel)))
    }
}
Write-Output "--- HKCU Brave NativeMessagingHosts ---"
reg query "HKCU\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.brave.musicdownloader" /s 2>&1 | Write-Output
Write-Output "--- HKCU Chrome NativeMessagingHosts ---"
reg query "HKCU\Software\Google\Chrome\NativeMessagingHosts\com.brave.musicdownloader" /s 2>&1 | Write-Output
# Registry exports for evidence
reg export "HKCU\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts" (Join-Path $LogDir "hkcu-brave-nativehosts-$Stamp.reg") /y 2>&1 | Write-Output

Step "Screenshot (best effort)"
try {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $b = [System.Windows.Forms.SystemInformation]::VirtualScreen
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($b.X, $b.Y, 0, 0, $bmp.Size)
    $bmp.Save((Join-Path $LogDir "sandbox-$Stamp.png"))
    Write-Output "screenshot saved"
} catch { Write-Output ("screenshot failed: " + $_.Exception.Message) }

Step "TODO Phase 37 (scripted next)"
Write-Output "1. Brave standalone install (silent) inside Sandbox; load extension ZIP unpacked WITH production key; verify ID == lliokngbogdlnnjffdfgdjabpmjpobab."
Write-Output "2. Playwright inside Sandbox (portable Node download) for popup/native E2E, or manual GUI pass with screenshots."
Write-Output "3. Offline run: relaunch Sandbox with <Networking>Disable</Networking> and run offline exe /VERYSILENT."
Write-Output "4. 2.7.0 -> 2.7.1 upgrade + uninstall matrix (see PHASE-36-REPORT.md SS17 runbook)."

Stop-Transcript
