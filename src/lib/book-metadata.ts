// Both previews use the same source IDs for links into the merged catalog.
interface BookSource {
  name: string
  url: string
  tags?: string[]
}

export function bookMetadata(sources: BookSource[]) {
  const primary = sources.find(source => source.name === '豆瓣') ?? sources[0]
  const slug = new URL(primary.url).pathname.split('/').filter(Boolean).pop()!
  const sourceId = slug.replace(/^(\d+).*$/, '$1')
  return {
    primary,
    id: `book-${primary.name === '豆瓣' ? 'douban' : 'goodreads'}-${sourceId}`,
    tags: [...new Set(sources.flatMap(source => source.tags ?? []))],
  }
}
