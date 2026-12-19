import { render, screen } from '@testing-library/react';
import App from './App';
import JobCard from './components/JobCard';
import { layout } from './components/TreeResult';
import { checkFile, Job, mapApiStatusToFrontend } from './services/api';

describe('mapApiStatusToFrontend', () => {
  test.each([
    ['AWAITING_UPLOAD', 'pending'],
    ['QUEUED', 'pending'],
    ['PENDING', 'pending'],
    ['RUNNING', 'running'],
    ['PROCESSING', 'running'],
    ['SUCCEEDED', 'completed'],
    ['COMPLETED', 'completed'],
    ['FAILED', 'error'],
  ])('maps %s to %s', (apiStatus, expected) => {
    expect(mapApiStatusToFrontend(apiStatus)).toBe(expected);
  });

  test('unknown statuses fall back to pending', () => {
    expect(mapApiStatusToFrontend('SOMETHING_NEW')).toBe('pending');
  });
});

describe('checkFile', () => {
  const file = (name: string, size: number) => {
    const result = new File(['x'], name);
    Object.defineProperty(result, 'size', { value: size });
    return result;
  };

  test('accepts matching files', () => {
    expect(checkFile(file('reads.FASTQ.gz', 500), 'fastqc')).toBeNull();
    expect(checkFile(file('gene.fa', 500), 'blast')).toBeNull();
  });

  test('rejects wrong types, empty files and large files', () => {
    expect(checkFile(file('gene.fa', 500), 'fastqc')).toMatch(/ending in/);
    expect(checkFile(file('gene.fa', 0), 'blast')).toMatch(/empty/);
    expect(checkFile(file('gene.fa', 10000001), 'blast')).toMatch(/10 MB/);
  });
});

const job: Job = {
  jobId: 'a'.repeat(32),
  fileName: 'gene.fasta',
  analysisType: 'blast',
  status: 'COMPLETED',
  createdAt: '2026-12-19T12:00:00+00:00',
  updatedAt: '2026-12-19T12:01:00+00:00',
};

test('shows BLAST hits and download buttons for a finished job', () => {
  const hit = {
    query: 'q1', subject: 'NM_000518.5', title: 'Homo sapiens HBB', identity: 99.5,
    coverage: 100, length: 628, evalue: '0.0', bitscore: 1100,
  };
  render(<JobCard job={{
    ...job,
    files: [{ name: 'blast_hits.tsv', size: 10 }],
    summary: { tool: 'BLAST+', sequences: 1, totalHits: 1, hits: [hit] },
  }} />);
  expect(screen.getByText(/Homo sapiens HBB/)).toBeInTheDocument();
  expect(screen.getByText('99.5%')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /Download hits/ })).toBeInTheDocument();
});

test('shows quality before and after trimming', () => {
  const stage = { reads: 4000, bases: 400000, meanLength: 100, q20: 95, q30: 80.5, gc: 44 };
  render(<JobCard job={{
    ...job,
    analysisType: 'fastp',
    summary: {
      tool: 'fastp', before: stage, after: { ...stage, q30: 91.2 },
      filtered: { lowQuality: 12, tooShort: 3, tooManyN: 0 }, adapterTrimmedReads: 7,
      qualityBefore: [[1, 35], [2, 30]], qualityAfter: [[1, 35], [2, 34]],
    },
  }} />);
  expect(screen.getByText('80.5%')).toBeInTheDocument();
  expect(screen.getByText('91.2%')).toBeInTheDocument();
  expect(screen.getByRole('img', { name: /before and after trimming/ })).toBeInTheDocument();
});

test('draws a tree with branch lengths to scale', () => {
  const tree = {
    length: 0,
    children: [
      { length: 4, name: 'D' },
      { length: 1, support: 0.95, children: [{ length: 1, name: 'A' }, { length: 2, name: 'B' }] },
    ],
  };
  const [d, a, b] = layout(tree).leaves;
  expect([d.name, a.name, b.name]).toEqual(['D', 'A', 'B']);
  expect((d.x - 12) / (a.x - 12)).toBeCloseTo(2);
  expect(b.y).toBeGreaterThan(a.y);

  render(<JobCard job={{
    ...job, analysisType: 'phylo', summary: { tool: 'MAFFT and FastTree', sequences: 3, alignmentLength: 1200, tree },
  }} />);
  expect(screen.getByRole('img', { name: 'Phylogenetic tree of D, A, B' })).toBeInTheDocument();
  expect(screen.getByText('95')).toBeInTheDocument();
});

test('shows why a job failed', () => {
  render(<JobCard job={{ ...job, status: 'FAILED', errorMessage: 'The file is not valid FASTA.' }} />);
  expect(screen.getByText('The file is not valid FASTA.')).toBeInTheDocument();
});

test('the page renders without any jobs', () => {
  localStorage.clear();
  render(<App />);
  expect(screen.getByText(/Nothing here yet/)).toBeInTheDocument();
});
