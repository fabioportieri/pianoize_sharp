import test from "node:test";
import assert from "node:assert/strict";
import { FORMAT_VERSION, fingered, numberAt } from "../js/fingers.js";
import { drawNotes } from "../js/falling.js";
import { keyLayout } from "../js/keyboard.js";
import { keptFile } from "../js/picker.js";
import { style } from "../js/style.js";

const notes = [
  { pitch: 48, hand: "left", on: 0, off: 2 },
  { pitch: 72, hand: "right", on: 0, off: 0.5 },
  { pitch: 73, hand: "right", on: 0.5, off: 1 },
];
const fingers = notes.map(({ pitch, hand, on }, i) => ({ pitch, hand, on, finger: i + 1 }));
const file = (list) => ({ format_version: FORMAT_VERSION, fingers: list });

test("each note takes its finger, and the arrangement's own notes stay as they were", () => {
  assert.deepEqual(fingered(file(fingers), notes).map((n) => n.finger), [1, 2, 3]);
  assert.ok(notes.every((n) => !("finger" in n)));
});

test("another version's, another arrangement's or a broken file is refused", () => {
  assert.throws(() => fingered({ format_version: 2, fingers }, notes), /2.*1/);
  assert.throws(() => fingered({ format_version: FORMAT_VERSION }, notes), /no fingers array/);
  const not = /not the arrangement's/;
  assert.throws(() => fingered(file(fingers.slice(1)), notes), not);
  assert.throws(() => fingered(file([null, ...fingers.slice(1)]), notes), not);
  for (const change of [{ pitch: 50 }, { hand: "right" }, { on: 0.1 }]) {
    assert.throws(() => fingered(file([{ ...fingers[0], ...change }, ...fingers.slice(1)]), notes), not);
  }
  for (const finger of [0, 6, 1.5, "1", undefined]) {
    const broken = [{ ...fingers[0], finger }, ...fingers.slice(1)];
    assert.throws(() => fingered(file(broken), notes), /from 1 to 5/);
  }
});

const look = style.notes.finger;
const rect = { x: 100, y: 200, w: 31, h: 150, full: 150 };

test("a number sits in the middle of its note, near the bottom", () => {
  const at = numberAt(rect, look);
  assert.equal(at.x, 115.5);
  assert.equal(at.inside, true);
  assert.ok(at.y + look.size / 2 <= 350 && at.y > 320);
});

test("a note too short to hold its number has it just above", () => {
  const at = numberAt({ ...rect, h: 12, full: 12 }, look);
  assert.equal(at.inside, false);
  assert.ok(at.y + look.size / 2 <= 200 && at.y > 170);
});

test("a number stays inside a long note that shrinks into the keys", () => {
  assert.equal(numberAt({ ...rect, h: 12 }, look).inside, true);
});

// Records what is written, and takes every other call.
function recorder() {
  const written = [];
  const calls = [];
  const ctx = new Proxy({}, {
    get: (_, name) => (...args) => {
      calls.push(name);
      if (name === "fillText") written.push(args[0]);
    },
    set: () => true,
  });
  return { ctx, written, calls };
}

test("only notes with a finger get a number", () => {
  const layout = keyLayout(1920, 880, 200, style.keyboard);
  const plain = recorder();
  drawNotes(plain.ctx, notes, -1, layout, style);
  assert.ok(plain.calls.length > 0);
  assert.deepEqual(plain.written, []);
  const numbered = recorder();
  drawNotes(numbered.ctx, fingered(file(fingers), notes), -1, layout, style);
  assert.deepEqual(numbered.written.toSorted(), [1, 2, 3]);
});

test("a fingering waits for its arrangement, and one that isn't its own is dropped", () => {
  const ours = [{ name: "fingering.json" }, file(fingers)];
  const problems = [];
  assert.equal(keptFile(null, ours, null, false, problems, fingered), ours);
  assert.equal(keptFile(ours, null, notes, true, problems, fingered), ours);
  assert.deepEqual(problems, []);
  assert.equal(keptFile(ours, null, notes.slice(1), true, problems, fingered), null);
  assert.deepEqual(problems, ["fingering.json: its notes are not the arrangement's"]);
});

test("a number seen further away is smaller, and fits a note that much shorter", () => {
  const look = { size: 20, pad: 5 };
  const short = { x: 0, y: 0, w: 20, h: 20, full: 20 };
  assert.equal(numberAt(short, look).inside, false);
  assert.deepEqual(numberAt({ ...short, scale: 0.5 }, look), { x: 10, y: 12.5, inside: true });
});
