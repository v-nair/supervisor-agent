# supervisor-ui

React + Vite frontend for the Supervisor Agent. Shows agent routing decisions, tool calls, and the reflection loop in real time.

## Features

- Live agent activity sidebar showing routing decisions
- Inline tool call display with inputs
- Expandable reflection panel (draft / critique)
- Persistent session across reloads (same `session_id`)

## Setup

```bash
npm install
npm run dev
```

Requires `supervisor-api` running on `http://localhost:8009`.
