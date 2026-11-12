Attribute VB_Name = "modExportAccess"
Option Compare Database
Option Explicit

' A double quote inside a VBA string literal is written as two of them, which makes
' JSON-building lines unreadable. One constant, used by the specification export.
Private Const Q As String = """"

' This file's own module name, so the export can leave itself out of the corpus.
' Kept beside the Attribute at the top of the file, which is where it comes from.
Private Const MODULE_NAME As String = "modExportAccess"

' Printed into the manifest so a stale copy sitting in a database is visible. A45
' solved this for the PowerShell extractor by hashing its bytes into the bundle id;
' nothing did it for this route, and one project's backend proved why - it has been exporting
' with a pre-A44 copy since 2026-09-10, printing `imex_specification_rows=no link
' declares DSN=` on a kit where that gate no longer exists. A manifest carrying no
' `exporter_version=` line was written by a copy older than 2.12.
Private Const EXPORTER_VERSION As String = "2.34.0"

' A module the kit told the operator to import is not application code. The guard
' above is a single hard-coded name, which protected this file and nothing else -
' and the kit's other tool, `ListStaleLinks`, was imported into one project's frontend to
' delete 153 dead links, landed under Access's default name `Module1`, and was
' exported on 2026-09-14 as the application's eighth module.
'
' So the test is what the module *is*, not what it is called. `@ak-tool` marks the
' kit's own files; the entry-point names below catch a copy imported before that
' marker existed, which is exactly the copy one frontend was found carrying.
Private Const KIT_TOOL_MARKER As String = "@ak-tool"
Private Const KIT_TOOL_ENTRY_POINTS As String = "Sub ListStaleLinks(|Sub DeleteStaleLinks(|Sub ExportAccessObjects("

' =============================================================================
' Access Modernization Kit - manual Access export
' =============================================================================
' Export every Access object to text from INSIDE Access, without external COM
' automation and without administrator elevation. Use this when the runtime
' extractor cannot run - for example on a machine without Access, when the
' registered Access executable requires elevation, or for a split database
' whose startup code fails.
'
' HOW TO RUN
'   1. Open the database in Microsoft Access. For a database whose startup
'      (AutoExec) code errors, HOLD SHIFT while opening to bypass startup.
'   2. Press Alt+F11 to open the Visual Basic editor (a separate window titled
'      "Microsoft Visual Basic").
'   3. In THAT editor's menu use File > Import File... (Ctrl+M) and pick this
'      .bas file. (Do NOT use the Access application's File > Get External Data
'      > Import - that dialog only lists database files, not .bas.)
'      Alternatively: Insert > Module, then paste this whole file.
'   4. Press Ctrl+G for the Immediate window and run, replacing the path:
'
'          ExportAccessObjects "<WORKSPACE_ROOT>\<APP>\input\exports\<DATABASE_ID>-<YYYY-MM-DD>"
'
'      A NEW dated folder each time, beside the last one rather than over it.
'      `$ak completeness` compares an export with the previous reading of the
'      same object, and overwriting removes the thing it compares against.
'      The path was `<APP>\sources\<DATABASE_ID>` until 2.10 moved every
'      supplied input under `input/`; a workspace created before that still
'      answers on the old path and `contracts/workspace.py` knows which.
'
' OUTPUT (created under the folder you pass)
'   forms\      one .txt per form      (SaveAsText)
'   reports\    one .txt per report    (SaveAsText)
'   macros\     one .txt per macro     (SaveAsText)
'   vba\        one .txt per module    (SaveAsText)
'   queries\    one .sql per query     (QueryDef.SQL, UTF-8)
'   ui\controls.json    every control on every form and report: name, type,
'                       caption, ATTACHED LABEL, tooltip, visible, position and
'                       OnClick. Two of those cannot be recovered from the
'                       definition text. Access stores a button's visible text on
'                       a separate label control and records no link between the
'                       two, so reading a button's Name as its caption is a guess;
'                       and a hidden control looks exactly like a live one.
'   schema\tables.json  table list with linked/local flag, fields and indexes (UTF-8).
'   schema\imex-specs.json  the import/export specification tables, written when
'                       some link declares DSN=. A text link saying HDR=NO has no header
'                       row, so its columns are positional and the specification is the
'                       only declaration of what those positions mean. Absent when no
'                       link names one, which export-manifest.txt states rather than
'                       leaving it to be inferred from a missing file.
'                       System (MSys*), temp (~*), and Access ImportErrors
'                       tables are excluded; the manifest carries the count, the
'                       names, and for a shape-based exclusion the three field
'                       names it was decided on.
'   schema\relations.json  the relationships the database DECLARES (Database.Relations):
'                       name, table, foreign_table, attributes and the field pairs. The
'                       same shape extract_access.ps1 writes; an empty list when none is
'                       declared, which is a finding and not a missing file.
'   schema\project-context.json  startup form, "show database window" option,
'                       conditional-compilation arguments, whether an AutoExec macro
'                       exists, and the VBA REFERENCES (name, guid, major, minor,
'                       full_path, built_in, broken) read from Access's own
'                       References collection. A broken reference is why a module
'                       will not compile on another machine.
'   schema\row-counts.json  one row count per table, taken with a Count(*) query. Row
'                       DATA is never read. LOCAL tables only by default: a linked table
'                       can reach a server, so it is counted only when the second
'                       argument is True, and is listed as "not counted" otherwise:
'
'          ExportAccessObjects "<folder>", True
'
'   export-manifest.txt object counts and the list of skipped objects
'
' Every object is exported independently: a single failing object is recorded
' in export-manifest.txt and the export continues. File names keep the original
' (Japanese) object names, stripping only characters illegal in Windows file
' names, and add a numeric suffix only on a real collision - so nothing is lost.
' =============================================================================

Private mUsed As Object    ' Scripting.Dictionary of used (lower-cased) file paths
Private mSkipped As String ' accumulated "kind<TAB>name<TAB>error" lines
Private mSkipCount As Long

Public Sub ExportAccessObjects(ByVal OutRoot As String, Optional ByVal CountLinkedRows As Boolean = False)
    Dim fso As Object
    Set fso = CreateObject("Scripting.FileSystemObject")
    Set mUsed = CreateObject("Scripting.Dictionary")
    mSkipped = ""
    mSkipCount = 0

    EnsureDir fso, OutRoot
    Dim sub_ As Variant
    For Each sub_ In Array("forms", "reports", "macros", "vba", "queries", "schema")
        EnsureDir fso, OutRoot & "\" & sub_
    Next

    Dim nForm As Long, nReport As Long, nMacro As Long, nModule As Long
    Dim nQuery As Long, nTable As Long
    Dim ao As Object

    For Each ao In CurrentProject.AllForms
        If TrySaveAsText(acForm, ao.Name, UniquePath(OutRoot & "\forms", ao.Name, "txt"), "form") Then nForm = nForm + 1
    Next
    For Each ao In CurrentProject.AllReports
        If TrySaveAsText(acReport, ao.Name, UniquePath(OutRoot & "\reports", ao.Name, "txt"), "report") Then nReport = nReport + 1
    Next
    For Each ao In CurrentProject.AllMacros
        If TrySaveAsText(acMacro, ao.Name, UniquePath(OutRoot & "\macros", ao.Name, "txt"), "macro") Then nMacro = nMacro + 1
    Next
    ' This module is imported into the database to run the export, so without the
    ' guard it exports itself: one frontend export carried seven
    ' modules against the previous six, the extra one being this file. Small as
    ' contamination goes, but it is then measured as if it were the application's
    ' - `$ak completeness` records its shape and `$ak meanings` asks what it is
    ' for.
    Dim modulePath As String, nKitTool As Long, kitToolNames As String
    For Each ao In CurrentProject.AllModules
        If ao.Name <> MODULE_NAME Then
            modulePath = UniquePath(OutRoot & "\vba", ao.Name, "txt")
            If TrySaveAsText(acModule, ao.Name, modulePath, "module") Then
                If IsKitToolModule(modulePath) Then
                    ' Removed, and named in the manifest. Silently dropping an object
                    ' the operator can see in the navigation pane is how a count
                    ' becomes unexplainable.
                    On Error Resume Next
                    Kill modulePath
                    On Error GoTo 0
                    nKitTool = nKitTool + 1
                    kitToolNames = kitToolNames & "  " & ao.Name & vbCrLf
                Else
                    nModule = nModule + 1
                End If
            End If
        End If
    Next

    Dim db As DAO.Database, qd As DAO.QueryDef
    Set db = CurrentDb
    For Each qd In db.QueryDefs
        If Left$(qd.Name, 1) <> "~" Then          ' skip hidden/temporary queries
            If TryWriteQuery(qd, UniquePath(OutRoot & "\queries", qd.Name, "sql")) Then nQuery = nQuery + 1
        End If
    Next

    Dim td As DAO.TableDef, sb As String, nExcluded As Long, excludedNames As String
    Dim nImexRows As Long
    Dim nKeptShape As Long, keptShapeNames As String
    Dim rowCountsBody As String, nRowCounts As Long
    For Each td In db.TableDefs
        If IsSystemOrJunkTable(td) Then
            nExcluded = nExcluded + 1
            ' The three field names beside the name, for the tables excluded by shape.
            ' An exclusion whose evidence the exclusion destroys can only be trusted:
            ' with the name alone nobody can tell エラー / フィールド / 行 from
            ' <code> / <name> / <class code>. Backlog A22.
            excludedNames = excludedNames & "  " & td.Name
            If HasImportErrorsShape(td) Then excludedNames = excludedNames & ": " & FieldShapeText(td)
            excludedNames = excludedNames & vbCrLf
        Else
            ' Kept, and worth saying so: after the field-name condition the excluded
            ' list holds only genuine error tables, and nothing else would show how
            ' close a real master came to being dropped.
            If HasImportErrorsShape(td) Then
                nKeptShape = nKeptShape + 1
                keptShapeNames = keptShapeNames & "  " & td.Name & ": " & FieldShapeText(td) & vbCrLf
            End If
            If nTable > 0 Then sb = sb & "," & vbCrLf
            sb = sb & TableSchemaJson(td)
            nTable = nTable + 1
            If nRowCounts > 0 Then rowCountsBody = rowCountsBody & "," & vbCrLf
            rowCountsBody = rowCountsBody & RowCountJson(db, td, CountLinkedRows)
            nRowCounts = nRowCounts + 1
        End If
    Next
    WriteUtf8 OutRoot & "\schema\tables.json", "[" & vbCrLf & sb & vbCrLf & "]" & vbCrLf

    ' Unconditionally, since A44. MSysIMEXSpecs and MSysIMEXColumns are Access's own
    ' bookkeeping, and IsSystemOrJunkTable excludes every MSys* table from the schema
    ' export for good reason - but a saved specification declares the column layout of
    ' a headerless feed, and it is the only copy of that contract which does not need
    ' the upstream file to be reachable. A17 for why, A21 for why here.
    '
    ' The gate used to be "some link declares DSN=", which is the wrong question.
    ' One application had NO text links and six saved specifications, four of them called from VBA
    ' by name - `TransferText acImportDelim, "<specification name>", ...` and three more.
    ' Those four declare the layout of four inbound CSV feeds. The old gate collected
    ' them only by accident, because an ODBC link also carries DSN=; remove the
    ' accident and all six disappear. A spec named in code cannot be seen from a link
    ' at all, so the condition was never answerable here.
    '
    ' The cost of reading them always is a database with no specifications writing an
    ' empty table, which is nothing. The cost of the gate was four inbound formats.
    nImexRows = ExportImexSpecifications(OutRoot, db)

    WriteUtf8 OutRoot & "\schema\row-counts.json", "[" & vbCrLf & rowCountsBody & vbCrLf & "]" & vbCrLf

    Dim nRelations As Long, nReferences As Long
    nRelations = ExportRelations(OutRoot, db)
    nReferences = ExportProjectContext(OutRoot, db)

    ' The control inventory. A separate pass because it opens each object in
    ' design view - slower, and able to fail per object - and because an operator
    ' may want to re-run only this part after a form changes.
    ExportControlInventory OutRoot

    Dim summary As String
    summary = "forms=" & nForm & vbCrLf & _
              "reports=" & nReport & vbCrLf & _
              "macros=" & nMacro & vbCrLf & _
              "modules=" & nModule & vbCrLf & _
              "queries=" & nQuery & vbCrLf & _
              "tables=" & nTable & vbCrLf & _
              "excluded_system_or_junk_tables=" & nExcluded & vbCrLf & _
              "imex_specification_rows=" & CStr(nImexRows) & vbCrLf & _
              "relations=" & nRelations & vbCrLf & _
              "vba_references=" & nReferences & vbCrLf & _
              "row_counts=" & nRowCounts & vbCrLf & _
              "linked_row_counts=" & IIf(CountLinkedRows, "counted", "not counted") & vbCrLf & _
              "excluded_kit_tool_modules=" & nKitTool & vbCrLf & _
              "exporter_version=" & EXPORTER_VERSION & vbCrLf & _
              "skipped=" & mSkipCount & vbCrLf
    If nKitTool > 0 Then
        summary = summary & vbCrLf & "EXCLUDED modules (this kit's own tools, not application code):" & vbCrLf & kitToolNames
    End If
    If nExcluded > 0 Then
        summary = summary & vbCrLf & "EXCLUDED tables (system / temp / Access ImportErrors):" & vbCrLf & excludedNames
    End If
    If nKeptShape > 0 Then
        summary = summary & vbCrLf & "KEPT tables with the ImportErrors shape but not its field names:" & vbCrLf & keptShapeNames
    End If
    If mSkipCount > 0 Then
        summary = summary & vbCrLf & "SKIPPED (kind" & vbTab & "name" & vbTab & "error):" & vbCrLf & mSkipped
    End If
    WriteUtf8 OutRoot & "\export-manifest.txt", summary
    Debug.Print summary
    Debug.Print "Export complete -> " & OutRoot
End Sub

' Declared relationships, in the shape extract_access.ps1 writes to the same path:
' name, table (the primary side), foreign_table, attributes, fields[{name, foreign_name}].
' Written even when the list is empty, because "this database declares none" is a
' finding the SQL-join inference needs to know about, and an absent file reads as an
' older exporter. A relation that cannot be read is recorded and the rest continue.
Private Function ExportRelations(ByVal OutRoot As String, ByVal db As Object) As Long
    Dim rel As Object, fld As Object, sb As String, fields As String, n As Long
    Dim relName As String, one As String, relCount As Long, i As Long
    On Error Resume Next
    Err.Clear
    relCount = db.Relations.Count
    If Err.Number <> 0 Then
        AddSkip "relations", "(all)", Err.Description
        Err.Clear
        relCount = 0
    End If
    For i = 0 To relCount - 1
        Set rel = db.Relations(i)
        relName = "?"
        relName = CStr(rel.Name)
        Err.Clear
        fields = ""
        For Each fld In rel.Fields
            If Len(fields) > 0 Then fields = fields & ", "
            fields = fields & "{" & Q & "name" & Q & ": " & Q & JsonEscape(CStr(fld.Name)) & Q & _
                     ", " & Q & "foreign_name" & Q & ": " & Q & JsonEscape(CStr(fld.ForeignName)) & Q & "}"
        Next
        one = "  {" & Q & "name" & Q & ": " & Q & JsonEscape(relName) & Q & _
              ", " & Q & "table" & Q & ": " & Q & JsonEscape(CStr(rel.Table)) & Q & _
              ", " & Q & "foreign_table" & Q & ": " & Q & JsonEscape(CStr(rel.ForeignTable)) & Q & _
              ", " & Q & "attributes" & Q & ": " & CStr(CLng(rel.Attributes)) & _
              ", " & Q & "fields" & Q & ": [" & fields & "]}"
        If Err.Number <> 0 Then
            AddSkip "relation", relName, Err.Description
            Err.Clear
        Else
            If n > 0 Then sb = sb & "," & vbCrLf
            sb = sb & one
            n = n + 1
        End If
    Next
    On Error GoTo 0
    WriteUtf8 OutRoot & "\schema\relations.json", "[" & vbCrLf & sb & vbCrLf & "]" & vbCrLf
    ExportRelations = n
End Function

' Startup options and VBA references, in one small file. The field names are the ones
' extract_access.ps1 puts under project_context, so a consumer reads either route alike;
' `built_in` is added here because Access states it and the PowerShell host tier does
' not read it. Returns the number of references.
Private Function ExportProjectContext(ByVal OutRoot As String, ByVal db As Object) As Long
    Dim startupForm As String, showDb As String, condArgs As String, autoexec As Boolean
    startupForm = DbPropertyText(db, "StartupForm")
    showDb = DbPropertyText(db, "StartupShowDBWindow")
    condArgs = DbPropertyText(db, "Conditional Compilation Arguments")

    On Error Resume Next
    Dim ao As Object
    Err.Clear
    For Each ao In CurrentProject.AllMacros
        If StrComp(ao.Name, "AutoExec", vbTextCompare) = 0 Then autoexec = True
    Next
    If Err.Number <> 0 Then
        AddSkip "autoexec", "(macros)", Err.Description
        Err.Clear
    End If

    Dim refs As String, n As Long, r As Object, one As String, refName As String
    Dim refCount As Long, i As Long
    refCount = Application.References.Count
    If Err.Number <> 0 Then
        AddSkip "references", "(all)", Err.Description
        Err.Clear
        refCount = 0
    End If
    For i = 1 To refCount
        Set r = Application.References(i)
        refName = "?"
        refName = CStr(r.Name)
        Err.Clear
        one = "    {" & Q & "name" & Q & ": " & Q & JsonEscape(refName) & Q & _
              ", " & Q & "guid" & Q & ": " & Q & JsonEscape(CStr(r.Guid)) & Q & _
              ", " & Q & "major" & Q & ": " & CStr(CLng(r.Major)) & _
              ", " & Q & "minor" & Q & ": " & CStr(CLng(r.Minor)) & _
              ", " & Q & "full_path" & Q & ": " & Q & JsonEscape(CStr(r.FullPath)) & Q & _
              ", " & Q & "built_in" & Q & ": " & LCase$(CStr(CBool(r.BuiltIn))) & _
              ", " & Q & "broken" & Q & ": " & LCase$(CStr(CBool(r.IsBroken))) & "}"
        If Err.Number <> 0 Then
            AddSkip "reference", refName, Err.Description
            Err.Clear
        Else
            If n > 0 Then refs = refs & "," & vbCrLf
            refs = refs & one
            n = n + 1
        End If
    Next
    On Error GoTo 0

    Dim s As String
    s = "{" & vbCrLf & _
        "  " & Q & "startup_form" & Q & ": " & Q & JsonEscape(startupForm) & Q & "," & vbCrLf & _
        "  " & Q & "startup_show_db_window" & Q & ": " & Q & JsonEscape(showDb) & Q & "," & vbCrLf & _
        "  " & Q & "conditional_compilation_constants" & Q & ": " & Q & JsonEscape(condArgs) & Q & "," & vbCrLf & _
        "  " & Q & "autoexec_present" & Q & ": " & LCase$(CStr(autoexec)) & "," & vbCrLf & _
        "  " & Q & "references" & Q & ": [" & vbCrLf & refs & vbCrLf & "  ]" & vbCrLf & "}" & vbCrLf
    WriteUtf8 OutRoot & "\schema\project-context.json", s
    ExportProjectContext = n
End Function

' A database property as text, or "" when it is not set. DAO raises 3270 for a property
' that was never created, which is the normal state of StartupForm.
Private Function DbPropertyText(ByVal db As Object, ByVal propName As String) As String
    On Error Resume Next
    DbPropertyText = ""
    DbPropertyText = CStr(db.Properties(propName).Value)
    Err.Clear
    On Error GoTo 0
End Function

' One record of schema/row-counts.json. Count(*) only - no row is ever read. A linked
' table is not counted unless the operator asked for it, because the query runs on
' whatever server the link points at; it is still listed, with counted=false, so the
' absence of a number is stated rather than left to be inferred.
Private Function RowCountJson(ByVal db As Object, ByVal td As Object, ByVal countLinked As Boolean) As String
    Dim tblName As String, isLinked As Boolean, countText As String, counted As Boolean
    Dim reason As String, rs As Object
    tblName = CStr(td.Name)
    On Error Resume Next
    isLinked = (Len(CStr(td.Connect)) > 0)
    Err.Clear
    On Error GoTo 0

    If isLinked And Not countLinked Then
        reason = "linked table: not counted unless the exporter is run with CountLinkedRows True"
    ElseIf InStr(tblName, "]") > 0 Then
        reason = "table name contains a closing bracket"
        AddSkip "row-count", tblName, reason
    Else
        On Error Resume Next
        Err.Clear
        Set rs = db.OpenRecordset("SELECT Count(*) FROM [" & tblName & "]")
        If Err.Number = 0 Then countText = CStr(CLng(rs.Fields(0).Value))
        If Err.Number = 0 Then
            counted = True
            rs.Close
        Else
            reason = Err.Description
            AddSkip "row-count", tblName, reason
            Err.Clear
        End If
        On Error GoTo 0
    End If

    RowCountJson = "  {" & Q & "table" & Q & ": " & Q & JsonEscape(tblName) & Q & _
                   ", " & Q & "linked" & Q & ": " & LCase$(CStr(isLinked)) & _
                   ", " & Q & "counted" & Q & ": " & LCase$(CStr(counted)) & _
                   ", " & Q & "rows" & Q & ": " & IIf(counted, countText, "null") & _
                   ", " & Q & "reason" & Q & ": " & Q & JsonEscape(reason) & Q & "}"
End Function

Private Function TrySaveAsText(ByVal objType As Integer, ByVal name As String, ByVal path As String, ByVal kind As String) As Boolean
    On Error Resume Next
    Err.Clear
    ' Access SaveAsText writes in the system ANSI codepage (Shift-JIS / CP932 on
    ' a Japanese Windows), not UTF-8. Write to a temp file, then transcode to
    ' UTF-8 so every export file is a single, consistent encoding.
    Dim tempPath As String
    tempPath = path & ".ansi.tmp"
    Application.SaveAsText objType, name, tempPath
    If Err.Number = 0 Then
        Dim content As String
        content = ReadAnsiFile(tempPath)
        If Err.Number = 0 Then WriteUtf8 path, content
    End If
    Dim errNum As Long, errDesc As String
    errNum = Err.Number
    errDesc = Err.Description
    ' Best-effort temp cleanup (its own errors must not change the outcome).
    On Error Resume Next
    If Len(Dir(tempPath)) > 0 Then Kill tempPath
    On Error GoTo 0
    If errNum <> 0 Then
        AddSkip kind, name, errDesc
        TrySaveAsText = False
    Else
        TrySaveAsText = True
    End If
End Function

Private Function ReadAnsiFile(ByVal path As String) As String
    ' Read a Shift-JIS (CP932) text file produced by SaveAsText into a Unicode
    ' VBA string. Falls back to the raw system codepage name if needed.
    Dim stm As Object
    Set stm = CreateObject("ADODB.Stream")
    stm.Type = 2
    stm.Charset = "shift_jis"
    stm.Open
    stm.LoadFromFile path
    ReadAnsiFile = stm.ReadText
    stm.Close
End Function

Private Function TryWriteQuery(ByVal qd As Object, ByVal path As String) As Boolean
    On Error Resume Next
    Err.Clear
    Dim sql As String
    sql = qd.SQL
    If Err.Number = 0 Then WriteUtf8 path, sql
    If Err.Number <> 0 Then
        AddSkip "query", qd.Name, Err.Description
        TryWriteQuery = False
    Else
        TryWriteQuery = True
    End If
    Err.Clear
    On Error GoTo 0
End Function

Private Function IsSystemOrJunkTable(ByVal td As Object) As Boolean
    ' Exclude non-model tables from the schema export:
    '  - MSys*  : Access system tables
    '  - ~*     : temporary/work tables
    '  - Access auto-generated ImportErrors tables: the shape below AND the field
    '    names Access gives them. Shape alone dropped two business masters out of
    '    one backend - a code / name / class-code layout is Text/Text/Long
    '    too - and recorded nothing but their names, so the exclusion could only be
    '    trusted, never reviewed. Backlog A22.
    Dim n As String
    n = td.name
    If Left$(n, 4) = "MSys" Then IsSystemOrJunkTable = True: Exit Function
    If Left$(n, 1) = "~" Then IsSystemOrJunkTable = True: Exit Function
    If HasImportErrorsShape(td) Then IsSystemOrJunkTable = HasImportErrorsFieldNames(td)
End Function

Private Function HasImportErrorsShape(ByVal td As Object) As Boolean
    ' Exactly Error(Text 255) / Field(Text 255) / Row(Long); dbText=10, dbLong=4.
    On Error Resume Next
    If td.Fields.Count = 3 Then
        If td.Fields(0).Type = 10 And td.Fields(1).Type = 10 And td.Fields(2).Type = 4 Then
            HasImportErrorsShape = True
        End If
    End If
    On Error GoTo 0
End Function

Private Function HasImportErrorsFieldNames(ByVal td As Object) As Boolean
    ' Access names these three fields for Error/Field/Row in the UI language that
    ' created the table. Both spellings seen in real backends are here, and the identical list
    ' is in scripts/extract_access.ps1: tests/test_import_errors_rule.py holds the two
    ' against each other, because the two routes drifting apart is what A21 was.
    '
    ' The field names, never the table name: that one is user-editable and localized,
    ' and this corpus already has a legitimate table matching the Japanese word for
    ' "error". Written as code points because a .bas file's own encoding is whatever
    ' the editor that saved it used, and a mojibake literal would silently stop
    ' matching; the trailing & keeps &H884C a Long rather than a negative Integer.
    Dim jaError As String, jaField As String, jaRow As String
    jaError = ChrW(&H30A8&) & ChrW(&H30E9&) & ChrW(&H30FC&)
    jaField = ChrW(&H30D5&) & ChrW(&H30A3&) & ChrW(&H30FC&) & ChrW(&H30EB&) & ChrW(&H30C9&)
    jaRow = ChrW(&H884C&)
    If FieldNamesAre(td, "Error", "Field", "Row") Then HasImportErrorsFieldNames = True: Exit Function
    If FieldNamesAre(td, jaError, jaField, jaRow) Then HasImportErrorsFieldNames = True
End Function

Private Function FieldNamesAre(ByVal td As Object, ByVal first As String, ByVal second As String, ByVal third As String) As Boolean
    ' vbTextCompare rather than =: in an East Asian locale it also treats a half-width
    ' ｴﾗｰ and a full-width エラー as the one name they are on screen, which is what the
    ' PowerShell route gets from NFKC.
    On Error Resume Next
    FieldNamesAre = (StrComp(td.Fields(0).name, first, vbTextCompare) = 0 _
                     And StrComp(td.Fields(1).name, second, vbTextCompare) = 0 _
                     And StrComp(td.Fields(2).name, third, vbTextCompare) = 0)
    On Error GoTo 0
End Function

Private Function FieldShapeText(ByVal td As Object) As String
    ' The three field names with their Access types, so an exclusion can be reviewed
    ' from the manifest alone. "type = 10" tells a reader nothing; "Text" does.
    On Error Resume Next
    Dim s As String, i As Long
    For i = 0 To td.Fields.Count - 1
        If i > 0 Then s = s & " / "
        s = s & td.Fields(i).name & "(" & DaoTypeName(CLng(td.Fields(i).Type)) & ")"
    Next
    FieldShapeText = s
    On Error GoTo 0
End Function

Private Function DaoTypeName(ByVal daoType As Long) As String
    ' Enough of specifications/dao-field-types.yaml to make that line readable. An
    ' unmapped code prints as its own number rather than being guessed at.
    Select Case daoType
        Case 1: DaoTypeName = "Boolean"
        Case 2: DaoTypeName = "Byte"
        Case 3: DaoTypeName = "Integer"
        Case 4: DaoTypeName = "Long"
        Case 5: DaoTypeName = "Currency"
        Case 6: DaoTypeName = "Single"
        Case 7: DaoTypeName = "Double"
        Case 8: DaoTypeName = "Date"
        Case 9: DaoTypeName = "Binary"
        Case 10: DaoTypeName = "Text"
        Case 11: DaoTypeName = "LongBinary"
        Case 12: DaoTypeName = "Memo"
        Case 15: DaoTypeName = "GUID"
        Case 16: DaoTypeName = "BigInt"
        Case 17: DaoTypeName = "VarBinary"
        Case 18: DaoTypeName = "Char"
        Case 19: DaoTypeName = "Numeric"
        Case 20: DaoTypeName = "Decimal"
        Case 21: DaoTypeName = "Float"
        Case 22: DaoTypeName = "Time"
        Case 23: DaoTypeName = "TimeStamp"
        Case 101: DaoTypeName = "Attachment"
        Case 109: DaoTypeName = "ComplexText"
        Case Else: DaoTypeName = "type " & daoType
    End Select
End Function

Private Function JsonEscape(ByVal s As String) As String
    Dim r As String
    r = Replace$(s, "\", "\\")
    r = Replace$(r, """", "\""")
    r = Replace$(r, vbCr, "\r")
    r = Replace$(r, vbLf, "\n")
    r = Replace$(r, vbTab, "\t")
    JsonEscape = r
End Function

' Emits one record of schema/tables.json, the shape specifications/evidence-layout.yaml
' declares for both routes. The tab-delimited tables.txt this replaced carried no index
' detail and no field flags, so an export could never supply field_inventory or
' key_index_inventory and Phase 1 was reachable only by extracting here.
Private Function TableSchemaJson(ByVal td As Object) As String
    On Error Resume Next
    Dim s As String, fld As Object, idx As Object, ixf As Object
    Dim parts As String, first As Boolean, readErr As String

    s = "  {" & vbCrLf
    s = s & "    ""name"": """ & JsonEscape(td.name) & """," & vbCrLf
    s = s & "    ""source_table_name"": """ & JsonEscape(td.SourceTableName) & """," & vbCrLf
    s = s & "    ""connect"": """ & JsonEscape(RedactConnect(td.Connect)) & """," & vbCrLf
    s = s & "    ""attributes"": " & CStr(td.Attributes) & "," & vbCrLf

    ' Reading a linked table's fields is where an unreachable target throws, and the
    ' error has to be captured HERE rather than after the loops. With On Error Resume
    ' Next in force a For Each that cannot initialise still reaches its Next, and the
    ' Next raises Err 92 "For loop not initialized" - which overwrites the real message
    ' before anything reads it. One project's first export recorded that 154 times, once per
    ' stale link, where every one should have read that the linked path is not valid.
    ' The substituted message reads as a fault in this exporter; the real one reads as
    ' a finding about the application, which is what it is.
    '
    ' A count is enough to provoke it, and costs nothing on a table that opens.
    Dim fieldCount As Long
    Err.Clear
    fieldCount = td.Fields.Count
    If Err.Number <> 0 Then
        readErr = Err.Description
        Err.Clear
    End If

    parts = ""
    first = True
    If Len(readErr) = 0 Then
        For Each fld In td.Fields
            If Not first Then parts = parts & "," & vbCrLf
            parts = parts & "      {""name"": """ & JsonEscape(fld.name) & """, ""type"": " & CStr(fld.Type) & _
                    ", ""size"": " & CStr(fld.Size) & ", ""required"": " & LCase$(CStr(fld.Required)) & "}"
            first = False
        Next
    End If
    s = s & "    ""fields"": [" & vbCrLf & parts & vbCrLf & "    ]," & vbCrLf

    parts = ""
    first = True
    If Len(readErr) = 0 Then
        For Each idx In td.Indexes
            Dim ixFields As String, ixFirst As Boolean
            ixFields = ""
            ixFirst = True
            For Each ixf In idx.Fields
                If Not ixFirst Then ixFields = ixFields & ", "
                ixFields = ixFields & """" & JsonEscape(ixf.name) & """"
                ixFirst = False
            Next
            If Not first Then parts = parts & "," & vbCrLf
            parts = parts & "      {""name"": """ & JsonEscape(idx.name) & """, ""primary"": " & LCase$(CStr(idx.Primary)) & _
                    ", ""unique"": " & LCase$(CStr(idx.Unique)) & ", ""fields"": [" & ixFields & "]}"
            first = False
        Next
    End If
    s = s & "    ""indexes"": [" & vbCrLf & parts & vbCrLf & "    ]," & vbCrLf

    ' A table linked to a missing external file throws when its fields are read. Keep
    ' the identity and the link target: an unreachable interface is boundary evidence,
    ' and dropping it would hide the very thing Phase 1 needs.
    '
    ' `readErr` is already set when the field count above threw, and that message is the
    ' one worth keeping. This clause covers a table that counted its fields and failed
    ' later, so it must not overwrite a message it did not produce.
    If Len(readErr) = 0 And Err.Number <> 0 Then
        readErr = Err.Description
    End If
    If Len(readErr) > 0 Then
        AddSkip "table", td.name, readErr
    End If
    Err.Clear
    s = s & "    ""read_error"": """ & JsonEscape(readErr) & """" & vbCrLf
    s = s & "  }"
    On Error GoTo 0
    TableSchemaJson = s
End Function

' Connection strings can carry credentials. The runtime extractor redacts the same
' keys; an export that did not would put them in a file someone copies around.
Private Function ExportImexSpecifications(ByVal OutRoot As String, ByVal db As Object) As Long
    ' Written in the same shape scripts/extract_access.ps1 emits, so a bundle
    ' assembled from either route carries the same evidence - which is what
    ' specifications/evidence-layout.yaml requires of these two routes.
    Dim sb As String, rows As Long
    sb = ImexTableJson(db, "MSysIMEXSpecs", rows) & "," & vbCrLf & _
         ImexTableJson(db, "MSysIMEXColumns", rows)
    WriteUtf8 OutRoot & "\schema\imex-specs.json", "[" & vbCrLf & sb & vbCrLf & "]" & vbCrLf
    ExportImexSpecifications = rows
End Function

Private Function ImexTableJson(ByVal db As Object, ByVal tableName As String, _
                               ByRef rowCount As Long) As String
    ' Every field of every row, not a chosen few. These column names are Access's own
    ' and are not verified against a live database anywhere in this package's tests,
    ' so naming a subset is how a rename or a version difference would silently drop
    ' the layout this exists to capture. Joining SpecID is the consumer's job.
    Dim rs As Object, fld As Object, sb As String, cells As String, n As Long
    Dim errDesc As String
    On Error Resume Next
    Err.Clear
    Set rs = db.OpenRecordset("SELECT * FROM [" & tableName & "]")
    errDesc = Err.Description
    If Err.Number <> 0 Then
        ' A database with no saved specification has no such table. Recorded rather
        ' than raised: it means this application never saved one, or the specification
        ' was deleted after whatever used it - and then that feed has no declared layout
        ' anywhere, which is itself the finding.
        Err.Clear
        On Error GoTo 0
        ImexTableJson = "  {" & Q & "table" & Q & ": " & Q & JsonEscape(tableName) & Q & _
                        ", " & Q & "status" & Q & ": " & Q & "absent" & Q & _
                        ", " & Q & "reason" & Q & ": " & Q & JsonEscape(errDesc) & Q & _
                        ", " & Q & "rows" & Q & ": []}"
        Exit Function
    End If
    On Error GoTo 0

    Do Until rs.EOF
        cells = ""
        For Each fld In rs.Fields
            If Len(cells) > 0 Then cells = cells & ", "
            cells = cells & Q & JsonEscape(fld.Name) & Q & ": " & ImexValueJson(fld)
        Next
        If n > 0 Then sb = sb & "," & vbCrLf
        sb = sb & "      {" & cells & "}"
        n = n + 1
        rs.MoveNext
    Loop
    rs.Close
    rowCount = rowCount + n
    ImexTableJson = "  {" & Q & "table" & Q & ": " & Q & JsonEscape(tableName) & Q & _
                    ", " & Q & "status" & Q & ": " & Q & "read" & Q & _
                    ", " & Q & "reason" & Q & ": " & Q & Q & _
                    ", " & Q & "rows" & Q & ": ["
    If n > 0 Then ImexTableJson = ImexTableJson & vbCrLf & sb & vbCrLf & "    "
    ImexTableJson = ImexTableJson & "]}"
End Function

Private Function ImexValueJson(ByVal fld As Object) As String
    ' Every value as a JSON string, matching the runtime route, which casts to
    ' [string] for the same reason: SpecID is a Long here and a string there, and a
    ' consumer joining the two must not have to know which route wrote the file.
    Dim v As Variant
    On Error Resume Next
    Err.Clear
    v = fld.Value
    On Error GoTo 0
    If IsNull(v) Then
        ImexValueJson = "null"
    Else
        ImexValueJson = Q & JsonEscape(CStr(v)) & Q
    End If
End Function

Private Function RedactConnect(ByVal value As String) As String
    Dim r As String
    r = value
    If Len(r) = 0 Then
        RedactConnect = ""
        Exit Function
    End If
    r = RedactKey(r, "PWD")
    r = RedactKey(r, "PASSWORD")
    r = RedactKey(r, "UID")
    RedactConnect = r
End Function

Private Function RedactKey(ByVal value As String, ByVal key As String) As String
    Dim upper As String, pos As Long, tail As Long, result As String
    result = value
    upper = UCase$(result)
    pos = InStr(upper, key & "=")
    Do While pos > 0
        tail = InStr(pos, result, ";")
        If tail = 0 Then tail = Len(result) + 1
        result = Left$(result, pos + Len(key)) & "<REDACTED>" & Mid$(result, tail)
        upper = UCase$(result)
        pos = InStr(pos + Len(key) + 10, upper, key & "=")
    Loop
    RedactKey = result
End Function

Private Sub AddSkip(ByVal kind As String, ByVal name As String, ByVal errText As String)
    mSkipped = mSkipped & kind & vbTab & name & vbTab & errText & vbCrLf
    mSkipCount = mSkipCount + 1
    Debug.Print "SKIP " & kind & " " & name & ": " & errText
End Sub

Private Function UniquePath(ByVal folder As String, ByVal baseName As String, ByVal ext As String) As String
    Dim safe As String, candidate As String, i As Long
    safe = SafeName(baseName)
    candidate = folder & "\" & safe & "." & ext
    i = 1
    Do While mUsed.Exists(LCase$(candidate))
        i = i + 1
        candidate = folder & "\" & safe & "-" & i & "." & ext
    Loop
    mUsed.Add LCase$(candidate), True
    UniquePath = candidate
End Function

Private Function SafeName(ByVal s As String) As String
    Dim bad As Variant, ch As Variant
    bad = Array("\", "/", ":", "*", "?", """", "<", ">", "|", vbCr, vbLf, vbTab)
    For Each ch In bad
        s = Replace(s, CStr(ch), "_")
    Next
    If Len(s) = 0 Then s = "object"
    SafeName = s
End Function

Private Sub EnsureDir(ByVal fso As Object, ByVal path As String)
    If Len(path) = 0 Then Exit Sub
    If fso.FolderExists(path) Then Exit Sub
    EnsureDir fso, fso.GetParentFolderName(path)
    fso.CreateFolder path
End Sub

Private Sub WriteUtf8(ByVal path As String, ByVal text As String)
    Dim stm As Object
    Set stm = CreateObject("ADODB.Stream")
    stm.Type = 2                 ' adTypeText
    stm.Charset = "UTF-8"
    stm.Open
    stm.WriteText text
    stm.SaveToFile path, 2       ' adSaveCreateOverWrite
    stm.Close
End Sub

' =============================================================================
' Control inventory - the half SaveAsText cannot give you
' =============================================================================
' SaveAsText writes every control's properties, but two things a reader needs
' are not recoverable from that text without guessing:
'
'   The visible label. Access stores a button's caption on a SEPARATE label
'   control, and the definition text does not say which label belongs to which
'   button - only that both exist at certain coordinates. Reading the button's
'   Name as though it were the caption produced three wrong claims in one
'   analysis, including test instructions naming buttons that appear on no tab.
'   A control's attached label is Controls(0) at run time, and that is exact.
'
'   Visible. A control the designer hid is still in the definition text, with
'   nothing to distinguish it from one an operator uses every morning. In the
'   one frontend 21 buttons were hidden, 14 of them on the main menu alone -
'   including one this analysis had reported as a live hazard.
'
' Each object is opened in DESIGN view, hidden, read, and closed with acSaveNo.
' Design view does not fire Form_Open or Form_Load, so startup code never runs.
' Nothing is ever saved: the 印刷設定 module in this very application shows what
' opening a report acDesign and closing acSaveYes does to a file.
' =============================================================================
Public Sub ExportControlInventory(ByVal OutRoot As String)
    Dim fso As Object
    Set fso = CreateObject("Scripting.FileSystemObject")
    EnsureDir fso, OutRoot
    EnsureDir fso, OutRoot & "\ui"

    Dim ao As Object, sb As String, first As Boolean, n As Long, failed As Long
    first = True

    For Each ao In CurrentProject.AllForms
        Dim body As String
        body = ObjectControlsJson(acForm, "form", ao.Name)
        If Len(body) > 0 Then
            If Not first Then sb = sb & "," & vbCrLf
            sb = sb & body
            first = False
            n = n + 1
        Else
            failed = failed + 1
        End If
    Next
    For Each ao In CurrentProject.AllReports
        body = ObjectControlsJson(acReport, "report", ao.Name)
        If Len(body) > 0 Then
            If Not first Then sb = sb & "," & vbCrLf
            sb = sb & body
            first = False
            n = n + 1
        Else
            failed = failed + 1
        End If
    Next

    WriteUtf8 OutRoot & "\ui\controls.json", "[" & vbCrLf & sb & vbCrLf & "]" & vbCrLf
    Debug.Print "Control inventory: " & n & " object(s) read, " & failed & " could not be opened"
    Debug.Print "  -> " & OutRoot & "\ui\controls.json"
End Sub

Private Function ObjectControlsJson(ByVal objType As Integer, ByVal kind As String, _
                                    ByVal objName As String) As String
    On Error GoTo Failed
    Dim obj As Object, ctl As Object, sb As String, first As Boolean

    If objType = acForm Then
        DoCmd.OpenForm objName, acDesign, , , , acHidden
        Set obj = Forms(objName)
    Else
        DoCmd.OpenReport objName, acDesign, , , acHidden
        Set obj = Reports(objName)
    End If

    first = True
    For Each ctl In obj.Controls
        If Not first Then sb = sb & "," & vbCrLf
        sb = sb & ControlJson(ctl)
        first = False
    Next

    If objType = acForm Then
        DoCmd.Close acForm, objName, acSaveNo
    Else
        DoCmd.Close acReport, objName, acSaveNo
    End If

    ObjectControlsJson = "  {" & vbCrLf & _
        "    ""object"": """ & JsonEscape(objName) & """," & vbCrLf & _
        "    ""kind"": """ & kind & """," & vbCrLf & _
        "    ""controls"": [" & vbCrLf & sb & vbCrLf & "    ]" & vbCrLf & "  }"
    Exit Function

Failed:
    ' Close whatever managed to open, save nothing, and record the failure the
    ' same way the rest of this module does: an object that cannot be read is
    ' reported, never silently dropped.
    On Error Resume Next
    If objType = acForm Then
        DoCmd.Close acForm, objName, acSaveNo
    Else
        DoCmd.Close acReport, objName, acSaveNo
    End If
    AddSkip kind & "-controls", objName, Err.Description
    ObjectControlsJson = ""
End Function

Private Function ControlJson(ByVal ctl As Object) As String
    On Error Resume Next
    Dim cap As String, tip As String, onClick As String, vis As String
    Dim lbl As String, sect As String, parentName As String

    cap = "": cap = CStr(ctl.Caption)
    tip = "": tip = CStr(ctl.ControlTipText)
    onClick = "": onClick = CStr(ctl.OnClick)
    vis = "true": vis = LCase$(CStr(ctl.Visible))
    sect = "": sect = CStr(ctl.Section)
    parentName = "": parentName = CStr(ctl.Parent.Name)

    ' The attached label. This is the visible text for a control that has no
    ' caption of its own, and it is the association the definition text loses.
    lbl = ""
    If ctl.Controls.Count > 0 Then lbl = CStr(ctl.Controls(0).Caption)

    ControlJson = "      {""name"": """ & JsonEscape(CStr(ctl.Name)) & """" & _
        ", ""type"": " & CStr(ctl.ControlType) & _
        ", ""caption"": """ & JsonEscape(cap) & """" & _
        ", ""attached_label"": """ & JsonEscape(lbl) & """" & _
        ", ""tooltip"": """ & JsonEscape(tip) & """" & _
        ", ""visible"": " & vis & _
        ", ""on_click"": """ & JsonEscape(onClick) & """" & _
        ", ""section"": """ & JsonEscape(sect) & """" & _
        ", ""parent"": """ & JsonEscape(parentName) & """" & _
        ", ""left"": " & CStr(NzLong(ctl.Left)) & _
        ", ""top"": " & CStr(NzLong(ctl.Top)) & _
        ", ""width"": " & CStr(NzLong(ctl.Width)) & _
        ", ""height"": " & CStr(NzLong(ctl.Height)) & "}"
End Function

Private Function NzLong(ByVal v As Variant) As Long
    On Error Resume Next
    NzLong = 0
    NzLong = CLng(v)
End Function

Private Function IsKitToolModule(ByVal path As String) As Boolean
    ' Reads the module the export just wrote. Content, not name: `ListStaleLinks`
    ' arrived in one frontend as `Module1`, which is what Access calls a module somebody
    ' pasted code into, and no name test could ever have caught it.
    On Error GoTo Fail
    Dim handle As Integer, textLine As String, scanned As Long
    Dim parts() As String, i As Long
    parts = Split(KIT_TOOL_ENTRY_POINTS, "|")
    handle = FreeFile
    Open path For Input As #handle
    Do While Not EOF(handle) And scanned < 200
        Line Input #handle, textLine
        scanned = scanned + 1
        If InStr(1, textLine, KIT_TOOL_MARKER, vbTextCompare) > 0 Then
            Close #handle
            IsKitToolModule = True
            Exit Function
        End If
        For i = LBound(parts) To UBound(parts)
            If InStr(1, textLine, parts(i), vbTextCompare) > 0 Then
                Close #handle
                IsKitToolModule = True
                Exit Function
            End If
        Next i
    Loop
    Close #handle
    Exit Function
Fail:
    ' Unreadable is not kit tooling. Keeping the module is the safe error: an extra
    ' object is visible in the count, a missing one is not.
    On Error Resume Next
    Close #handle
    IsKitToolModule = False
End Function
