import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { handModel } from "../js/handmodel.js";

const file = await readFile(new URL("../models/hand.glb", import.meta.url));
const model = handModel(file.buffer.slice(file.byteOffset, file.byteOffset + file.length));
const gap = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

test("the model is a right hand in millimetres, its back up and its fingers away from the viewer", () => {
  const [thumb, index, middle, ring, little] = model.bones.fingers;
  assert.deepEqual([thumb, index, middle, ring, little].map((f) => f.length), [4, 5, 5, 5, 5]);
  const tips = [thumb, index, middle, ring, little].map((f) => f.at(-1)[0]);
  assert.deepEqual(tips, tips.toSorted((a, b) => a - b));
  assert.ok(middle[4][2] < middle[1][2] && middle[1][2] < model.bones.wrist[2]);
  const long = gap(model.bones.wrist, middle[4]);
  assert.ok(long > 150 && long < 200, `${long} mm`);
  assert.ok(model.backs[2][1] > 0.9);
});

test("every vertex hangs on bones there are, with weights that add up to 1", () => {
  const count = model.position.length / 3;
  assert.equal(model.normal.length, count * 3);
  for (let v = 0; v < count; v++) {
    const weights = model.weight.subarray(v * 4, v * 4 + 4);
    assert.ok(Math.abs(weights.reduce((a, b) => a + b) - 1) < 1e-3);
    assert.ok(model.joint.subarray(v * 4, v * 4 + 4).every((j) => j < model.order.length));
    const facing = Math.hypot(...model.normal.subarray(v * 3, v * 3 + 3));
    assert.ok(Math.abs(facing - 1) < 1e-2);
  }
  assert.ok(model.index.every((v) => v < count));
});
