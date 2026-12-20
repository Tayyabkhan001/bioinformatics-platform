import React from 'react';
import { FastpStage, FastpSummary, QualityCurve } from '../services/api';

const ROWS: [string, (stage: FastpStage) => string][] = [
  ['Reads', stage => stage.reads.toLocaleString()],
  ['Bases', stage => stage.bases.toLocaleString()],
  ['Mean read length', stage => stage.meanLength.toLocaleString()],
  ['Bases at quality 20 or better', stage => `${stage.q20.toFixed(1)}%`],
  ['Bases at quality 30 or better', stage => `${stage.q30.toFixed(1)}%`],
  ['GC content', stage => `${stage.gc.toFixed(1)}%`],
];

const FastpResult: React.FC<{ summary: FastpSummary }> = ({ summary }) => (
  <>
    <div className="table-wrap">
      <table>
        <thead><tr><th>Measure</th><th>Before</th><th>After</th></tr></thead>
        <tbody>
          {ROWS.map(([label, show]) => (
            <tr key={label}><td>{label}</td><td>{show(summary.before)}</td><td>{show(summary.after)}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
    <p className="hint">
      Reads removed: {summary.filtered.lowQuality.toLocaleString()} for low quality,{' '}
      {summary.filtered.tooShort.toLocaleString()} too short, {summary.filtered.tooManyN.toLocaleString()} with too
      many unknown bases. Adapters were trimmed from {summary.adapterTrimmedReads.toLocaleString()} reads.
    </p>
    {summary.qualityBefore.length > 1 && (
      <QualityChart before={summary.qualityBefore} after={summary.qualityAfter} />
    )}
  </>
);

const WIDTH = 720;
const HEIGHT = 264;
const LEFT = 36;
const BOTTOM = 60;
const TOP = 10;
const MAX_QUALITY = 42;

const QualityChart: React.FC<{ before: QualityCurve; after: QualityCurve }> = ({ before, after }) => {
  const last = Math.max(...[...before, ...after].map(([position]) => position));
  const x = (position: number) => LEFT + ((position - 1) / Math.max(1, last - 1)) * (WIDTH - LEFT - 16);
  const y = (quality: number) => TOP + (1 - quality / MAX_QUALITY) * (HEIGHT - TOP - BOTTOM);
  const line = (curve: QualityCurve) => curve.map(([position, quality]) => `${x(position)},${y(quality)}`).join(' ');

  return (
    <figure className="figure quality">
      <figcaption>Mean quality at each position in the read. Higher is better.</figcaption>
      <div className="legend">
        <span><svg viewBox="0 0 28 8" aria-hidden="true"><path className="before" d="M0 4H28" /></svg>Before trimming</span>
        <span><svg viewBox="0 0 28 8" aria-hidden="true"><path className="after" d="M0 4H28" /></svg>After trimming</span>
      </div>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label="Mean read quality before and after trimming">
        {[0, 10, 20, 30, 40].map(quality => (
          <g key={quality}>
            <line className="grid" x1={LEFT} x2={WIDTH - 16} y1={y(quality)} y2={y(quality)} />
            <text x={LEFT - 8} y={y(quality) + 4} textAnchor="end">{quality}</text>
          </g>
        ))}
        {Array.from(new Set([1, Math.round(last / 2), last])).map(position => (
          <text
            key={position}
            x={x(position)}
            y={HEIGHT - BOTTOM + 22}
            textAnchor={position === 1 ? 'start' : position === last ? 'end' : 'middle'}
          >
            {position}
          </text>
        ))}
        <text x={(LEFT + WIDTH) / 2} y={HEIGHT - 4} textAnchor="middle">Position in the read (bases)</text>
        <polyline className="before" points={line(before)} />
        <polyline className="after" points={line(after)} />
      </svg>
    </figure>
  );
};

export default FastpResult;
