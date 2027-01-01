# Review note for the lime redesign (2027-01-01)

One independent reviewer (fresh subagent, read-only, no access to the build conversation) checked the diff
against `TASK.md`, the mockup and the old code. No blocker or major findings, two minor.

| # | Finding | Severity | Outcome |
|---|---|---|---|
| 1 | `AiPanel.tsx`, `ServiceRow`: "Failed" was hidden by any action error, also for an app that is running but whose readiness failed. A failed Stop then hid that the app itself had failed | MINOR | Fixed: hidden only when the service state is `failed`, where the error replaces the same fact |
| 2 | `CLAUDE.md`: older lines still said "joined" secondary button, `WARMING UP…`, "HUD look" and "NOT READY" | MINOR | Fixed in place |
| 3 | Optional, not against `TASK.md`: every Start/Stop/Open has the same accessible name, so a screen reader lists "Stop, Stop, Stop". The old UI did too | note | Not done: outside the task |

The reviewer did not open the 1920/2560 screenshots or run the app, backend or lab tests. The builder did.

## Found and fixed while building

- A long error beside both Open and Stop wrapped into a ~110 px column at 360 px. It now gets its own full-width line.
- Busy buttons ("Stopping…") were wider than the others in the list; less padding.

## Choices where TASK.md left room

- "Start llama" in the model part shows its failure there, where it was tapped; the llama row's Start shows it in the row.
- A two-tap Start in the Stopped list is neutral text without a frame, like the lime Starts around it.
- The offline text says "Power it on under Machines", not "above" as in the mockup: on desktop Machines is to the left.
- llama stopping, unknown, or a router that isn't answering has no Start button, because its row has none either.
- A GPU with only a few MiB used and no service on it counts as free. One without a memory number says "No reading".
- Comma instead of "·" in model names ("gemma3-4b-q8, 16k, 2070"), from the mockup.
- Tones in `logic.ts` are named by role (online, wait, error, off) like the CSS variables. Old test assertions changed
  only for those names and the new strings; the `modelBoxMessage` test became the `modelPart` tests in `redesign.test.ts`.

## Tried in the browser

Headless Chrome. Live against both mock backends at 360×640: offline, starting headless, online, armed and disarmed
after 5 s, GUI stop, failed GUI start, warming up, "Stops ACE Music", failed start, switch, unload, failed load,
llama stopped and started again, not ready, keyboard focus, lab unreachable, Pi unreachable. With stubbed data at
360×640, 1100×800, 1920×1080 and 2560×1440: 17 states, including long errors and zero or one GPU. In each, a script
checked for no horizontal scroll, 44 px targets, 12 px text and two panels. Not tried: a real phone.
