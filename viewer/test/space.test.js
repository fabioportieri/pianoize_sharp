import test from "node:test";
import assert from "node:assert/strict";
import { PerspectiveCamera, Vector3 } from "../node_modules/three/build/three.module.js";
import { keyLayout } from "../js/keyboard.js";
import { space, dips } from "../js/space.js";
import { style } from "../js/style.js";

const { width, height, keyboard } = style;
const top = height - keyboard.height;
const layout = keyLayout(width, top, keyboard.height, keyboard);
const key = (pitch) => layout.find((k) => k.pitch === pitch);
const note = (pitch, on = 0, off = 1) => ({ pitch, hand: "right", on, off });
const near = (a, b, by = 1e-6) => assert.ok(Math.abs(a - b) < by, `${a} is not ${b}`);
const middle = [note(55), note(72)];

test("the notes land on one level line, where the keys begin", () => {
  const s = space(middle, layout, style);
  for (const k of layout) near(s.flat(k.x, top).y, style.solid.strike * height);
});

test("the roll's top is the frame's top", () => {
  const s = space(middle, layout, style);
  near(s.flat(0, 0).y, 0);
  near(s.flat(width, 0).y, 0);
});

test("a lane runs on from its key, narrowing away from the viewer", () => {
  const s = space(middle, layout, style);
  const k = key(60);
  const wide = (y) => s.flat(k.x + k.w, y).x - s.flat(k.x, y).x;
  assert.ok(wide(top) > wide(top / 2) && wide(top / 2) > wide(0));
});

test("every key the song plays is in the frame, with room beside it", () => {
  for (const [low, high] of [[21, 108], [55, 72], [21, 40], [90, 108], [36, 96]]) {
    const s = space([note(low), note(high)], layout, style);
    const front = style.solid.whiteLength;
    const [left, right] = [key(low), key(high)];
    const x = (at) => s.project(s.across(at), 0, front).x;
    assert.ok(x(left.x) >= -1e-6, `${low} is cut`);
    assert.ok(x(right.x + right.w) <= width + 1e-6, `${high} is cut`);
  }
});

test("a small range is shown no nearer than the closest view", () => {
  const seen = (notes) => {
    const s = space(notes, layout, style);
    const x = (at) => s.project(s.across(at), 0, style.solid.whiteLength).x;
    return x(key(62).x) - x(key(60).x);
  };
  near(seen([note(60)]), seen([note(58), note(64)]));
  near(seen([note(60)]), width / style.solid.fewestKeys);
});

test("with no notes the whole keyboard is shown", () => {
  const s = space([], layout, style);
  near(s.project(s.across(0), 0, style.solid.whiteLength).x, 0);
});

test("three's camera sees what the projection says", () => {
  const s = space(middle, layout, style);
  const camera = new PerspectiveCamera(style.solid.fov, width / height, 1, 1e4);
  camera.position.set(...s.camera.position);
  camera.lookAt(...s.camera.target);
  camera.updateMatrixWorld();
  for (const at of [[0, 0, 0], [120, 12, 90], [-300, 0, -400], [50, -10, 150]]) {
    const v = new Vector3(...at).project(camera);
    const p = s.project(...at);
    near(((v.x + 1) / 2) * width, p.x, 1e-3);
    near(((1 - v.y) / 2) * height, p.y, 1e-3);
  }
});

test("a key is all the way down from its note-on to its note-off", () => {
  const { press, release } = style.solid;
  const at = (t) => dips([note(60, 1, 2)], t, style.solid).get(60) ?? 0;
  assert.equal(at(1 - press - 0.001), 0);
  assert.ok(at(1 - press / 2) > 0 && at(1 - press / 2) < 1);
  assert.equal(at(1), 1);
  assert.equal(at(1.999), 1);
  assert.ok(at(2 + release / 2) > 0 && at(2 + release / 2) < 1);
  assert.equal(at(2 + release), 0);
});

test("a key struck again right away still comes up in between", () => {
  const notes = [note(60, 0, 1), note(60, 1, 2)];
  const at = (t) => dips(notes, t, style.solid).get(60);
  assert.equal(at(0.5), 1);
  assert.ok(at(1 - style.solid.press / 2) < 1);
  assert.equal(at(1), 1);
});
