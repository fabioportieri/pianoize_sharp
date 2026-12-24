// The hands' movement, without three.js: from the notes and their fingers, where every joint is at
// a music time. Lengths are the solid view's millimetres (space.js). Both hands are worked out as a
// right hand, the left in a mirror.
//
// A hand is led by where its middle finger's tip rests. That place follows the notes smoothly over
// the whole part, and each finger then reaches from the hand to its own key.

// The hands that have notes, as a function of a music time and of how far down each key is (space.js's
// dips): [{hand, elbow, wrist, carpals, knuckles, thumb, fingers: [{joints, pressing}]}], a finger's
// joints from its knuckle to its tip, and the thumb's from its root. The palm's bones go from the
// carpals to the knuckles.
export function hands(notes, layout, space, style) {
  const parts = ["left", "right"].map((hand) => {
    const own = notes.filter((n) => n.hand === hand);
    return own.length ? onePart(own, hand, layout, space, style.solid) : null;
  });
  return (tMusic, down) => parts.filter(Boolean).map((part) => part(tMusic, down));
}

function onePart(notes, hand, layout, space, solid) {
  const look = solid.hand;
  const side = hand === "left" ? -1 : 1;
  const keys = new Map(layout.map((k) => [k.pitch, k]));
  const touches = notes.map((n) => {
    const k = keys.get(n.pitch);
    const f = n.finger - 1;
    return {
      ...n,
      f,
      x: (side * (space.across(k.x) + space.across(k.x + k.w))) / 2,
      z: (k.black ? look.onBlack : look.onWhite)[f],
      top: k.black ? solid.blackHeight : 0,
    };
  }).toSorted((a, b) => a.on - b.on || a.x - b.x);
  const lead = path(touches, look);
  // A finger plays a white key where the hand brings it, further in with a hand that is over the
  // black keys, and not between them.
  for (const n of touches) {
    if (n.top) continue;
    const at = lead(n.on);
    const [rx, rz] = look.rest[n.f];
    const brought = turn(at, look)(rx, 0, rz)[2];
    n.z = Math.min(n.z, Math.max(brought, solid.blackLength + look.nearest));
  }
  const fingers = look.bones.map((_, f) => visits(touches.filter((n) => n.f === f), lead, solid));

  return (tMusic, down) => {
    const at = lead(tMusic);
    const turned = turn(at, look);
    // Where each finger is by its notes, and how much of it they hold: 1 on a key, 0 at rest.
    const surface = (n, z) =>
      n.top - ((down.get(n.pitch) ?? 0) * solid.travel * (solid.pivot + z))
        / (solid.pivot + solid.whiteLength);
    const held = fingers.map((visit) => visit(tMusic, surface));
    const natural = look.rest.map(([x, z]) => turned(x, 0, z));
    const pulls = held.map(({ place, hold }, f) => (place ? hold * (place[0] - natural[f][0]) : 0));
    const joints = look.bones.map((bones, f) => {
      const { place, hold, lift } = held[f];
      // A finger at rest goes along with its neighbours when they stretch.
      let pull = 0;
      let weight = 1;
      pulls.forEach((p, other) => {
        if (other === f || other === 0) return;
        const near = look.follow ** Math.abs(other - f) * held[other].hold;
        pull += near * p;
        weight += near;
      });
      const rest = [natural[f][0] + pull / weight, 0, natural[f][2]];
      rest[1] = hover(rest[2], f, look, solid);
      const tip = place ? mix(rest, place, hold) : rest;
      tip[1] += lift;
      const root = turned(...(f ? look.knuckles[f - 1] : look.thumbRoot));
      const up = f ? [0, 1, 0] : look.thumbBulge;
      const end = [tip[0], tip[1] + look.tip, tip[2]];
      // In the air it goes no further than it reaches, and waits for the hand.
      return bent(root, held[f].pressing ? end : within(root, end, bones), bones, up);
    });
    const flip = ([x, y, z]) => [side * x, y, z];
    return {
      hand,
      elbow: flip(elbow(at, look)),
      wrist: flip(turned(...look.wrist)),
      carpals: look.carpals.map((c) => flip(turned(...c))),
      knuckles: look.knuckles.map((k) => flip(turned(...k))),
      thumb: flip(turned(...look.thumbRoot)),
      fingers: joints.map((js, f) => ({ joints: js.map(flip), pressing: held[f].pressing })),
    };
  };
}

const LEGATO = 0.02; // seconds between two notes still played joined
const SWEEPS = 60;
const PASSES = 4;
const SCAN = 1 / 120; // seconds between two looks at whether a finger still reaches

const length = (bones) => bones.reduce((sum, bone) => sum + bone, 0);
const mix = (a, b, s) => a.map((v, i) => v + (b[i] - v) * s);
const ease = (s) => s * s * s * (10 - 15 * s + 6 * s * s);

// A place no further from `root` than the bones reach.
function within(root, place, bones) {
  const most = length(bones);
  const distance = Math.hypot(...place.map((v, i) => v - root[i]));
  return distance > most ? mix(root, place, most / distance) : place;
}

// How high a finger rests: over the white keys, or higher where the black ones are.
function hover(z, f, look, solid) {
  const over = Math.min(1, Math.max(0, (solid.blackLength + look.clear - z) / look.clear));
  return look.hover[f] + ease(over) * solid.blackHeight;
}

// The elbow, which goes along with the hand part of the way, from beside the body.
function elbow({ x, y, z }, { arm }) {
  return [arm.x + arm.follow * x, y + arm.y, z + arm.z];
}

// The hand's own coordinates to the world's: it turns part of the way towards its elbow, about its
// middle finger's resting tip.
function turn(at, look) {
  const [ex, , ez] = elbow(at, look);
  const angle = look.arm.turn * Math.atan2(ex - at.x, ez - at.z);
  const [sin, cos] = [Math.sin(angle), Math.cos(angle)];
  return (x, y, z) => [at.x + x * cos + z * sin, at.y + y, at.z - x * sin + z * cos];
}

// Where the hand is over time. At each onset its notes ask for a place, a thumb alone less than the
// other fingers, since it passes under; what moves the hand between two onsets costs more the closer
// they are. The least-squares answer is a quiet hand, and it is kept within reach of its keys.
function path(touches, look) {
  const onsets = [...new Set(touches.map((n) => n.on))];
  let [xs, zs] = [null, null];
  // Where a finger rests depends on how far the hand is turned, and that on where it is.
  for (let pass = 0; pass < PASSES; pass++) {
    const rests = onsets.map((_, i) => resting(pass ? xs[i] : null, look));
    const asked = onsets.map((on, i) => wanted(touches, on, rests[i], look));
    // A leap goes all the way: the further apart two places are, the less one holds the other.
    const ties = asked.slice(1).map((a, i) => {
      const far = (a.x / a.weight - asked[i].x / asked[i].weight) / look.leap;
      return look.quiet / Math.max(onsets[i + 1] - onsets[i], 0.05) / (1 + far * far);
    });
    [xs, zs] = ["x", "z"].map((axis) => settle(asked, ties, axis));
  }

  // It stays until it has to go: a long wait ends `travel` seconds before the next onset.
  const [times, places] = [[], []];
  onsets.forEach((on, i) => {
    if (i && on - onsets[i - 1] > look.travel) {
      times.push(on - look.travel);
      places.push([xs[i - 1], zs[i - 1]]);
    }
    times.push(on);
    places.push([xs[i], zs[i]]);
  });
  const [x, z] = [0, 1].map((axis) => curve(times, places.map((p) => p[axis])));
  return (t) => {
    const speed = Math.abs(x(t + 0.01) - x(t - 0.01)) / 0.02;
    // It rises a little on its way over a leap.
    return { x: x(t), y: look.leapRise * (1 - Math.exp(-speed / look.leapSpeed)), z: z(t) };
  };
}

// Where each finger rests from the hand's place, [x, z], with the hand at `x`.
function resting(x, look) {
  if (x === null) return look.rest;
  const turned = turn({ x, y: 0, z: 0 }, look);
  return look.rest.map(([rx, rz]) => {
    const [px, , pz] = turned(rx, 0, rz);
    return [px - x, pz];
  });
}

// What an onset's notes ask of the hand: the sum of the places they want by their weights, and the
// room their fingers' reach leaves it.
function wanted(touches, on, rest, look) {
  let [weight, x, z] = [0, 0, 0];
  const sounding = touches.filter((n) => n.on === on || (n.on < on && n.off > on));
  for (const n of sounding) {
    const passing = n.f === 0 && sounding.length === 1;
    const w = (n.on === on ? 1 : look.heldWeight) * (passing ? look.thumbWeight : 1);
    weight += w;
    x += w * (n.x - rest[n.f][0]);
    z += w * (n.z - rest[n.f][1]);
  }
  // The notes struck come first, then the ones held into this onset, as far as they fit.
  const room = { x: [-Infinity, Infinity], z: [-Infinity, Infinity] };
  const linked = touches.filter((n) => n.on < on && n.off >= on - LEGATO).reverse();
  for (const n of [...touches.filter((n) => n.on === on), ...linked]) {
    const fit = (axis, value, [least, most]) => [
      Math.max(room[axis][0], value - most),
      Math.min(room[axis][1], value - least),
    ];
    const across = fit("x", n.x - rest[n.f][0], look.sideways[n.f]);
    const along = fit("z", n.z - rest[n.f][1], look.inward);
    if (across[0] > across[1] || along[0] > along[1]) continue;
    room.x = across;
    room.z = along;
  }
  return { weight, x, z, room };
}

// The values least far from what is asked and from each other, each within its room: a tridiagonal
// solve, then sweeps that push what is out of its room back in and let the others follow.
function settle(asked, ties, axis) {
  const n = asked.length;
  const diagonal = asked.map((a, i) => a.weight + (ties[i - 1] ?? 0) + (ties[i] ?? 0));
  const right = asked.map((a) => a[axis]);
  for (let i = 1; i < n; i++) {
    const m = ties[i - 1] / diagonal[i - 1];
    diagonal[i] -= m * ties[i - 1];
    right[i] += m * right[i - 1];
  }
  const out = Array(n);
  for (let i = n - 1; i >= 0; i--) {
    out[i] = (right[i] + (i < n - 1 ? ties[i] * out[i + 1] : 0)) / diagonal[i];
  }
  for (let sweep = 0; sweep < SWEEPS; sweep++) {
    asked.forEach((a, i) => {
      const [before, after] = [ties[i - 1] ?? 0, ties[i] ?? 0];
      const pulled = a[axis] + before * (out[i - 1] ?? 0) + after * (out[i + 1] ?? 0);
      const free = pulled / (a.weight + before + after);
      out[i] = Math.min(Math.max(free, a.room[axis][0]), a.room[axis][1]);
    });
  }
  return out;
}

// A smooth curve through the values that never passes beyond two neighbours (Fritsch and Carlson's
// monotone cubic), still before the first and after the last.
function curve(times, values) {
  const n = times.length;
  if (n === 1) return () => values[0];
  const steps = times.slice(1).map((t, i) => t - times[i]);
  const slopes = steps.map((h, i) => (values[i + 1] - values[i]) / h);
  const tangents = times.map((_, i) => {
    const [a, b] = [slopes[i - 1] ?? 0, slopes[i] ?? 0];
    return a * b > 0 ? (2 * a * b) / (a + b) : 0;
  });
  return (t) => {
    if (t <= times[0]) return values[0];
    if (t >= times[n - 1]) return values[n - 1];
    const i = last(times, t);
    const h = steps[i];
    const s = (t - times[i]) / h;
    const [s2, s3] = [s * s, s * s * s];
    return (2 * s3 - 3 * s2 + 1) * values[i] + (s3 - 2 * s2 + s) * h * tangents[i]
      + (3 * s2 - 2 * s3) * values[i + 1] + (s3 - s2) * h * tangents[i + 1];
  };
}

// The index of the last time at or before t; -1 before the first.
function last(times, t) {
  let [low, high] = [0, times.length];
  while (low < high) {
    const middle = (low + high) >> 1;
    if (times[middle] <= t) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}

// One finger's way from note to note. It touches a key as the key starts down, rides it, and
// leaves at the note's end, or sooner where the next note needs it or the hand has gone on.
function visits(notes, lead, solid) {
  const { press, hand: look } = solid;
  const starts = notes.map((n) => n.on - press);
  const ends = notes.map((n, i) => {
    const off = reached(n, lead, look);
    if (i === notes.length - 1) return off;
    const room = Math.max(0, starts[i + 1] - n.on);
    return Math.min(off, starts[i + 1] - Math.min(look.reach, look.hurry * room));
  });
  const nothing = { place: null, hold: 0, lift: 0, pressing: false };
  return (t, surface) => {
    const i = last(starts, t);
    const on = (n) => [n.x, surface(n, n.z), n.z];
    if (i >= 0 && t <= ends[i]) {
      return { place: on(notes[i]), hold: 1, lift: 0, pressing: t >= notes[i].on };
    }
    const [from, to] = [notes[i], notes[i + 1]];
    const left = from ? t - ends[i] : Infinity;
    const until = to ? starts[i + 1] - t : Infinity;
    if (left + until <= 2 * look.reach) {
      // Straight to the next key, over whatever is between.
      const s = left / (left + until);
      const place = mix(on(from), on(to), ease(s));
      const rise = look.lift + Math.abs(from.top - to.top) / 2;
      return { ...nothing, place, hold: 1, lift: rise * 4 * s * (1 - s) * Math.min(1, (left + until) / look.reach) };
    }
    if (left < look.reach) return { ...nothing, place: on(from), hold: 1 - ease(left / look.reach) };
    if (until < look.reach) return { ...nothing, place: on(to), hold: 1 - ease(until / look.reach) };
    return nothing;
  };
}

// Until when the hand's way lets a finger stay on its note's key: as long as its bones reach, or
// as far as it had to stretch to strike it.
function reached(n, lead, look) {
  const root = n.f ? look.knuckles[n.f - 1] : look.thumbRoot;
  const away = (t) => {
    const from = turn(lead(t), look)(...root);
    return Math.hypot(n.x - from[0], n.top + look.tip - from[1], n.z - from[2]);
  };
  const most = Math.max(length(look.bones[n.f]), away(n.on)) * (1 + look.give);
  for (let t = n.on + SCAN; t < n.off; t += SCAN) {
    if (away(t) > most) return t;
  }
  return n.off;
}

// Three bones from `root` to `tip`, bent towards `bulge`: the last joint bends with the middle one,
// as a finger's does. Bones too short to reach are drawn out evenly.
export function bent(root, tip, bones, bulge) {
  const LAST = 1.35; // the last bone's angle to the first, as a share of the middle one's
  const chain = (a) => {
    const angles = [0, -a, -LAST * a];
    const points = [[0, 0]];
    bones.forEach((bone, i) => {
      const [x, y] = points[i];
      points.push([x + bone * Math.cos(angles[i]), y + bone * Math.sin(angles[i])]);
    });
    return points;
  };
  const away = tip.map((v, i) => v - root[i]);
  const distance = Math.hypot(...away);
  let [low, high] = [0, 2];
  for (let i = 0; i < 40; i++) {
    const a = (low + high) / 2;
    if (Math.hypot(...chain(a)[3]) > distance) low = a;
    else high = a;
  }
  const points = chain(low);
  const [ex, ey] = points[3];
  const reached = Math.hypot(ex, ey);
  const scale = distance / reached;
  const along = away.map((v) => v / distance);
  const dot = along.reduce((sum, v, i) => sum + v * bulge[i], 0);
  const across = bulge.map((v, i) => v - dot * along[i]);
  const size = Math.hypot(...across);
  return points.map(([x, y]) => {
    const u = ((x * ex + y * ey) / reached) * scale;
    const v = (((y * ex - x * ey) / reached) * scale) / size;
    return root.map((r, i) => r + u * along[i] + v * across[i]);
  });
}
