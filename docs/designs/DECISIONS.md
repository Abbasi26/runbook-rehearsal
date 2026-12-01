# Design decisions

## Placeholder contact markers

- Extend the existing `placeholders` check instead of adding another check.
- Treat standalone `TODO` in contact and owner fields as unfinished ownership data.
- Match `example.com` only as the reserved email domain or one of its subdomains.
- Put stable, zero-based field paths in messages and in JSON `evidence.fieldPath`.
- Treat field paths as field references, not finding IDs; multiple markers in
  one field may produce findings with the same path.
- Keep `target`, scoring, report table layouts, and the narrow `555-010` marker unchanged.
