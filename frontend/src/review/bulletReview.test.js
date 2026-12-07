// Run with `npm test` (node's built-in test runner, no extra packages).
import test from "node:test";
import assert from "node:assert/strict";
import { addedWords, describeAdded } from "./bulletReview.js";

const marked = (text, sources) =>
  addedWords(text, sources).segments.filter((s) => s.added).map((s) => s.text.trim());

test("an added purpose clause is one phrase, small words included", () => {
  const { phrases } = addedWords("Cleaned a small CSV dataset to prepare it for analysis.", ["cleaned a small CSV dataset"]);
  assert.deepEqual(phrases, ["to prepare it for analysis"]);
});

test("word endings and case don't count as added", () => {
  assert.deepEqual(marked("Organized circulation records", ["organize circulation record"]), []);
  assert.deepEqual(marked("Logged 40 samples weekly", ["logged 40 samples a week"]), []);
  assert.deepEqual(marked("Logged 40 samples for the lab", ["logged 40 samples"]), ["for the lab"]);
});

test("the leading action verb is never marked", () => {
  assert.deepEqual(marked("Maintained glassware", ["cleaned glassware"]), []);
});

test("a number the student didn't give is marked", () => {
  assert.deepEqual(marked("Answered questions from 25 students", ["answered questions from about 20 students"]), ["25"]);
});

test("segments rebuild the bullet exactly", () => {
  const text = "Sorted  glassware for 12 lab sections";
  assert.equal(addedWords(text, ["sorted glassware"]).segments.map((s) => s.text).join(""), text);
});

test("only phrases of two or more words get a note", () => {
  assert.equal(describeAdded(["weekly"]), "");
  assert.equal(describeAdded(["weekly", "for the library"]), 'Added: "for the library". Keep it only if true.');
});
