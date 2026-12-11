import type { ImpactNode, Report } from "@/lib/types";

const WIDTH = 220;
const HEIGHT = 30;
const GAP_X = 70;
const GAP_Y = 12;
const PER_COLUMN = 12;

const short = (path: string) => (path.length > 32 ? `…${path.slice(-31)}` : path);

/** Changed files on the left; each column to the right is one import step further away. */
export function ImpactGraph({ impact }: { impact: Report["impact"] }) {
  const columns: ImpactNode[][] = [];
  for (const node of impact.nodes) (columns[node.depth] ??= []).push(node);

  const position = new Map<string, { x: number; y: number }>();
  const hidden: number[] = [];
  columns.forEach((column, depth) => {
    column.slice(0, PER_COLUMN).forEach((node, row) => {
      position.set(node.path, { x: depth * (WIDTH + GAP_X), y: row * (HEIGHT + GAP_Y) + 24 });
    });
    hidden[depth] = Math.max(0, column.length - PER_COLUMN);
  });
  const rows = Math.max(1, ...columns.map((c) => Math.min(c.length, PER_COLUMN)));
  const width = columns.length * (WIDTH + GAP_X) - GAP_X;
  const height = rows * (HEIGHT + GAP_Y) + 44;

  return (
    <div className="overflow-x-auto">
      <svg width={width} height={height} role="img" aria-label="Files affected by this change, by import distance">
        {columns.map((_, depth) => (
          <text key={depth} x={depth * (WIDTH + GAP_X)} y={12} className="fill-muted text-xs">
            {depth === 0 ? "Changed" : `${depth} step${depth > 1 ? "s" : ""} away`}
          </text>
        ))}
        {impact.edges.map(([from, to]) => {
          const a = position.get(to); // the imported file
          const b = position.get(from); // the file that depends on it
          if (!a || !b || a.x >= b.x) return null;
          const y1 = a.y + HEIGHT / 2;
          const y2 = b.y + HEIGHT / 2;
          return (
            <path
              key={`${from}>${to}`}
              d={`M${a.x + WIDTH},${y1} C${a.x + WIDTH + 40},${y1} ${b.x - 40},${y2} ${b.x},${y2}`}
              className="fill-none stroke-foreground/25"
            />
          );
        })}
        {impact.nodes.map((node) => {
          const at = position.get(node.path);
          if (!at) return null;
          return (
            <g key={node.path} transform={`translate(${at.x},${at.y})`}>
              <title>{node.uses?.length ? `${node.path} uses ${node.uses.join(", ")}` : node.path}</title>
              <rect
                width={WIDTH}
                height={HEIGHT}
                rx={6}
                strokeDasharray={node.is_test ? "4 3" : undefined}
                className={node.depth === 0 ? "fill-series/15 stroke-series" : "fill-surface stroke-foreground/30"}
              />
              <text x={10} y={19} className="fill-foreground font-mono text-[11px]">{short(node.path)}</text>
            </g>
          );
        })}
        {hidden.map(
          (count, depth) =>
            count > 0 && (
              <text key={depth} x={depth * (WIDTH + GAP_X)} y={height - 6} className="fill-muted text-xs">
                and {count} more
              </text>
            ),
        )}
      </svg>
    </div>
  );
}
