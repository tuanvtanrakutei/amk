param(
  [Parameter(Mandatory = $true)][string]$Database,
  [string]$Backends = "",
  [string]$Pins = "",
  [Parameter(Mandatory = $true)][string]$Steps,
  [string]$Data = "",
  [Parameter(Mandatory = $true)][string]$Out,
  [Parameter(Mandatory = $true)][string]$PidFile,
  [ValidateSet('keep', 'strip')][string]$Code = 'strip'
)
# Replays one exporting procedure of a DISPOSABLE copy, step by step, the way its code runs
# them. Called by capture_export_output.py, which reads the steps out of the code,
# makes the copies and points every export at a file of its own; never point this at an
# original.
#
# -Steps names a JSON file: a list of steps, each one of
#   {"kind": "delete_table", "name": ...}       DoCmd.DeleteObject acTable (a missing table is not an error,
#                                               as the code's `On Error Resume Next` around it makes it)
#   {"kind": "open_query", "name": ...}         DoCmd.OpenQuery: an action query runs, a select query's
#                                               datasheet is closed again
#   {"kind": "run_sql", "sql": ...}             DoCmd.RunSQL
#   {"kind": "execute", "sql": ...}             CurrentDb.Execute
#   {"kind": "export", "seq": n, "verb": "TransferSpreadsheet"|"TransferText"|"OutputTo", ...}
# Warnings are off for the whole run, as the procedures set them: an action query's
# confirmation would otherwise wait for a person.
#
# After each export the rows of the exported table or query are read, as the file was
# written; the result lists per export whether it ran, its rows and its error.
#
# -Code strip deletes the standard modules on the copy first: where this host cannot load the
# application's VBA, a query calling one of its functions raises the VBA editor's error dialog,
# which waits for a person; without the module it fails with an error instead.
$ErrorActionPreference = 'Stop'
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class AkExport {
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
}
"@
. (Join-Path $PSScriptRoot 'access_copy.ps1')
$log = New-Object System.Collections.Generic.List[string]
$result = [ordered]@{ exports = @(); loaded = [ordered]@{}; stripped = $false; removed = @(); error = '' }
$utf8 = New-Object System.Text.UTF8Encoding $false

$result.error = Initialize-Copy $Database $Backends $Data $log $result.loaded $Pins
if ($result.error) {
  [System.IO.File]::WriteAllText($PidFile, '0')
  $result.log = $log.ToArray()
  [System.IO.File]::WriteAllText($Out, (ConvertTo-Json -InputObject $result -Depth 8), $utf8)
  exit 0
}
# PowerShell 5.1 writes a JSON array as one object; the pipe unrolls it.
$plan = @((ConvertFrom-Json (Get-Content -Raw -Encoding UTF8 -LiteralPath $Steps)) | ForEach-Object { $_ })

$app = New-Object -ComObject Access.Application
try { $app.AutomationSecurity = 1 } catch { }
$h = [IntPtr]$app.hWndAccessApp()
$accessPid = [uint32]0
[AkExport]::GetWindowThreadProcessId($h, [ref]$accessPid) | Out-Null
[System.IO.File]::WriteAllText($PidFile, "$accessPid")
$app.OpenCurrentDatabase($Database, $false)
# OutputTo refuses to run in a hidden Access ("isn't available now").
$app.Visible = $true
$exports = New-Object System.Collections.Generic.List[object]
try {
  if ($Code -eq 'strip') {
    $modules = @(foreach ($m in $app.CurrentProject.AllModules) { [string]$m.Name })
    foreach ($m in $modules) { $app.DoCmd.DeleteObject(5, $m) }
    $result.stripped = $modules.Count -gt 0
    $result.removed = $modules
    $log.Add("STRIPPED`t" + ($modules -join ','))
  }
  $app.DoCmd.SetWarnings($false)
  $failed = $false
  foreach ($step in $plan) {
    $kind = [string]$step.kind
    if ($failed -and $kind -ne 'export') { continue }
    if ($kind -eq 'delete_table') {
      try { $app.DoCmd.DeleteObject(0, [string]$step.name); $log.Add("DELETED`t" + $step.name) }
      catch { $log.Add("DELETE none`t" + $step.name) }
      continue
    }
    try {
      if ($kind -eq 'open_query') {
        $app.DoCmd.OpenQuery([string]$step.name, 0, 1)
        try { $app.DoCmd.Close(1, [string]$step.name, 2) } catch { }
        $log.Add("QUERY`t" + $step.name)
      } elseif ($kind -eq 'run_sql') {
        $app.DoCmd.RunSQL([string]$step.sql)
        $log.Add("RUNSQL`t" + $step.sql)
      } elseif ($kind -eq 'execute') {
        $app.CurrentDb().Execute([string]$step.sql, 128)
        $log.Add("EXECUTE`t" + $step.sql)
      } elseif ($kind -eq 'export') {
        $entry = [ordered]@{ seq = [int]$step.seq; ran = $false; range_dropped = $false; fields = @(); rows = @(); error = '' }
        if ($failed) {
          $entry.error = 'not run: an earlier step failed'
          $exports.Add($entry)
          continue
        }
        try {
          $file = [string]$step.file
          $verb = [string]$step.verb
          if ($verb -eq 'TransferSpreadsheet') {
            $range = if ($step.range) { [string]$step.range } else { [Type]::Missing }
            $names = if ($null -ne $step.has_field_names) { [bool]$step.has_field_names } else { [Type]::Missing }
            $existed = Test-Path -LiteralPath $file
            try {
              $app.DoCmd.TransferSpreadsheet(1, [int]$step.type, [string]$step.source, $file, $names, $range)
            } catch {
              # A range names a sheet of a workbook that already exists; Access 2003 refuses it on
              # a new file ("'<sheet>$A:J' is not a valid name"). With no workbook supplied, the
              # rows are written to a new file without the range, and the result says so.
              if ($existed -or -not $step.range) { throw }
              $app.DoCmd.TransferSpreadsheet(1, [int]$step.type, [string]$step.source, $file, $names)
              $entry.range_dropped = $true
              $log.Add("RANGE dropped`t" + $step.seq + "`t" + $_.Exception.Message)
            }
          } elseif ($verb -eq 'TransferText') {
            $spec = if ($step.spec) { [string]$step.spec } else { [Type]::Missing }
            $names = if ($null -ne $step.has_field_names) { [bool]$step.has_field_names } else { [Type]::Missing }
            $app.DoCmd.TransferText([int]$step.type, $spec, [string]$step.source, $file, $names)
          } else {
            $app.DoCmd.OutputTo([int]$step.object_type, [string]$step.source, [string]$step.format, $file, $false)
          }
          $entry.ran = $true
          $log.Add("EXPORT`t" + $step.seq + "`t" + $verb + "`t" + $step.source)
          $rs = $app.CurrentDb().OpenRecordset([string]$step.source, 4)
          $entry.fields = @(foreach ($f in $rs.Fields) { [string]$f.Name })
          $entry.rows = Read-Rows $rs
          $rs.Close()
        } catch {
          $entry.error = $_.Exception.Message
          if (-not $entry.ran) { $failed = $true }
          $log.Add("FAIL`texport " + $step.seq + "`t" + $_.Exception.Message)
        }
        $exports.Add($entry)
        continue
      } else {
        $log.Add("SKIP`t" + $kind)
      }
    } catch {
      # The procedures stop at their error handler on the first failure; so does the replay.
      $failed = $true
      $result.error = "$kind " + [string]$step.name + [string]$step.sql + ': ' + $_.Exception.Message
      $log.Add("FAIL`t$kind`t" + $_.Exception.Message)
    }
  }
} catch {
  $result.error = $_.Exception.Message
  $log.Add("FAIL`t" + $_.Exception.Message)
} finally {
  try { $app.DoCmd.SetWarnings($true) } catch { }
  # Whatever failed, Access closes: a copy left open keeps its lock file, and the caller's
  # temporary folder cannot be removed.
  try { $app.CloseCurrentDatabase() } catch { }
  try { $app.Quit() } catch { }
  [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
}
$result.exports = $exports.ToArray()
$result.log = $log.ToArray()
[System.IO.File]::WriteAllText($Out, (ConvertTo-Json -InputObject $result -Depth 8), $utf8)
