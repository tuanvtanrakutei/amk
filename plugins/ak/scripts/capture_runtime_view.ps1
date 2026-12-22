param(
  [Parameter(Mandatory = $true)][string]$Database,
  [string]$Backends = "",
  [Parameter(Mandatory = $true)][string]$Requests,
  [Parameter(Mandatory = $true)][string]$OutDir,
  [Parameter(Mandatory = $true)][string]$Out,
  [Parameter(Mandatory = $true)][string]$PidFile,
  [string]$State = "",
  [ValidateSet('auto', 'keep', 'strip')][string]$Code = 'auto'
)
# Opens every form of a DISPOSABLE copy in the view it opens in, as an operator would see
# it, captures the Access window with any pop-up form drawn where it sits, and reads each
# control's runtime properties (A93). Called by capture_runtime_view.py, which makes the
# copies and checks each against its source's hash; never point this at an original.
#
# Whether a form has a module is read from the copy itself (SaveAsText), not from the
# bundle: a bundle's form text can stop before `CodeBehindForm`. On a host whose Access
# cannot load the application's VBA, a form with a module is cancelled on opening. With
# -Code auto that is detected on the first such form and every form's code-behind is
# removed on the copy: first through SaveAsText / LoadFromText, and where that fails, by
# opening the form in design view and setting HasModule off. Each form records which route
# removed its code, or why neither did. A request with `strip` loses its code whatever -Code says.
#
# Code can raise a dialog, which waits for a person. -PidFile receives the Access process id, so
# the caller can close Access then: the form it was opening is the last one in the result, and
# `probing` names the form when that happened while the code was only being tried.
#
# -State names a module that sets public variables of the application (what a sign-in form would
# have set): it is run before each form opens. `setting` says a run stopped in it.
#
# The Access window is maximised. A form whose controls reach past what its window shows is
# widened (maximised, or a pop-up resized), and if it is still wider than the screen it is
# captured again after moving the focus right, part by part, and the same down the form;
# whatever no part shows is logged as CUT, never passed over.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class AkRun {
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
  [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h, int x, int y, int w, int hh, bool r);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr h);
  [DllImport("user32.dll")] public static extern int GetSystemMetrics(int index);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  public delegate bool EnumProc(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc f, IntPtr p);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  // The other visible top-level windows of the process: a pop-up form is one of them.
  public static System.Collections.Generic.List<IntPtr> Others(IntPtr main) {
    uint mine; GetWindowThreadProcessId(main, out mine);
    var found = new System.Collections.Generic.List<IntPtr>();
    EnumWindows(delegate (IntPtr h, IntPtr p) {
      uint pid; GetWindowThreadProcessId(h, out pid);
      if (pid == mine && h != main && IsWindowVisible(h)) { found.Add(h); }
      return true;
    }, IntPtr.Zero);
    return found;
  }
}
"@
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$log = New-Object System.Collections.Generic.List[string]
# PowerShell 5.1 hands a parsed JSON array on as one object; foreach enumerates it.
$parsed = ConvertFrom-Json (Get-Content -Raw -Encoding UTF8 -LiteralPath $Requests)
$forms = @(foreach ($item in $parsed) { $item })

# The copy: no start-up form (its code is not what is being captured), and every link whose
# target has the name of a supplied backend re-pointed at that backend's copy.
$dao = New-Object -ComObject DAO.DBEngine.36
$db = $dao.OpenDatabase($Database)
try { $db.Properties.Delete('StartupForm'); $log.Add('STARTUP removed') } catch { $log.Add('STARTUP none') }
$backendFiles = @($Backends.Split(';') | Where-Object { $_ })
foreach ($table in $db.TableDefs) {
  $connect = [string]$table.Connect
  $index = $connect.ToUpper().IndexOf('DATABASE=')
  if ($index -lt 0) { continue }
  $leaf = Split-Path ($connect.Substring($index + 9)) -Leaf
  foreach ($backend in $backendFiles) {
    if ((Split-Path $backend -Leaf) -eq $leaf) {
      $table.Connect = ';DATABASE=' + $backend
      $table.RefreshLink()
      $log.Add("RELINK`t" + $table.Name)
    }
  }
}
$db.Close()

# Some Access installations cannot give PowerShell the type information of a Form object
# (TYPE_E_CANTLOADLIBRARY), so a form is only ever reached through IDispatch by name.
function Get-Member2($o, [string]$n) { [System.__ComObject].InvokeMember($n, [System.Reflection.BindingFlags]::GetProperty, $null, $o, $null) }
function Set-Member2($o, [string]$n, $v) { [void][System.__ComObject].InvokeMember($n, [System.Reflection.BindingFlags]::SetProperty, $null, $o, @($v)) }

$app = New-Object -ComObject Access.Application
try { $app.AutomationSecurity = 1 } catch { }
$app.Visible = $true
$h = [IntPtr]$app.hWndAccessApp()
$accessPid = [uint32]0
[AkRun]::GetWindowThreadProcessId($h, [ref]$accessPid) | Out-Null
[System.IO.File]::WriteAllText($PidFile, "$accessPid")
# Asked, not looked up: a process that is being closed is listed for a moment longer, and the
# next form would be blamed for the dialog that closed it.
function Test-Access { try { [void]$app.hWndAccessApp(); return $true } catch { return $false } }
$probing = ''
$setting = $false
. (Join-Path $PSScriptRoot 'access_copy.ps1')
function Set-Variables {
  $script:setting = $true
  Set-State $app
  $script:setting = $false
}
$app.OpenCurrentDatabase($Database, $false)
# Maximised, so a form has the whole screen to show its columns in.
[AkRun]::ShowWindow($h, 3) | Out-Null
$results = New-Object System.Collections.Generic.List[object]
$scratch = Join-Path ([System.IO.Path]::GetTempPath()) ('ak-runtime-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
try {

function Ev([string]$e) { try { $v = $app.Eval($e); if ($null -eq $v) { return $null } return "$v" } catch { return '#ERR' } }
function Yes($v) { return ($v -eq 'True' -or $v -eq '-1') }
function Num($v, [double]$default = 0) { $n = 0.0; if ([double]::TryParse([string]$v, [ref]$n)) { return $n } return $default }

# The form's definition text on the copy, as bytes: it is in the database's code page,
# whose trail bytes never fall on CR or LF, so lines are split and matched on ASCII only.
function Read-Lines([string]$file) {
  $bytes = [System.IO.File]::ReadAllBytes($file)
  $lines = New-Object System.Collections.Generic.List[byte[]]
  $start = 0
  for ($i = 0; $i -lt $bytes.Length - 1; $i++) {
    if ($bytes[$i] -eq 13 -and $bytes[$i + 1] -eq 10) {
      if ($i -gt $start) { $lines.Add([byte[]]$bytes[$start..($i - 1)]) } else { $lines.Add([byte[]]@()) }
      $start = $i + 2; $i++
    }
  }
  if ($start -lt $bytes.Length) { $lines.Add([byte[]]$bytes[$start..($bytes.Length - 1)]) }
  return , $lines
}

$ascii = [System.Text.Encoding]::ASCII
$OPENING = '^\s*(?:Private\s+|Public\s+)?Sub\s+(Form_(?:Open|Load|Activate|Current))\s*\('
# An event property that runs code: an event procedure or a function call expression.
$EVENT = '^\s*(?:On[A-Z]\w*|Before[A-Z]\w*|After[A-Z]\w*)\s*="(?:\[Event Procedure\]|=)'

# What the copy says about one form's code: whether it has a module, the opening procedures
# it holds, and the event properties that call code.
function Read-Code([string]$name, [string]$file) {
  $app.SaveAsText(2, $name, $file)
  $lines = Read-Lines $file
  $found = @{ module = $false; opening = @(); events = 0 }
  $code = $false
  foreach ($line in $lines) {
    $text = if ($line.Length) { $ascii.GetString($line) } else { '' }
    if ($code) {
      if ($text -match $OPENING) { $found.opening += $Matches[1] }
      continue
    }
    if ($text -match '^CodeBehindForm') { $code = $true; $found.module = $true; continue }
    if ($text -match '^\s*HasModule\s*=\s*NotDefault') { $found.module = $true }
    if ($text -match $EVENT) { $found.events++ }
  }
  $found.opening = @($found.opening | Sort-Object -Unique)
  return $found
}

# Route 1: the definition text without its module, Checksum and code-calling events, loaded
# under a scratch name and swapped in only once it loaded, so a failure leaves the form.
function Strip-Text([string]$name, [string]$file) {
  $lines = Read-Lines $file
  $out = New-Object System.IO.MemoryStream
  foreach ($line in $lines) {
    $text = if ($line.Length) { $ascii.GetString($line) } else { '' }
    if ($text -match '^CodeBehindForm') { break }
    if ($text -match '^\s*(HasModule|Checksum)\b' -or $text -match $EVENT) { continue }
    if ($line.Length) { $out.Write($line, 0, $line.Length) }
    $out.WriteByte(13); $out.WriteByte(10)
  }
  $clean = $file + '.clean.txt'
  [System.IO.File]::WriteAllBytes($clean, $out.ToArray())
  $temp = 'ak_strip_' + [guid]::NewGuid().ToString('N').Substring(0, 8)
  $app.LoadFromText(2, $temp, $clean)
  $app.DoCmd.DeleteObject(2, $name)
  $app.DoCmd.Rename($name, 2, $temp)
}

# Route 2: the form in design view, HasModule set off (which deletes the module), saved.
function Strip-Design([string]$name) {
  $app.DoCmd.SetWarnings($false)
  try {
    $app.DoCmd.OpenForm($name, 1)
    $form = $app.Forms.Item($name)
    Set-Member2 $form 'HasModule' $false
    $app.DoCmd.Close(2, $name, 1)
  } finally {
    try { $app.DoCmd.Close(2, $name, 2) } catch { }
    $app.DoCmd.SetWarnings($true)
  }
}

Add-State $app $State $log

# Every form's code, read from the copy before anything opens.
$k = 0
foreach ($f in $forms) {
  $k++
  $f | Add-Member -NotePropertyName file -NotePropertyValue (Join-Path $scratch ("form-$k.txt")) -Force
  try {
    $c = Read-Code ([string]$f.name) $f.file
    $f | Add-Member -NotePropertyName copy_module -NotePropertyValue $c.module -Force
    $f | Add-Member -NotePropertyName copy_opening -NotePropertyValue $c.opening -Force
    $f | Add-Member -NotePropertyName copy_events -NotePropertyValue $c.events -Force
  } catch {
    # The text cannot be read: the bundle's word is all there is.
    $f | Add-Member -NotePropertyName copy_module -NotePropertyValue ([bool]$f.has_module) -Force
    $f | Add-Member -NotePropertyName copy_opening -NotePropertyValue @($f.opening) -Force
    $f | Add-Member -NotePropertyName copy_events -NotePropertyValue 0 -Force
    $f | Add-Member -NotePropertyName text_error -NotePropertyValue $_.Exception.Message -Force
    $log.Add("TEXTFAIL`t" + $f.name + "`t" + $_.Exception.Message)
  }
}

# Can this host run the forms' code? Try the first form that has a module.
$strip = $Code -eq 'strip'
$vba = 'untested'
$vbaReason = ''
if ($Code -eq 'auto') {
  $probe = $forms | Where-Object { $_.copy_module -and -not $_.strip } | Select-Object -First 1
  if ($probe) {
    try {
      $probing = [string]$probe.name
      Set-Variables
      $app.DoCmd.OpenForm([string]$probe.name, [int]$probe.view)
      $app.DoCmd.Close(2, [string]$probe.name, 2)
      $vba = 'loads'
      $probing = ''
      $log.Add('VBA loads')
    } catch {
      if (-not (Test-Access)) { throw 'Access was closed while the code was being tried' }
      $probing = ''
      $strip = $true
      $vba = 'fails'
      $vbaReason = $_.Exception.Message
      $log.Add("VBA does not load`t" + $probe.name + "`t" + $vbaReason)
    }
  } else {
    $log.Add('VBA untested: no form of the copy has a module')
  }
}
$strippedNames = @{}
if ($strip -or @($forms | Where-Object { $_.strip }).Count) {
  foreach ($f in $forms) {
    if (-not ($strip -or $f.strip)) { continue }
    if (-not ($f.copy_module -or $f.copy_events)) { continue }
    $name = [string]$f.name
    $why = @()
    if (-not $f.text_error) {
      try { Strip-Text $name $f.file; $strippedNames[$name] = 'text'; $log.Add("STRIPPED`t$name`ttext"); continue }
      catch { $why += 'text: ' + $_.Exception.Message }
    } else { $why += 'text: ' + $f.text_error }
    try { Strip-Design $name; $strippedNames[$name] = 'design'; $log.Add("STRIPPED`t$name`tdesign`t" + ($why -join '; ')); continue }
    catch { $why += 'design: ' + $_.Exception.Message }
    $f | Add-Member -NotePropertyName strip_error -NotePropertyValue ($why -join '; ') -Force
    $log.Add("STRIPFAIL`t$name`t" + ($why -join '; '))
  }
}

function Save-Window([string]$path) {
  $r = New-Object AkRun+RECT
  [AkRun]::GetWindowRect($h, [ref]$r) | Out-Null
  $bmp = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $dc = $g.GetHdc()
  [AkRun]::PrintWindow($h, $dc, 2) | Out-Null
  $g.ReleaseHdc($dc)
  # A pop-up form is its own window, outside the Access window: draw it where it sits.
  foreach ($o in [AkRun]::Others($h)) {
    $q = New-Object AkRun+RECT
    [AkRun]::GetWindowRect($o, [ref]$q) | Out-Null
    $w = $q.R - $q.L; $hh = $q.B - $q.T
    if ($w -lt 20 -or $hh -lt 20) { continue }
    $pop = New-Object System.Drawing.Bitmap $w, $hh
    $pg = [System.Drawing.Graphics]::FromImage($pop)
    $pdc = $pg.GetHdc(); [AkRun]::PrintWindow($o, $pdc, 2) | Out-Null; $pg.ReleaseHdc($pdc); $pg.Dispose()
    $g.DrawImage($pop, $q.L - $r.L, $q.T - $r.T); $pop.Dispose()
  }
  $g.Dispose()
  $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
}

# Control types a datasheet shows as a column.
$COLUMN_TYPES = 106, 107, 108, 109, 110, 111
# Control types the focus can move to, which scrolls the form to them.
$FOCUS_TYPES = 106, 109, 110, 111, 104

# Twips per pixel as Access draws (it is not DPI-aware, and neither is this process).
$probeGraphics = [System.Drawing.Graphics]::FromHwnd($h)
$twipsPerPixel = 1440.0 / $probeGraphics.DpiX
$probeGraphics.Dispose()

# What the form shows across, in twips of section (form view) or datasheet: the extent
# of its visible controls or columns, and the range its window shows now. InsideWidth
# leaves out the vertical scroll bar; CurrentSectionLeft is the record selector's width
# while the form is not scrolled ($selector, measured on opening) and drops by what the
# form has scrolled.
function Get-Span($f, [string]$p, [int]$view, $rows, $selector = $null) {
  $inside = Num (Ev "$p.InsideWidth")
  $m = [ordered]@{ inside = [int]$inside; extent = 0; from = 0; to = 0; selector = 0; columns = @() }
  if ($view -eq 3) {
    # A datasheet's record selector is about 18 pixels wide; its column offset is not
    # exposed, so a part's range is computed from the column moved to.
    $selector = if (Yes (Ev "$p.RecordSelectors")) { 18 * $twipsPerPixel } else { 0 }
    $cols = @($rows | Where-Object { $COLUMN_TYPES -contains [int](Num $_.ControlType) -and -not (Yes $_.ColumnHidden) } |
      Sort-Object { Num $_.ColumnOrder })
    $x = 0
    foreach ($c in $cols) {
      $w = Num $c.ColumnWidth
      if ($w -le 0) { $w = 1440 }
      $m.columns += [ordered]@{ name = $c.name; left = [int]$x; right = [int]($x + $w) }
      $x += $w
    }
    $m.extent = [int]$x
    $m.selector = [int]$selector
    $m.to = [int]($inside - $selector)
  } else {
    $right = 0
    foreach ($c in $rows) {
      if ($c.Visible -ne $null -and -not (Yes $c.Visible)) { continue }
      $r = (Num $c.Left) + (Num $c.Width)
      if ($r -gt $right) { $right = $r }
    }
    $m.extent = [int]$right
    $left = Num (Ev "$p.CurrentSectionLeft")
    if ($null -eq $selector) { $selector = [math]::Max(0, $left) }
    $m.selector = [int]$selector
    $m.from = [int][math]::Max(0, $selector - $left)
    $m.to = [int]($m.from + $inside - $selector)
  }
  return $m
}

# What the form shows down, in twips of its detail section: the extent of the section's visible
# controls, and the range its window shows now. The header and the footer keep their place, so
# the detail has what they leave of InsideHeight; CurrentSectionTop is the detail's top edge,
# which drops by what the form has scrolled. A datasheet scrolls through its rows instead.
function Get-Drop([string]$p, $rows) {
  $heights = @{}
  foreach ($n in 1, 2) {
    $heights[$n] = if (Yes (Ev "$p.Section($n).Visible")) { Num (Ev "$p.Section($n).Height") } else { 0 }
  }
  $bottom = 0
  foreach ($c in $rows) {
    if ([int](Num $c.Section -1) -ne 0 -or -not (Yes $c.Visible)) { continue }
    $b = (Num $c.Top) + (Num $c.Height)
    if ($b -gt $bottom) { $bottom = $b }
  }
  $room = (Num (Ev "$p.InsideHeight")) - $heights[1] - $heights[2]
  $top = Num (Ev "$p.CurrentSectionTop") $heights[1]
  $from = [int][math]::Max(0, $heights[1] - $top)
  return [ordered]@{ extent = [int]$bottom; from = $from; to = [int]($from + [math]::Max(0, $room)); room = [int]$room }
}

# A control's right edge within this many pixels of what is shown counts as shown: its
# border is drawn inside the window's edge.
$EDGE = 3 * $twipsPerPixel

$FORM_KEYS = 'DefaultView', 'CurrentView', 'AllowEdits', 'AllowAdditions', 'AllowDeletions', 'RecordSelectors',
             'NavigationButtons', 'ScrollBars', 'DividingLines', 'PopUp', 'Modal', 'InsideHeight', 'InsideWidth',
             'RecordsetClone.RecordCount'
$CONTROL_KEYS = 'Visible', 'Enabled', 'Locked', 'BackColor', 'BackStyle', 'ForeColor', 'FontBold', 'FontSize',
                'SpecialEffect', 'BorderStyle', 'Left', 'Top', 'Width', 'Height', 'FormatConditions.Count',
                'ControlType', 'ColumnWidth', 'ColumnHidden', 'ColumnOrder', 'TabStop', 'Section'
foreach ($f in $forms) {
  $index = [int]$f.index
  $name = [string]$f.name
  $view = [int]$f.view
  $entry = [ordered]@{ name = $name; file = ''; view = $view; form = [ordered]@{}; controls = @(); error = '';
                       has_module = [bool]$f.copy_module; opening = @($f.copy_opening);
                       code_removed = $strippedNames.ContainsKey($name); strip_route = [string]$strippedNames[$name];
                       strip_error = [string]$f.strip_error; notes = @(); width = $null; height = $null; parts = @(); cut = $false }
  try {
    if (-not $strip) { Set-Variables }
    $app.DoCmd.OpenForm($name, $view)
    Start-Sleep -Milliseconds 1200
    $p = "[Forms]![$name]"
    $fh = [IntPtr][long](Num (Ev "$p.hWnd"))
    $popup = Yes (Ev "$p.PopUp")
    # A form that opens minimised shows nothing: restore it.
    if ($fh -ne [IntPtr]::Zero -and [AkRun]::IsIconic($fh)) {
      [AkRun]::ShowWindow($fh, 9) | Out-Null; Start-Sleep -Milliseconds 400
      $entry.notes += 'restored from minimised'
    }
    if ([AkRun]::IsIconic($h)) { [AkRun]::ShowWindow($h, 3) | Out-Null; $entry.notes += 'Access window restored' }
    foreach ($k in $FORM_KEYS) { $entry.form[$k] = Ev "$p.$k" }
    $controls = New-Object System.Collections.Generic.List[object]
    $names = @($f.controls | Where-Object { $_ })
    if (-not $names.Count) {
      # The bundle named no control (its text can stop short): ask the open form.
      $count = [int](Num (Ev "$p.Controls.Count"))
      $names = @(for ($i = 0; $i -lt $count; $i++) { Ev "$p.Controls($i).Name" })
      if ($count) { $entry.notes += "controls read from the open form ($count)" }
    }
    foreach ($c in $names) {
      $row = [ordered]@{ name = [string]$c }
      foreach ($k in $CONTROL_KEYS) { $row[$k] = Ev "$p![$c].$k" }
      $controls.Add($row)
    }
    $entry.controls = $controls.ToArray()
    $m = Get-Span $f $p $view $controls
    $maximised = $false
    if ($m.extent -gt $m.to + $EDGE) {
      # Wider than its window: give it the room the screen has.
      if ($popup) {
        $wr = New-Object AkRun+RECT
        [AkRun]::GetWindowRect($fh, [ref]$wr) | Out-Null
        $need = [int](($m.extent - $m.to) / $twipsPerPixel) + 8
        $screen = [AkRun]::GetSystemMetrics(0)
        $width = [math]::Min($screen, ($wr.R - $wr.L) + $need)
        [AkRun]::MoveWindow($fh, [math]::Max(0, [math]::Min($wr.L, $screen - $width)), $wr.T, $width, $wr.B - $wr.T, $true) | Out-Null
        $entry.notes += "pop-up widened to $width px"
      } else {
        $app.DoCmd.SelectObject(2, $name, $false)
        $app.DoCmd.Maximize()
        $maximised = $true
        $entry.notes += 'maximised'
      }
      Start-Sleep -Milliseconds 600
      $m = Get-Span $f $p $view $controls $m.selector
    }
    $d = if ($view -eq 3) { $null } else { Get-Drop $p $controls }
    if ($d -and $d.extent -gt $d.to + $EDGE -and -not $maximised) {
      # Longer than its window: the same, down.
      if ($popup) {
        $wr = New-Object AkRun+RECT
        [AkRun]::GetWindowRect($fh, [ref]$wr) | Out-Null
        $need = [int](($d.extent - $d.to) / $twipsPerPixel) + 8
        $screen = [AkRun]::GetSystemMetrics(1)
        $tall = [math]::Min($screen, ($wr.B - $wr.T) + $need)
        [AkRun]::MoveWindow($fh, $wr.L, [math]::Max(0, [math]::Min($wr.T, $screen - $tall)), $wr.R - $wr.L, $tall, $true) | Out-Null
        $entry.notes += "pop-up lengthened to $tall px"
      } else {
        $app.DoCmd.SelectObject(2, $name, $false)
        $app.DoCmd.Maximize()
        $maximised = $true
        $entry.notes += 'maximised'
      }
      Start-Sleep -Milliseconds 600
      $m = Get-Span $f $p $view $controls $m.selector
      $d = Get-Drop $p $controls
    }
    # The file name is an index: a production name can hold characters a file name cannot.
    $entry.file = 'form-{0:D3}.png' -f $index
    Save-Window (Join-Path $OutDir $entry.file)
    $covered = [int]$m.to
    $entry.parts += [ordered]@{ file = $entry.file; from = $m.from; to = $m.to }
    $part = 1
    # Still wider than the screen: move the focus to the furthest control (or column) that
    # one more window's width reaches, which scrolls it into view, and capture that stretch.
    if ($view -eq 3) {
      $stops = @($m.columns | ForEach-Object { [ordered]@{ name = $_.name; right = $_.right } })
    } else {
      $stops = @($controls | Where-Object { $FOCUS_TYPES -contains [int](Num $_.ControlType) -and (Yes $_.Visible) -and (Yes $_.Enabled) } |
        ForEach-Object { [ordered]@{ name = $_.name; right = [int]((Num $_.Left) + (Num $_.Width)) } })
    }
    $stops = @($stops | Sort-Object { $_.right })
    $span = $m.to - $m.from
    while ($covered + $EDGE -lt $m.extent -and $part -lt 12) {
      $ahead = @($stops | Where-Object { $_.right -gt $covered })
      $reach = @($ahead | Where-Object { $_.right -le $covered + $span })
      $next = if ($reach.Count) { $reach[-1] } elseif ($ahead.Count) { $ahead[0] } else { $null }
      $target = if ($next) { $next.name } else { $null }
      if (-not $target) { break }
      try { $app.DoCmd.GoToControl([string]$target) } catch { break }
      Start-Sleep -Milliseconds 500
      $part++
      if ($view -eq 3) {
        # A datasheet scrolls a column into view at the window's right edge.
        $to = [int]$next.right; $from = [int][math]::Max(0, $to - $m.to)
      } else {
        $now = Get-Span $f $p $view $controls $m.selector
        $from = $now.from; $to = $now.to
      }
      if ($to -le $covered) { break }
      $file = 'form-{0:D3}-{1}.png' -f $index, $part
      Save-Window (Join-Path $OutDir $file)
      $entry.parts += [ordered]@{ file = $file; from = $from; to = $to; focus = [string]$target }
      $log.Add(("PART`tform`t{0}`t{1}`t{2}-{3} of {4} twips" -f $name, $file, $from, $to, $m.extent))
      $covered = $to
    }
    if ($covered + $EDGE -ge $m.extent) { $covered = $m.extent }
    $entry.width = [ordered]@{ visible = $m.to - $m.from; extent = $m.extent; covered = [math]::Min($covered, $m.extent); unit = 'twips' }
    $entry.cut = $covered -lt $m.extent
    if ($d) {
      # Still longer than the screen: the focus moves to the lowest control one more window's
      # height reaches, and that stretch is captured.
      $deep = [int]$d.to
      $stops = @($controls | Where-Object { [int](Num $_.Section -1) -eq 0 -and $FOCUS_TYPES -contains [int](Num $_.ControlType) -and (Yes $_.Visible) -and (Yes $_.Enabled) } |
        ForEach-Object { [ordered]@{ name = $_.name; bottom = [int]((Num $_.Top) + (Num $_.Height)) } } | Sort-Object { $_.bottom })
      while ($deep + $EDGE -lt $d.extent -and $part -lt 24) {
        $ahead = @($stops | Where-Object { $_.bottom -gt $deep })
        if (-not $ahead.Count) { break }
        $reach = @($ahead | Where-Object { $_.bottom -le $deep + $d.room })
        $next = if ($reach.Count) { $reach[-1] } else { $ahead[0] }
        try { $app.DoCmd.GoToControl([string]$next.name) } catch { break }
        Start-Sleep -Milliseconds 500
        $now = Get-Drop $p $controls
        # A stretch that starts below what is covered would leave a gap nobody sees.
        if ($now.to -le $deep -or $now.from -gt $deep + $EDGE) { break }
        $part++
        $file = 'form-{0:D3}-{1}.png' -f $index, $part
        Save-Window (Join-Path $OutDir $file)
        $entry.parts += [ordered]@{ file = $file; top = $now.from; bottom = $now.to; focus = [string]$next.name }
        $log.Add(("PART`tform`t{0}`t{1}`t{2}-{3} of {4} twips down" -f $name, $file, $now.from, $now.to, $d.extent))
        $deep = $now.to
      }
      if ($deep + $EDGE -ge $d.extent) { $deep = $d.extent }
      $entry.height = [ordered]@{ visible = $d.room; extent = $d.extent; covered = [math]::Min($deep, $d.extent); unit = 'twips' }
      if ($deep -lt $d.extent) {
        $entry.cut = $true
        $log.Add(("CUT`tform`t{0}`tshows {1} of {2} twips down" -f $name, $deep, $d.extent))
      }
    }
    foreach ($w in $entry.notes) { $log.Add(("NOTE`tform`t{0}`t{1}" -f $name, $w)) }
    $log.Add(("OK`tform`t{0}`t{1}" -f $name, $entry.file))
    if ($covered -lt $m.extent) { $log.Add(("CUT`tform`t{0}`tshows {1} of {2} twips across" -f $name, $covered, $m.extent)) }
    # Access keeps the next form maximised too: give it back its own size.
    if ($maximised) { try { $app.DoCmd.Restore() } catch { } }
    $app.DoCmd.Close(2, $name, 2)
  } catch {
    $entry.error = $_.Exception.Message
    $log.Add(("FAIL`tform`t{0}`t{1}" -f $name, $_.Exception.Message))
    # Closed from outside, because a dialog held this form: the ones after it are not tried here.
    if (-not (Test-Access)) { $results.Add($entry); break }
    try { $app.DoCmd.Close(2, $name, 2) } catch { }
  }
  $results.Add($entry)
}
} catch {
  if (Test-Access) { throw }
} finally {
  # Whatever failed, Access closes: a copy left open keeps its lock file, and the caller's
  # temporary folder cannot be removed.
  try { $app.CloseCurrentDatabase() } catch { }
  try { $app.Quit() } catch { }
  [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
  Remove-Item -Recurse -Force -LiteralPath $scratch -ErrorAction SilentlyContinue
}
$utf8 = New-Object System.Text.UTF8Encoding $false
$payload = @{ log = $log.ToArray(); probing = $probing; setting = $setting; stripped = $strip; vba = $vba; vba_reason = $vbaReason; forms = $results.ToArray() }
[System.IO.File]::WriteAllText($Out, (ConvertTo-Json -InputObject $payload -Depth 8), $utf8)
