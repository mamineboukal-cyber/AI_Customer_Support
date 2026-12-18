# Chat and Widget Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Bring the selected welcome panel, animated bubbles and branded launcher to both customer views.

**Architecture:** Keep App and useChat responsible for data. Share ChatCard, MessageList, welcome and composer in both layouts. Keep the plain JavaScript launcher isolated in Shadow DOM.

**Tech Stack:** React, CSS, Vite, Vitest. Paths below are relative to frontend/chat.

### Shared chat
- [x] Update App, live and embed tests to assert four topics, removal of sidebar, settings, topic sends, collapse and reset. Run npm test and confirm failures.
- [x] Replace sidebar with a header and shared welcome in src/components. Pass topic questions through the existing send handler. Update composer and messages for typing feedback, confirmed checks, ratings and follow-ups.
- [x] Use src/styles/app.css for responsive styling and reduced motion. Check both layouts and rerun tests.

### Launcher
- [x] Assert branded icon persistence, lazy iframe and accessible toggle in src/widget.test.js. Run the focused tests before editing public/widget.js.
- [x] Apply the logo, sizing and panel transitions while preserving custom colors and Escape handling. Run npm test and npm run build. Inspect demo/store.html in the browser.

### Review focus
Check custom settings, failed sends, handoff, small screens, and motion preferences. Verify existing session and embed behavior remain covered.
