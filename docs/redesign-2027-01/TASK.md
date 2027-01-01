# Task: lime redesign of the dashboard

Approved by Daniel 2027-01-01 (round 3 mockup, "byg til staging"). Target look: `mockup.html` in this
folder; open it with `?s=normal`, `busy`, `trouble` or `offline`. It uses sample data and has no behaviour.

Frontend only. No change to the backend, lab, API, `types.ts`, polling or dependencies. The container status
line on the P53 card is not part of this. `docs/v0.2-design.md` and `docs/v0.3-design.md` stay untouched: where
they describe looks or UI strings, this file wins; their behaviour (two taps, 5 s arming, panel states, GUI
states, 3 min timeout) still holds.

## Look

- Exactly two panels, Machines and AI core, same frame and the same two corner brackets on both, in every state
  (also OFFLINE, CHECKING, NOT READY, LAB UNREACHABLE). Inside a panel, parts are split by 1 px lines.
- Colour roles, as CSS variables named by role (no `--cyan` holding lime):
  lime `#b4f22e` = accent: start/open/power on, section titles, corners, VRAM. Ice blue `#7cd8ff` = online/running/loaded.
  Orange `#ff9a3c` = in progress, and a GPU over 90 % full. Red `#ff4f64` = armed Confirm and errors only. Grey = off.
- Shut down, Stop, Stop GUI, Unload and a two-tap Start/Load/Switch are neutral at rest; they turn red only when armed.
- Framed buttons and Confirm share one cut corner. The two Battlestation buttons are separate, 4 px apart.
- Caps on the title, section titles and buttons. Sentence case for states and messages. Minimum text size 12 px.
- Phone first: 360x640, no horizontal scroll, every tap target at least 44 px high, tap only.
- Keep the 1100/1600/2200 px breakpoints: machines left, AI core right as one panel with GPU + model beside services.
- Visible keyboard focus. `clip-path` cuts off an outline, so draw the focus ring inside the button.

## Behaviour of the new parts

- Services: group "Running" = active, activating, deactivating; "Stopped" = inactive, failed, unknown. Backend order
  within a group; an empty group shows no heading. A plain running or stopped row has no state text. Show text for
  Starting, Stopping, Warming up, Failed, Unknown, "Stops X" while armed, and errors.
- A failed action shows in the row it belongs to, in plain words plus the backend's detail when there is one
  ("Failed to start: ..."). Wrap long text, don't cut it. Machine errors show in the machine's part, model errors
  in the model part. Error keys therefore become per service.
- GPUs: one part, two bars. "10.2 of 12 GB", or "8 GB free" when nothing is used. Users listed underneath; other
  use in GB ("0.3 GB other"). Bar orange over 90 %. Cope with zero, one or two GPUs.
- Model: loaded model with context and GPU, then the select and a button: "Switch" when a model is loaded (two taps),
  "Load" when none is. The select needs an accessible name. Hide select and button when there is nothing to pick.
- llama stopped or failed: "No model", the reason, and a lime "Start llama" that runs the same action as its Start row
  (same button id, so pending state is shared). llama starting, or the router not answering: the reason, no select.
- Header "Synced 3s ago"; "Can't reach backend" in red. The stale warning in the footer stays.

## Done when

1. Tests first, in `frontend/tests/`, for the pure logic that changes: grouping, GPU text and the 90 % limit, model part
   states, error text, GUI state lines. Old assertions change only where this file changes the string.
2. `node --test tests/*.test.ts`, the CLAUDE.md "Definition of done" and the existing backend and lab tests pass.
3. An independent reviewer has checked the diff against this file; findings and what was done about each are in
   `docs/redesign-2027-01/REVIEW.md`.
4. CLAUDE.md is updated: current status, the background colour and the UI colour rule.
