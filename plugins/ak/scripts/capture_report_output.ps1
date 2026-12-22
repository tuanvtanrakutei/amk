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
  [string]$OpenForm = "",
  [string]$FormValues = "",
  [string]$State = "",
  [int]$MaxPages = 0
)
# Prints one report of a DISPOSABLE copy, as its preview button would, and reads the rows its
# RecordSource returns (A115). Called by capture_report_output.py, which makes the copies;
# never point this at an original.
#
# The output is `<Case>.pdf` where this Access can write PDF (2007 and later). Access 2003
# cannot, so there the report is opened in preview, as an operator sees it, and each page of
# the preview window is captured: `<Case>-p001.png`, ... The report's own Page property says
# which page is shown, so a slow page is waited for. The last page is the one [Pages] gives, or,
# where the report does not print it, the one that repeated turns do not leave. `pages_total`
# against `pages_captured` says whether any page is missing. The page-down key is posted to the
# report's own window: Access need not be the active window, and nothing else receives the key.
#
# The report is opened once. Its rows, sorting and pages are all read before it closes: code
# that empties a work table when the report closes would leave a second opening with nothing.
#
# -OpenForm names a form to open, hidden, before the report: the report's code or controls may
# read it. -FormValues names a JSON file {"<control>": "<value>"} written into that form.
# -State names a module that sets public variables of the application; it is run before the form
# and again before the report opens.
#
# -Data names a JSON file {"tables": {"<table>": [{"<field>": value, ...}, ...]}}: each
# table named is emptied and refilled with those rows before the report opens, so a case
# written for the replacement runs on the legacy system too.
#
# -Code strip removes the report's code-behind (and the -OpenForm form's) on the copy before it
# opens; the result names the event procedures that went with it. On a host whose Access cannot load the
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
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
}
"@
$log = New-Object System.Collections.Generic.List[string]
$result = [ordered]@{ report = $Report; output_kind = ''; files = @(); record_source = ''; group_levels = @();
                      fields = @(); rows = @(); loaded = [ordered]@{}; stripped = $false; removed = @();
                      pages_total = 0; pages_captured = 0; form = [ordered]@{}; error = '' }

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

# Reached through IDispatch by name: on a report whose module loaded, PowerShell's late binding
# returns '' for RecordSource while InvokeMember returns the statement.
function Get-Value($o, [string]$n, $a = $null) { [System.__ComObject].InvokeMember($n, [System.Reflection.BindingFlags]::GetProperty, $null, $o, $a) }

function Step-Page([int]$from, [int]$tries) {
  # One page forward; the page shown afterwards, which is $from when there is no further page.
  # Reading Page waits while Access formats, so a slow page is not taken for the last one.
  for ($try = 1; $try -le $tries; $try++) {
    [AkReport]::PostMessage($window, 0x0100, [IntPtr]0x22, [IntPtr]0x01510001) | Out-Null
    [AkReport]::PostMessage($window, 0x0101, [IntPtr]0x22, [IntPtr](-1051656191)) | Out-Null
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    do {
      Start-Sleep -Milliseconds 50
      $now = [int](Get-Value $rpt 'Page')
      if ($now -ne $from) { return $now }
    } while ($watch.ElapsedMilliseconds -lt 1500)
  }
  return $from
}

function Save-Settled([string]$path) {
  # A page is captured when two looks at it are equal: a page still being drawn is not.
  $before = Save-Window $path
  for ($look = 1; $look -le 20; $look++) {
    Start-Sleep -Milliseconds 200
    $after = Save-Window $path
    if ($after -eq $before) { return $true }
    $before = $after
  }
  return $false
}

# The application's own confirmations ("You are about to delete 12 rows") wait for a person.
$app.DoCmd.SetWarnings($false)

if ($Code -eq 'strip') {
  $removed = @(Remove-Code $app 3 $Report (Join-Path $OutDir 'ak-strip.tmp') $log)
  if ($OpenForm) { $removed += @(Remove-Code $app 2 $OpenForm (Join-Path $OutDir 'ak-strip.tmp') $log) }
  Remove-Item -LiteralPath (Join-Path $OutDir 'ak-strip.tmp') -ErrorAction SilentlyContinue
  $result.stripped = $removed.Count -gt 0
  $result.removed = $removed
}

$app.Visible = $true
Add-State $app $State $log
Set-State $app
if ($OpenForm) {
  $app.DoCmd.OpenForm($OpenForm, 0, [Type]::Missing, [Type]::Missing, [Type]::Missing, 1)
  if ($FormValues) {
    $given = ConvertFrom-Json (Get-Content -Raw -Encoding UTF8 -LiteralPath $FormValues)
    $opened = $app.Forms.Item($OpenForm)
    $either = [System.Reflection.BindingFlags]::GetProperty -bor [System.Reflection.BindingFlags]::InvokeMethod
    foreach ($prop in $given.PSObject.Properties) {
      try { $control = [System.__ComObject].InvokeMember('Controls', $either, $null, $opened, @([string]$prop.Name)) }
      catch { throw "form $OpenForm has no control $($prop.Name)" }
      [void][System.__ComObject].InvokeMember('Value', [System.Reflection.BindingFlags]::SetProperty, $null, $control, @([string]$prop.Value))
      $result.form[[string]$prop.Name] = [string](Get-Value $control 'Value')
    }
  }
  $log.Add("FORM`t$OpenForm`topened hidden`t" + ((@($result.form.Keys) | ForEach-Object { "$_=" + $result.form[$_] }) -join '; '))
}

# The Access window at a fixed size, the report in preview, as the operator sees it.
[AkReport]::ShowWindow($h, 1) | Out-Null
[AkReport]::MoveWindow($h, 0, 0, 1100, 1400, $true) | Out-Null
Set-State $app
$app.DoCmd.OpenReport($Report, 2)
$rpt = $app.Reports.Item($Report)
$result.record_source = [string](Get-Value $rpt 'RecordSource')
$levels = New-Object System.Collections.Generic.List[object]
for ($g = 0; $g -lt 10; $g++) {
  try { $lv = Get-Value $rpt 'GroupLevel' @($g) } catch { break }
  $levels.Add([ordered]@{ field = [string](Get-Value $lv 'ControlSource'); descending = [bool](Get-Value $lv 'SortOrder') })
}
$result.group_levels = $levels.ToArray()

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
  $app.DoCmd.SelectObject(3, $Report)
  $app.DoCmd.Maximize()
  # Fitted to the window, a page down is a page turn. Not fitted, it first scrolls the page.
  $tries = 3
  try { $app.DoCmd.RunCommand(245) } catch { $tries = 12; $log.Add("FIT`t" + $_.Exception.Message) }
  $window = [IntPtr][long](Get-Value $rpt 'hWnd')
  $files = New-Object System.Collections.Generic.List[string]
  $result.output_kind = 'preview-png'
  $total = [int](Get-Value $rpt 'Pages')
  $result.pages_total = $total
  $page = [int](Get-Value $rpt 'Page')
  while ($true) {
    if ($MaxPages -le 0 -or $files.Count -lt $MaxPages) {
      $name = '{0}-p{1:D3}.png' -f $Case, $page
      if (-not (Save-Settled (Join-Path $OutDir $name))) { $log.Add("UNSETTLED`tpage $page was still changing when it was captured") }
      $files.Add($name)
      # Kept page by page, so a run that stops says which pages it has.
      $result.files = $files.ToArray()
      $result.pages_captured = $files.Count
    }
    if ($total -gt 0 -and ($page -ge $total -or ($MaxPages -gt 0 -and $files.Count -ge $MaxPages))) { break }
    $next = Step-Page $page $tries
    if ($next -eq $page) { break }
    if ($next -ne $page + 1) { $log.Add("SKIPPED`tfrom page $page to $next") }
    $page = $next
  }
  if ($total -le 0) { $total = $page }
  $result.pages_total = $total
  $log.Add("OK`tpreview`t$Report`t$($files.Count) of $total page(s)")
}
$app.DoCmd.Close(3, $Report, 2)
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
