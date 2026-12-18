import { expect, test } from "vitest";
import STRINGS from "./strings";

test.each(STRINGS.topics)("the $label shortcut sends an explicit customer question", ({ question }) => {
  expect(question).toMatch(/\?$/);
  expect(question.trim().length).toBeGreaterThan(10);
});

test("each topic offers a different question", () => {
  expect(new Set(STRINGS.topics.map(topic => topic.question)).size).toBe(4);
});
