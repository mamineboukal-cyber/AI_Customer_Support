# PolyChat customer chat and widget

Customers should see a useful first screen, feel feedback while typing, and recognize the same assistant on the demo store and full page. The user chose the illustrated support desk, removed the sidebar panels and chose Bubbles and the PolyChat mark in the interactive previews.

## Approaches

The selected welcome banner with parcel art and four short topic buttons gives more context than the centered logo concept. Plain conversation bubbles keep responses readable in narrow windows and work with existing text replies. Structured cards would require interpreting free text. The branded white launcher matches the assistant avatar, while a generic bubble or mascot would add a second identity.

## Experience

Use a centered standalone panel below the logo and New chat action. Show the configured assistant name and greeting, lavender welcome art, supported languages and Delivery, Product stock, Returns and Payment. Collapse this introduction on send. Show purple customer bubbles, soft neutral replies with avatar, time, existing feedback buttons, and contextual follow-up buttons. Animate the input while typing, send button, waiting dots and new messages. Honor reduced motion. No sidebar, mockup controls or fabricated replies.

Use the same React conversation inside the existing 380 × 600 panel. Combine branding, assistant name, new chat and minimize in a compact header. Keep full screen on phones. The 56px rounded white launcher uses the two-color PolyChat icon and unread badge. Preserve position, label, custom color, session, focus and Escape behavior.

## Implementation choices

Keep the backend and dashboard unchanged. The builder chooses motion timing, CSS, breakpoints and exact question wording. Use a visual reveal of completed replies, never delay sending or invent read receipts. Reserve check marks for confirmed sends. Keep settings, RTL text, saved conversations, retry, handoff and polling intact. Verify both entry points, responsive layout, keyboard interaction, reduced motion, existing tests and build.
