interface TailState {
  angle: number;
  middle: number;
  end: number;
  length: number;
}

const LENGTH_FOLLOW_MS = 24;
const radians = Math.PI / 180;
const clampTurn = (angle: number, limit: number) => Math.max(-limit, Math.min(limit, angle));
const round = (value: number) => Math.round(value * 100) / 100;
const point = (x: number, y: number) => `${round(x)} ${round(y)}`;

export function updateTailPath(
  tail: TailState,
  angle: number,
  speed: number,
  radius: number,
  delta: number,
) {
  // Give slow drags room to taper, then let the linear swipe response take over.
  const drag = Math.max(0, speed - 0.4);
  const slowLength = radius + 21 * drag / (drag + 0.9);
  const target = drag === 0 ? 0 : Math.min(Math.max(speed * 2.5, slowLength), 80);
  // Filter length separately from position and bend, including brief pauses.
  const active = tail.length > 0;
  let length = active
    ? target + (tail.length - target) * Math.exp(-delta / LENGTH_FOLLOW_MS)
    : target;
  if (length <= radius) {
    tail.length = 0;
    return '';
  }

  // Track the turn through the ±180° boundary. A reversal retracts the tail
  // instead of folding it back over the head.
  const turn = ((angle - tail.angle + 540) % 360) - 180;
  const reversing = active && Math.abs(turn) > 135;
  if (!active || reversing) {
    tail.middle = tail.end = 0;
    if (reversing) length = radius + (length - radius) * 0.3;
  } else {
    // The middle catches up faster than the end, so the bend travels down the tail.
    tail.middle = clampTurn((tail.middle + turn) * Math.exp(-delta / 30), 60);
    tail.end = clampTurn((tail.end + turn) * Math.exp(-delta / 55), 120);
  }
  tail.angle = angle;
  tail.length = length;

  // Limit the bend while the tail is still close to the head.
  const extension = (length - radius) / radius;
  const limit = extension * 18 * Math.min(1, extension * extension / 3);
  const middle = clampTurn(tail.middle, limit) * radians;
  const end = clampTurn(tail.end, 2 * limit) * radians;
  const step = length / 4;
  const cos = Math.cos(end);
  const sin = Math.sin(end);
  const controlX = -step - 2 * step * Math.cos(middle);
  const controlY = 2 * step * Math.sin(middle);
  const endX = controlX - step * cos;
  const endY = controlY + step * sin;
  // Keep the edges tangent to the head, then narrow toward one shared point.
  const controlWidth = radius * Math.max(0.3, 0.75 - 0.45 * extension);
  const nx = controlWidth * sin;
  const ny = controlWidth * cos;

  // Each pair of quadratics shares a tangent at its midpoint (SVG T).
  return `M0 ${-radius} Q${point(-step, -radius)} ${point((controlX - nx - step) / 2, (controlY - ny - radius) / 2)} `
    + `T${point(endX, endY)} `
    + `Q${point(controlX + nx, controlY + ny)} ${point((controlX + nx - step) / 2, (controlY + ny + radius) / 2)} `
    + `T0 ${radius}Z`;
}
