# UI design

Mockups and design tokens for the Android app. This is the source of truth for how screens look. The Android developer builds from it.

The board has 10 phone screens and a design-system sheet. Live copy: https://claude.ai/artifact/FnEk2gmJpxu5QbJodnmAuj (private to the owner, so the files here are the shared copy).

## What is in `screens/`

Each `*.dc.html` file is one artboard, a plain HTML page that opens in a browser on its own. `canvas.json` records where each artboard sits on the board. The pages load a small `support.js` runtime that comes from the design tool and is not stored here, so open them through the live board or read the markup directly.

| File | Screen |
|---|---|
| `SignIn`, `Home`, `Join`, `PreJoin` | Getting into a meeting |
| `Main` | The call, humans and AI agents in one grid |
| `AddAgent`, `Approval`, `AINotice` | Adding an agent, approving an agent action, the AI notice before joining |
| `Transcript`, `Summary` | After and during the call |
| `DesignSystem` | Color, type, shape, AI participant states, Material 3 to Compose mapping |

## Rules the design follows

Indigo (`#4F46E5`) marks people and actions. Amber (`#F5A524`) is only for AI, so an agent is never mistaken for a human. The call screens are dark and everything else is light. An agent's state (listening, speaking, working) shows as a word and a ring style, not color alone. Touch targets are at least 44dp, call controls are 56dp. The font is Figtree, bundled in `res/font`.

## Not designed yet

Empty, error and reconnecting states, the participant list, tablet and landscape layouts. The look is a proposal and can change in review.
