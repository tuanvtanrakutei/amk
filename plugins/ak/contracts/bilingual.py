"""Compose an English name from Japanese terms, and say how much of it was covered.

Every published name in this kit is the production name, unchanged - that rule does
not move. What this adds is a second name beside it, for the people who have to build
the replacement and cannot type `日用品Ⅱアイテム別確認表フッタ` into a migration script.

Three things keep it honest:

  Coverage is reported, never hidden. A name composed from terms that cover 60% of
  its characters is a *partial* proposal and says so. A fully covered name is still a
  proposal - composition is mechanical, and mechanical is not the same as correct.

  Provenance travels with the name. A term decided in the reference conversion table is
  precedent, binding on later projects; a term this analysis proposed is a suggestion
  a person has not yet accepted. A rendered name that mixes them is only as settled
  as its weakest term, and `provenance` returns that.

  A trailing index is a position, not a word. `店舗コード1` … `店舗コード21` are one
  term twenty-one times, which is why a few hundred columns collapse to far fewer base names -
  and why the index is stripped before matching and re-attached afterwards.

Nothing here decides anything. `input/decisions/glossary.yaml` is where a person
accepts or overrides a name, and an accepted name always wins over a composed one.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# A term whose English name a reference conversion table already decided, and a name that
# mixes such terms with proposed ones. Glossaries written before the rename say `A01` and
# `A01+analysis`, and are read as these.
REFERENCE = "reference"
REFERENCE_MIX = "reference+analysis"
LEGACY_PROVENANCE = {"A01": REFERENCE, "A01+analysis": REFERENCE_MIX}


def normalize_provenance(value: Any) -> str:
    """The current label for a provenance, whatever spelling the file used."""
    text = str(value if value is not None else "")
    return LEGACY_PROVENANCE.get(text, text)

SPEC_NAME = "ja-en-terms.yaml"

# A run of digits at the end, in either width. `数量12` -> `数量` + `12`.
TRAILING_INDEX = re.compile(r"([0-9０-９]+)$")
# A run of characters that is already Latin and needs no translation. A run, not a
# character, so a date or a code inside a name survives as one token.
LATIN_RUN = re.compile(r"[A-Za-z0-9_\-. ]+")


@dataclass
class Rendered:
    """One name, its English proposal, and how much of it is actually accounted for."""

    japanese: str
    english: str
    terms_used: list[str]
    covered: float
    provenance: str
    accepted: bool = False

    @property
    def is_complete(self) -> bool:
        return self.covered >= 0.999

    @property
    def is_settled(self) -> bool:
        """No `?` needed: either a person accepted it, or the reference table decided it.

        A name composed only from terms the reference conversion table decided is not a new
        proposal - it is precedent applied. Marking those with a `?` put a question
        mark on about a quarter of one application's names that nobody needs to re-decide, and diluted the
        one signal that matters: `?` should mean "this analysis made this up".
        """
        return self.accepted or (self.provenance == REFERENCE and self.is_complete)

    def bilingual(self) -> str:
        """`商品コード (product_cd)`, the form a reader sees. No marker.

        There was a `?` here for anything nobody had accepted. It went on 500 of 649
        names, which is not a warning - it is wallpaper, and it made the documents
        harder to read for a developer, who is the person the second name exists for.

        Status did not go away; it moved to where it can be acted on. Every document's
        appendix records, per name, whether it is accepted, reference precedent, a proposal
        or partial, and `input/decisions/glossary.yaml` is where a correction is made.
        A partial name is still never printed inline: it appears only in the appendix,
        because a half-finished name in a sentence reads like a finished one.
        """
        if not self.english:
            return self.japanese
        return f"{self.japanese} ({self.english})"


def load_terms(package_root: Path, glossary_path: Path | None = None) -> dict[str, dict[str, Any]]:
    """The kit's vocabulary, with the project's own terms layered over it.

    `glossary.yaml` has always had a `terms:` section and `load_accepted` has always
    read it - as a whole-name override, which is the one thing a *term* is not for. So
    a project that added `仕入` to it got `仕入` translated when a column was called
    exactly that, and `仕入単位` still came out `unit`: the section existed, was read,
    and could not do the job it is named after.

    It matters beyond coverage, because a vocabulary with a hole in it does not return
    nothing - it returns the best match it has. An application with seven columns named for a
    weekday (one weekday character plus a common word) needs `月` and `金` as single-character terms, and
    without `月初` and `金額` above them the composer read `月初在庫` as `monday_stock`
    and `合計金額` as `total_friday`. Both were labelled `_partial_`, which a reader
    takes for *unfinished* rather than *wrong*.

    Project terms win, and the longest match wins over both (`compose` orders by
    length), so adding a compound is how a project corrects a bad short match.
    """
    import yaml

    path = Path(package_root) / "specifications" / SPEC_NAME
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    # Keys are coerced to text because YAML 1.1 turns a bare `No`, `Yes`, `On` or
    # `Off` into a boolean, and a term dictionary for Japanese business names has
    # every reason to contain a column called `No`. A spec typo should read oddly,
    # not raise from inside a normaliser three calls away.
    terms = {str(key): value for key, value in (data.get("terms") or {}).items()}
    terms.update(project_terms(glossary_path))
    return terms


def project_terms(glossary_path: Path | None) -> dict[str, dict[str, Any]]:
    """The `terms:` section of a project's glossary, as composable vocabulary.

    Only entries a person marked `accepted`, for the same reason `load_accepted` reads
    only those: a `proposed` row is what the kit guessed, and feeding a guess back in
    as vocabulary would let one bad proposal spread across every name containing it.
    """
    if glossary_path is None or not Path(glossary_path).is_file():
        return {}
    import yaml

    data = yaml.safe_load(Path(glossary_path).read_text(encoding="utf-8")) or {}
    found: dict[str, dict[str, Any]] = {}
    for japanese, entry in (data.get("terms") or {}).items():
        if isinstance(entry, dict) and entry.get("status") == "accepted" and entry.get("en"):
            found[str(japanese)] = {"en": str(entry["en"]), "provenance": "glossary"}
    return found


def _is_separator(char: str) -> bool:
    """Punctuation, symbols and spacing - characters a term dictionary cannot hold.

    `・` in `受付・結果更新` and `店頭・倉庫切替` is the case that found this. Deciding by
    Unicode category rather than a list, because the next application will separate its
    words with something this one does not use.
    """
    return unicodedata.category(char)[0] in ("P", "Z", "C")


def _whole_latin_word(target: str, at: int, length: int) -> bool:
    """A term whose edge is a Latin letter or digit matches only a whole Latin word there.

    `Ｐ` is a term, and NFKC makes it `P`, so it matched the first letter of a column
    called `PaperSize` and the name came out `p`, 11% covered. A name already in Latin
    letters is its own translation; a short code may not be carved out of it. The edge
    rule leaves `SKコード` and `C品` matching, because their other side is Japanese.
    """
    end = at + length
    if _is_ascii_alnum(target[at]) and at > 0 and _is_ascii_alnum(target[at - 1]):
        return False
    if _is_ascii_alnum(target[end - 1]) and end < len(target) and _is_ascii_alnum(target[end]):
        return False
    return True


def _is_ascii_alnum(char: str) -> bool:
    return char.isascii() and char.isalnum()


def normalise(text: str) -> str:
    """NFKC, because `ＦＬＧ` and `FLG` are the same term written two ways.

    Access names differ by width freely - a most-joined column pair can be
    `SKコード` against `ＳＫコード` - so matching without normalising would translate
    one and miss the other.
    """
    return unicodedata.normalize("NFKC", text)


def compose(
    name: str,
    terms: dict[str, dict[str, Any]],
    accepted: dict[str, str] | None = None,
) -> Rendered:
    """Render one Japanese name, longest term first, left to right."""
    accepted = accepted or {}
    if name in accepted:
        return Rendered(name, accepted[name], ["(accepted)"], 1.0, "accepted", True)

    stem, index = name, ""
    match = TRAILING_INDEX.search(name)
    if match and len(match.group(1)) < len(name):
        stem, index = name[: match.start()], normalise(match.group(1))

    if stem in accepted:
        english = accepted[stem] + (f"_{index}" if index else "")
        return Rendered(name, english, ["(accepted)"], 1.0, "accepted", True)

    # Normalised lookup, longest first, so `移動元` wins over `元` and `ＳＫコード`
    # over `コード`.
    lookup = {normalise(k): (k, v) for k, v in terms.items()}
    ordered = sorted(lookup, key=len, reverse=True)

    target = normalise(stem)
    pieces: list[tuple[int, str, str]] = []  # position, english, original term
    consumed = [False] * len(target)
    for key in ordered:
        start = 0
        while True:
            at = target.find(key, start)
            if at < 0:
                break
            if not any(consumed[at : at + len(key)]) and _whole_latin_word(target, at, len(key)):
                original, entry = lookup[key]
                pieces.append((at, str(entry.get("en", "")), original))
                for i in range(at, at + len(key)):
                    consumed[i] = True
            start = at + 1

    # Anything already Latin is its own translation. Digits and letters are taken as
    # runs rather than character by character: `商品マスタ20241231バックアップ`
    # rendered as `..._2_0_2_4_1_2_3_1` before this, which is not a name anyone would
    # accept and buried the real problem - a date in a table name.
    for run in LATIN_RUN.finditer(target):
        if any(consumed[run.start():run.end()]):
            continue
        pieces.append((run.start(), run.group(0).lower().strip(" ."), run.group(0)))
        for i in range(run.start(), run.end()):
            consumed[i] = True

    pieces.sort(key=lambda p: p[0])
    english = "_".join(p[1] for p in pieces if p[1])
    english = re.sub(r"_+", "_", english).strip("_")
    if index and english:
        english = f"{english}_{index}"

    # A53. Coverage asks how much of the *name* a term accounted for, and a separator is
    # not part of the name. `受付・結果更新` composed as `reception_result_update` - correct
    # and complete - and still read `_partial_`, because the katakana middle dot matched no
    # term and never will. A reader chasing that marker goes looking for a missing word
    # that does not exist, which is worse than no marker at all.
    #
    # Latin punctuation is already inside LATIN_RUN; this covers the rest of Unicode.
    accounted = [hit for c, hit in zip(target, consumed) if not _is_separator(c)]
    covered = (sum(accounted) / len(accounted)) if accounted else 0.0
    used = [p[2] for p in pieces]
    provenances = {
        normalize_provenance(terms[t].get("provenance", "analysis")) for t in used if t in terms
    }
    if not provenances:
        provenance = "none"
    elif provenances == {REFERENCE}:
        provenance = REFERENCE
    elif "analysis" in provenances and REFERENCE in provenances:
        provenance = REFERENCE_MIX
    else:
        provenance = sorted(provenances)[0]
    return Rendered(name, english, used, covered, provenance)


GLOSSARY_SECTIONS = ("tables", "columns", "screens", "queries", "modules", "terms")


def load_accepted_sections(glossary_path: Path) -> dict[str, dict[str, str]]:
    """Accepted names per glossary section, so one production name can be two objects.

    An Access file may name a table and a form alike (a datasheet form over its table); the
    flat map of `load_accepted` keeps one English name per Japanese name, and leaves out the
    screen, query and module sections entirely. A catalogue row knows what kind of object
    it prints and looks its name up in that section.
    """
    if not glossary_path.is_file():
        return {}
    import yaml

    data = yaml.safe_load(glossary_path.read_text(encoding="utf-8")) or {}
    found: dict[str, dict[str, str]] = {}
    for section in GLOSSARY_SECTIONS:
        for japanese, entry in (data.get(section) or {}).items():
            if isinstance(entry, dict) and entry.get("status") == "accepted" and entry.get("en"):
                found.setdefault(section, {})[japanese] = str(entry["en"])
            elif isinstance(entry, str):
                found.setdefault(section, {})[japanese] = entry
    return found


def load_accepted(glossary_path: Path) -> dict[str, str]:
    """Names a person has accepted or overridden. These always win.

    A missing file is not an error: it means nobody has accepted anything yet, which
    is the correct state for a run that has just been published.
    """
    if not glossary_path.is_file():
        return {}
    import yaml

    data = yaml.safe_load(glossary_path.read_text(encoding="utf-8")) or {}
    accepted: dict[str, str] = {}
    for section in ("tables", "columns", "terms"):
        for japanese, entry in (data.get(section) or {}).items():
            if isinstance(entry, dict) and entry.get("status") == "accepted":
                english = entry.get("en")
                if english:
                    accepted[japanese] = str(english)
            elif isinstance(entry, str):
                accepted[japanese] = entry
    return accepted
