[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Snapshot,
    [Parameter(Mandatory = $true)][string]$DatabaseId,
    [Parameter(Mandatory = $true)][string]$SessionId,
    [Parameter(Mandatory = $true)][string]$OutputDir,
    [string]$PasswordEnvironment = '',
    # Which runtime to drive, declared rather than inferred. COM resolves a bare
    # ProgId to whichever Office registered itself last; a version-qualified one
    # ('Access.Application.11') pins the install the caller actually means.
    [string]$AccessProgId = 'Access.Application',
    [string]$DaoProgId = 'DAO.DBEngine.36',
    # Skip the Access host entirely and keep only the DAO tier.
    [switch]$SkipObjectExport,
    # msoAutomationSecurityForceDisable by default. Suppressing macros keeps an
    # unattended run from stalling in the VBA debugger, and on an application whose
    # startup code relinks stale table connections it also suppresses the repair the
    # application depends on - so a faithful run needs to be able to allow them.
    [ValidateSet('force_disable', 'allow')][string]$AutomationSecurity = 'force_disable',
    # Do not register forms, reports, macros, modules or queries at all. Use this when an
    # imported export of the same database supplies them: without it both adapters
    # describe the same objects and the bundle counts every one of them twice.
    [switch]$SkipObjectInventory,
    # Show the Access host so an operator can dismiss dialogs it raises. A database
    # whose VBA project has a broken reference throws a modal "Error in loading DLL"
    # while opening - before any macro runs, so AutomationSecurity cannot prevent it -
    # and a hidden host then waits forever on a dialog nobody can see. This makes the
    # attended run possible instead of leaving the objects unexportable.
    [switch]$VisibleHost
)

$ErrorActionPreference = 'Stop'

# Enough of specifications/dao-field-types.yaml to make an exclusion line readable.
# `type = 10` tells a reviewer nothing; `Text` tells them what Access shows in the
# designer. An unmapped code prints as its own number rather than being guessed at,
# and tests/test_import_errors_rule.py holds this against the specification.
$daoTypeNames = @{
    1 = 'Boolean'; 2 = 'Byte'; 3 = 'Integer'; 4 = 'Long'; 5 = 'Currency'; 6 = 'Single';
    7 = 'Double'; 8 = 'Date'; 9 = 'Binary'; 10 = 'Text'; 11 = 'LongBinary'; 12 = 'Memo';
    15 = 'GUID'; 16 = 'BigInt'; 17 = 'VarBinary'; 18 = 'Char'; 19 = 'Numeric';
    20 = 'Decimal'; 21 = 'Float'; 22 = 'Time'; 23 = 'TimeStamp'; 101 = 'Attachment';
    109 = 'ComplexText'
}

function Format-FieldShape($Fields) {
    # Field names with their Access types, in the order the table declares them.
    $parts = @()
    foreach ($field in $Fields) {
        $name = if ($daoTypeNames.ContainsKey($field.type)) { $daoTypeNames[$field.type] } else { ('type {0}' -f $field.type) }
        $parts += ('{0}({1})' -f $field.name, $name)
    }
    return ($parts -join ' / ')
}

# The three field names Access gives an ImportErrors table, in the UI language that
# created it. Measured on one backend where both spellings exist: its two genuine
# error tables read `エラー / フィールド / 行` and its two business masters caught by
# the same shape read `<code> / <name> / <class code>`.
#
# The field names, not the table name. The table name is user-editable and localized,
# and this corpus already has a legitimate table matching the Japanese word for
# "error"; these three names are Access's own and a person never types them. Add a
# locale here rather than loosening the comparison. The identical list is in
# tools/ExportAccessObjects.bas and tests/test_import_errors_rule.py holds the two
# against each other, because two routes drifting apart is what A21 was.
#
# Spelled as code points because Windows PowerShell reads a BOM-less script in the
# host's ANSI code page: this file's Japanese *comments* already arrive mojibake there
# and nobody notices, and a literal doing the same would silently stop matching.
# `-join` on each, not `+` between code points: `[char] + [char], [char]` binds the
# comma tighter and PowerShell then renders `string + array` as one space-separated
# string, which turned this list into a single element that matched nothing. The run
# on a real backend is what found it.
$importErrorsFieldNames = @(
    @('Error', 'Field', 'Row'),
    @(
        (-join ([char]0x30A8, [char]0x30E9, [char]0x30FC)),
        (-join ([char]0x30D5, [char]0x30A3, [char]0x30FC, [char]0x30EB, [char]0x30C9)),
        (-join ([char]0x884C))
    )
)

function Normalize-AccessName([string]$Name) {
    # What Access object identity means here: NFKC and case-folded, so a half-width
    # `ｴﾗｰ` and a full-width `エラー` are the one name they are on screen. The kit
    # already decided this for the import manifest's conflict key.
    if ($null -eq $Name) { return '' }
    return ([string]$Name).Normalize([System.Text.NormalizationForm]::FormKC).Trim().ToLowerInvariant()
}

function Test-ImportErrorsShape($Fields) {
    # Exactly Error(Text) / Field(Text) / Row(Long): dbText=10, dbLong=4.
    if ($null -eq $Fields -or @($Fields).Count -ne 3) { return $false }
    $three = @($Fields)
    return ($three[0].type -eq 10 -and $three[1].type -eq 10 -and $three[2].type -eq 4)
}

function Test-ImportErrorsNaming($Fields) {
    # The second condition. Shape alone dropped two business masters out of one
    # backend and recorded nothing but their names, so nobody could see it had.
    $three = @($Fields)
    if ($three.Count -ne 3) { return $false }
    $actual = @($three | ForEach-Object { Normalize-AccessName $_.name })
    foreach ($candidate in $importErrorsFieldNames) {
        $expected = @($candidate | ForEach-Object { Normalize-AccessName $_ })
        if ($actual[0] -eq $expected[0] -and $actual[1] -eq $expected[1] -and $actual[2] -eq $expected[2]) {
            return $true
        }
    }
    return $false
}

function Get-NameDigest([string]$Name) {
    $sha1 = [System.Security.Cryptography.SHA1]::Create()
    try {
        $digest = $sha1.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($Name))
    } finally {
        $sha1.Dispose()
    }
    return (-join ($digest[0..3] | ForEach-Object { $_.ToString('x2') }))
}

function Get-SafeName([string]$Name) {
    # Keep the object's real name. NTFS stores Japanese filenames perfectly well, and
    # an earlier version replaced every non-[A-Za-z0-9_.-] character with an
    # underscore - which turned an entire Japanese application into unreadable
    # `_______-84e869a1.txt` files and forced a hash suffix to undo the collisions the
    # sanitize had just created. Only characters Windows genuinely forbids in a file
    # name are replaced, and the digest is appended solely when the name had to be
    # altered or truncated, so it can no longer collide.
    # Name the set rather than asking the host for it. `GetInvalidFileNameChars()`
    # returns the *running* platform's set, and on Linux that is only NUL and `/`,
    # so `q:x` came back unaltered there and `c_d-<digest>` on Windows - the same
    # function producing two different names for one object. `evidence-layout.yaml`
    # requires this script and `tools/ExportAccessObjects.bas` to write the same
    # container names, the .bas already hard-codes this list, and an exported tree
    # has to be checked out on Windows whatever host produced it.
    $illegal = [regex]::Escape((-join (0..31 | ForEach-Object { [char]$_ })) + '<>:"/\|?*')
    $sanitized = ($Name -replace "[$illegal]", '_')
    $altered = $sanitized -ne $Name
    if ([string]::IsNullOrWhiteSpace($sanitized)) {
        $sanitized = 'object'
        $altered = $true
    }
    # Leave headroom under the 255-character path component limit for the extension
    # and any digest suffix.
    if ($sanitized.Length -gt 120) {
        $sanitized = $sanitized.Substring(0, 120)
        $altered = $true
    }
    # A trailing dot or space is legal in the string but not on disk.
    $trimmed = $sanitized.TrimEnd('.', ' ')
    if ($trimmed -ne $sanitized) {
        $sanitized = if ([string]::IsNullOrEmpty($trimmed)) { 'object' } else { $trimmed }
        $altered = $true
    }
    # CON, PRN, NUL, COM1 and friends cannot be used as a file name on Windows even
    # with an extension, so a query legitimately named one of them needs the suffix.
    if ($sanitized -match '^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$') { $altered = $true }
    if ($altered) { return ('{0}-{1}' -f $sanitized, (Get-NameDigest $Name)) }
    return $sanitized
}

function Redact-Connection([string]$Value) {
    if ([string]::IsNullOrWhiteSpace($Value)) { return '' }
    # The key must start a word: without the guard `UID` matched inside a form's
    # `GUID = Begin` block, and the value ran to the next `;` - in a SaveAsText
    # export that is the rest of the file, so every form lost its sections,
    # controls and code. The value also stops at a line end or a closing quote, so
    # one key cannot redact the lines after it; an opening quote is kept so a value
    # written as a VBA string literal is redacted rather than skipped.
    $redacted = $Value -replace '(?i)(?<![A-Z0-9])(PWD|PASSWORD|TOKEN|SECRET|API[_-]?KEY)\s*=\s*("?)[^;\r\n"]*', '$1=$2<REDACTED>'
    return $redacted -replace '(?i)(?<![A-Z0-9])(UID|USER ID)\s*=\s*("?)[^;\r\n"]*', '$1=$2<REDACTED>'
}

function Scrub-Export([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $text = Get-Content -Raw -LiteralPath $Path
    $text = Redact-Connection $text
    Set-Content -LiteralPath $Path -Value $text -Encoding UTF8
}

function Resolve-ActiveXClass([string]$ProgId) {
    # A VBA reference resolves through the CLSID; embedding a control resolves through
    # the ProgID and its TypeLib. Those can be registered into different registry
    # views, so a reference reporting broken=false says nothing about whether the
    # control will load. Read from this process, whose bitness matches the Access host.
    $result = [ordered]@{ prog_id = $ProgId; registered = $false; clsid = ''; server = ''; server_exists = $false; type_lib = ''; type_lib_registered = $false }
    $sep = [char]92
    foreach ($classesRoot in @('HKLM:\SOFTWARE\Classes', 'HKCU:\SOFTWARE\Classes')) {
        try {
            $clsid = (Get-ItemProperty -Path ($classesRoot + $sep + $ProgId + $sep + 'CLSID') -ErrorAction Stop).'(default)'
            if (-not [string]::IsNullOrWhiteSpace($clsid)) { break }
        } catch { $clsid = '' }
    }
    if ([string]::IsNullOrWhiteSpace($clsid)) { return $result }
    $result.registered = $true
    $result.clsid = [string]$clsid
    foreach ($hive in @('HKLM:\SOFTWARE\Classes\CLSID', 'HKCU:\SOFTWARE\Classes\CLSID')) {
        $key = $hive + $sep + $clsid
        try {
            $server = (Get-ItemProperty -Path ($key + $sep + 'InprocServer32') -ErrorAction Stop).'(default)'
            if (-not [string]::IsNullOrWhiteSpace($server)) {
                $result.server = [string]$server
                $result.server_exists = Test-Path -LiteralPath ([string]$server)
            }
        } catch {}
        try {
            $lib = (Get-ItemProperty -Path ($key + $sep + 'TypeLib') -ErrorAction Stop).'(default)'
            if (-not [string]::IsNullOrWhiteSpace($lib)) { $result.type_lib = [string]$lib }
        } catch {}
        if ($result.server -ne '') { break }
    }
    if (-not [string]::IsNullOrWhiteSpace($result.type_lib)) {
        # A control whose type library is registered only in the other view is exactly
        # the defect this exists to catch, so the check has to read from here.
        $result.type_lib_registered = (Test-Path -LiteralPath ('HKLM:\SOFTWARE\Classes\TypeLib' + $sep + $result.type_lib))
    }
    return $result
}

function Get-DbProperty($Database, [string]$Name) {
    try { return [string]$Database.Properties.Item($Name).Value } catch { return '' }
}

function Add-Component($List, [string]$Kind, [string]$Name, [string]$SourcePath, [string]$Container, [hashtable]$Metadata, [string]$Text = '') {
    $id = ('{0}:{1}:{2}' -f $DatabaseId, $Kind, $Name)
    $component = [ordered]@{
        id = $id
        kind = $Kind
        name = $Name
        container = $Container
        module_hint = $Container
        source_paths = @($SourcePath)
        depends_on = @()
        metadata = $Metadata
    }
    # Code records travel with their text so the bundle can write real content
    # instead of an empty file next to a correct-looking inventory entry.
    if (-not [string]::IsNullOrEmpty($Text)) { $component['text'] = $Text }
    [void]$List.Add($component)
}

$snapshotPath = (Resolve-Path -LiteralPath $Snapshot).Path
# Hash the snapshot before Access opens it. Access keeps the file handle for a
# moment after Quit(), so hashing at the end raced the release and threw
# FileReadError, killing the script before it could write access-extraction.json
# and taking every collected warning with it. Opening the database also mutates
# it (lock bookkeeping, AutoExec), so the pre-open digest is the one that
# actually matches the source the caller handed us.
$snapshotHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $snapshotPath).Hash.ToLowerInvariant()
$root = [System.IO.Path]::GetFullPath($OutputDir)
$directories = @('forms', 'reports', 'macros', 'vba', 'queries', 'schema')
New-Item -ItemType Directory -Path $root -Force | Out-Null
foreach ($directory in $directories) {
    New-Item -ItemType Directory -Path (Join-Path $root $directory) -Force | Out-Null
}

$components = [System.Collections.ArrayList]::new()
$warnings = [System.Collections.ArrayList]::new()
# What this run did, as against what a person must act on. The two channels are the
# whole of A25: every diagnostic used to travel as a warning, the bundle classified it
# by its opening word, and a line with no marker was counted as an object that could
# not be read - so a perfect managed acquisition reported two failures, every time.
#
# The rule for deciding, and it is the reason this is a second collection rather than
# a third prefix: a *warning* is something a person must act on, whether the fault is
# the kit's (a table that would not read) or the application's (an ActiveX control
# that cannot load). A *note* states what this run chose to do, so that a reader can
# weigh the evidence it produced. Neither is the other's fallback.
$notes = [System.Collections.ArrayList]::new()
$tables = [System.Collections.ArrayList]::new()
# Every import/export specification this database has saved. Not only the ones a text
# link points at: a specification can be named by code, and one application named four from VBA with
# no text link anywhere (A44). Empty when the database saved none.
$imexSpecs = [System.Collections.ArrayList]::new()
$relations = [System.Collections.ArrayList]::new()
# Set once the relation loop has walked the whole collection. Until then `relations` is
# left out of the result: an empty list means "read, none declared", and a DAO tier that
# never reached the loop must not say that.
$relationsRead = $false
$references = [System.Collections.ArrayList]::new()
$application = $null
$automationUsed = $false
$skippedTables = 0
$skippedQueries = 0
# One line per table the shape rule drops, carrying its three field names. An
# exclusion whose evidence is destroyed by the exclusion can only be trusted, never
# reviewed: with the name alone nobody can tell `Error / Field / Row`, which is
# Access's own bookkeeping, from `<code> / <name> / <count>`, which is a business master.
# Backlog A22.
$excludedByShape = [System.Collections.ArrayList]::new()
# And one line per table the shape rule *would* have dropped before it had a second
# condition. Without these the tightening is invisible: after it, the excluded list
# holds only genuine error tables, and nothing shows how close a real master came.
$keptDespiteShape = [System.Collections.ArrayList]::new()
$macroNames = [System.Collections.Generic.HashSet[string]]::new()
$database = $null
$status = 'EXTRACTED'
$databasePassword = if ([string]::IsNullOrWhiteSpace($PasswordEnvironment)) { '' } else { [Environment]::GetEnvironmentVariable($PasswordEnvironment) }
if (-not [string]::IsNullOrWhiteSpace($PasswordEnvironment) -and $null -eq $databasePassword) {
    throw "Password environment variable is not set: $PasswordEnvironment"
}

$isAdp = [System.IO.Path]::GetExtension($snapshotPath).ToLowerInvariant() -eq '.adp'
$objectIndex = @{}
$projectContext = [ordered]@{
    access_version = ''
    process_bitness = if ([IntPtr]::Size -eq 8) { '64-bit' } else { '32-bit' }
    file_format = [System.IO.Path]::GetExtension($snapshotPath).TrimStart('.').ToLowerInvariant()
    startup_form = ''
    startup_show_db_window = ''
    autoexec_present = $false
    conditional_compilation_constants = ''
    references = $references
}

# The two tables that define a text link's columns, read only when a link needs them.
#
# One application links six delimited text files, every one declaring `FMT=Delimited;HDR=NO;IMEX=2`
# and `DSN=<spec name>`. With `HDR=NO` there is no header row, so a column's meaning is
# positional, and the `DSN=` says where the positions are defined: `MSysIMEXSpecs` and
# `MSysIMEXColumns`, inside the database. Both are ordinary Jet tables and readable
# through DAO, unlike the `MSys*` tables the loop below skips for want of read-
# definitions permission.
#
# Excluding them cost the layout of the entire inbound boundary. All six linked tables
# reported `read_error` - "could not find the object 'order.txt'" - with `columns: 0`,
# because the share was not mounted when the database was acquired, and Access cannot
# enumerate a text link's columns without reading the file. So the only copy of that
# layout which does not depend on the upstream file being reachable was the one being
# skipped, and Phase 3 was published as inference on that basis. Backlog A17.
#
# Every field of every row is emitted rather than a chosen few. The column names of
# these two tables are Access's own and are not verified here against a live database,
# so naming a subset is how a rename or a version difference would silently drop the
# very evidence this exists to capture. Joining `SpecID` is left to the consumer, where
# it can be tested.
function Read-ImexSpecifications($Database, $Collector) {
    foreach ($tableName in @('MSysIMEXSpecs', 'MSysIMEXColumns')) {
        try {
            $recordset = $Database.OpenRecordset("SELECT * FROM [$tableName]")
        } catch {
            # A database with no saved specification has no such table. That is not a
            # failure: it means no link declared a DSN, or the spec was deleted after
            # the link was made - which is itself worth recording, because the link
            # then has no declared layout anywhere.
            $Collector.Add([ordered]@{ table = $tableName; status = 'absent'; reason = "$($_.Exception.Message)"; rows = @() }) | Out-Null
            continue
        }
        try {
            $rows = @()
            while (-not $recordset.EOF) {
                $row = [ordered]@{}
                foreach ($field in $recordset.Fields) {
                    $value = $null
                    try { $value = $field.Value } catch {}
                    $row[[string]$field.Name] = if ($null -eq $value) { $null } else { [string]$value }
                }
                $rows += $row
                $recordset.MoveNext()
            }
            $Collector.Add([ordered]@{ table = $tableName; status = 'read'; reason = ''; rows = $rows }) | Out-Null
        } catch {
            $Collector.Add([ordered]@{ table = $tableName; status = 'read_error'; reason = "$($_.Exception.Message)"; rows = @() }) | Out-Null
        } finally {
            try { $recordset.Close() } catch {}
        }
    }
}

# Reads everything the Jet layer knows: schema, queries, and the object inventory.
# Called with a DAO Database, which can come from DAO itself or, for an ADP, from
# the Access host.
function Read-JetLayer($Database) {
    foreach ($table in $Database.TableDefs) {
        # Every Access database carries MSys* system tables whose definitions the DAO
        # account cannot read ("no read definitions permission for table or query
        # 'MSysACEs'"). They are Access's own bookkeeping, never business schema, so
        # they are skipped rather than reported as failures.
        $tableName = [string]$table.Name
        if ($tableName -like 'MSys*') { continue }
        # Temporary/work tables Access leaves behind, excluded by the same rule this
        # package's own exporter applies in tools/ExportAccessObjects.bas.
        if ($tableName -like '~*') { $script:skippedTables++; continue }
        # Read the link metadata first. A table linked to a missing external file
        # throws when its fields are enumerated, and those are exactly the tables that
        # define the application's boundary - losing them loses the boundary evidence
        # Phase 1 depends on.
        $connect = ''
        $sourceTableName = ''
        try {
            $connect = Redact-Connection ([string]$table.Connect)
            $sourceTableName = [string]$table.SourceTableName
        } catch {}
        $linked = -not [string]::IsNullOrWhiteSpace($connect)
        # One unreadable table must never abort the whole extraction. Before this
        # guard a single failure ended the run at that table and silently dropped
        # every later table plus all queries, forms, reports and modules.
        try {
            $fields = @()
            foreach ($field in $table.Fields) {
                # `LEGACY_EVIDENCE.md` names table definitions as a place business rules
                # live and lists these four properties by name, and its manual-export
                # instructions tell an operator to dump them. Reading name/type/size/
                # required only made this extractor produce weaker evidence than the
                # manual path the same package documents. A72.
                #
                # Each property is read on its own. A linked table's fields raise on
                # some of them depending on what the link supports, and one refusal
                # must not cost the other three or the field itself.
                $default = $null
                $validationRule = $null
                $validationText = $null
                $allowZeroLength = $null
                $attributes = $null
                try { $default = [string]$field.DefaultValue } catch {}
                try { $validationRule = [string]$field.ValidationRule } catch {}
                try { $validationText = [string]$field.ValidationText } catch {}
                try { $allowZeroLength = [bool]$field.AllowZeroLength } catch {}
                try { $attributes = [int]$field.Attributes } catch {}
                # An empty string and an unset property are different facts: Access
                # writes "" for a text field defaulting to the empty string, and the
                # property is absent when no default was ever set. Keeping $null
                # distinct from "" is what lets a catalogue say which one it saw.
                if ($default -eq '') { $default = $null }
                if ($validationRule -eq '') { $validationRule = $null }
                if ($validationText -eq '') { $validationText = $null }
                $fields += [ordered]@{ name = [string]$field.Name; type = [int]$field.Type; size = [int]$field.Size; required = [bool]$field.Required; default_value = $default; validation_rule = $validationRule; validation_text = $validationText; allow_zero_length = $allowZeroLength; attributes = $attributes }
            }
            $indexes = @()
            foreach ($index in $table.Indexes) {
                $indexFields = @()
                foreach ($indexField in $index.Fields) { $indexFields += [string]$indexField.Name }
                $indexes += [ordered]@{ name = [string]$index.Name; primary = [bool]$index.Primary; unique = [bool]$index.Unique; fields = $indexFields }
            }
            # Access creates an ImportErrors table for every failed import, and a
            # long-lived application accumulates hundreds of them: one older frontend
            # carried some two hundred against 22 real tables, which would have inflated the
            # bundle's own table inventory tenfold. They are identified by shape -
            # exactly Error(Text)/Field(Text)/Row(Long) - and never by table name,
            # because that name is localized and one legitimate table here also
            # matched the Japanese word for "error".
            #
            # All 208 of them share one field-name triple, `エラー / フィールド / 行`,
            # measured 2026-09-08. That is what makes the second condition safe: it
            # keeps every one of those exclusions and returns the two masters.
            #
            # Shape alone is not enough either, and a real backend proved it: two
            # business masters have exactly that shape and were dropped, leaving no
            # record but their names, so the exclusion could only be trusted. The
            # field names decide it, and both routes carry the same list. Backlog A22.
            $hasErrorsShape = Test-ImportErrorsShape $fields
            if ($hasErrorsShape -and (Test-ImportErrorsNaming $fields)) {
                $script:skippedTables++
                [void]$script:excludedByShape.Add(('EXCLUDED table {0}: {1} - Access ImportErrors shape and field names' -f $tableName, (Format-FieldShape $fields)))
            } else {
                if ($hasErrorsShape) {
                    [void]$script:keptDespiteShape.Add(('KEPT table {0}: {1} - the ImportErrors shape, but not its field names' -f $tableName, (Format-FieldShape $fields)))
                }
                # One Count(*) per local table, never a row. A linked table is not counted:
                # the query would reach another system, which this extraction was not asked
                # to do. It is kept with the reason, so a missing number is stated.
                $rowsCounted = $false
                $rowsValue = $null
                $rowsReason = ''
                if ($linked) {
                    $rowsReason = 'linked table: not counted, a count would reach the linked source'
                } else {
                    $counter = $null
                    try {
                        $counter = $Database.OpenRecordset(('SELECT Count(*) AS n FROM [{0}]' -f $tableName), 4)
                        $rowsValue = [int64]$counter.Fields.Item(0).Value
                        $rowsCounted = $true
                    } catch {
                        $rowsReason = [string]$_.Exception.Message
                    } finally {
                        if ($null -ne $counter) { try { $counter.Close() } catch {} }
                    }
                }
                [void]$tables.Add([ordered]@{ name = $tableName; source_table_name = $sourceTableName; connect = $connect; attributes = [int]$table.Attributes; fields = $fields; indexes = $indexes; rows = $rowsValue; rows_counted = $rowsCounted; rows_reason = $rowsReason; read_error = '' })
                # connect belongs on the component too. The bundle builds its linked-table
                # records from components, not from the tables array, so omitting it left the
                # boundary half-recorded: source_table_name gave the file or table name while
                # the location it lives in - here a mapped L: drive every linked table in the
                # application depends on - reached the bundle only inside an error sentence.
                Add-Component $components 'table' $tableName 'schema/tables.json' 'data' @{ linked = $linked; source_table_name = $sourceTableName; connect = $connect }
            }
        } catch {
            $script:status = 'PARTIAL'
            $reason = [string]$_.Exception.Message
            [void]$warnings.Add(('Could not read table {0}: {1}' -f $tableName, $reason))
            # Keep the identity and link target even when the definition is unreadable,
            # so an unreachable interface is recorded as a known boundary rather than
            # vanishing from the inventory.
            [void]$tables.Add([ordered]@{ name = $tableName; source_table_name = $sourceTableName; connect = $connect; attributes = 0; fields = @(); indexes = @(); read_error = $reason })
            Add-Component $components 'table' $tableName 'schema/tables.json' 'data' @{ linked = $linked; source_table_name = $sourceTableName; connect = $connect; read_error = $reason }
        }
    }
    # Only when a link needs them. Reading the specification tables unconditionally
    # would put Access bookkeeping in every bundle; reading them never cost A17 the
    # layout of an entire boundary. The condition is the link's own declaration, and
    # `Redact-Connection` leaves `DSN=` intact - it redacts credentials, not
    # specification names - so the collected connect strings are enough to decide.
    # Unconditionally, since A44. The gate used to be "some link declares DSN=", and
    # that is the wrong question twice over.
    #
    # A saved specification declares the column layout of a headerless feed, and it can
    # be named by CODE as easily as by a link: one application had NO text links and six saved
    # specifications, four of them called by name from VBA -
    # `TransferText acImportDelim, "<specification name>", ...` and three more - declaring the
    # layout of four inbound CSV feeds. The DAO tier cannot see a TransferText call at
    # all when `skip_object_export` is set, so the condition was never answerable here.
    #
    # And the old gate collected that application's six only by accident, because an ODBC connect
    # carries `DSN=` as well, where it names an ODBC data source rather than a
    # specification (A42). Fixing that accident without fixing the gate would have
    # dropped four inbound formats - measured, not supposed.
    #
    # Reading them always costs an application with no specifications an empty table.
    # Not reading them cost A17 the layout of an entire boundary.
    Read-ImexSpecifications $Database $imexSpecs
    # Counted in specifications, not in tables. `$imexSpecs.Count` is always two - the
    # two bookkeeping tables - so a note keyed on it announced specifications for a
    # backend that has none, which is the reader-facing half of the defect A44 fixed:
    # an empty table read is worth recording, and it is not worth announcing as a find.
    $specRows = 0
    foreach ($spec in $imexSpecs) { $specRows += @($spec.rows).Count }
    if ($specRows -gt 0) {
        [void]$notes.Add(('{0} saved import/export specification row(s) read; a specification declares the column layout of a headerless feed, and code can name one where no link does' -f $specRows))
    }
    foreach ($relation in $Database.Relations) {
        try {
            $relationFields = @()
            foreach ($field in $relation.Fields) { $relationFields += [ordered]@{ name = [string]$field.Name; foreign_name = [string]$field.ForeignName } }
            [void]$relations.Add([ordered]@{ name = [string]$relation.Name; table = [string]$relation.Table; foreign_table = [string]$relation.ForeignTable; attributes = [int]$relation.Attributes; fields = $relationFields })
        } catch {
            $script:status = 'PARTIAL'
            [void]$warnings.Add(('Could not read a relation: {0}' -f $_.Exception.Message))
        }
    }
    $script:relationsRead = $true
    foreach ($query in $Database.QueryDefs) {
        $queryName = '?'
        try { $queryName = [string]$query.Name } catch {}
        # Access generates hidden ~sq_* queries to back form and report record
        # sources. They are not authored objects, and this package's own exporter
        # skips them; including them doubled this frontend's query count.
        if ($queryName.StartsWith('~')) {
            $script:skippedQueries++
            continue
        }
        # An imported export carries the query SQL too, so "object inventory" covers
        # queries as well. Registering them here as well doubled the bundle's own
        # access_sql count.
        if ($SkipObjectInventory) { continue }
        try {
            $safe = Get-SafeName $queryName
            $relative = "queries/$safe.sql"
            $queryText = Redact-Connection ([string]$query.SQL)
            Set-Content -LiteralPath (Join-Path $root $relative) -Value $queryText -Encoding UTF8
            # The bundle's code sections carry the text inline, so a component that
            # only points at a sibling file assembles into an empty record.
            Add-Component $components 'query' $queryName $relative 'queries' @{ connect = Redact-Connection ([string]$query.Connect); returns_records = [bool]$query.ReturnsRecords } $queryText
        } catch {
            $script:status = 'PARTIAL'
            [void]$warnings.Add(('Could not read query {0}: {1}' -f $queryName, $_.Exception.Message))
        }
    }
    # DAO's own containers list every form, report, macro and module by name. That is
    # the whole object inventory without starting the Access host - so a database
    # whose VBA project will not load still yields a complete inventory, and only the
    # exported definition text is missing.
    foreach ($container in @(
        @{ Name = 'Forms'; Kind = 'form'; Folder = 'forms' },
        @{ Name = 'Reports'; Kind = 'report'; Folder = 'reports' },
        @{ Name = 'Scripts'; Kind = 'macro'; Folder = 'macros' },
        @{ Name = 'Modules'; Kind = 'module'; Folder = 'vba' }
    )) {
        try {
            foreach ($document in $Database.Containers($container.Name).Documents) {
                $name = [string]$document.Name
                # Still noted, because project_context reports whether an AutoExec
                # macro exists and that is a real startup fact either way.
                if ($container.Kind -eq 'macro') { [void]$macroNames.Add($name) }
                if ($SkipObjectInventory) { continue }
                $component = [ordered]@{
                    id = ('{0}:{1}:{2}' -f $DatabaseId, $container.Kind, $name)
                    kind = $container.Kind
                    name = $name
                    container = $container.Folder
                    module_hint = $container.Folder
                    source_paths = @()
                    depends_on = @()
                    metadata = @{ definition_exported = $false }
                }
                [void]$components.Add($component)
                $objectIndex[($container.Kind + '|' + $name)] = $component
            }
        } catch {
            $script:status = 'PARTIAL'
            [void]$warnings.Add(('Could not list the {0} container: {1}' -f $container.Name, $_.Exception.Message))
        }
    }
    $projectContext['startup_form'] = Get-DbProperty $Database 'StartupForm'
    $projectContext['startup_show_db_window'] = Get-DbProperty $Database 'StartupShowDBWindow'
    $projectContext['conditional_compilation_constants'] = Get-DbProperty $Database 'Conditional Compilation Arguments'
    $projectContext['autoexec_present'] = $macroNames.Contains('AutoExec')
}

function Write-Extraction {
    # `-InputObject @(...)`, not a pipe, and the `@()` is not decoration. A73.
    #
    # Piping an EMPTY collection into ConvertTo-Json sends it no objects, so it emits
    # nothing and Set-Content writes no file at all. `schema/relations.json` was therefore
    # absent from every database that declares zero relationships - and absent is exactly
    # what an older extractor that never wrote the file looks like. One bundle was read
    # as the second when it was the first, which turned "this application declares no
    # relationships" into "we cannot know whether it does", and left a screen unable to
    # say whether the legacy engine already refused a delete.
    #
    # The one-element case is worse than the empty one: a pipe unrolls a single-item
    # collection into a scalar, so a database with exactly one table would write `{...}`
    # where every consumer expects `[{...}]`. `@()` forces array shape in both directions.
    ConvertTo-Json -InputObject @($tables) -Depth 12 | Set-Content -LiteralPath (Join-Path $root 'schema/tables.json') -Encoding UTF8
    ConvertTo-Json -InputObject @($relations) -Depth 12 | Set-Content -LiteralPath (Join-Path $root 'schema/relations.json') -Encoding UTF8
    $generatedAt = [DateTime]::UtcNow.ToString('o')
    $componentIndex = [ordered]@{ schema_version = '2.1'; app_id = $DatabaseId; generated_at = $generatedAt; components = $components }
    $componentIndex | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath (Join-Path $root 'component-index.json') -Encoding UTF8
    $hash = $snapshotHash
    $result = [ordered]@{
        schema_version = '2.1'
        database_id = $DatabaseId
        session_id = $SessionId
        source = [ordered]@{ path = '<ORIGINAL_REDACTED_BY_ADAPTER>'; format = [System.IO.Path]::GetExtension($snapshotPath).TrimStart('.').ToLowerInvariant(); sha256 = $hash }
        snapshot = [ordered]@{ path = $snapshotPath; sha256 = $hash }
        status = $status
        runtime = [ordered]@{
            adapter = 'extract_access.ps1'
            access_automation = $automationUsed
            runtime_tested = $true
            # Which tier produced what, so a consumer can tell a names-only inventory
            # from one carrying exported definitions.
            dao_tier = [ordered]@{ prog_id = $DaoProgId; used = $daoUsed }
            object_export_tier = [ordered]@{ prog_id = $AccessProgId; used = $automationUsed; skipped = [bool]$SkipObjectExport }
        }
        project_context = $projectContext
        components = $components
        # Field and index detail travels with the result, not only in schema/tables.json.
        # The bundle adapter normalizes from this record alone, so detail left behind in
        # a sibling file could never reach databases.fields / databases.indexes, and the
        # capabilities Phase 1 requires stayed permanently unreachable.
        tables = $tables
        imex_specs = $imexSpecs
        warnings = $warnings
        # Emitted even when empty, so a consumer can tell an extraction that had
        # nothing to say from one written before this channel existed.
        notes = $notes
    }
    # Declared relationships, in the shape of schema/relations.json, so the adapter that
    # normalizes from this record alone can load them: the file beside it was written and
    # never read, and no route emitted declared_relationship_inventory. Only when the loop
    # ran to the end: absent means "not read", an empty list means "read, none declared".
    if ($relationsRead) { $result['relations'] = $relations }
    $result | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath (Join-Path $root 'access-extraction.json') -Encoding UTF8
}

# ---- Tier 1: DAO, read-only. No Access host means no AutoExec, no VBA project
# load, and therefore none of the modal dialogs that can stall an unattended run.
$daoEngine = $null
$daoUsed = $false
if (-not $isAdp) {
    try {
        $daoEngine = New-Object -ComObject $DaoProgId
        $database = if ([string]::IsNullOrEmpty($databasePassword)) {
            $daoEngine.OpenDatabase($snapshotPath, $false, $true)
        } else {
            $daoEngine.OpenDatabase($snapshotPath, $false, $true, (';PWD=' + $databasePassword))
        }
        $daoUsed = $true
        Read-JetLayer $database
    } catch {
        $status = 'PARTIAL'
        [void]$warnings.Add(('DAO tier failed ({0}): {1}' -f $DaoProgId, $_.Exception.Message))
    } finally {
        if ($null -ne $database) { try { $database.Close() } catch {} ; $database = $null }
        if ($null -ne $daoEngine) { try { [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($daoEngine) } catch {} ; $daoEngine = $null }
    }
}

# A silent exclusion reads as "this is everything there was", so say what was
# dropped and why.
if ($skippedTables -gt 0) {
    [void]$warnings.Add(('EXCLUDED: {0} non-model tables: Access temporary (~*) and auto-generated ImportErrors tables.' -f $skippedTables))
}
# Every shape-excluded table names its own three fields, so the rule can be reviewed
# rather than trusted. One line each, however many there are: a summary that collapsed
# them would hide the single business master among two hundred error tables, which is
# the exact case this exists for.
foreach ($excluded in $excludedByShape) {
    [void]$warnings.Add($excluded)
}
foreach ($kept in $keptDespiteShape) {
    [void]$warnings.Add($kept)
}
if ($skippedQueries -gt 0) {
    [void]$warnings.Add(('EXCLUDED: {0} Access-generated hidden queries (~*) backing form and report record sources.' -f $skippedQueries))
}

# Persist what the DAO tier produced before starting a host that may hang. The
# caller's timeout kills this process outright, so anything written only at the end
# would be lost along with a complete, usable schema inventory.
Write-Extraction

# ---- Tier 2: the Access host, needed only to export object definition text and to
# read VBA references. It is allowed to fail without costing the DAO tier's results.
if ($SkipObjectExport) {
    [void]$notes.Add('Object definition export was skipped; the inventory carries names only.')
}
$hostPidsBefore = @(Get-Process MSACCESS -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
if (-not $SkipObjectExport) {
try {
    $application = New-Object -ComObject $AccessProgId
    $application.Visible = [bool]$VisibleHost
    if ($VisibleHost) {
        [void]$notes.Add('Access host ran visible: an operator may have dismissed dialogs, so this run is attended and not reproducible unattended.')
    }
    # Record which Access processes this run started. A hung host has to be
    # killable by the caller, and only these PIDs are ours - an Access instance the
    # operator opened by hand must never be touched.
    $ourPids = @(Get-Process MSACCESS -ErrorAction SilentlyContinue | Where-Object { $hostPidsBefore -notcontains $_.Id } | ForEach-Object { $_.Id })
    if ($ourPids.Count -gt 0) {
        [ordered]@{ session_id = $SessionId; pids = $ourPids } | ConvertTo-Json -Compress | Set-Content -LiteralPath (Join-Path $root 'access-host.json') -Encoding UTF8
    }
    # Opening a database runs its AutoExec macro and startup VBA. On a real
    # application that code hit an error and dropped into the VBA debugger's break
    # mode - invisible, because the host is hidden - and the extraction hung forever.
    # Asking for macros to be force-disabled is worth doing, but do not rely on it:
    # measured against Access 2003, the property is accepted without error and the
    # startup VBA still executes, because it governs macro security for documents
    # opened by automation rather than Access's own startup path. The defences that
    # actually hold are the DAO tier (no host at all), the timeout, and -VisibleHost
    # for a database that genuinely needs an operator.
    if ($AutomationSecurity -eq 'force_disable') {
        try { $application.AutomationSecurity = 3 } catch { [void]$warnings.Add(('Could not force-disable automation macros: {0}' -f $_.Exception.Message)) }
    } else {
        [void]$notes.Add('Automation macros were allowed to run: startup code executed, so this extraction reflects what the application does on open rather than the file as it sits at rest.')
    }
    if ($isAdp) {
        $application.OpenAccessProject($snapshotPath, $false)
    } else {
        if ([string]::IsNullOrEmpty($databasePassword)) {
            $application.OpenCurrentDatabase($snapshotPath, $false)
        } else {
            $application.OpenCurrentDatabase($snapshotPath, $false, $databasePassword)
        }
    }
    # An ADP has no Jet file for the DAO tier to open, so its schema has to come
    # through the host. For an MDB the DAO tier already did this work.
    if (-not $daoUsed) {
        try { $database = $application.CurrentDb() } catch { [void]$warnings.Add('DAO CurrentDb is unavailable; ADP/server metadata may require a separate SQL Server export.') }
        if ($null -ne $database) { Read-JetLayer $database }
    }

    $exports = @(
        @{ Collection = $application.CurrentProject.AllForms; Type = 2; Folder = 'forms'; Kind = 'form' },
        @{ Collection = $application.CurrentProject.AllReports; Type = 3; Folder = 'reports'; Kind = 'report' },
        @{ Collection = $application.CurrentProject.AllMacros; Type = 4; Folder = 'macros'; Kind = 'macro' },
        @{ Collection = $application.CurrentProject.AllModules; Type = 5; Folder = 'vba'; Kind = 'module' }
    )
    foreach ($export in $exports) {
        foreach ($object in $export.Collection) {
            $name = [string]$object.Name
            $safe = Get-SafeName $name
            $relative = ('{0}/{1}.txt' -f $export.Folder, $safe)
            $target = Join-Path $root $relative
            try {
                $application.SaveAsText([int]$export.Type, $name, $target)
                Scrub-Export $target
                # The DAO tier already registered this object by name. Attach the
                # exported definition to that entry instead of adding a duplicate;
                # only an object DAO could not see needs a fresh component.
                $key = ([string]$export.Kind) + '|' + $name
                if ($objectIndex.ContainsKey($key)) {
                    $objectIndex[$key]['source_paths'] = @($relative)
                    $objectIndex[$key]['metadata']['definition_exported'] = $true
                    # Modules land in the bundle's code section, which carries text
                    # inline. Forms and reports only feed an inventory, so their
                    # definition stays on disk rather than bloating the result.
                    if ($export.Kind -eq 'module') {
                        try { $objectIndex[$key]['text'] = [string](Get-Content -Raw -LiteralPath $target) } catch {}
                    }
                } else {
                    Add-Component $components ([string]$export.Kind) $name $relative ([string]$export.Folder) @{ definition_exported = $true }
                }
            } catch {
                $status = 'PARTIAL'
                [void]$warnings.Add(('Failed to export {0} {1}: {2}' -f $export.Kind, $name, $_.Exception.Message))
            }
        }
    }
    # Every ActiveX class a form or report embeds, taken from the definitions just
    # exported. A class that will not resolve here will not load for an operator
    # either, and nothing else in the receipt would say so.
    $activexClasses = [System.Collections.Generic.HashSet[string]]::new()
    foreach ($folder in @('forms', 'reports')) {
        $dir = Join-Path $root $folder
        if (-not (Test-Path -LiteralPath $dir)) { continue }
        foreach ($file in Get-ChildItem -LiteralPath $dir -Filter *.txt -ErrorAction SilentlyContinue) {
            try {
                # Not preceded by a letter, because SaveAsText also writes
                # OLEClass ="<localized display name>" beside the real Class ="<ProgID>".
                # Matching that too reported a caption as an unloadable control.
                foreach ($match in [regex]::Matches([string](Get-Content -Raw -LiteralPath $file.FullName), '(?<![A-Za-z])Class\s*=\s*"([^"]+)"')) {
                    [void]$activexClasses.Add($match.Groups[1].Value)
                }
            } catch {}
        }
    }
    $activex = @()
    foreach ($cls in ($activexClasses | Sort-Object)) {
        $resolved = Resolve-ActiveXClass $cls
        $activex += $resolved
        if (-not $resolved.registered) {
            $status = 'PARTIAL'
            [void]$warnings.Add(('ActiveX class {0} is embedded in an object but is not registered in the view this Access host reads; the object cannot load.' -f $cls))
        } elseif (-not $resolved.server_exists) {
            $status = 'PARTIAL'
            [void]$warnings.Add(('ActiveX class {0} is registered but its server {1} is missing.' -f $cls, $resolved.server))
        }
    }
    $projectContext['activex_controls'] = $activex

    try {
        foreach ($reference in $application.References) {
            [void]$references.Add([ordered]@{ name = [string]$reference.Name; guid = [string]$reference.Guid; major = [int]$reference.Major; minor = [int]$reference.Minor; full_path = [string]$reference.FullPath; broken = [bool]$reference.IsBroken })
        }
    } catch { [void]$warnings.Add(('Could not enumerate VBA references: {0}' -f $_.Exception.Message)) }

    $projectContext['access_version'] = [string]$application.Version
} catch {
    # A failed host no longer costs the DAO tier its results: schema, queries and the
    # object inventory survive, and only the exported definition text is missing.
    $status = if ($daoUsed) { 'PARTIAL' } else { 'BLOCKED' }
    [void]$warnings.Add(('Access host failed ({0}): {1}' -f $AccessProgId, $_.Exception.Message))
} finally {
    if ($application -ne $null) {
        # Record whether automation ran before releasing the RCW. Touching
        # $application afterwards - even a $null comparison - throws
        # InvalidComObjectException and aborts the run just before the result
        # file is written.
        $automationUsed = $true
        try { $application.CloseCurrentDatabase() } catch {}
        try { $application.Quit() } catch {}
        try { [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($application) } catch {}
        $application = $null
    }
}
}
Write-Extraction
if ($status -eq 'BLOCKED') { exit 2 }
exit 0
