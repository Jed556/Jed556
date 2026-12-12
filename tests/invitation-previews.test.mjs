import assert from 'node:assert/strict';
import test from 'node:test';
import sharp from 'sharp';
import { flatProjects } from '../src/data/projects.ts';

test('Birthday Invitation uses screen-sized images for all four modal slides', async () => {
  const project = flatProjects.find(({ name }) => name === 'Birthday Invitation');
  const slides = project.fullResPreviews ?? project.previews;
  assert.equal(slides.length, 4);

  for (const [index, slide] of slides.entries()) {
    const { width, height } = await sharp(`public${slide}`, { limitInputPixels: false }).metadata();
    const thumbnail = await sharp(`public${project.previews[index]}`).metadata();
    assert.ok(width > thumbnail.width, `${slide} should retain more detail than the gallery thumbnail`);
    assert.ok(width * height <= 5_000_000, `${slide} exceeds the 5 MP decode budget`);
  }
});
