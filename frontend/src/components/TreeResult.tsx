import React from 'react';
import { PhyloSummary, TreeNode } from '../services/api';

const ROW = 28;
const LEFT = 12;
const TREE_WIDTH = 400;
const WIDTH = 760;

interface Drawing {
  lines: string[];
  leaves: { name: string; x: number; y: number }[];
  supports: { text: string; x: number; y: number }[];
}

const depth = (node: TreeNode): number =>
  node.length + Math.max(0, ...(node.children || []).map(depth));

/** Places each sequence on its own row and each branch at its distance from the root. */
export const layout = (tree: TreeNode): Drawing & { scale: number } => {
  const scale = TREE_WIDTH / (depth(tree) || 1);
  const drawing: Drawing = { lines: [], leaves: [], supports: [] };

  const place = (node: TreeNode, start: number): number => {
    const x = start + node.length * scale;
    let y: number;
    if (!node.children?.length) {
      y = ROW * (drawing.leaves.length + 0.5);
      drawing.leaves.push({ name: node.name || '', x, y });
    } else {
      const rows = node.children.map(child => place(child, x));
      y = (rows[0] + rows[rows.length - 1]) / 2;
      drawing.lines.push(`M${x} ${rows[0]}V${rows[rows.length - 1]}`);
      if (node.support !== undefined) {
        drawing.supports.push({ text: String(Math.round(node.support * 100)), x: x - 4, y: y - 5 });
      }
    }
    drawing.lines.push(`M${start} ${y}H${x}`);
    return y;
  };

  place(tree, LEFT);
  return { ...drawing, scale };
};

/** A round number close to a quarter of the tree's depth. */
const scaleBar = (total: number): number => {
  const target = total / 4;
  const power = 10 ** Math.floor(Math.log10(target));
  return ([5, 2, 1].find(step => step * power <= target) || 1) * power;
};

const TreeResult: React.FC<{ summary: PhyloSummary }> = ({ summary }) => {
  const { lines, leaves, supports, scale } = layout(summary.tree);
  const bar = depth(summary.tree) > 0 ? scaleBar(depth(summary.tree)) : 0;
  const height = leaves.length * ROW + 40;

  return (
    <figure className="figure tree">
      <figcaption>
        {summary.sequences} sequences, {summary.alignmentLength.toLocaleString()} aligned positions. Sequences that
        share a nearby branch are more closely related. Numbers show how well the data supports a group, out of 100.
      </figcaption>
      <div className="table-wrap">
        <svg
          viewBox={`0 0 ${WIDTH} ${height}`}
          role="img"
          aria-label={`Phylogenetic tree of ${leaves.map(leaf => leaf.name).join(', ')}`}
        >
          <path d={lines.join('')} />
          {supports.map(item => (
            <text key={`${item.x}-${item.y}`} x={item.x} y={item.y} textAnchor="end">{item.text}</text>
          ))}
          {leaves.map(leaf => (
            <text key={leaf.y} className="leaf" x={leaf.x + 8} y={leaf.y + 5}>{leaf.name}</text>
          ))}
          {bar > 0 && (
            <>
              <path d={`M${LEFT} ${height - 14}h${bar * scale}`} />
              <text x={LEFT + bar * scale + 8} y={height - 10}>{Number(bar.toPrecision(1))} changes per position</text>
            </>
          )}
        </svg>
      </div>
      <p className="hint">The tree is rooted at its midpoint, not with a known outgroup.</p>
    </figure>
  );
};

export default TreeResult;
