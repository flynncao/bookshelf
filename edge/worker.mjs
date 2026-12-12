// These routes share the published static site, so catalog updates deploy once.
export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (url.hostname === 'book.flynncao.uk') {
      url.protocol = 'https:';
      url.host = 'books.flynncao.uk';
      url.port = '';
      return Response.redirect(url.href, 301);
    }
    if (url.hostname !== 'books.flynncao.uk') return new Response(null, { status: 404 });
    if (!['GET', 'HEAD'].includes(request.method)) {
      return new Response(null, { status: 405, headers: { Allow: 'GET, HEAD' } });
    }
    const upstream = new URL('https://flynncao.github.io/bookshelf/');
    upstream.pathname += url.pathname.slice(1);
    upstream.search = url.search;
    const headers = new Headers();
    for (const name of ['If-None-Match', 'If-Modified-Since']) {
      if (request.headers.has(name)) headers.set(name, request.headers.get(name));
    }
    return fetch(upstream, { method: request.method, headers, redirect: 'manual' });
  },
};
