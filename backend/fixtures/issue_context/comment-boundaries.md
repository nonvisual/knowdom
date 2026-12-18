The token <!-- is literal here.

## Acceptance criteria

- Ship the required fix.

```text
-->
```

<!-- template note --> Do not delete the original.

<!-- another template
Hidden multiline criteria note.
--> Keep the recorded result.

<!-- Hidden-only criterion. --> <!-- Second hidden-only criterion. -->

## Proof

<!-- proof note --> Run the smoke proof.

<!-- multiline note
Hidden multiline proof note.
--> Record the proof result.

<!-- Hidden-only proof note. -->

Record a literal <!-- in this proof.

This proof before quoted code is visible.

> --> Quoted example closer.

Proof remains visible after the quote.

## Requirements

Mention a literal <!-- before indented code.

Keep the requirement before indented code.

    --> Indented example closer.

Mention a literal <!-- before an ordinary list.
- Keep this ordinary list requirement.
  --> This ordinary list suffix is visible.

Mention a literal <!-- before a blank-separated checklist.

- [ ] Keep the blank-separated task.
  --> This blank-separated suffix is visible.

- [ ] Keep this parent task.

  A visible requirement before a genuine inline <!-- template:
  - [ ] Hidden adjacent template task.
    --> Keep this visible suffix in the parent task.
  - [ ] Keep the sibling after the template.

  Resume the parent task.

  A visible sentence with an inline <!-- template note
  and a hidden continuation.
  --> Keep the inline multiline suffix too.

  A literal <!-- marker before an adjacent task.
  - [ ] Keep the unrelated adjacent task.
    --> Keep the adjacent task suffix too.

  An unclosed marker with the template spelling <!-- template:

  - [ ] Keep the unrelated blank-separated nested task.
    --> Keep its closing-marker example.

  An unclosed marker before quoted material <!-- template:
  > --> The nested quote stays an example.

  Keep the requirement after the nested quote.

  A visible note before another inline <!-- drafting note:
  - [ ] Hidden task under a differently worded comment.
    --> Keep the differently worded comment suffix.

  A visible note before a commented section <!-- draft
  ## Proof
  --> Keep this qualifier in criteria, not proof.

  A literal <!-- marker before a separate section.

  ## Verification

  --> Keep the separate proof paragraph.
