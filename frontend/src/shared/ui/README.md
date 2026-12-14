# Shared UI styles

Import `theme.css` and put `kd-theme` on a screen or layout root to use the
Knowdom colors, typography, spacing, and focus styles. Import `forms.css` for
forms. These styles are opt-in and do not change screens outside that root.

Use the shared classes with native HTML:

| Purpose | Classes |
| --- | --- |
| Heading, badge, and inset panel | `kd-display-heading`, `kd-badge`, `kd-panel-subtle` |
| Form grouping and layout | `kd-fieldset`, `kd-form-stack` |
| Labeled text field | `kd-field kd-field-label` on the label, `kd-text-input` on the input |
| Checkbox or radio | `kd-check-control` on the input; `kd-choice-card` on a radio's enclosing label for a selectable surface |
| Primary action or error | `kd-button`, `kd-form-error` |

Use the `--kd-*` tokens for feature styling. Keep each screen's grid, artwork,
and positioning in that feature. Shared classes supply visual styling; labels,
validation, and accessible names belong to the feature.
