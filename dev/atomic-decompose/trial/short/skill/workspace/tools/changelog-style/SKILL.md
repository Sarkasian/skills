---
name: changelog-style
description: The house style for an entry in CHANGELOG.md. Use it whenever a changelog entry is written or edited.
---

# Changelog style

One entry per released version, newest first.

## Heading

`## <version> - <date>`, the date as `YYYY-MM-DD`. When the release date is not known, write `unreleased` in its place.

## Sections

Only these four, in this order, and only the ones that have a line: `### Added`, `### Changed`, `### Fixed`, `### Removed`.

## Lines

- One change per line, starting with `- ` and a verb in the past tense (`Added`, `Fixed`, `Dropped`).
- Name the thing that changed as the user sees it, not the file or the function.
- No line longer than 100 characters. No trailing full stop.
- A line that closes a reported issue ends with the issue number in brackets, like `(#42)`.
