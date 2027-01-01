$ErrorActionPreference='SilentlyContinue'
# AibotOps 安全中心 Windows 探针（P1 入侵面 H4-H14）— 全只读，分节输出
# 由 sec_engine 每轮下发执行（WinRM run_ps / SSH SFTP落盘 -File），不装 agent。
# 占位符：__WIN__=4625回看分钟 __LB8__=4624回看分钟 __LB3__=灭迹/杀软/进程回看分钟
# 注意：PS5.1 SSH 控制台输出为 GBK；WinRM run_ps 为 UTF-8（引擎侧按通道解码）
Write-Output '##EVT##'
$st=(Get-Date).AddMinutes(-__WIN__)
try { Get-WinEvent -FilterHashtable @{LogName='Security';Id=4625;StartTime=$st} -MaxEvents 400 -ErrorAction Stop | ForEach-Object { try { $x=[xml]$_.ToXml(); $ip=''; $acct=''; $lt=''; foreach ($dd in $x.Event.EventData.Data) { if ($dd.Name -eq 'IpAddress') {$ip=$dd.'#text'}; if ($dd.Name -eq 'TargetUserName') {$acct=$dd.'#text'}; if ($dd.Name -eq 'LogonType') {$lt=$dd.'#text'} }; Write-Output ($ip + '|' + $acct + '|' + $lt) } catch { } } } catch { Write-Output ('ERR|' + $_.Exception.Message.Substring(0,[math]::Min(80,$_.Exception.Message.Length))) }
Write-Output '##IPSEC##'
try {
  $enc=[System.Text.Encoding]::GetEncoding(936)
  $psi=New-Object System.Diagnostics.ProcessStartInfo
  $psi.FileName='netsh.exe';$psi.Arguments='ipsec static show filterlist name=deny level=verbose'
  $psi.RedirectStandardOutput=$true;$psi.UseShellExecute=$false;$psi.StandardOutputEncoding=$enc
  $pr=[System.Diagnostics.Process]::Start($psi)
  $fltxt=$pr.StandardOutput.ReadToEnd();$pr.WaitForExit()
  if($pr.ExitCode -eq 0){
    $ipset=@{}
    foreach($mm in [regex]::Matches($fltxt,'\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b')){
      $v=$mm.Groups[1].Value
      # 子网掩码识别：32位取反后低位全1即为连续掩码(覆盖/25等非整字节掩码)，防掩码误入封禁IP集（有意偏离源secmon）
      $oct=$v.Split('.')
      $iv=([uint64]$oct[0] -shl 24) -bor ([uint64]$oct[1] -shl 16) -bor ([uint64]$oct[2] -shl 8) -bor [uint64]$oct[3]
      $inv=4294967295 - $iv
      if(($inv -band ($inv+1)) -eq 0){continue}
      if($v -like '0.*'){continue}
      $ipset[$v]=1
    }
    foreach($k in $ipset.Keys){Write-Output $k}
    Write-Output 'IPSEC-OK'
  }
} catch { }
Write-Output '##BAN##'
Get-Content C:\Windows\Temp\autoban.log -Tail 30 -ErrorAction SilentlyContinue | ForEach-Object { Write-Output $_ }
Write-Output '##LOGON##'
$st8=(Get-Date).AddMinutes(-__LB8__)
try { Get-WinEvent -FilterHashtable @{LogName='Security';Id=4624;StartTime=$st8} -MaxEvents 300 -ErrorAction Stop | ForEach-Object { try { $x=[xml]$_.ToXml(); $ip=''; $acct=''; $lt=''; $t=$_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss'); foreach ($dd in $x.Event.EventData.Data) { if ($dd.Name -eq 'IpAddress') {$ip=$dd.'#text'}; if ($dd.Name -eq 'TargetUserName') {$acct=$dd.'#text'}; if ($dd.Name -eq 'LogonType') {$lt=$dd.'#text'} }; if ($lt -eq '10' -or ($lt -eq '3' -and $ip -match '^\d+\.\d+\.\d+\.\d+$')) { Write-Output ($t + '|' + $ip + '|' + $acct + '|' + $lt) } } catch { } } } catch { }
Write-Output '##USER##'
try { Get-LocalUser | ForEach-Object { Write-Output ($_.Name + '|' + $_.Enabled) } } catch { Write-Output 'USERERR|Get-LocalUser unavailable' }
Write-Output '##ADM##'
try { Get-LocalGroupMember -Group 'Administrators' | ForEach-Object { Write-Output ($_.Name + '|' + $_.ObjectClass) } } catch { }
try { Get-LocalGroupMember -Group 'Remote Desktop Users' | ForEach-Object { Write-Output ('RDP:' + $_.Name + '|' + $_.ObjectClass) } } catch { }
Write-Output '##TASK##'
try { Get-ScheduledTask | ForEach-Object { $a=($_.Actions | ForEach-Object { $_.Execute + ' ' + $_.Arguments }) -join ';'; Write-Output ($_.TaskPath + $_.TaskName + '|' + $_.State + '|' + $a) } } catch { }
Write-Output '##NET##'
try {
  $pn=@{}; Get-Process -ErrorAction SilentlyContinue | ForEach-Object { $pn[[int]$_.Id]=$_.ProcessName }
  Get-NetTCPConnection -State Listen -ErrorAction Stop | ForEach-Object { Write-Output ('LISTEN|' + $_.LocalAddress + '|' + $_.LocalPort + '|' + $_.OwningProcess + '|' + $pn[[int]$_.OwningProcess]) }
  Get-NetTCPConnection -State Established -ErrorAction Stop | ForEach-Object { if ($_.LocalPort -ge 49152) { Write-Output ('CONN|' + $_.RemoteAddress + '|' + $_.RemotePort + '|' + $_.OwningProcess + '|' + $pn[[int]$_.OwningProcess]) } }
  Write-Output 'NET-OK'
} catch { Write-Output ('NETERR|' + $_.Exception.Message.Substring(0,[math]::Min(60,$_.Exception.Message.Length))) }
Write-Output '##CLEAN##'
$stC=(Get-Date).AddMinutes(-__LB3__)
try { Get-WinEvent -FilterHashtable @{LogName='Security';Id=1102;StartTime=$stC} -MaxEvents 20 -ErrorAction Stop | ForEach-Object { Write-Output ('1102|' + $_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss') + '|Security') } } catch { }
try { Get-WinEvent -FilterHashtable @{LogName='System';Id=104;StartTime=$stC} -MaxEvents 20 -ErrorAction Stop | ForEach-Object { $m=$_.Message.Replace([string][char]13,' ').Replace([string][char]10,' '); if ($m.Length -gt 100) { $m=$m.Substring(0,100) }; Write-Output ('104|' + $_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss') + '|' + $m) } } catch { }
try { Get-WinEvent -FilterHashtable @{LogName='Security';Id=4719;StartTime=$stC} -MaxEvents 50 -ErrorAction Stop | ForEach-Object { try { $x=[xml]$_.ToXml(); $acct=''; $chg=''; foreach ($dd in $x.Event.EventData.Data) { if ($dd.Name -eq 'SubjectUserName') {$acct=$dd.'#text'}; if ($dd.Name -eq 'AuditPolicyChanges') {$chg=$dd.'#text'} }; Write-Output ('4719|' + $_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss') + '|' + $acct + '|' + $chg) } catch { } } } catch { }
Write-Output 'CLEAN-OK'
Write-Output '##GUARD##'
try { $s = Get-MpComputerStatus -ErrorAction Stop; Write-Output ('MP|' + $s.RealTimeProtectionEnabled + '|' + $s.AntivirusEnabled + '|' + $s.AntispywareEnabled + '|' + $s.AntivirusSignatureAge) } catch { Write-Output 'MPERR' }
try { Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction Stop | ForEach-Object { Write-Output ('AVP|' + $_.displayName + '|' + $_.productState) } } catch { }
$stG = (Get-Date).AddMinutes(-__LB3__)
try { Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Windows Defender/Operational';Id=1116,1117;StartTime=$stG} -MaxEvents 20 -ErrorAction Stop | ForEach-Object { try { $x=[xml]$_.ToXml(); $tn=''; $fn=''; foreach ($dd in $x.Event.EventData.Data) { if ($dd.Name -eq 'Threat Name') {$tn=$dd.'#text'}; if ($dd.Name -eq 'Path') {$fn=$dd.'#text'} }; $ln=($tn + ' ' + $fn).Replace('|',' '); if ($ln.Length -gt 120) { $ln=$ln.Substring(0,120) }; Write-Output ('DEVT|' + $_.Id + '|' + $_.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss') + '|' + $ln) } catch { } } } catch { }
Write-Output 'GUARD-OK'
Write-Output '##PERSIST##'
try { $h = Get-Content "$env:windir\System32\drivers\etc\hosts" -ErrorAction Stop | Where-Object { $_ -notmatch '^\s*#' -and $_.Trim() }; Write-Output ('HOSTS|' + ($h -join ';')) } catch { }
foreach ($rk in @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run','HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run')) {
  try { $k = Get-ItemProperty -Path $rk -ErrorAction Stop; $k.PSObject.Properties | Where-Object { $_.Name -notmatch '^PS' } | ForEach-Object { $v = [string]$_.Value; if ($v.Length -gt 160) { $v = $v.Substring(0,160) }; $v = $v.Replace('|',' '); Write-Output ('RUN|' + $rk + '|' + $_.Name + '|' + $v) } } catch { }
}
Write-Output 'PERSIST-OK'
Write-Output '##PROC##'
try {
  $stP=(Get-Date).AddMinutes(-__LB3__)
  $evP=@(Get-WinEvent -FilterHashtable @{LogName='Security';Id=4688;StartTime=$stP} -MaxEvents 800 -ErrorAction Stop)
  foreach ($e in $evP) {
    try {
    $x=[xml]$e.ToXml(); $np=''; $pp=''; $cl=''; $su=''
    foreach ($dd in $x.Event.EventData.Data) { if ($dd.Name -eq 'NewProcessName') {$np=$dd.'#text'}; if ($dd.Name -eq 'ParentProcessName') {$pp=$dd.'#text'}; if ($dd.Name -eq 'CommandLine') {$cl=$dd.'#text'}; if ($dd.Name -eq 'SubjectUserName') {$su=$dd.'#text'} }
    $cl=$cl.Replace([string][char]13,' ').Replace([string][char]10,' ').Replace('|',' ')
    if ($cl.Length -gt 200) { $cl=$cl.Substring(0,200) }
    Write-Output ('P4688|' + $e.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss') + '|' + $np + '|' + $pp + '|' + $su + '|' + $cl)
    } catch {}
  }
  Write-Output ('PROC-OK|' + $evP.Count)
} catch { Write-Output ('PROCERR|' + $_.Exception.Message.Substring(0,[math]::Min(60,$_.Exception.Message.Length))) }
Write-Output '##DONE##'
