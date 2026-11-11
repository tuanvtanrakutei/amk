# Shared by the capture scripts that run part of the application on a DISPOSABLE copy
# (`capture_report_output.ps1`, `capture_export_output.ps1`). Dot-source it; never point it at
# an original.
#
# Initialize-Copy prepares the copy through DAO before Access opens it: no start-up form,
# every link whose target has the name of a supplied backend re-pointed at that backend's
# copy, and, with -Data, each named table emptied and refilled with the case's rows, so a
# case written for the replacement runs on the legacy system too. It returns '' or why the
# case could not be loaded.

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

function Initialize-Copy([string]$Database, [string]$Backends, [string]$Data, $Log, $Loaded) {
  $dao = New-Object -ComObject DAO.DBEngine.36
  $db = $dao.OpenDatabase($Database)
  try { $db.Properties.Delete('StartupForm'); $Log.Add('STARTUP removed') } catch { $Log.Add('STARTUP none') }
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
        $Log.Add("RELINK`t" + $table.Name)
      }
    }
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
