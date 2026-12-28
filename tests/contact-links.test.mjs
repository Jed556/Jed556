import assert from 'node:assert/strict';
import test from 'node:test';
import sharp from 'sharp';
import contacts from '../src/data/contact.json' with { type: 'json' };

test('Ko-fi follows Email in the visible contacts and has a square icon', async () => {
  const visible = contacts.filter(contact => contact.url);
  const email = visible.findIndex(contact => contact.platform === 'Email');
  assert.ok(email >= 0);
  const kofi = visible[email + 1];
  assert.equal(kofi.platform, 'Ko-fi');
  assert.equal(kofi.url, 'https://ko-fi.com/Jed556');
  const { format, width, height } = await sharp(`public${kofi.icon}`).metadata();
  assert.equal(format, 'svg');
  assert.equal(width, height);
});
