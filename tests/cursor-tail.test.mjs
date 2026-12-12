import assert from 'node:assert/strict';
import test from 'node:test';
import { updateTailPath } from '../src/components/cursor/cursorTail.ts';

function trail() {
  const tail = { angle: 0, middle: 0, end: 0, length: 0 };
  return (angle, speed = 40, delta = 16) => {
    const path = updateTailPath(tail, angle, speed, 6, delta);
    if (!path) return null;
    const [, top, [x, y], bottom] = path.split(/[QT]/).map(part => part.trim().split(' ').map(Number));
    return {
      x, y,
      middleY: (top[3] + bottom[3]) / 2,
    };
  };
}

test('slow drags have room to taper without amplifying jitter or fast swipes', () => {
  const move = trail();
  assert.equal(move(0, 0.4), null);
  assert.ok(move(0, 0.5).x < -6);
  assert.ok(trail()(0, 1).x < -12);
  assert.ok(trail()(0, 2).x < -18);
  assert.equal(trail()(0, 12).x, -30);
  assert.equal(move(0, 0.4), null);
});

test('both sides meet at a single point during straight and curved drags', () => {
  for (const speed of [1, 2, 12, 40]) {
    const tail = { angle: 0, middle: 0, end: 0, length: 0 };
    for (const angle of [0, 45, 90]) {
      const path = updateTailPath(tail, angle, speed, 6, 7);
      assert.match(path, /T-?[\d.]+ -?[\d.]+ Q/);
    }
  }
});

test('both edges stay outside the cursor circle during slow turns', () => {
  for (const radius of [6, 9]) {
    for (const speed of [0.45, 0.6, 0.9, 1.2, 1.5, 2]) {
      const tail = { angle: 0, middle: 0, end: 0, length: 0 };
      updateTailPath(tail, 0, speed, radius, 7);
      const path = updateTailPath(tail, 50, speed, radius, 7);
      const [, top, , bottom] = path.split(/[QT]/).map(part => part.trim().split(' ').map(Number));
      // A midpoint hidden under the circle creates a notch as the edge emerges.
      for (const [, , x, y] of [top, bottom]) {
        assert.ok(Math.hypot(x, y) >= radius - 0.01);
      }
    }
  }
});

test('length damps one-frame spikes and brief pauses equally over the same elapsed time', () => {
  const slow = trail();
  const fast = trail();
  slow(0, 10);
  fast(0, 10);
  const spike = fast(0, 20, 7);
  assert.ok(-spike.x > 25.2 && -spike.x < 33);
  assert.deepEqual(fast(0, 20, 7), slow(0, 20, 14));
  assert.ok(fast(0, 0, 7));
  assert.equal(fast(0, 0, 40), null);
});

test('tail bends toward the previous direction and resets at rest', () => {
  const move = trail();
  assert.deepEqual(move(0), { x: -80, y: 0, middleY: 0 });
  assert.ok(move(90).y > 0);
  move(90, 0, 40);
  assert.equal(move(90, 0, 40), null);
  assert.deepEqual(move(180), { x: -80, y: 0, middleY: 0 });
  assert.ok(move(90).y < 0);
});

test('the whole tail bends steadily through repeated circles in either direction', () => {
  for (const sign of [-1, 1]) {
    const move = trail();
    let previous;
    for (let i = 0; i < 72; i++) {
      const angle = sign * ((i * 15 + 180) % 360 - 180);
      const tip = move(angle, 20);
      if (i > 24) {
        assert.ok(sign * tip.middleY > 2);
        assert.ok(sign * tip.y > 2 * sign * tip.middleY);
        assert.ok(Math.hypot(tip.x - previous.x, tip.y - previous.y) < 0.1);
      }
      previous = tip;
    }
  }
});

test('a reversal shortens the tail without swinging it sideways', () => {
  const move = trail();
  move(0);
  const tip = move(180);
  assert.ok(tip.x < 0 && tip.x > -80);
  assert.equal(Math.abs(tip.y), 0);
});

test('bend follows elapsed time across angle wraparound', () => {
  const slow = trail();
  const fast = trail();
  slow(170);
  fast(170);
  fast(-170, 40, 8);
  const tip = slow(-170);
  assert.ok(tip.y > 0 && tip.y < 30);
  assert.deepEqual(fast(-170, 40, 8), tip);
});
