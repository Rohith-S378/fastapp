# Pharmacist portal design

The portal is a workstation for claiming and reviewing prescriptions. Use a light work surface for readability at a lit pharmacy counter. The violet rail shows the current workflow step. The dark scan area distinguishes the camera view from the form fields.

## Layout

- Pair camera scanning with manual entry at desktop widths. Stack the two paths on narrow screens and keep both usable without a camera.
- Show the source prescription crop and its row number beside the safety flags and catalogue field. On narrow screens, keep those items together in source, flags, and catalogue order.
- Keep flagged evidence first. Preserve the original row number when triage reorders it. Keep flags visible after a catalogue selection.

## Visual rules

- Use violet for primary actions, focus, and the current step. Use amber for checks that need attention and red for conflicts and unsupported medicines. Pair state colours with text and icons.
- Use the shared system sans stack for controls and headings. Reserve monospace for prescription IDs and safety codes.
- Keep camera capture inside the viewfinder and use an inline error with a manual entry fallback. Show visible focus on inputs and catalogue options.

## Demo evidence

The JPEGs in `fixtures/` are synthetic prescription excerpts created for the portal preview. Each crop is labelled as synthetic. The preview uses these fixtures with the shared conflict mock. Camera and manual entry feed the same claim handler.
