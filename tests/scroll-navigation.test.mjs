import assert from 'node:assert/strict';
import test from 'node:test';

async function navigation(t) {
  let now = 0;
  let frame;
  t.mock.method(performance, 'now', () => now);
  globalThis.requestAnimationFrame = callback => { frame = callback; };
  t.after(() => { delete globalThis.requestAnimationFrame; });

  // Each test starts with a fresh manager at section 1.
  const { scrollManager } = await import(`../src/utils/ScrollManager.ts?${encodeURIComponent(t.name)}`);
  return {
    manager: scrollManager,
    advance(ms) {
      now += ms;
      const callback = frame;
      frame = undefined;
      callback(now);
    },
  };
}

test('repeated navigation and logo clicks keep the original animation timing', async t => {
  const { manager, advance } = await navigation(t);
  for (const target of [4, 0]) {
    manager.setSection(target);
    // A four-section jump takes 1700 ms. Repeat clicks throughout the first half.
    for (let i = 0; i < 8; i++) {
      advance(100);
      manager.setSection(target);
    }
    advance(50);
    assert.equal(manager.scrollValue, 2);
    advance(850);
    assert.equal(manager.scrollValue, target);
  }
});

test('clicking the section being passed through redirects the animation immediately', async t => {
  const { manager, advance } = await navigation(t);
  manager.setSection(4);
  advance(100);
  advance(800);
  assert.equal(manager.currentSection, 2);
  assert.ok(manager.scrollValue > 2);

  const before = manager.scrollValue;
  manager.setSection(2);
  advance(100);
  assert.ok(manager.scrollValue < before);
  advance(700);
  assert.equal(manager.scrollValue, 2);
});

test('only chosen destinations are reported during a multi-section jump', async t => {
  const { manager, advance } = await navigation(t);
  const visits = [];
  manager.addEventListener('sectionChange', () => visits.push(manager.destinationSection));
  manager.setSection(4);
  advance(100);
  advance(750);
  assert.equal(manager.currentSection, 2);
  assert.equal(manager.destinationSection, 4);
  manager.setSection(4);
  advance(850);
  assert.deepEqual(visits, [4]);
});

test('history jumps animate from the current frame and do not report new visits', async t => {
  const browser = new EventTarget();
  browser.location = { hash: '#5' };
  globalThis.window = browser;
  t.after(() => { delete globalThis.window; });
  const { manager, advance } = await navigation(t);
  assert.equal(manager.scrollValue, 4, 'Initial load starts directly at the linked section');
  manager.addEventListener('sectionChange', () => assert.fail('History replay created a new visit'));
  browser.location.hash = '#1';
  browser.dispatchEvent(new Event('popstate'));
  assert.equal(manager.scrollValue, 4);
  advance(100);
  advance(750);
  assert.equal(manager.scrollValue, 2);
  browser.dispatchEvent(new Event('hashchange'));
  advance(100);
  assert.ok(manager.scrollValue < 2, 'The second event must not restart the jump');
  const before = manager.scrollValue;
  browser.location.hash = '#5';
  browser.dispatchEvent(new Event('popstate'));
  assert.equal(manager.scrollValue, before);
  advance(100);
  assert.ok(manager.scrollValue > before);
  advance(1200);
  assert.equal(manager.scrollValue, 4);
});
