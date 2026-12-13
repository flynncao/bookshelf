#!/usr/bin/env bash
set -euo pipefail

bookshelf=$(cd "$(dirname "$0")/.." && pwd)
blog=${1:?Pass the path to the astro-blog checkout}

cp -- "$bookshelf/data/catalog.json" "$blog/src/data/bookshelf-catalog.json"
cp -- "$bookshelf/data/goodreads.json" "$blog/src/data/bookshelf-goodreads.json"
mkdir -p -- "$blog/public/bookshelf/covers"
cp -- "$bookshelf"/public/covers/*.jpg "$blog/public/bookshelf/covers/"
