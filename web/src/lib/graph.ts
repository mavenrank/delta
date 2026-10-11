import type { Commit } from '../types';
export interface GraphRow {
  commit: Commit;
  lane: number;
  columns: number;
  edges: { from: number; to: number; target: string; boundary: boolean }[];
}
// Edges come only from actual parent IDs; truncated/shallow parents terminate at a boundary.
export function layout(commits: Commit[]): GraphRow[] {
  const known = new Set(commits.map((c) => c.hash));
  const lanes: string[] = [];
  return commits.map((commit) => {
    let lane = lanes.indexOf(commit.hash);
    if (lane < 0) {
      lane = lanes.length;
      lanes.push(commit.hash);
    }
    const before = lanes.slice();
    lanes.splice(lane, 1);
    commit.parents.forEach((parent, index) => {
      let target = lanes.indexOf(parent);
      if (target < 0 && known.has(parent)) {
        target = Math.min(lane + index, lanes.length);
        lanes.splice(target, 0, parent);
      }
    });
    // Resolve destinations after every insertion: a later parent can move an earlier lane.
    const edges: GraphRow['edges'] = commit.parents.map((parent, index) => ({
      from: lane,
      to: known.has(parent) ? lanes.indexOf(parent) : lane + index,
      target: parent,
      boundary: !known.has(parent),
    }));
    // Carry active lanes to the next row even where another commit occupies this row.
    before.forEach((hash, from) => {
      if (hash !== commit.hash)
        edges.push({
          from,
          to: lanes.indexOf(hash),
          target: hash,
          boundary: false,
        });
    });
    return {
      commit,
      lane,
      columns: Math.max(
        before.length,
        lanes.length,
        ...edges.map((edge) => edge.to + 1),
        1,
      ),
      edges,
    };
  });
}
