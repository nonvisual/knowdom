- Scope for the CLI:

  ## Acceptance criteria

  - Preserve the CLI result.

  ### Same section, deeper heading

  This still belongs to the criteria.

  ## Proof

  Run the scoped CLI proof.

- A sibling item is not proof.
- ## Acceptance criteria

  Criteria can start on the marker line.

  - Nested example operation:

    __Verification__:

    Run the nested operation proof.

  - The parent criteria resume here.

- A new operation:

  **Acceptance criteria:**

  - Preserve the new operation.

  **Proof:**

  Run the new operation proof.

100. Ordered scope:

     Acceptance criteria
     -------------------

     Preserve the ordered scope.

     ## Other notes

     This note is outside the ordered criteria.

<!-- Hidden template body:
- [ ] Hidden root task.
## Proof
No proof should be inferred from this comment.
-->

- [ ] Keep the genuine task before the quote.

  > ```md
  > - [ ] Not a requirement in quoted code.
  > ```

  Continue the requirement after quoted code.

  > > Another quoted sample
  > > - [ ] Nested quote task.

  > A quoted paragraph
  Lazy continuation of the quote.

  <!--
  - [ ] Hidden task in a real checklist item.
  ## Proof
  Hidden proof in that item.
  -->

  Continue the requirement after the comment.

  Visible requirement with an inline comment. <!-- template:
  - [ ] Hidden task after an inline opener.
  -->

  Continue the requirement after the inline comment.

  `<!--` is only a literal code span.

  Keep the requirement after the literal.

  > <!-- Unclosed comment in a quote
  > - [ ] Hidden task in a quote.

  Keep the requirement after the quote ends.

- <!--
  - [ ] Hidden task after a list marker.

- [ ] A sibling can end an unclosed item comment.

## Proof

> - [ ] Quoted task in an explicit proof section.

<!-- Single-line template comment. -->

    - [ ] Indented example in an explicit proof section.

Run the global proof after the examples.
