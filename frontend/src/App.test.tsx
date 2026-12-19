import { render, screen } from '@testing-library/react';
import App from './App';
import JobCard from './components/JobCard';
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

test('shows why a job failed', () => {
  render(<JobCard job={{ ...job, status: 'FAILED', errorMessage: 'The file is not valid FASTA.' }} />);
  expect(screen.getByText('The file is not valid FASTA.')).toBeInTheDocument();
});

test('the page renders without any jobs', () => {
  localStorage.clear();
  render(<App />);
  expect(screen.getByText(/Nothing here yet/)).toBeInTheDocument();
});
