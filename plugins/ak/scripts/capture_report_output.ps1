param(
  [Parameter(Mandatory = $true)][string]$Database,
  [string]$Backends = "",
  [string]$Pins = "",
  [Parameter(Mandatory = $true)][string]$Report,
  [string]$Data = "",
  [Parameter(Mandatory = $true)][string]$OutDir,
  [Parameter(Mandatory = $true)][string]$Case,
  [Parameter(Mandatory = $true)][string]$Out,
  [Parameter(Mandatory = $true)][string]$PidFile,
  [ValidateSet('keep', 'strip')][string]$Code = 'strip',
  [int]$MaxPages = 50
)
# Prints one report of a DISPOSABLE copy, as its preview button would, and reads the rows its
# RecordSource returns (A115). Called by capture_report_output.py, which makes the copies;
# never point this at an original.
#
# The output is `<Case>.pdf` where this Access can write PDF (2007 and later). Access 2003
# cannot, so there the report is opened in preview, as an operator sees it, and each page of
# the preview window is captured: `<Case>-p001.png`, ... until a page turn changes nothing.
#
# -Data names a JSON file {"tables": {"<table>": [{"<field>": value, ...}, ...]}}: each
# table named is emptied and refilled with those rows before the report opens, so a case
# written for the replacement runs on the legacy system too.
#
# -Code strip removes the report's code-behind on the copy before it opens; the result names
# the event procedures that went with it. On a host whose Access cannot load the
# application's VBA, opening a report with a module raises the VBA editor's error dialog,
# which waits for a person and is never an exception here: the caller decides. -PidFile
# receives the Access process id, so the caller can end it if a dialog holds the run anyway.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class AkReport {
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
  [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h, int x, int y, int w, int hh, bool r);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
}
"@
$log = New-Object System.Collections.Generic.List[string]
$result = [ordered]@{ report = $Report; output_kind = ''; files = @(); record_source = ''; group_levels = @();
                      fields = @(); rows = @(); loaded = [ordered]@{}; stripped = $false; removed = @(); error = '' }

. (Join-Path $PSScriptRoot 'access_copy.ps1')
# The copy: no start-up form, links re-pointed at the backends' copies, the case's rows loaded.
$result.error = Initialize-Copy $Database $Backends $Data $log $result.loaded $Pins
if ($result.error) {
  [System.IO.File]::WriteAllText($PidFile, '0')
  $result.log = $log.ToArray()
  [System.IO.File]::WriteAllText($Out, (ConvertTo-Json -InputObject $result -Depth 8), (New-Object System.Text.UTF8Encoding $false))
  exit 0
}

$app = New-Object -ComObject Access.Application
try { $app.AutomationSecurity = 1 } catch { }
$h = [IntPtr]$app.hWndAccessApp()
$accessPid = [uint32]0
[AkReport]::GetWindowThreadProcessId($h, [ref]$accessPid) | Out-Null
[System.IO.File]::WriteAllText($PidFile, "$accessPid")
$app.OpenCurrentDatabase($Database, $false)
try {

function Strip-Code([string]$name, [string]$file) {
  # Byte level: the text is in the database's code page, whose trail bytes never fall on
  # CR or LF, so only ASCII markers are matched.
  $ascii = [System.Text.Encoding]::ASCII
  $app.SaveAsText(3, $name, $file)
  $bytes = [System.IO.File]::ReadAllBytes($file)
  $text = $ascii.GetString($bytes)
  $procs = @([regex]::Matches($text, '(?im)^\s*(?:Private|Public)?\s*Sub\s+(Report_\w+|\w+_(?:Format|Print|Retreat))\s*\(') |
             ForEach-Object { $_.Groups[1].Value })
  $out = New-Object System.IO.MemoryStream
  $start = 0; $changed = $false
  for ($i = 0; $i -lt $bytes.Length - 1; $i++) {
    if ($bytes[$i] -eq 13 -and $bytes[$i + 1] -eq 10) {
      $line = if ($i -gt $start) { $bytes[$start..($i - 1)] } else { @() }
      $start = $i + 2; $i++
      $t = if ($line.Length) { $ascii.GetString($line) } else { '' }
      if ($t -match '^CodeBehindForm') { $changed = $true; break }
      if ($t -match '^\s*(HasModule|Checksum)\b' -or $t -match '="\[Event Procedure\]"') { $changed = $true; continue }
      if ($line.Length) { $out.Write($line, 0, $line.Length) }
      $out.WriteByte(13); $out.WriteByte(10)
    }
  }
  if (-not $changed) { return @() }
  [System.IO.File]::WriteAllBytes($file, $out.ToArray())
  try {
    $app.DoCmd.DeleteObject(3, $name)
    $app.LoadFromText(3, $name, $file)
    $log.Add("STRIP-ROUTE`ttext")
  } catch {
    # Some files cancel DeleteObject on a report with a module ("The DeleteObject action was
    # canceled"). The report in design view with HasModule set off deletes the module instead.
    $log.Add("STRIP-ROUTE`tdesign`t" + $_.Exception.Message)
    $app.DoCmd.SetWarnings($false)
    try {
      $app.DoCmd.OpenReport($name, 1)
      [void][System.__ComObject].InvokeMember('HasModule', [System.Reflection.BindingFlags]::SetProperty, $null,
                                               $app.Reports.Item($name), @($false))
      $app.DoCmd.Close(3, $name, 1)
    } finally {
      try { $app.DoCmd.Close(3, $name, 2) } catch { }
      $app.DoCmd.SetWarnings($true)
    }
  }
  return $procs
}

function Save-Window([string]$path) {
  # Saves the whole window and returns a hash of what lies between its title bar and its
  # page-navigation bar: the title bar is drawn in another colour whenever activation
  # flickers, the caret blinks in the page-number box, and two captures of one page must
  # compare equal.
  $r = New-Object AkReport+RECT
  [AkReport]::GetWindowRect($h, [ref]$r) | Out-Null
  $bmp = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $dc = $g.GetHdc()
  [AkReport]::PrintWindow($h, $dc, 2) | Out-Null
  $g.ReleaseHdc($dc); $g.Dispose()
  $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
  $top = [Math]::Min($bmp.Height - 1, 40)
  $height = [Math]::Max(1, $bmp.Height - $top - 50)
  $body = $bmp.Clone((New-Object System.Drawing.Rectangle 0, $top, $bmp.Width, $height), $bmp.PixelFormat)
  $stream = New-Object System.IO.MemoryStream
  $body.Save($stream, [System.Drawing.Imaging.ImageFormat]::Bmp)
  $hash = [BitConverter]::ToString([System.Security.Cryptography.SHA256]::Create().ComputeHash($stream.ToArray()))
  $body.Dispose(); $bmp.Dispose(); $stream.Dispose()
  return $hash
}

if ($Code -eq 'strip') {
  $removed = @(Strip-Code $Report (Join-Path $env:TEMP 'ak-report-strip.txt'))
  $result.stripped = $removed.Count -gt 0
  $result.removed = $removed
  $log.Add("STRIPPED`t" + ($removed -join ','))
}

# acViewPreview, hidden: the RecordSource and the sorting are read from the open report.
$app.DoCmd.OpenReport($Report, 2, [Type]::Missing, [Type]::Missing, 1)
$rpt = $app.Reports.Item($Report)
# Read through IDispatch: on a report whose module loaded, PowerShell's late binding returns
# '' for RecordSource while InvokeMember returns the statement.
$get = { param($o, [string]$n, $a) [System.__ComObject].InvokeMember($n, [System.Reflection.BindingFlags]::GetProperty, $null, $o, $a) }
$result.record_source = [string](& $get $rpt 'RecordSource' $null)
$levels = New-Object System.Collections.Generic.List[object]
for ($g = 0; $g -lt 10; $g++) {
  try { $lv = & $get $rpt 'GroupLevel' @($g) } catch { break }
  $levels.Add([ordered]@{ field = [string](& $get $lv 'ControlSource' $null); descending = [bool](& $get $lv 'SortOrder' $null) })
}
$result.group_levels = $levels.ToArray()
$app.DoCmd.Close(3, $Report, 2)

# The rows the report prints, in the order its RecordSource returns them; the group levels
# above are the order it prints them in.
$rs = $app.CurrentDb().OpenRecordset($result.record_source, 4)
$result.fields = @(foreach ($f in $rs.Fields) { [string]$f.Name })
$result.rows = Read-Rows $rs
$rs.Close()

$pdf = Join-Path $OutDir "$Case.pdf"
try {
  $app.DoCmd.OutputTo(3, $Report, 'PDF Format (*.pdf)', $pdf, $false)
  $result.output_kind = 'pdf'
  $result.files = @("$Case.pdf")
  $log.Add("OK`tpdf`t$Report")
} catch {
  $log.Add("NOPDF`tAccess " + $app.Version + "`t" + $_.Exception.Message)
  # Preview, as the operator sees it: the Access window at a fixed size, the report
  # maximized and fitted to it, one capture per page. A page turn is a key press, which
  # reaches the preview only while Access is the active window.
  $app.Visible = $true
  [AkReport]::ShowWindow($h, 1) | Out-Null
  [AkReport]::MoveWindow($h, 0, 0, 1100, 1400, $true) | Out-Null
  $app.DoCmd.OpenReport($Report, 2)
  $app.DoCmd.Maximize()
  try { $app.DoCmd.RunCommand(245) } catch { $log.Add("FIT`t" + $_.Exception.Message) }
  $shell = New-Object -ComObject WScript.Shell
  $files = New-Object System.Collections.Generic.List[string]
  $last = ''
  for ($page = 1; $page -le $MaxPages; $page++) {
    $app.DoCmd.SelectObject(3, $Report)
    if (-not $shell.AppActivate([int]$accessPid)) { $log.Add("ACTIVATE failed on page $page") }
    Start-Sleep -Milliseconds 900
    $name = '{0}-p{1:D3}.png' -f $Case, $page
    $path = Join-Path $OutDir $name
    $hash = Save-Window $path
    if ($hash -eq $last) { Remove-Item -LiteralPath $path; break }
    $files.Add($name); $last = $hash
    $shell.SendKeys('{PGDN}')
  }
  if ($files.Count -ge $MaxPages) { $log.Add("PAGES stopped at $MaxPages") }
  $app.DoCmd.Close(3, $Report, 2)
  $result.output_kind = 'preview-png'
  $result.files = $files.ToArray()
  $log.Add("OK`tpreview`t$Report`t$($files.Count) page(s)")
}
} catch {
  $result.error = $_.Exception.Message
  $log.Add("FAIL`treport`t$Report`t" + $_.Exception.Message)
} finally {
  # Whatever failed, Access closes: a copy left open keeps its lock file, and the caller's
  # temporary folder cannot be removed.
  try { $app.CloseCurrentDatabase() } catch { }
  try { $app.Quit() } catch { }
  [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
}
$result.log = $log.ToArray()
$utf8 = New-Object System.Text.UTF8Encoding $false
[System.IO.File]::WriteAllText($Out, (ConvertTo-Json -InputObject $result -Depth 8), $utf8)
