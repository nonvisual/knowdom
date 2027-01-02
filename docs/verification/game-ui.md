# Can a player understand what just happened?

Start with a goal such as “bring a dragon home”. Give the reviewer the first
screen without a walkthrough. Record their prediction before revealing the
next screen. A scripted run can reach mission 80 while the first visit
still makes no sense.

## What should the reviewer try?

1. **Start empty.** Use ordinary funds, then a fresh funded save. Count
   competing invitations. Which action stands out? What does it cost and
   what will change? Look for rewards that appear before they are earned,
   spoilers in the introduction, and optional activities that appear
   without a reason. Check skip, replay, and an older save.
2. **Inspect without buying.** Compare the same landmark on the map and
   in the sheet. Tap the exposed landscape, Back and Escape separately.
   Check for accidental purchases, taps reaching a second building, lost
   focus or a missing way back. Try this at phone width after any resize.
3. **Follow a blocked goal.** Find the first unmet requirement and go to
   it. Count taps, scrolls and detours. Try a different order and an
   occupied worker. Flag an unexplained lock, circular link, misleading
   shortcut, long form menu or path that disagrees with the actual next step.
4. **Compare consecutive frames.** Capture before, inspecting, waiting,
   ready, collected and reloaded. Wait for a visible new state before
   capturing. For a nest, identify exactly when the egg arrives and
   disappears. Check the story, book, result, map and detail together.
   Try a failed save and retry. A second purchase must never be necessary.
5. **Try the extremes.** Inspect zero, one and several real alternatives.
   Compare both choices at normal size and after reload. Cover labels and
   point to the changed part of the landscape. Flag a picker with only
   the current value, identical pictures, a generic marker or decoration
   that looks actionable. Check that artwork fits its surroundings.
6. **Return later.** Inspect the last locked and first eligible visit for
   optional systems. Can the player explain why the activity appeared,
   what they get, and how to ignore it? Repeat with an active project
   and a crowded late save. Check German and English on a small phone
   and a tablet. Include the bottom of scrollable sheets.

## What counts as evidence?

For each applicable journey record **prediction → observed outcome →
consequence**, revision, viewport, locale and frame paths or timestamps.
List the action that caused the change. Separate what the reviewer tried
from scripted actions and API setup. Never infer usability from a successful
request, a DOM attribute, or an end-state screenshot. Mark missing evidence
as unverified. Report misleading ownership, inaccessible actions, broken
cause and effect and invisible paid changes as blockers. Give each a
reproduction and a test that would fail on the old behavior.

## Design references

- [Xbox Accessibility Guideline 114: UI context](https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/114)
  asks whether the player can predict what activating a control will do.
- [Supercell's village interface redesign](https://supercell.com/en/games/clashofclans/blog/news/weve-revamped-the-clash-of-clans-user-interface)
  describes opening the relevant building from a requirement and dismissing
  a panel by touching the village.
- [Celia Hodent on onboarding](https://www.gdcvault.com/play/1023231/The-Gamer-s-Brain-Part)
  explains why first-session attention and learning need separate evaluation.
