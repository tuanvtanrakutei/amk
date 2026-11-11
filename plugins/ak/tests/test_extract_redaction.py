"""The credential redaction must not eat a form definition.

`extract_access.ps1` scrubs every SaveAsText export with `Redact-Connection`. Its
`UID` key once matched inside the `GUID = Begin` block every form carries, and the
value ran to the next `;` - in a form export that is the rest of the file, or the
first `;` in its code. Every form in the bundle then ended at `GUID=<REDACTED>` and
the controls read from that text were an empty list.

These tests run the shipped function, not a copy of it, against a synthetic form
definition.
"""
from __future__ import annotations

import base64
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE))

from adapters import definition_controls  # noqa: E402

PS1 = PACKAGE / "scripts" / "extract_access.ps1"

# Invented names and values only.
FORM = """Version =19
Begin Form
    DefaultView =0
    RecordSource ="tblWidget"
    RecSrcDt = Begin
        0x6b841c0f17a0e640
    End
    GUID = Begin
        0x0a1b2c3d4e5f60718293a4b5c6d7e8f9
    End
    Begin
        Begin TextBox
            BorderLineStyle =0
        End
    End
    Begin Section
        Height =1000
        Begin
            Begin TextBox
                Left =100
                Top =100
                Width =1250
                Height =300
                Name ="txtCol01"
                ControlSource ="Col01"
            End
            Begin TextBox
                Left =1400
                Top =100
                Width =1250
                Height =300
                Name ="txtCol02"
                ControlSource ="Col02"
            End
        End
    End
End
CodeBehindForm
Attribute VB_GlobalNameSpace = False
Option Compare Database
Private Sub Form_Open(Cancel As Integer)
    Dim s As String
    s = "ODBC;DSN=FakeDsn;UID=fakeuser;PWD=fakepass;"
    MY_API_KEY = "fakekey"
    Debug.Print "done"
End Sub
"""

HARNESS = """
$ErrorActionPreference = 'Stop'
$c = Get-Content -Raw -LiteralPath '{script}'
$m = [regex]::Match($c, '(?ms)^function Redact-Connection.*?^\\}}')
if (-not $m.Success) {{ throw 'Redact-Connection not found in the script' }}
Invoke-Expression $m.Value
$text = Get-Content -Raw -Encoding UTF8 -LiteralPath '{source}'
$out = Redact-Connection $text
[Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($out))
"""


def redact(text: str, tmp_path: Path) -> str:
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        pytest.skip("PowerShell not available on this platform")
    source = tmp_path / "form.txt"
    source.write_bytes(text.encode("utf-8"))
    command = HARNESS.format(script=PS1.as_posix(), source=source.as_posix())
    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", command],
        check=False, capture_output=True)
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    return base64.b64decode(result.stdout.strip()).decode("utf-8")


def test_a_guid_block_survives_and_so_does_everything_after_it(tmp_path: Path) -> None:
    scrubbed = redact(FORM, tmp_path)
    assert "GUID = Begin\n        0x0a1b2c3d4e5f60718293a4b5c6d7e8f9\n    End" in scrubbed
    assert "GUID=<REDACTED>" not in scrubbed
    for kept in ("Begin Section", 'Name ="txtCol02"', "CodeBehindForm",
                 'Debug.Print "done"', "End Sub"):
        assert kept in scrubbed, kept
    names = [row.get("name") for row in definition_controls.controls(scrubbed)]
    assert names == ["txtCol01", "txtCol02"]


def test_credentials_in_the_code_are_still_redacted(tmp_path: Path) -> None:
    scrubbed = redact(FORM, tmp_path)
    for secret in ("fakeuser", "fakepass", "fakekey"):
        assert secret not in scrubbed, secret
    assert 's = "ODBC;DSN=FakeDsn;UID=<REDACTED>;PWD=<REDACTED>;"' in scrubbed
    # The value stops at the line end: the next line is untouched.
    assert 'MY_API_KEY="<REDACTED>"\n    Debug.Print "done"' in scrubbed


def test_a_connect_string_is_redacted_as_before(tmp_path: Path) -> None:
    scrubbed = redact("ODBC;DSN=Fake;UID=someone;PWD=secret;DATABASE=FakeDb", tmp_path)
    assert scrubbed == "ODBC;DSN=Fake;UID=<REDACTED>;PWD=<REDACTED>;DATABASE=FakeDb"
