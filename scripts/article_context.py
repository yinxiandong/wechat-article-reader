#!/usr/bin/env python3
"""Inspect a saved article or read one bounded part, without network or state writes."""
import argparse
import hashlib
import json
import sys
from pathlib import Path


def split_ranges(text, size):
    """Cover every character exactly once, preferring nearby paragraph boundaries."""
    ranges = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            newline = text.rfind('\n', start + size // 2, end)
            if newline >= 0:
                end = newline + 1
        ranges.append((start, end))
        start = end
    return ranges


def context(article, field='text', chunk_size=5000, part=None):
    if not isinstance(article, dict):
        raise ValueError('article must be a JSON object')
    if field not in ('text', 'markdown'):
        raise ValueError('field must be text or markdown')
    if type(chunk_size) is not int or not 256 <= chunk_size <= 12000:
        raise ValueError('chunk-size must be between 256 and 12000 characters')
    title = article.get('title')
    text = article.get('text')
    body = article.get(field)
    if not isinstance(title, str) or not title.strip():
        raise ValueError('article.title must be non-empty text')
    if not isinstance(text, str) or not isinstance(body, str):
        raise ValueError('article must contain the selected body and text strings')
    text_sha = hashlib.sha256(text.encode('utf-8')).hexdigest()
    diagnostics = article.get('diagnostics') or {}
    if not isinstance(diagnostics, dict):
        raise ValueError('article.diagnostics must be an object')
    if diagnostics.get('text_sha256') not in (None, text_sha):
        raise ValueError('article text differs from its recorded hash; check the archive')
    ranges = split_ranges(body, chunk_size)
    result = {
        'title': title, 'field': field, 'characters': len(body),
        'article_text_sha256': text_sha,
        'content_sha256': hashlib.sha256(body.encode('utf-8')).hexdigest(),
        'chunk_size': chunk_size, 'total_parts': len(ranges),
    }
    if part is None:
        result.update({
            'author': article.get('author'), 'account': article.get('account'),
            'published_at': article.get('published_at'), 'fetched_at': article.get('fetched_at'),
            'warnings': article.get('warnings', []),
            'image_count': diagnostics.get('image_count'),
            'code_block_count': diagnostics.get('code_block_count'),
            'table_count': diagnostics.get('table_count'),
            'tail_excerpt': body[-240:],
            'coverage': 'not_tracked; inspect every part and relevant images before assessing coverage',
        })
    else:
        if type(part) is not int or not 1 <= part <= len(ranges):
            raise ValueError('part is outside the available range; inspect the article first')
        start, end = ranges[part - 1]
        result.update({'part': part, 'start': start, 'end': end,
                       'next_part': part + 1 if part < len(ranges) else None,
                       'content': body[start:end]})
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--article', type=Path, required=True, help='Saved article JSON')
    parser.add_argument('--field', choices=('text', 'markdown'), default='text')
    parser.add_argument('--chunk-size', type=int, default=5000)
    parser.add_argument('--part', type=int, help='1-based part; omit for metadata only')
    args = parser.parse_args(argv)
    try:
        article = json.loads(args.article.read_text(encoding='utf-8-sig'))
        print(json.dumps(context(article, args.field, args.chunk_size, args.part),
                         ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError) as exc:
        # Do not echo input paths, URL queries or archive content on failure.
        message = str(exc) if type(exc) is ValueError else 'unable to read article JSON'
        print(f'ERROR: {message}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(main())
