Indented code at the root:

    - [ ] Unordered code, not a criterion.
    100. [x] Ordered code, not a criterion.

	- [ ] Tab-indented code, not a criterion.

100. Ordered example input:

     ````md
     ## Acceptance criteria
     - [ ] Ordered list fence example.
     ```
     - [ ] Still in the ordered list fence.
     ````

- ~~~md
  - [ ] Fence starts on the bullet line.
  ~~~

100. ```md
     - [ ] Fence starts on the ordered marker line.
     ```

- Outer example list:
  - ~~Example label~~

    ~~~md
    - [ ] Fence two lists deep.
    ~~~

-      - [ ] Excess marker padding opens indented code.

- A nested fence can end with its container:

  ```
  - [ ] Unclosed fence inside the list.

- [ ] A new list item is outside the unclosed fence.

- [ ] Keep this parent requirement.
Unindented lazy continuation of the parent.

  This second paragraph still belongs to the parent.

      - [ ] Indented code within the parent item.

  - [x] A genuine nested checklist item.

    The nested item has its own paragraph.

  Parent requirement resumes after the nested item.

This paragraph is outside the list.

100. Ordinary ordered list item.

     - [ ] Genuine nested task under a wide ordered marker.
     This lazy line belongs to the nested task.

100. [ ] Genuine ordered checklist item.

     This second paragraph belongs to the ordered item.

## **Acceptance criteria**

- Ordinary criterion from the explicit section.

    - [ ] This nested checklist is not indented code.

### Detail that stays under the explicit section

This explanation is inside the section.

    - [ ] Indented code inside the explicit criteria section.

## Other information

Not part of the preceding acceptance section.
