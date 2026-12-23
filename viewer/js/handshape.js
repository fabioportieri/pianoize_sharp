// The hands' shapes, drawn by three.js: rounded bones from joint to joint, moved to a pose
// (hands.js) for every frame.
import * as THREE from "../node_modules/three/build/three.module.js";

const UP = new THREE.Vector3(0, 1, 0);

// One hand's shapes added to `scene`, as a function that sets them to a pose.
export function handShape(scene, hand, style) {
  const look = style.solid.hand;
  const skin = new THREE.MeshStandardMaterial({ color: look.skin, roughness: look.roughness });
  // A finger on a key takes its hand's colour from its middle joint on, as the key does.
  const touching = new THREE.MeshStandardMaterial({
    color: style.hands[hand],
    emissive: style.hands[hand],
    emissiveIntensity: look.touchGlow,
    roughness: look.roughness,
  });
  const bone = (from, to) => {
    const mesh = new THREE.Mesh(new THREE.BufferGeometry(), skin);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    scene.add(mesh);
    let made = 0;
    // Its length is known from its first pose, and a stretch after that only scales it.
    return (a, b, material = skin) => {
      const [start, end] = [new THREE.Vector3(...a), new THREE.Vector3(...b)];
      const way = end.sub(start);
      const length = way.length();
      if (!made) {
        made = length;
        mesh.geometry = rounded(from, to, length);
      }
      mesh.material = material;
      mesh.position.copy(start);
      mesh.quaternion.setFromUnitVectors(UP, way.normalize());
      mesh.scale.y = length / made;
    };
  };

  const { fingers, palm, web, arm } = look.radii;
  const bones = fingers.map((radii) => radii.slice(1).map((r, i) => (
    // A joint's ball belongs to the bone that starts there: two alike would flicker together.
    bone(radii[i], i < 2 ? r * 0.96 : r)
  )));
  const palms = look.knuckles.map(() => bone(palm[0], palm[1]));
  const webs = [bone(web, web), bone(web, web)];
  const forearm = bone(arm[0], arm[1]);
  return (pose) => {
    pose.fingers.forEach(({ joints, pressing }, f) => bones[f].forEach((set, i) => {
      set(joints[i], joints[i + 1], pressing && i > 0 ? touching : skin);
    }));
    pose.knuckles.forEach((knuckle, i) => palms[i](pose.carpals[i], knuckle));
    webs[0](pose.thumb, pose.knuckles[0]);
    webs[1](pose.thumb, pose.carpals[1]);
    forearm(pose.wrist, pose.elbow);
  };
}

// A bone standing on the origin: a ball of each radius at its ends, and a cone between them.
function rounded(from, to, length) {
  const STEPS = 8;
  const arc = (radius, y, start) => Array.from({ length: STEPS + 1 }, (_, i) => {
    const angle = start + (i / STEPS) * (Math.PI / 2);
    return new THREE.Vector2(Math.max(0, radius * Math.cos(angle)), y + radius * Math.sin(angle));
  });
  return new THREE.LatheGeometry([...arc(from, 0, -Math.PI / 2), ...arc(to, length, 0)], 20);
}
