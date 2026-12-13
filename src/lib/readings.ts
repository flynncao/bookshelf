import type catalog from '../../data/catalog.json';
import goodreads from '../../data/goodreads.json';

type CatalogBook = (typeof catalog.books)[number];
type Source = CatalogBook['sources'][number] & { comment?: string; dateKind?: string };
const goodreadsReviews = new Map(goodreads.map(record => [record.url, record.comment]));

export function dateStamp(value: string | null) {
  const first = value?.split(';')[0].trim();
  if (!first) return NaN;
  return Date.parse(/^\d{4}-\d{2}-\d{2}$/.test(first) ? first : first + ' 00:00:00 GMT');
}

export function shelfEntry(book: CatalogBook) {
  const sources: Source[] = book.sources;
  const gr = sources.find(source => source.name === 'Goodreads');
  const grReview = gr && goodreadsReviews.get(gr.url);
  // When both editions have comments, the merger keeps the Douban comment on
  // the book and the Goodreads review on its source. A sole review is on the book.
  const mergedIsGoodreads = !gr?.comment && book.comment === grReview;
  const dbComment = mergedIsGoodreads ? null : book.comment;
  const readings = sources.filter(source => source.status === 'read').map(source => {
    const dates = (source.date?.split(';') ?? []).map(date => {
      const stamp = dateStamp(date);
      return Number.isFinite(stamp) ? new Date(stamp).toISOString().slice(0, 10) : date.trim();
    }).sort();
    return {
      ...source, dates,
      comment: source.comment ?? (source.name === 'Goodreads' ? grReview : dbComment),
    };
  });
  // The catalog's source order breaks same-day ties. Undated records go last.
  readings.sort((a, b) => {
    if (!a.dates.length || !b.dates.length) return b.dates.length - a.dates.length;
    return a.dates[0].localeCompare(b.dates[0]);
  });
  return { ...book, status: readings.length ? 'read' : book.status, readings };
}

export type ShelfEntry = ReturnType<typeof shelfEntry>;
