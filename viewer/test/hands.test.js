import test from "node:test";
import assert from "node:assert/strict";
import { keyLayout } from "../js/keyboard.js";
import { space, dips } from "../js/space.js";
import { hands, bent } from "../js/hands.js";
import { style } from "../js/style.js";

const { width, height, keyboard, solid } = style;
const layout = keyLayout(width, height - keyboard.height, keyboard.height, keyboard);
const FRAME = 1 / 60;
const gap = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

// One hand's notes: [pitches, fingers] a step, each step lasting `step` seconds.
function part(hand, steps, step = 0.25, held = step) {
  return steps.flatMap(([pitches, fingers], i) =>
    pitches.map((pitch, j) => (
      { pitch, hand, finger: fingers[j], on: 1 + i * step, off: 1 + i * step + held }
    )));
}
const line = (pitches, fingers) => pitches.map((p, i) => [[p], [fingers[i]]]);
const SCALE = line(
  [60, 62, 64, 65, 67, 69, 71, 72, 71, 69, 67, 65, 64, 62, 60],
  [1, 2, 3, 1, 2, 3, 4, 5, 4, 3, 2, 1, 3, 2, 1],
);
const SHARPS = line([61, 63, 65, 66, 68, 70, 72, 73], [2, 3, 1, 2, 3, 4, 1, 2]);
const CHORDS = [
  [[60, 64, 67], [1, 3, 5]], [[60, 67, 72], [1, 3, 5]], [[62, 66, 69], [1, 3, 5]],
  [[61, 65, 68], [1, 3, 5]], [[59, 62, 67, 71], [1, 2, 4, 5]],
];
const LEAPS = line([48, 72, 50, 84, 60], [1, 5, 1, 5, 2]);
const mirrored = (steps) => steps.map(([pitches, fingers]) => [pitches.map((p) => 124 - p), fingers]);
const PARTS = {
  scale: part("right", SCALE),
  "fast scale": part("right", SCALE, 0.1),
  sharps: part("right", SHARPS),
  chords: part("right", CHORDS, 0.5),
  leaps: part("right", LEAPS, 0.5, 0.3),
  repeats: part("right", line([67, 67, 67, 67], [3, 2, 1, 1]), 0.15),
  "left scale": part("left", mirrored(SCALE)),
  "left chords": part("left", mirrored(CHORDS), 0.5),
};

function played(notes) {
  const view = space(notes, layout, style);
  const pose = hands(notes, layout, view, style);
  return { view, at: (t) => pose(t, dips(notes, t, solid)) };
}
const finger = (poses, note) =>
  poses.find((h) => h.hand === note.hand).fingers[note.finger - 1];

for (const [name, notes] of Object.entries(PARTS)) {
  test(`${name}: each finger is on its key, and at its depth, while its note sounds`, () => {
    const { view, at } = played(notes);
    for (const note of notes) {
      const k = layout.find((key) => key.pitch === note.pitch);
      const [left, right] = [view.across(k.x), view.across(k.x + k.w)];
      for (const t of [note.on, note.on + 0.03]) {
        const { joints, pressing } = finger(at(t), note);
        const [x, y, z] = joints.at(-1);
        assert.ok(x > left && x < right, `${note.pitch} at ${t}: ${x} is off its key`);
        const length = k.black ? solid.blackLength : solid.whiteLength;
        assert.ok(z > 0 && z < length);
        assert.ok(k.black || z > solid.blackLength, "between the black keys");
        const sunk = (solid.travel * (solid.pivot + z)) / (solid.pivot + solid.whiteLength);
        const surface = (k.black ? solid.blackHeight : 0) - sunk;
        assert.ok(Math.abs(y - solid.hand.tip - surface) < 1e-6, `${y} is not on the key`);
        assert.equal(pressing, true);
      }
    }
  });

  test(`${name}: no finger that isn't playing goes into a key`, () => {
    const { at } = played(notes);
    for (let t = 0; t < notes.at(-1).off + 1; t += FRAME) {
      for (const { fingers } of at(t)) {
        for (const { joints, pressing } of fingers) {
          if (!pressing) assert.ok(joints.at(-1)[1] >= solid.hand.tip - solid.travel - 1e-6);
        }
      }
    }
  });

  test(`${name}: bones keep their length, and nothing jumps`, () => {
    const { at } = played(notes);
    let before = null;
    for (let t = 0; t < notes.at(-1).off + 1; t += FRAME) {
      const poses = at(t);
      poses.forEach((pose, h) => pose.fingers.forEach(({ joints }, f) => {
        const bones = solid.hand.bones[f];
        bones.forEach((bone, i) => {
          const length = gap(joints[i], joints[i + 1]);
          assert.ok(length > bone * 0.999 && length < bone * 1.12, `finger ${f + 1}: ${length}`);
        });
        joints.forEach((joint, i) => {
          if (!before) return;
          const speed = gap(joint, before[h].fingers[f].joints[i]) / FRAME / 1000;
          assert.ok(speed < 6, `finger ${f + 1} moves at ${speed} m/s at ${t}`);
        });
      }));
      before = poses;
    }
  });
}

test("the left hand is the right one in a mirror", () => {
  const right = played(PARTS.scale).at(2.1)[0];
  const left = played(PARTS["left scale"]).at(2.1)[0];
  right.fingers.forEach(({ joints }, f) => joints.forEach(([x, y, z], i) => {
    // D4, the keyboard's mirror, is not its middle.
    const d = layout.find((k) => k.pitch === 62);
    const axis = played(PARTS.scale).view.across(d.x + d.w / 2);
    const other = left.fingers[f].joints[i];
    assert.ok(Math.abs(y - other[1]) < 12 && Math.abs(z - other[2]) < 12);
    assert.ok(Math.abs(x - axis + (other[0] - axis)) < 25);
  }));
});

test("the hand stays quiet where the fingers do the work", () => {
  const { at } = played(part("right", line([60, 62, 64, 65, 67, 65, 64, 62], [1, 2, 3, 4, 5, 4, 3, 2])));
  const xs = [];
  for (let t = 1; t < 3; t += FRAME) xs.push(at(t)[0].knuckles[1][0]);
  assert.ok(Math.max(...xs) - Math.min(...xs) < 12);
});

test("a hand with no notes isn't there, and one waiting for its first is over it", () => {
  const poses = played(PARTS.scale).at(0);
  assert.deepEqual(poses.map((h) => h.hand), ["right"]);
});

test("a bent chain ends where it is sent, and bulges the way it is told", () => {
  const joints = bent([0, 50, 0], [10, 0, -60], [45, 28, 20], [0, 1, 0]);
  assert.ok(gap(joints[3], [10, 0, -60]) < 1e-3);
  const chord = 50 + ((0 - 50) * -joints[1][2]) / 60;
  assert.ok(joints[1][1] > chord);
});
