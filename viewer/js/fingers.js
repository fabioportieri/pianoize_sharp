export const FORMAT_VERSION = 1;

// The arrangement's notes, each with its finger from a fingering JSON, once that is known to be of
// these notes. Both files list the notes in one order.
export function fingered(json, notes) {
  if (json?.format_version !== FORMAT_VERSION) {
    throw new Error(
      `fingering format_version ${json?.format_version}, this viewer reads ${FORMAT_VERSION}`,
    );
  }
  const { fingers } = json;
  if (!Array.isArray(fingers)) throw new Error("the fingering has no fingers array");
  const same = (f, n) => f?.pitch === n.pitch && f.hand === n.hand && f.on === n.on;
  if (fingers.length !== notes.length || !notes.every((n, i) => same(fingers[i], n))) {
    throw new Error("its notes are not the arrangement's");
  }
  return notes.map((n, i) => {
    const { finger } = fingers[i];
    if (!Number.isInteger(finger) || finger < 1 || finger > 5) {
      throw new Error(`a note's finger is ${finger}; fingers go from 1 to 5`);
    }
    return { ...n, finger };
  });
}

// Where a note's number goes, from its rectangle: inside, near the bottom, or above a note too
// short to hold it. A long note keeps its number inside while it shrinks into the keys. A
// rectangle seen from further away has a `scale` its number shrinks by.
export function numberAt(rect, look) {
  const [size, pad] = [look.size, look.pad].map((length) => length * (rect.scale ?? 1));
  const inside = rect.full >= size + 2 * pad;
  const y = inside ? rect.y + rect.h - pad - size / 2 : rect.y - pad - size / 2;
  return { x: rect.x + rect.w / 2, y, inside };
}

// The numbers of the notes that have a finger, over all the notes.
export function drawNumbers(ctx, rects, style) {
  const look = style.notes.finger;
  ctx.save();
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.lineJoin = "round";
  for (const r of rects) {
    const { x, y, inside } = numberAt(r, look);
    ctx.save();
    ctx.font = `${look.weight} ${look.size * (r.scale ?? 1)}px ${style.cards.fontFamily}`;
    if (inside) {
      // Cut by the note's own edges as it comes in and as it goes under the keys.
      ctx.beginPath();
      ctx.rect(r.x, r.y, r.w, r.h);
      ctx.clip();
      ctx.fillStyle = look.colour;
    } else {
      ctx.strokeStyle = style.background;
      ctx.lineWidth = look.outline;
      ctx.strokeText(r.finger, x, y);
      ctx.fillStyle = style.light[r.hand];
    }
    ctx.fillText(r.finger, x, y);
    ctx.restore();
  }
  ctx.restore();
}
