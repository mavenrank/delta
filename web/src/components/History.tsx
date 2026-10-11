import { useMemo } from 'react';
import { ExternalLink, GitCommitHorizontal } from 'lucide-react';
import { layout } from '../lib/graph';
import type { Commit } from '../types';

const colours = [
  'var(--accent)',
  'var(--success)',
  '#b692f6',
  '#d99b46',
  '#d36aa1',
];
export default function History({ commits }: { commits: Commit[] }) {
  const rows = useMemo(() => layout(commits), [commits]);
  if (!rows.length)
    return (
      <p className="empty-small">No commits available in this local copy.</p>
    );
  const columns = Math.max(
    ...rows.map((r) => Math.max(r.columns, ...r.edges.map((e) => e.to + 1))),
  );
  const width = columns * 18 + 20;
  return (
    <>
      <p className="muted">
        Up to 100 commits · solid edges follow parents; dashed ends leave this
        window. Remote refs are cached.
      </p>
      <div className="history-scroll">
        <div className="history" style={{ paddingLeft: width }}>
          <svg
            className="history-graph"
            width={width}
            height={rows.length * 60}
            role="img"
            aria-label="Commit parent graph"
          >
            {rows.map((row, i) => (
              <g key={row.commit.hash}>
                {row.edges.map((e, n) => (
                  <path
                    key={n}
                    d={`M ${e.from * 18 + 14} ${i * 60 + 20} C ${e.from * 18 + 14} ${i * 60 + 50}, ${e.to * 18 + 14} ${i * 60 + 50}, ${e.to * 18 + 14} ${i * 60 + (e.boundary ? 52 : 80)}`}
                    fill="none"
                    stroke={colours[e.from % colours.length]}
                    strokeWidth="1.6"
                    strokeDasharray={e.boundary ? '3 3' : undefined}
                  />
                ))}
                <circle
                  cx={row.lane * 18 + 14}
                  cy={i * 60 + 20}
                  r={4}
                  fill="var(--surface)"
                  stroke={colours[row.lane % colours.length]}
                  strokeWidth={2}
                />
              </g>
            ))}
          </svg>
          {rows.map(({ commit }) => (
            <div className="history-row" key={commit.hash}>
              <div className="history-subject" title={commit.subject}>
                {commit.subject}
              </div>
              <div className="history-meta">
                <code>{commit.hash.slice(0, 8)}</code>
                <span>{commit.author}</span>
                <time
                  dateTime={new Date(Number(commit.date) * 1000).toISOString()}
                  title={new Date(Number(commit.date) * 1000).toLocaleString()}
                >
                  {new Date(Number(commit.date) * 1000).toLocaleDateString()}
                </time>
                {commit.decoration && (
                  <span className="ref-label" title={commit.decoration}>
                    {commit.decoration}
                  </span>
                )}
                {commit.web_url && (
                  <a
                    href={commit.web_url}
                    target="_blank"
                    rel="noreferrer"
                    aria-label={'Open commit ' + commit.hash.slice(0, 8)}
                  >
                    <ExternalLink size={13} />
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
      <p className="muted">
        <GitCommitHorizontal size={14} /> Graph reflects locally available
        history, including shallow boundaries.
      </p>
    </>
  );
}
