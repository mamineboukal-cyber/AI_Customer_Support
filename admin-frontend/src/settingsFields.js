// What the admin API does not send about each setting: its maximum length (copied
// from SETTINGS in app/settings.py, keep them in step) and how to edit it here.
// The labels and help lines are in strings.js. A key the API returns that is not
// listed here is still shown, with its key as label and no length limit.
export const SETTING_FIELDS = {
  bot_name: { maxLength: 40, multiline: false },
  welcome_message: { maxLength: 300, multiline: true },
  handoff_notice: { maxLength: 300, multiline: true },
  error_message: { maxLength: 300, multiline: true },
  store_name: { maxLength: 60, multiline: false },
  store_about: { maxLength: 600, multiline: true },
  support_hours: { maxLength: 120, multiline: false },
  support_email: { maxLength: 120, multiline: false },
};

// How the server counts: line breaks as one character, outer spaces trimmed,
// one per Unicode code point (Python len()).
export function serverLength(value) {
  return [...value.replace(/\r\n/g, "\n").trim()].length;
}
