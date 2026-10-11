import { expect, test } from 'bun:test';
import { layout } from './graph';
import type { Commit } from '../types';
const c = (hash: string, parents: string[]): Commit => ({
  hash,
  parents,
  subject: hash,
  author: 'a',
  date: '0',
  decoration: '',
  web_url: '',
});
test('linear history uses actual parents and shows truncated boundaries', () => {
  const rows = layout([c('a', ['b']), c('b', ['c'])]);
  expect(rows[0].edges[0].target).toBe('b');
  expect(rows[1].edges[0].boundary).toBe(true);
});
test('octopus merge keeps every parent and reconverges without invented commits', () => {
  const rows = layout([
    c('m', ['a', 'b', 'c']),
    c('a', ['r']),
    c('b', ['r']),
    c('c', ['r']),
    c('r', []),
  ]);
  expect(
    rows[0].edges.filter((e) => ['a', 'b', 'c'].includes(e.target)),
  ).toHaveLength(3);
  expect(rows[1].edges.some((e) => e.target === 'b')).toBe(true);
  expect(rows[4].commit.hash).toBe('r');
});

test('later parent insertion keeps existing edges aligned with their destination lane', () => {
  const rows = layout([
    c('m', ['n', 'a', 'b']),
    c('n', ['b', 'x']),
    c('a', ['r']),
    c('x', ['r']),
    c('b', ['r']),
    c('r', []),
  ]);
  const branchEdge = rows[1].edges.find(
    (edge) => edge.from === rows[1].lane && edge.target === 'b',
  );
  const carriedEdge = rows[1].edges.find(
    (edge) => edge.from !== rows[1].lane && edge.target === 'b',
  );
  expect(branchEdge?.to).toBe(2);
  expect(branchEdge?.to).toBe(carriedEdge?.to);
});
test('truncated octopus parents reserve space for every boundary', () => {
  const row = layout([c('m', ['a', 'b', 'c'])])[0];
  expect(row.columns).toBe(3);
  expect(row.edges.every((edge) => edge.boundary)).toBe(true);
});
