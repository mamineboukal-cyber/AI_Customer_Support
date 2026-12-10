// How to edit each setting here. The limits and rules come from the API
// (max_length, rule), not from this file. The labels and help lines are in
// strings.js. A key the API returns that is not listed here is still shown, with
// its key as label, as a one-line box, and with the API's max_length.
// rows: the starting height of a long text; the box grows with its content.
export const SETTING_FIELDS = {
  bot_name: { multiline: false },
  welcome_message: { multiline: true, rows: 2 },
  handoff_notice: { multiline: true, rows: 2 },
  error_message: { multiline: true, rows: 2 },
  waiting_human_notice: { multiline: true, rows: 2 },
  store_name: { multiline: false },
  store_about: { multiline: true, rows: 3 },
  support_hours: { multiline: false },
  support_email: { multiline: false },
};

// How the server counts: line breaks as one character, outer spaces trimmed,
// one per Unicode code point (Python len()).
export function serverLength(value) {
  return [...value.replace(/\r\n/g, "\n").trim()].length;
}
