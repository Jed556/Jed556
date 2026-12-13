import assert from 'node:assert/strict';
import test from 'node:test';
import sharp from 'sharp';
import { flatProjects } from '../src/data/projects.ts';

for (const id of ['herald', 'agrikitph']) {
  test(`${id} keeps desktop and phone viewports intact in both preview sizes`, async () => {
    const project = flatProjects.find(item => item.id === id);
    assert.equal(project.previewFit, 'contain');
    assert.equal(project.previews.length, project.fullResPreviews.length);

    const orientations = new Set();
    for (const [index, path] of project.fullResPreviews.entries()) {
      const full = await sharp(`public${path}`).metadata();
      const thumbnail = await sharp(`public${project.previews[index]}`).metadata();
      const phone = full.width < full.height;
      orientations.add(phone ? 'phone' : 'desktop');
      const ratio = phone ? 390 / 844 : 1440 / 900;
      assert.equal(full.width / full.height, ratio, `${path} must be a single screen`);
      assert.ok(Math.abs(thumbnail.width - thumbnail.height * ratio) <= 1, `${path} thumbnail is cropped`);
      assert.ok(Math.max(thumbnail.width, thumbnail.height) <= 1024);
    }
    assert.deepEqual(orientations, new Set(['desktop', 'phone']));
  });
}
