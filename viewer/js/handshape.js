// The hands' shapes, drawn by three.js: the model's skin (handmodel.js) on its bones, moved to a
// pose (hands.js) for every frame.
import * as THREE from "../node_modules/three/build/three.module.js";

const UP = new THREE.Vector3(0, 1, 0);
const vector = (place) => new THREE.Vector3(...place);

// One hand's shapes added to `scene`, as a function that sets them to a pose.
export function handShape(scene, hand, style, model) {
  const look = style.solid.hand;
  const side = hand === "left" ? -1 : 1;
  const flip = ([x, y, z]) => vector([side * x, y, z]);
  const rest = model.bones.fingers.map((joints) => joints.map(flip));
  // The model's last joint lies inside the fingertip, further from its end than a pose's.
  for (const joints of rest) {
    const [before, tip] = joints.slice(-2);
    tip.addScaledVector(tip.clone().sub(before).normalize(), look.model.tip);
  }
  const ends = (fingers) => fingers.map((joints) => joints.slice(1).map((to, i) => [joints[i], to]));
  const lateral = (fingers) => fingers[4][1].clone().sub(fingers[1][1]);
  const still = ends(rest).map((bones, f) => bones.map(([from, to]) => (
    frame(from, to, f ? lateral(rest) : UP).invert()
  )));

  const bones = model.order.map(() => new THREE.Bone());
  const mesh = new THREE.SkinnedMesh(skinShape(model, side), skin(style, hand, model));
  // The bones are given in the world's coordinates, each as how it moved from the model's rest.
  mesh.bindMode = THREE.DetachedBindMode;
  mesh.bind(new THREE.Skeleton(bones, bones.map(() => new THREE.Matrix4())), new THREE.Matrix4());
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.frustumCulled = false;
  scene.add(mesh);
  const sleeve = forearm(scene, look);

  return (pose) => {
    const fingers = pose.fingers.map(({ joints }, f) => (
      (f ? [pose.carpals[f - 1], ...joints] : joints).map(vector)
    ));
    const moved = ends(fingers).map((segments, f) => segments.map(([from, to], i) => {
      const [a, b] = ends(rest)[f][i];
      const along = from.distanceTo(to) / a.distanceTo(b);
      return frame(from, to, f ? lateral(fingers) : UP)
        .scale(new THREE.Vector3(look.model.scale, along, look.model.scale))
        .multiply(still[f][i]);
    }));
    model.order.forEach((bone, i) => {
      const [f, joint] = bone ?? [2, 0]; // the wrist goes with the middle of the palm
      bones[i].matrixWorld.copy(moved[f][Math.min(joint, moved[f].length - 1)]);
    });
    pose.fingers.forEach(({ pressing }, f) => {
      mesh.material.userData.touching.value[f] = pressing ? 1 : 0;
    });
    sleeve(vector(pose.wrist), vector(pose.elbow));
  };
}

// A bone's own axes at its start: y along it, and x as near `across` as that leaves.
function frame(from, to, across) {
  const y = to.clone().sub(from).normalize();
  const x = across.clone().addScaledVector(y, -across.dot(y)).normalize();
  const z = x.clone().cross(y);
  return new THREE.Matrix4().makeBasis(x, y, z).setPosition(from);
}

// The model's skin, a left hand's in a mirror. For the skin's look it also carries, for each vertex,
// its place at rest, `still`; the finger it goes with and how much it is of that finger's end,
// `finger`; its place on that end, across, along and out of the nail, `nail`; and how near a joint
// it is on the back of the hand, `joint`.
function skinShape(model, side) {
  const shape = new THREE.BufferGeometry();
  const mirrored = (values) => values.map((v, i) => (i % 3 ? v : side * v));
  const add = (name, values, size) => (
    shape.setAttribute(name, new THREE.BufferAttribute(values, size))
  );
  add("position", mirrored(model.position), 3);
  add("normal", mirrored(model.normal), 3);
  add("skinIndex", model.joint, 4);
  add("skinWeight", model.weight, 4);
  add("still", model.position, 3);

  const count = model.position.length / 3;
  const ends = model.bones.fingers.map((joints, f) => {
    const [from, to] = joints.slice(-2).map(vector);
    const out = vector(model.backs[f]);
    return { from, axes: frame(from, to, to.clone().sub(from).cross(out)).invert() };
  });
  const [finger, nail, creased] = [2, 3, 1].map((size) => new Float32Array(count * size));
  for (let v = 0; v < count; v++) {
    const place = vector(model.position.subarray(v * 3, v * 3 + 3));
    const facing = vector(model.normal.subarray(v * 3, v * 3 + 3));
    const own = [0, 0, 0, 0, 0];
    const end = [0, 0, 0, 0, 0];
    for (let i = v * 4; i < v * 4 + 4; i++) {
      const [f, joint] = model.order[model.joint[i]] ?? [2, 0];
      own[f] += model.weight[i];
      if (joint >= (f ? 3 : 2)) end[f] += model.weight[i];
    }
    const f = own.indexOf(Math.max(...own));
    finger.set([f, end[f]], v * 2);
    nail.set(place.clone().applyMatrix4(ends[f].axes).toArray(), v * 3);
    const out = Math.max(0, facing.dot(vector(model.backs[f])));
    const near = model.bones.fingers[f].slice(1, -1).map((joint) => (
      Math.exp(-((place.distanceTo(vector(joint)) / 13) ** 2))
    ));
    creased[v] = out * Math.max(...near);
  }
  add("finger", finger, 2);
  add("nail", nail, 3);
  add("creased", creased, 1);
  const turn = (_, i, all) => all[i - (i % 3) + 2 - (i % 3)];
  shape.setIndex(new THREE.BufferAttribute(side > 0 ? model.index : model.index.map(turn), 1));
  return shape;
}

// Skin: redder at the joints and the fingers' ends, with fine lines and nails. The nail of a finger
// on a key takes its hand's colour, as the key does, and the key's light falls on the finger.
function skin(style, hand, model) {
  const look = style.solid.hand;
  const material = new THREE.MeshPhysicalMaterial({
    color: look.skin,
    roughness: look.roughness,
    sheen: look.sheen.strength,
    sheenColor: look.sheen.colour,
    sheenRoughness: 0.5,
  });
  const touching = { value: [0, 0, 0, 0, 0] };
  const uniforms = {
    touching,
    glow: { value: new THREE.Color(style.hands[hand]) },
    flush: { value: new THREE.Color(look.flush) },
    nailed: { value: new THREE.Color(look.nail.colour) },
    tendons: { value: model.bones.fingers.slice(1).flatMap((joints) => joints.slice(0, 2).map(vector)) },
  };
  material.userData.touching = touching;
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    const put = (kind, name, code) => {
      shader[kind] = shader[kind].replace(`#include <${name}>`, `#include <${name}>\n${code}`);
    };
    put("vertexShader", "common", `
      attribute vec3 still; attribute vec2 finger; attribute vec3 nail; attribute float creased;
      uniform float touching[5];
      varying vec3 vStill; varying vec3 vNail; varying float vEnd; varying float vTouch;
      varying float vCreased; varying float vThumb;`);
    put("vertexShader", "begin_vertex", `
      vStill = still; vNail = nail; vEnd = finger.y; vCreased = creased;
      vThumb = finger.x < 0.5 ? 1.0 : 0.0;
      vTouch = finger.y * touching[int(finger.x + 0.5)];`);
    put("fragmentShader", "common", FRAGMENT);
    put("fragmentShader", "color_fragment", `
      float nailHere = onNail();
      float mottled = noise(vStill * 0.16) * 0.6 + noise(vStill * 0.5) * 0.4 - 0.5;
      float red = clamp(vCreased * 0.55 + vEnd * 0.35 + mottled * 0.35, 0.0, 1.0);
      diffuseColor.rgb = mix(diffuseColor.rgb, flush, red);
      diffuseColor.rgb *= 1.0 + mottled * 0.12;
      vec3 plate = mix(nailed, glow, vTouch * ${look.nail.lit.toFixed(2)});
      diffuseColor.rgb = mix(diffuseColor.rgb, plate, nailHere);`);
    put("fragmentShader", "roughnessmap_fragment", `
      roughnessFactor = mix(roughnessFactor, ${look.nail.roughness.toFixed(2)}, nailHere);`);
    put("fragmentShader", "normal_fragment_maps", `
      normal = bumped(normal, relief(nailHere));`);
    put("fragmentShader", "emissivemap_fragment", `
      float rim = pow(1.0 - clamp(dot(normal, normalize(vViewPosition)), 0.0, 1.0), 2.0);
      totalEmissiveRadiance += glow * vTouch * (nailHere * 0.25 + rim * ${look.touchGlow.toFixed(2)});
      totalEmissiveRadiance += flush * rim * ${look.sheen.edge.toFixed(2)};`);
  };
  return material;
}

const FRAGMENT = `
  uniform vec3 glow; uniform vec3 flush; uniform vec3 nailed; uniform vec3 tendons[8];
  varying vec3 vStill; varying vec3 vNail; varying float vEnd; varying float vTouch;
  varying float vCreased; varying float vThumb;

  float hash(vec3 p) {
    p = fract(p * 0.3183099 + 0.1);
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
  }
  float noise(vec3 at) {
    vec3 i = floor(at);
    vec3 f = fract(at);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x),
        mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
      mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x),
        mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
  }
  // How much of a nail is here: a rounded plate on the back of the finger's end.
  float onNail() {
    vec2 size = mix(vec2(5.6, 6.6), vec2(7.4, 8.4), vThumb);
    vec2 at = (vNail.xy - vec2(0.0, mix(15.5, 16.5, vThumb))) / size;
    float edge = pow(pow(abs(at.x), 2.6) + pow(abs(at.y), 2.6), 1.0 / 2.6);
    float soft = max(fwidth(edge), 0.05);
    return (1.0 - smoothstep(1.0 - soft, 1.0 + soft, edge)) * step(0.0, vNail.z) * step(0.5, vEnd);
  }
  // The tendons across the back of the hand, from the wrist to each knuckle, strongest there.
  float tendon() {
    float most = 0.0;
    for (int i = 0; i < 8; i += 2) {
      vec2 way = tendons[i + 1].xz - tendons[i].xz;
      vec2 at = vStill.xz - tendons[i].xz;
      float along = dot(at, way) / dot(way, way);
      float off = length(at - way * along) / 3.6;
      float here = smoothstep(0.1, 0.9, along) * (1.0 - smoothstep(0.95, 1.2, along));
      most = max(most, here * exp(-off * off));
    }
    return most;
  }
  // The skin's height, in millimetres: pores, folds over the joints, tendons, and the nail's plate.
  float relief(float nailHere) {
    float fine = noise(vStill * 1.1) * 0.06 + tendon() * 0.9;
    float folds = sin(vStill.z * 2.4 + noise(vStill * 0.35) * 5.0) * 0.14 * vCreased * vCreased;
    // Where the skin is squeezed or seen edge-on, a pixel spans too much of it to show any.
    float seen = 1.0 - smoothstep(0.7, 1.6, length(fwidth(vStill)));
    return mix(fine + folds, 0.25, nailHere) * seen;
  }
  vec3 bumped(vec3 normal, float height) {
    vec3 across = dFdx(-vViewPosition);
    vec3 down = dFdy(-vViewPosition);
    vec3 r1 = cross(down, normal);
    vec3 r2 = cross(normal, across);
    float det = dot(across, r1);
    vec3 slope = sign(det) * (dFdx(height) * r1 + dFdy(height) * r2);
    return normalize(abs(det) * normal - slope);
  }
`;

// The sleeve over the forearm, as a function that lays it from the wrist to the elbow.
function forearm(scene, look) {
  const { radii, gap, colour, flat } = look.sleeve;
  const length = 300;
  const outline = [
    [radii[0] - 5, 6], [radii[0] - 2, 1], [radii[0], 0], [radii[0] + 2, 2], [radii[0] + 2, 12],
    [radii[1], length],
  ].map(([r, y]) => new THREE.Vector2(r, y));
  const mesh = new THREE.Mesh(
    new THREE.LatheGeometry(outline, 48),
    new THREE.MeshStandardMaterial({ color: colour, roughness: 0.95, side: THREE.DoubleSide }),
  );
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.matrixAutoUpdate = false;
  scene.add(mesh);
  return (wrist, elbow) => {
    const way = elbow.clone().sub(wrist).normalize();
    mesh.matrix.copy(frame(wrist.addScaledVector(way, gap), elbow, new THREE.Vector3(1, 0, 0)))
      .scale(new THREE.Vector3(1, 1, flat));
  };
}
