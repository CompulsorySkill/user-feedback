import { describe, expect, it } from 'vitest';

import {
  buildPostQuery,
  normalizeAuthor,
  normalizeCategories,
  normalizeSearch,
  normalizeSort,
  normalizeTags,
} from '@/utils/postFilters';

describe('postFilters', () => {
  it('normalizes category and sort with safe defaults', () => {
    expect(normalizeCategories('started')).toEqual(['started']);
    expect(normalizeCategories(['planned', 'done', 'planned'])).toEqual(['planned']);
    expect(normalizeCategories('unclassified')).toEqual(['unclassified']);
    expect(normalizeCategories(null)).toEqual([]);
    expect(normalizeSort('top')).toBe('top');
    expect(normalizeSort('oldest')).toBe('recent');
  });

  it('normalizes the author filter', () => {
    expect(normalizeAuthor(' 林小满 ')).toBe('林小满');
    expect(normalizeAuthor('')).toBeNull();
    expect(normalizeAuthor(undefined)).toBeNull();
  });

  it('trims, deduplicates and limits tag filters', () => {
    expect(normalizeTags([' Bug ', 'bug', 'UI'])).toEqual(['Bug', 'UI']);
    expect(normalizeTags('性能')).toEqual(['性能']);
    expect(normalizeTags(undefined)).toEqual([]);
    expect(normalizeTags(['a', 'b', 'c', 'd', 'e', 'f'])).toEqual(['a', 'b', 'c', 'd', 'e']);
  });

  it('builds repeated category params and omits empty filters', () => {
    const query = new URLSearchParams(
      buildPostQuery({
        categories: ['planned', 'duplicate', 'unclassified'],
        author: '林小满',
        sort: 'top',
        q: '  登录  ',
        tags: ['Bug', '体验'],
      }),
    );

    expect(query.get('limit')).toBe('10');
    expect(query.getAll('category')).toEqual(['planned', 'duplicate', 'unclassified']);
    expect(query.get('author')).toBe('林小满');
    expect(query.get('sort')).toBe('top');
    expect(query.get('q')).toBe('登录');
    expect(query.getAll('tag')).toEqual(['Bug', '体验']);
    expect(query.get('cursor')).toBeNull();
  });

  it('normalizes search length', () => {
    expect(normalizeSearch('  hello  ')).toBe('hello');
    expect(normalizeSearch('x'.repeat(120))).toHaveLength(100);
    expect(normalizeSearch(42)).toBe('');
  });
});
