import { drawNumbers } from "./fingers.js";
import { noteRects } from "./roll.js";

// The notes falling onto the keyboard at music time tMusic, from the roll's top to the keys' top
// edge: a glow under them all, then each note with a light edge, then the fingers' numbers. `seen`
// maps a point of the roll to where it shows, for a roll seen at an angle.
export function drawNotes(ctx, notes, tMusic, layout, style, rollTop = 0, seen = null) {
  const keys = new Map(layout.map((k) => [k.pitch, k]));
  const keyboardTop = layout[0].y;
  const look = style.notes;
  const rects = noteRects(notes, tMusic, layout, rollTop, keyboardTop, style.fall.seconds, look);
  // A black key's lane overlaps its white neighbours', so its notes go on top, as its key does.
  const black = (r) => keys.get(r.pitch).black;
  const ordered = rects.toSorted((a, b) => black(a) - black(b));
  const outline = (r) => {
    // A sounding note meets its key square, as if sliding under the keyboard, and one still
    // entering is cut square by the roll's top. Rounded, since its bottom is a float sum that
    // can miss the keyboard's edge by a hair.
    const sounding = Math.round(r.y + r.h) >= Math.round(keyboardTop);
    const top = r.y > rollTop ? look.cornerRadius : 0;
    const bottom = sounding ? 0 : look.cornerRadius;
    ctx.beginPath();
    if (seen) seenRect(ctx, r, top, bottom, seen);
    else ctx.roundRect(r.x, r.y, r.w, r.h, [top, top, bottom, bottom]);
  };

  // Every note's glow first, so no glow lies over another note.
  ctx.save();
  ctx.globalCompositeOperation = "lighter";
  for (const r of ordered) {
    ctx.strokeStyle = style.hands[r.hand];
    outline(r);
    for (const [width, opacity] of look.glow) {
      ctx.globalAlpha = opacity;
      ctx.lineWidth = width;
      ctx.stroke();
    }
  }
  ctx.restore();

  for (const r of ordered) {
    outline(r);
    // Stroked before the fill, so only the stroke's outer half shows: a rim that keeps a note
    // apart from one it overlaps.
    ctx.strokeStyle = style.background;
    ctx.lineWidth = 2 * look.outline;
    ctx.stroke();
    ctx.fillStyle = style.hands[r.hand];
    ctx.fill();
    // The edge inside the note: clipped to it, a stroke on its outline shows its inner half.
    ctx.save();
    ctx.clip();
    ctx.globalAlpha = look.edgeOpacity;
    ctx.strokeStyle = style.light[r.hand];
    ctx.lineWidth = 2 * look.edgeWidth;
    ctx.stroke();
    ctx.restore();
  }

  const numbered = ordered.filter((r) => r.finger);
  const shown = seen ? numbered.map((r) => upright(r, seen, keyboardTop, style)) : numbered;
  if (shown.length) drawNumbers(ctx, shown, style);
}

// A note's outline as `seen` shows it, its top corners and its bottom ones rounded.
function seenRect(ctx, { x, y, w, h }, top, bottom, seen) {
  const at = (px, py) => Object.values(seen(px, py));
  const [t, b] = [top, bottom].map((radius) => Math.min(radius, w / 2, h / 2));
  const [right, end] = [x + w, y + h];
  ctx.moveTo(...at(x + t, y));
  ctx.lineTo(...at(right - t, y));
  ctx.quadraticCurveTo(...at(right, y), ...at(right, y + t));
  ctx.lineTo(...at(right, end - b));
  ctx.quadraticCurveTo(...at(right, end), ...at(right - b, end));
  ctx.lineTo(...at(x + b, end));
  ctx.quadraticCurveTo(...at(x, end), ...at(x, end - b));
  ctx.lineTo(...at(x, y + t));
  ctx.quadraticCurveTo(...at(x, y), ...at(x + t, y));
  ctx.closePath();
}

// The upright rectangle a note's number is set in: the note's own height where it shows, and its
// width at its near end, where the number is. The number shrinks away from the keys as
// the lanes do.
function upright(r, seen, keyboardTop, style) {
  const far = seen(r.x + r.w / 2, r.y);
  const [left, right] = [seen(r.x, r.y + r.h), seen(r.x + r.w, r.y + r.h)];
  const h = left.y - far.y;
  const w = right.x - left.x;
  const narrowed = w / (seen(r.x + r.w, keyboardTop).x - seen(r.x, keyboardTop).x);
  const scale = narrowed * style.solid.number;
  return { ...r, x: left.x, y: far.y, w, h, full: (r.full * h) / r.h, scale };
}
