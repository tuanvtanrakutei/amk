# Shared by the capture scripts that run part of the application on a DISPOSABLE copy
# (`capture_report_output.ps1`, `capture_export_output.ps1`). Dot-source it; never point it at
# an original.
#
# Remove-Code takes one form's or report's code-behind off the copy and names the event
# procedures that went with it. Add-State puts the caller's module that sets public variables on
# the copy, and Set-State runs it.
#
# Initialize-Copy prepares the copy through DAO before Access opens it: no start-up form,
# every link whose target has the name of a supplied backend re-pointed at that backend's
# copy (or at the one a -Pins file names for the link; backends that read as one master, with
# no pin, are an error), and, with -Data, each named table emptied and refilled with the case's rows,
# so a case written for the replacement runs on the legacy system too. It returns '' or why
# the case could not be loaded.

# DAO field types written as Jet SQL literals; anything else is refused rather than guessed.
$script:AkTextTypes = 10, 12
$script:AkNumberTypes = 2, 3, 4, 6, 7, 5, 20
function Sql-Literal($value, [int]$type, [string]$field) {
  if ($null -eq $value) { return 'NULL' }
  if ($script:AkTextTypes -contains $type) { return "'" + ([string]$value).Replace("'", "''") + "'" }
  if ($type -eq 8) {
    $when = [DateTime]::Parse([string]$value, [System.Globalization.CultureInfo]::InvariantCulture)
    return '#' + $when.ToString('yyyy-MM-dd HH:mm:ss', [System.Globalization.CultureInfo]::InvariantCulture) + '#'
  }
  if ($type -eq 1) { if ($value) { return 'True' } else { return 'False' } }
  if ($script:AkNumberTypes -contains $type) {
    $n = [decimal]::Parse([string]$value, [System.Globalization.CultureInfo]::InvariantCulture)
    return $n.ToString([System.Globalization.CultureInfo]::InvariantCulture)
  }
  throw "field $field has DAO type $type, which a case cannot fill"
}

function Initialize-Copy([string]$Database, [string]$Backends, [string]$Data, $Log, $Loaded, [string]$Pins = '') {
  $dao = New-Object -ComObject DAO.DBEngine.36
  $db = $dao.OpenDatabase($Database)
  try { $db.Properties.Delete('StartupForm'); $Log.Add('STARTUP removed') } catch { $Log.Add('STARTUP none') }
  $backendFiles = @($Backends.Split(';') | Where-Object { $_ })
  # -Pins names a JSON file {"pins": {"<table or file name the link has>": "<the backend's copy>"},
  # "groups": [{"files": ["<copies that read as one master>", ...]}]}. A pin decides alone. Without
  # one a link goes to the backend whose file name its target has, unless that backend is in a group:
  # master.mdb beside master2003.mdb cannot be told apart by name, and the right one is a person's
  # call, so the copy stops with a message instead of taking one.
  $pinMap = @{}
  $groups = @()
  if ($Pins) {
    $pinData = ConvertFrom-Json (Get-Content -Raw -Encoding UTF8 -LiteralPath $Pins)
    if ($pinData.pins) {
      foreach ($pin in $pinData.pins.PSObject.Properties) { $pinMap[([string]$pin.Name).ToUpperInvariant()] = [string]$pin.Value }
    }
    if ($pinData.groups) { $groups = @($pinData.groups) }
  }
  $ambiguous = New-Object System.Collections.Generic.List[string]
  foreach ($table in $db.TableDefs) {
    $connect = [string]$table.Connect
    $index = $connect.ToUpper().IndexOf('DATABASE=')
    if ($index -lt 0) { continue }
    $leaf = Split-Path ($connect.Substring($index + 9)) -Leaf
    $candidates = @($backendFiles | Where-Object { (Split-Path $_ -Leaf) -eq $leaf })
    $tableKey = ([string]$table.Name).ToUpperInvariant()
    $leafKey = $leaf.ToUpperInvariant()
    $chosen = $null
    if ($pinMap.ContainsKey($tableKey)) { $chosen = $pinMap[$tableKey] }
    elseif ($pinMap.ContainsKey($leafKey)) { $chosen = $pinMap[$leafKey] }
    elseif ($candidates.Count -ge 1) {
      $siblings = @($groups | Where-Object { @($_.files) -contains $candidates[0] })
      if ($candidates.Count -gt 1 -or $siblings.Count -gt 0) {
        $names = @(foreach ($g in $siblings) { foreach ($f in @($g.files)) { Split-Path $f -Leaf } }) + @($candidates | ForEach-Object { Split-Path $_ -Leaf })
        $ambiguous.Add($table.Name + ' -> ' + $leaf + ' (could be ' + (($names | Sort-Object -Unique) -join ', ') + ')')
        continue
      }
      $chosen = $candidates[0]
    }
    if ($null -eq $chosen) { $Log.Add("NOLINK`t" + $table.Name + "`t" + $leaf); continue }
    $table.Connect = ';DATABASE=' + $chosen
    $table.RefreshLink()
    $Log.Add("RELINK`t" + $table.Name + "`t" + (Split-Path $chosen -Leaf))
  }
  if ($ambiguous.Count -gt 0) {
    $db.Close()
    return 'ambiguous link: ' + ($ambiguous -join '; ') + '. Name the backend with --backend <table or file name>=<supplied file>'
  }
  # A case's rows replace the table's, through the link where the table is linked: the
  # backend written is the copy just re-pointed at. Rows go in as SQL: a DAO field's Value
  # cannot be assigned from PowerShell, whose COM binder takes it for a string.
  $failure = ''
  try {
    if ($Data) {
      $caseData = ConvertFrom-Json (Get-Content -Raw -Encoding UTF8 -LiteralPath $Data)
      foreach ($prop in $caseData.tables.PSObject.Properties) {
        $name = [string]$prop.Name
        $types = @{}
        foreach ($f in $db.TableDefs.Item($name).Fields) { $types[[string]$f.Name] = [int]$f.Type }
        $db.Execute("DELETE FROM [$name]", 128)
        $n = 0
        foreach ($row in @(foreach ($r in $prop.Value) { $r })) {
          $cells = @($row.PSObject.Properties)
          foreach ($cell in $cells) { if (-not $types.ContainsKey([string]$cell.Name)) { throw "table $name has no field $($cell.Name)" } }
          $columns = ($cells | ForEach-Object { '[' + $_.Name + ']' }) -join ', '
          $values = ($cells | ForEach-Object { Sql-Literal $_.Value $types[[string]$_.Name] ([string]$_.Name) }) -join ', '
          $db.Execute("INSERT INTO [$name] ($columns) VALUES ($values)", 128)
          $n++
        }
        $Loaded[$name] = $n
        $Log.Add("LOADED`t$name`t$n")
      }
    }
  } catch {
    $failure = 'loading the case: ' + $_.Exception.Message
    $Log.Add("FAIL`tload`t" + $_.Exception.Message)
  }
  $db.Close()
  return $failure
}

function Read-Rows($Recordset) {
  # The rows as the parity comparator reads them: a date at midnight is `yyyy-MM-dd`.
  $rows = New-Object System.Collections.Generic.List[object]
  while (-not $Recordset.EOF) {
    $row = [ordered]@{}
    foreach ($f in $Recordset.Fields) {
      $v = $f.Value
      if ($v -is [DateTime]) {
        $v = if ($v.TimeOfDay.Ticks -eq 0) { $v.ToString('yyyy-MM-dd') } else { $v.ToString('yyyy-MM-ddTHH:mm:ss') }
      } elseif ($v -is [System.DBNull]) { $v = $null }
      $row[[string]$f.Name] = $v
    }
    $rows.Add($row)
    $Recordset.MoveNext()
  }
  return , $rows.ToArray()
}

function Remove-Code($App, [int]$Type, [string]$Name, [string]$File, $Log) {
  # $Type is Access's object type: 2 a form, 3 a report. The definition text is in the
  # database's code page, whose trail bytes never fall on CR or LF, so lines are matched on
  # ASCII markers and copied as bytes; only the procedures' names are read in the code page,
  # because a section can carry a name that is not ASCII.
  $ascii = [System.Text.Encoding]::ASCII
  $App.SaveAsText($Type, $Name, $File)
  $bytes = [System.IO.File]::ReadAllBytes($File)
  $out = New-Object System.IO.MemoryStream
  $start = 0; $coded = $false; $codeAt = -1
  for ($i = 0; $i -lt $bytes.Length - 1; $i++) {
    if ($bytes[$i] -eq 13 -and $bytes[$i + 1] -eq 10) {
      $lineStart = $start
      $line = if ($i -gt $start) { $bytes[$start..($i - 1)] } else { @() }
      $start = $i + 2; $i++
      $t = if ($line.Length) { $ascii.GetString($line) } else { '' }
      if ($t -match '^CodeBehindForm') { $coded = $true; $codeAt = $lineStart; break }
      if ($t -match '^\s*HasModule\b' -or $t -match '="\[Event Procedure\]"') { $coded = $true; continue }
      if ($t -match '^\s*Checksum\b') { continue }
      if ($line.Length) { $out.Write($line, 0, $line.Length) }
      $out.WriteByte(13); $out.WriteByte(10)
    }
  }
  # Without code there is nothing to remove, and nothing is rebuilt.
  if (-not $coded) { $Log.Add("STRIP none`t$Name"); return @() }
  $procs = @()
  if ($codeAt -ge 0) {
    $code = [System.Text.Encoding]::Default.GetString($bytes, $codeAt, $bytes.Length - $codeAt)
    $procs = @([regex]::Matches($code, '(?im)^\s*(?:Private\s+|Public\s+)?Sub\s+(\w+_\w+)\s*\(') | ForEach-Object { $_.Groups[1].Value })
  }
  [System.IO.File]::WriteAllBytes($File, $out.ToArray())
  try {
    # Loaded under a scratch name and swapped in only once it loaded: a failure leaves the
    # object as it was, where deleting it first left nothing to open.
    $temp = 'ak_strip_' + [guid]::NewGuid().ToString('N').Substring(0, 8)
    $App.LoadFromText($Type, $temp, $File)
    $App.DoCmd.DeleteObject($Type, $Name)
    $App.DoCmd.Rename($Name, $Type, $temp)
    $Log.Add("STRIP-ROUTE`t$Name`ttext")
  } catch {
    # Some files cancel DeleteObject on an object with a module ("The DeleteObject action was
    # canceled"). In design view, HasModule set off deletes the module instead.
    $Log.Add("STRIP-ROUTE`t$Name`tdesign`t" + $_.Exception.Message)
    try {
      if ($Type -eq 3) { $App.DoCmd.OpenReport($Name, 1); $open = $App.Reports.Item($Name) }
      else { $App.DoCmd.OpenForm($Name, 1); $open = $App.Forms.Item($Name) }
      [void][System.__ComObject].InvokeMember('HasModule', [System.Reflection.BindingFlags]::SetProperty, $null, $open, @($false))
      $App.DoCmd.Close($Type, $Name, 1)
    } finally {
      try { $App.DoCmd.Close($Type, $Name, 2) } catch { }
    }
  }
  $Log.Add("STRIPPED`t$Name`t" + ($procs -join ','))
  return $procs
}

$script:AkStateFile = ''
function Add-State($App, [string]$File, $Log) {
  # The module is written in the system's code page, as SaveAsText writes one: a variable can
  # carry a name that is not ASCII.
  if (-not $File) { return }
  $text = [System.IO.File]::ReadAllText($File, (New-Object System.Text.UTF8Encoding $false))
  [System.IO.File]::WriteAllText($File, $text, [System.Text.Encoding]::Default)
  $App.LoadFromText(5, 'AkState', $File)
  $script:AkStateFile = $File
  $Log.Add("STATE`t" + ((@($text -split "`r`n") | Where-Object { $_ -match '^  \S' } | ForEach-Object { $_.Trim() }) -join '; '))
}

function Set-State($App) {
  # Before each opening: the application's own code, or an error, can have changed or cleared it.
  if ($script:AkStateFile) { [void]$App.Run('AkSetState') }
}
