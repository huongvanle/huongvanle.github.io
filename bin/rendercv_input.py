#!/usr/bin/env python3
"""Translate al-folio's _data/cv.yml into the schema RenderCV v2 expects.

The two tools read the same file but disagree about it. al-folio's CV page
needs `label`, `image`, `summary` and `address` at the top of `cv:`; RenderCV
v2 rejects every one of them as an extra input. al-folio is also relaxed about
an entry carrying whichever keys the template happens to use, where RenderCV
infers one entry type per section and then insists on it.

So neither file can satisfy both, and keeping two copies of a CV guarantees
they drift. This script keeps _data/cv.yml as the single source and produces a
throwaway RenderCV input beside it, which the workflow renders and deletes.

Usage: bin/rendercv_input.py [source] [destination]
"""

import copy
import pathlib
import sys

import yaml

# Keys al-folio puts at the top of `cv:` that RenderCV v2 refuses.
AL_FOLIO_ONLY = ("label", "image", "summary", "address")


def convert(data: dict) -> dict:
    out = copy.deepcopy(data)
    cv = out.get("cv")
    if not isinstance(cv, dict):
        raise SystemExit("cv.yml has no `cv:` mapping")

    summary = cv.get("summary")
    for key in AL_FOLIO_ONLY:
        cv.pop(key, None)

    sections = cv.get("sections")
    if not isinstance(sections, dict):
        raise SystemExit("cv.yml has no `cv.sections:` mapping")

    # The profile paragraph has nowhere to live at the top level in v2, so give
    # it a section of its own rather than dropping it from the PDF.
    if summary:
        sections = {"Profile": [summary.strip()], **sections}
        cv["sections"] = sections

    # al-folio renders a `bullet` entry by running its markdown through the
    # generic branch of the CV layout, which is how a section whose name the
    # layout does not recognise gets displayed at all. RenderCV has no such
    # entry: its equivalent is a bare string. Unwrap them.
    for name, entries in sections.items():
        if not isinstance(entries, list):
            continue
        sections[name] = [
            entry["bullet"]
            if isinstance(entry, dict) and set(entry) == {"bullet"}
            else entry
            for entry in entries
        ]

    for entries in sections.values():
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            # v2 accepts only the lowercase sentinel for an open end date.
            if str(entry.get("end_date", "")).strip().lower() == "present":
                entry["end_date"] = "present"
            # A bare year parses as an int, which the templater then tries to
            # run a regex over and dies on. Give it a string.
            for key in ("date", "releaseDate", "start_date", "end_date"):
                if isinstance(entry.get(key), int):
                    entry[key] = str(entry[key])
            # al-folio names the venue `publisher`; a v2 PublicationEntry reads
            # `journal` and silently drops anything else, so the venue would
            # vanish from the PDF without this.
            if "publisher" in entry and "journal" not in entry:
                entry["journal"] = entry["publisher"]

    # An award carrying title + url + date is read as a PublicationEntry, which
    # has no room for `awarder` or `summary`. Reshape it into a NormalEntry,
    # folding the awarder into the text so nothing is lost.
    for name, entries in sections.items():
        if not isinstance(entries, list):
            continue
        for i, entry in enumerate(entries):
            if not isinstance(entry, dict) or "awarder" not in entry:
                continue
            awarder = entry.pop("awarder")
            summary_text = entry.pop("summary", "")
            entry["name"] = entry.pop("title", name)
            parts = [p for p in (awarder, summary_text) if p]
            entry["summary"] = " — ".join(parts)
            entries[i] = entry

    return out


def main() -> None:
    src = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "_data/cv.yml")
    dst = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "_data/.rendercv-input.yml")
    data = yaml.safe_load(src.read_text(encoding="utf-8"))
    dst.write_text(
        yaml.safe_dump(convert(data), allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    print(f"wrote {dst}")


if __name__ == "__main__":
    main()
