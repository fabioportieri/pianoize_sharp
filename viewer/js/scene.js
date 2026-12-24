// The solid keys, drawn by three.js on a canvas of their own, which the frame lays over the notes.
// Only the solid view loads this module, and three.js with it.
import * as THREE from "../node_modules/three/build/three.module.js";
import { handShape } from "./handshape.js";
import { pressed } from "./roll.js";
import { dips } from "./space.js";

// The keyboard in `space`, as a function that draws it at a music time and returns its canvas.
// `pose` gives the hands over it (hands.js), and null leaves them out.
export function solidKeyboard(space, layout, style, pose = null, model = null) {
  const { solid } = style;
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(1);
  renderer.setSize(style.width, style.height, false);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;

  const camera = new THREE.PerspectiveCamera(solid.fov, style.width / style.height, 10, 5000);
  camera.position.set(...space.camera.position);
  camera.lookAt(...space.camera.target);

  const scene = new THREE.Scene();
  light(scene, solid);
  const looks = materials(style);
  const keys = layout.map((k) => {
    const mesh = new THREE.Mesh(keyShape(k, space, solid), looks[k.black ? "black" : "white"].idle);
    mesh.position.set((space.across(k.x) + space.across(k.x + k.w)) / 2, 0, -solid.pivot);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    scene.add(mesh);
    return { ...k, mesh, length: k.black ? solid.blackLength : solid.whiteLength };
  });
  scene.add(felt(space, style));
  const shapes = new Map();

  return (notes, tMusic) => {
    const down = dips(notes, tMusic, solid);
    const lit = pressed(notes, tMusic);
    for (const k of keys) {
      const look = looks[k.black ? "black" : "white"];
      k.mesh.material = look[lit.get(k.pitch)] ?? look.idle;
      const sunk = (down.get(k.pitch) ?? 0) * solid.travel;
      k.mesh.rotation.x = Math.asin(sunk / (solid.pivot + solid.whiteLength));
    }
    for (const at of pose?.(tMusic, down) ?? []) {
      if (!shapes.has(at.hand)) shapes.set(at.hand, handShape(scene, at.hand, style, model));
      shapes.get(at.hand)(at);
    }
    renderer.render(scene, camera);
    return renderer.domElement;
  };
}

// A key as its outline from the side, pulled across its width, with its edges bevelled. It turns
// about its own origin, `pivot` behind the landing line.
function keyShape(key, space, solid) {
  const { pivot, bevel, depth } = solid;
  const width = space.across(key.x + key.w) - space.across(key.x);
  const length = key.black ? solid.blackLength : solid.whiteLength;
  const top = key.black ? solid.blackHeight : 0;
  const edge = key.black ? bevel.black : bevel.white;
  // The bevel grows the outline, so it is drawn that much smaller.
  const [back, front, low, high] = [pivot + edge, pivot + length - edge, -depth + edge, top - edge];
  const side = new THREE.Shape();
  side.moveTo(back, low);
  side.lineTo(front, low);
  if (key.black) side.lineTo(front, -edge);
  // A black key slopes down at its front.
  side.lineTo(front - (key.black ? solid.blackSlope : 0), high);
  side.lineTo(back, high);
  const shape = new THREE.ExtrudeGeometry(side, {
    depth: width - 2 * edge,
    bevelSize: edge,
    bevelThickness: edge,
    bevelSegments: 3,
  });
  shape.translate(0, 0, -(width - 2 * edge) / 2);
  shape.rotateY(-Math.PI / 2);
  // The pictures run along the key: 0 at its far end, 1 at its front.
  const { position, uv } = shape.attributes;
  for (let i = 0; i < position.count; i++) {
    uv.setXY(i, 0.5, (position.getZ(i) - pivot) / length);
  }
  return shape;
}

// The strip across the keys' far end, where the notes go under.
function felt(space, style) {
  const { edge, solid } = { edge: style.keyboard.edge, solid: style.solid };
  const width = space.across(style.width) - space.across(0);
  const strip = new THREE.Mesh(
    new THREE.BoxGeometry(width, solid.depth, solid.felt),
    new THREE.MeshStandardMaterial({ color: edge, roughness: 1 }),
  );
  strip.position.set(0, -solid.depth / 2 + 1, -solid.felt / 2);
  return strip;
}

// The keys' materials: as they are, and lit in each hand's colour, near white at the far end.
function materials(style) {
  const { keyboard, hands, solid } = style;
  const lit = (hand) => [
    [0, style.light[hand]],
    [0.45, hands[hand]],
  ];
  const surface = (stops, roughness, glow) => {
    const map = gradient(stops);
    return new THREE.MeshStandardMaterial({
      map,
      roughness,
      ...(glow && { emissive: "#ffffff", emissiveMap: map, emissiveIntensity: solid.glow }),
    });
  };
  const looks = (idle, roughness) => ({
    idle: surface(idle, roughness, false),
    right: surface(lit("right"), roughness, true),
    left: surface(lit("left"), roughness, true),
  });
  return {
    white: looks([[0, keyboard.whiteKey]], solid.roughness.white),
    black: looks([[0, solid.blackKey]], solid.roughness.black),
  };
}

function gradient(stops) {
  const canvas = document.createElement("canvas");
  canvas.width = 1;
  canvas.height = 256;
  const ctx = canvas.getContext("2d");
  const g = ctx.createLinearGradient(0, 0, 0, canvas.height);
  for (const [offset, colour] of stops) g.addColorStop(offset, colour);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  const texture = new THREE.CanvasTexture(canvas);
  texture.flipY = false;
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

// A soft light from all round, and a lamp over the viewer's left shoulder that casts the shadows.
function light(scene, { lamp, sky }) {
  scene.add(new THREE.HemisphereLight(sky.above, sky.below, sky.strength));
  const sun = new THREE.DirectionalLight(lamp.colour, lamp.strength);
  sun.position.set(...lamp.from);
  sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 2048);
  sun.shadow.radius = lamp.softness;
  sun.shadow.normalBias = 5; // mm, past the folds of a hand that shades itself
  // The shadows' picture runs along the keyboard, whose length is its long side.
  sun.shadow.camera.up.set(0, 0, -1);
  Object.assign(sun.shadow.camera, {
    left: -700, right: 700, top: 350, bottom: -350, near: 10, far: 2000,
  });
  scene.add(sun);
}
