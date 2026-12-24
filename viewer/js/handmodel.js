// The hands' model, without three.js: a right hand's skin over its bones, read from a glTF binary
// (../models/hand.glb, whose license is beside it).

// The model's joints, by finger from the thumb, each from its root to its tip.
const FINGERS = [
  ["thumb-metacarpal", "thumb-phalanx-proximal", "thumb-phalanx-distal", "thumb-tip"],
  ...["index", "middle", "ring", "pinky"].map((name) => (
    ["metacarpal", "phalanx-proximal", "phalanx-intermediate", "phalanx-distal", "tip"]
      .map((part) => `${name}-finger-${part}`)
  )),
];
const TYPES = { 5121: Uint8Array, 5123: Uint16Array, 5126: Float32Array };
const SIZES = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 };

// From the model's metres, its fingers along -y and its back towards x, to the solid view's
// millimetres (space.js).
const placed = ([x, y, z]) => [z * 1000, x * 1000, y * 1000];

// Where a joint's own y axis points, away from the palm, from its rotation.
const back = ([x, y, z, w]) => placed([
  2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x),
]).map((v) => v / 1000);

// The model in `buffer`, an ArrayBuffer: its vertices' `position`, `normal`, `joint` and `weight`,
// four joints each, its triangles' `index`, and where the bones lie: {wrist, fingers}, a finger's
// joints from its root to its tip, and `backs`, which way each finger's nail faces. `joint` numbers the bones as `order` names them: [finger, joint],
// or null for the wrist.
export function handModel(buffer) {
  const view = new DataView(buffer);
  const size = view.getUint32(12, true);
  const json = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 20, size)));
  const read = (index) => {
    const { bufferView, byteOffset = 0, componentType, count, type } = json.accessors[index];
    const from = json.bufferViews[bufferView];
    const start = 28 + size + (from.byteOffset ?? 0) + byteOffset;
    const Type = TYPES[componentType];
    const values = count * SIZES[type];
    return new Type(buffer.slice(start, start + values * Type.BYTES_PER_ELEMENT));
  };
  const { attributes, indices } = json.meshes[0].primitives[0];
  const turned = (values) => {
    const out = new Float32Array(values.length);
    for (let i = 0; i < values.length; i += 3) out.set(placed(values.subarray(i, i + 3)), i);
    return out;
  };
  const normal = turned(read(attributes.NORMAL)).map((v) => v / 1000);
  const nodes = new Map(json.nodes.map((node) => [node.name, node]));
  const at = (name) => placed(nodes.get(name).translation);
  const order = json.skins[0].joints.map((node) => {
    const { name } = json.nodes[node];
    const finger = FINGERS.findIndex((names) => names.includes(name));
    return finger < 0 ? null : [finger, FINGERS[finger].indexOf(name)];
  });
  return {
    position: turned(read(attributes.POSITION)),
    normal,
    joint: read(attributes.JOINTS_0),
    weight: read(attributes.WEIGHTS_0),
    index: read(indices),
    bones: { wrist: at("wrist"), fingers: FINGERS.map((names) => names.map(at)) },
    backs: FINGERS.map((names) => back(nodes.get(names.at(-2)).rotation)),
    order,
  };
}
