# Design decisions

## Placeholder findings

- Extend the existing `placeholders` check instead of adding a second check or score rule.
- Report zero-based logical field paths in messages and `evidence.field`; keep existing finding targets stable.
- Match `TODO` as a case-insensitive word, while example domains and `(replace)` remain case-insensitive substrings.
- Keep `555-010` deliberately narrow and do not broaden phone-number classification.
