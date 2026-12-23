// The solid view's geometry, without three.js. The world is in millimetres: x to the right from
// the keyboard's middle, y up from the white keys' tops and z towards the viewer from the line
// where the notes land, at the keys' far end. The notes lie on the white keys' plane, beyond that
// line, and the camera looks down on it all.

// The camera that shows the keys `notes` play, and what it sees. The view stays put for the whole
// song: a camera that followed the hands would move the keys under the eye reading them.
export function space(notes, layout, style) {
  const { width, height, solid } = style;
  const top = layout[0].y;
  const whites = layout.filter((k) => !k.black).length;
  const scale = (whites * solid.whiteWidth) / width; // mm a pixel of the flat frame
  const across = (x) => (x - width / 2) * scale;

  const shown = framed(notes, layout, width / whites, whites, solid);
  const focal = height / 2 / Math.tan((solid.fov * Math.PI) / 360);
  const pitch = (solid.pitch * Math.PI) / 180;
  const [sin, cos] = [Math.sin(pitch), Math.cos(pitch)];
  // How far in front of the landing line the camera looks, as a share of its distance, for that
  // line to show at `strike` of the frame's height.
  const above = height / 2 - solid.strike * height;
  const ahead = above / (focal * sin - above * cos);
  // Near enough for the keys' front edge to fill the frame's width with the keys shown.
  const front = (focal * shown.keys * solid.whiteWidth) / width;
  const distance = (front + solid.whiteLength * cos) / (1 + ahead * cos);
  const centre = across(shown.middle);
  const aim = ahead * distance;

  const project = (x, y, z) => {
    const depth = distance - (z - aim) * cos - y * sin;
    const up = y * cos - (z - aim) * sin;
    return {
      x: width / 2 + (focal * (x - centre)) / depth,
      y: height / 2 - (focal * up) / depth,
    };
  };
  // How far beyond the landing line the frame's top edge sees.
  const reach = ((height / 2) * distance) / (focal * sin - (height / 2) * cos) - aim;

  return {
    across,
    project,
    // Where a point of the flat view's roll shows: its landing line is the flat keyboard's top.
    flat: (x, y) => project(across(x), 0, ((y - top) / top) * reach),
    camera: {
      position: [centre, distance * sin, aim + distance * cos],
      target: [centre, 0, aim],
    },
  };
}

// The white keys to show, and the flat frame's x in their middle: the song's range with room
// beside it, no fewer than fewestKeys, and never past the keyboard's ends.
function framed(notes, layout, whiteWidth, whites, solid) {
  if (!notes.length) return { keys: whites, middle: (whites * whiteWidth) / 2 };
  const keys = new Map(layout.map((k) => [k.pitch, k]));
  let [left, right] = [Infinity, -Infinity];
  for (const { pitch } of notes) {
    const k = keys.get(pitch);
    left = Math.min(left, k.x);
    right = Math.max(right, k.x + k.w);
  }
  const wanted = (right - left) / whiteWidth + 2 * solid.room;
  const shown = Math.min(Math.max(wanted, solid.fewestKeys), whites);
  const half = (shown * whiteWidth) / 2;
  const middle = Math.min(Math.max((left + right) / 2, half), whites * whiteWidth - half);
  return { keys: shown, middle };
}

// How far down each key is at tMusic, by pitch, from 0 to 1: all the way from its note-on to its
// note-off, going down before the one and coming up after the other. A key struck again comes up
// first, even where the note before it lasts to the new one.
export function dips(notes, tMusic, { press, release }) {
  const down = new Map();
  const caps = new Map();
  for (const n of notes) {
    if (tMusic <= n.on - 2 * press || tMusic >= n.off + release) continue;
    if (tMusic < n.on) {
      caps.set(n.pitch, Math.min(caps.get(n.pitch) ?? 1, Math.abs(tMusic - n.on + press) / press));
    }
    const going = 1 - (n.on - tMusic) / press;
    const coming = 1 - (tMusic - n.off) / release;
    const level = Math.min(1, Math.max(0, Math.min(going, coming)));
    down.set(n.pitch, Math.max(down.get(n.pitch) ?? 0, level));
  }
  for (const [pitch, level] of down) {
    const linear = Math.min(level, caps.get(pitch) ?? 1);
    down.set(pitch, linear * linear * (3 - 2 * linear));
  }
  return down;
}
