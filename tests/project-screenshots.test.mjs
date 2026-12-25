import assert from 'node:assert/strict';
import test from 'node:test';
import sharp from 'sharp';
import { flatProjects } from '../src/data/projects.ts';
import { cardSize } from '../src/components/sections/Section3/projectCard.ts';
import { isGif, normalizeGifDurationSeconds } from '../src/components/sections/Section3/gifTexture.ts';

test('amp references the updated AutoMidiPlayer README GIFs directly', () => {
  const project = flatProjects.find(item => item.id === 'amp');
  assert.equal(project.fullResPreviews, undefined);
  assert.equal(project.cardSlides, undefined);
  assert.equal(project.previews.length, 7);
  for (const url of project.previews) {
    assert.ok(url.startsWith('https://raw.githubusercontent.com/Jed556/AutoMidiPlayer/pages/docs/readme/'), url);
    assert.equal(isGif(url), true, url);
  }
});

test('gifTexture helpers detect GIF URLs and clamp frame delays to browser defaults', () => {
  assert.equal(isGif('https://example.com/demo.gif'), true);
  assert.equal(isGif('https://example.com/demo.GIF'), true);
  assert.equal(isGif('https://example.com/demo.gif?raw=true'), true);
  assert.equal(isGif('https://example.com/demo.gif#hash'), true);
  assert.equal(isGif('/projects/apollo.png'), false);
  assert.equal(isGif('/projects/apollo-webgl.webp'), false);
  assert.equal(isGif('/projects/demo.mp4'), false);

  assert.equal(normalizeGifDurationSeconds(80_000), 0.08);
  assert.equal(normalizeGifDurationSeconds(0), 0.1);
  assert.equal(normalizeGifDurationSeconds(10_000), 0.1);
  assert.equal(normalizeGifDurationSeconds(null), 0.1);
  assert.equal(normalizeGifDurationSeconds(undefined), 0.1);
});

test('screenshot cards use the entire 16:10 frame even when height is limited', () => {
  assert.deepEqual(cardSize(1.6, 5.5, true), { width: 8, height: 5 });
  assert.deepEqual(cardSize(1.6, 4, true), { width: 6.4, height: 4 });
  assert.deepEqual(cardSize(1.6, 4, false), { width: 8, height: 4 });
});

for (const id of ['herald', 'agrikitph', 'thesisflow', 'quietrack']) {
  test(`${id} keeps desktop and phone viewports intact in both preview sizes`, async () => {
    const project = flatProjects.find(item => item.id === id);
    assert.equal(project.previewFit, 'contain');
    assert.equal(project.previews.length, project.fullResPreviews.length);
    assert.deepEqual(project.cardSlides.flat(), project.previews);
    assert.equal(project.cardSlides.filter(Array.isArray).length, 1);
    const phones = project.cardSlides.find(Array.isArray);
    assert.equal(phones.length, 3);

    const orientations = new Set();
    for (const [index, path] of project.fullResPreviews.entries()) {
      const full = await sharp(`public${path}`).metadata();
      const thumbnail = await sharp(`public${project.previews[index]}`).metadata();
      const phone = full.width < full.height;
      assert.equal(phones.includes(project.previews[index]), phone);
      orientations.add(phone ? 'phone' : 'desktop');
      const ratio = phone ? 390 / 844 : 1440 / 900;
      assert.equal(full.width / full.height, ratio, `${path} must be a single screen`);
      assert.ok(Math.abs(thumbnail.width - thumbnail.height * ratio) <= 1, `${path} thumbnail is cropped`);
      assert.ok(Math.max(thumbnail.width, thumbnail.height) <= 1024);
    }
    assert.deepEqual(orientations, new Set(['desktop', 'phone']));
  });
}
