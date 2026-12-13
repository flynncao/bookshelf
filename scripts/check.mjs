import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

function read(name) {
  return JSON.parse(readFileSync(new URL('../data/' + name, import.meta.url), 'utf8'));
}

const snapshot = read('catalog.json');
const goodreads = read('goodreads.json');
const statuses = ['read', 'reading', 'to-read'];
const links = new Set();
const counts = { read: 0, reading: 0, 'to-read': 0 };
let overlaps = 0;
let conflicts = 0;
assert.ok(Number.isFinite(Date.parse(snapshot.updated)));
assert.ok(snapshot.books.length && goodreads.length);

function onlyKeys(record, allowed) {
  assert.ok(Object.keys(record).every(key => allowed.includes(key)), 'Unexpected field in published data');
}
onlyKeys(snapshot, ['updated', 'books']);
for (const record of goodreads) {
  onlyKeys(record, ['url', 'title', 'author', 'status', 'date', 'rating', 'comment', 'doubanId', 'tags', 'dateKind']);
  assert.ok(!record.dateKind || (record.dateKind === 'added' && record.status === 'read' && record.date));
}
const grByUrl = new Map(goodreads.map(row => [row.url, row]));
assert.equal(grByUrl.size, goodreads.length);
for (const book of snapshot.books) {
  onlyKeys(book, ['title', 'titleAlt', 'author', 'status', 'rating', 'date', 'comment', 'cover', 'sources', 'statusConflict']);
  assert.ok(book.title?.trim());
  assert.ok(statuses.includes(book.status));
  assert.ok(book.rating == null || (Number.isInteger(book.rating) && book.rating >= 1 && book.rating <= 5));
  assert.ok(!book.cover || /^https:\/\/img\d+\.doubanio\.com\/view\/subject\/s\/public\/s\d+\.jpg$/.test(book.cover));
  const names = book.sources.map(source => source.name);
  assert.ok(names.length && names.length <= 2);
  assert.equal(new Set(names).size, names.length);
  const db = book.sources.find(source => source.name === '豆瓣');
  const gr = book.sources.find(source => source.name === 'Goodreads');
  for (const source of book.sources) {
    onlyKeys(source, ['name', 'url', 'status', 'rating', 'date', 'tags', 'dateKind', 'comment']);
    const tags = source.tags ?? [];
    assert.ok(Array.isArray(tags) && tags.every(tag => typeof tag === 'string' && tag.trim()));
    const allowed = source.name === '豆瓣' ? /^https:\/\/book\.douban\.com\/subject\/\d+\/$/
      : source.name === 'Goodreads' ? /^https:\/\/www\.goodreads\.com\/book\/show\/[\w.%-]+$/ : null;
    assert.ok(allowed?.test(source.url), 'Unknown book source');
    assert.ok(statuses.includes(source.status));
    assert.ok(!links.has(source.url), 'Duplicate source record');
    links.add(source.url);
  }
  if (gr) {
    const record = grByUrl.get(gr.url);
    assert.ok(record);
    for (const key of ['status', 'date', 'dateKind', 'rating']) assert.equal(gr[key], record[key]);
    assert.deepEqual(gr.tags ?? [], record.tags ?? []);
    assert.ok(!(gr.tags ?? []).some(tag => ['read', 'currently-reading', 'to-read'].includes(tag)));
    if (record.comment) assert.equal(gr.comment ?? book.comment, record.comment);
    if (db) assert.equal(db.url, 'https://book.douban.com/subject/' + record.doubanId + '/');
    grByUrl.delete(gr.url);
  }
  if (db && gr) overlaps++;
  const conflict = db && gr && db.status !== gr.status;
  assert.deepEqual(book.statusConflict, conflict ? { goodreads: gr.status, douban: db.status } : undefined);
  assert.equal(book.status, (db ?? gr).status);
  if (conflict) conflicts++;
  counts[book.status]++;
}
assert.equal(grByUrl.size, 0, 'Goodreads rows missing from catalog');
console.log('Catalog verified', { total: snapshot.books.length, ...counts, overlaps, conflicts });
