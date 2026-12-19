import axios from 'axios';

export type AnalysisType = 'fastqc' | 'fastp' | 'blast' | 'phylo';
export type DisplayStatus = 'pending' | 'running' | 'completed' | 'error';

export interface FastqcSummary {
  tool: string;
  statistics: Record<string, string>;
  modules: { status: 'PASS' | 'WARN' | 'FAIL'; name: string }[];
}

export interface BlastSummary {
  tool: string;
  sequences: number;
  totalHits: number;
  hits: {
    query: string;
    subject: string;
    title: string;
    identity: number;
    coverage: number;
    length: number;
    evalue: string;
    bitscore: number;
  }[];
}

export interface FastpStage {
  reads: number;
  bases: number;
  meanLength: number;
  q20: number;
  q30: number;
  gc: number;
}

/** Base position and mean quality. */
export type QualityCurve = [number, number][];

export interface FastpSummary {
  tool: string;
  before: FastpStage;
  after: FastpStage;
  filtered: { lowQuality: number; tooShort: number; tooManyN: number };
  adapterTrimmedReads: number;
  qualityBefore: QualityCurve;
  qualityAfter: QualityCurve;
}

export interface TreeNode {
  length: number;
  name?: string;
  support?: number;
  children?: TreeNode[];
}

export interface PhyloSummary {
  tool: string;
  sequences: number;
  alignmentLength: number;
  tree: TreeNode;
}

export interface Job {
  jobId: string;
  fileName: string;
  analysisType: AnalysisType;
  status: string;
  createdAt: string;
  updatedAt: string;
  accessionId?: string;
  errorMessage?: string;
  files?: { name: string; size: number }[];
  summary?: FastqcSummary | BlastSummary | FastpSummary | PhyloSummary;
}

interface UploadJob extends Job {
  upload: { url: string; fields: Record<string, string> };
}

export const MAX_UPLOAD_MB = 10;

const FASTQ = ['.fastq', '.fq', '.fastq.gz', '.fq.gz'];
const FASTA = ['.fasta', '.fa', '.fas', '.fna'];

export const ANALYSES: Record<AnalysisType, { name: string; task: string; types: string[]; sample: string; hint: string }> = {
  fastqc: {
    name: 'FastQC', task: 'check the quality of FASTQ reads', types: FASTQ, sample: 'sample_reads.fastq',
    hint: 'Reports the quality of your sequencing reads.',
  },
  fastp: {
    name: 'fastp', task: 'trim FASTQ reads', types: FASTQ, sample: 'sample_untrimmed.fastq',
    hint: 'Cuts low-quality ends and common Illumina adapters, and shows the quality before and after. The sample has simulated reads.',
  },
  blast: {
    name: 'BLAST', task: 'search a FASTA sequence', types: FASTA, sample: 'sample_sequences.fasta',
    hint: 'Searches a small set of 14 reference sequences: viruses, bacterial 16S and human genes.',
  },
  phylo: {
    name: 'Phylogenetic tree', task: 'compare FASTA sequences', types: FASTA, sample: 'sample_tree.fasta',
    hint: 'Aligns 3 to 50 related sequences, up to 35,000 bases each. The sample has the spike gene of 8 coronaviruses.',
  },
};

const API_URL = (process.env.REACT_APP_JOBS_API_URL || '').replace(/\/$/, '');
export const isConfigured = API_URL !== '';
const client = axios.create({ baseURL: API_URL, timeout: 30000 });

export const mapApiStatusToFrontend = (apiStatus: string): DisplayStatus => {
  const mapping: Record<string, DisplayStatus> = {
    AWAITING_UPLOAD: 'pending',
    QUEUED: 'pending',
    PENDING: 'pending',
    PROCESSING: 'running',
    RUNNING: 'running',
    COMPLETED: 'completed',
    SUCCEEDED: 'completed',
    FAILED: 'error',
    ERROR: 'error',
  };
  return mapping[apiStatus] || 'pending';
};

/** Returns a message if the file cannot be used, or null if it is fine. */
export const checkFile = (file: File, analysisType: AnalysisType): string | null => {
  const allowed = ANALYSES[analysisType].types;
  if (!allowed.some(ending => file.name.toLowerCase().endsWith(ending))) {
    return `Please choose a file ending in ${allowed.join(', ')}.`;
  }
  if (file.size === 0) return 'This file is empty.';
  if (file.size > MAX_UPLOAD_MB * 1000000) return `The demo accepts files up to ${MAX_UPLOAD_MB} MB.`;
  return null;
};

const friendly = (error: unknown): Error => {
  if (axios.isAxiosError(error)) {
    const message = error.response?.data?.error;
    if (typeof message === 'string') return new Error(message);
    if (error.response?.status === 429) return new Error('Too many requests. Please wait a moment.');
    if (!error.response) return new Error('The server could not be reached. Please try again.');
  }
  return new Error('Something went wrong. Please try again.');
};

const wait = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

/** Tries again when the API is briefly too busy. A message from our own API, such as the daily limit, is final. */
async function post<T>(path: string, body: object): Promise<T> {
  for (let attempt = 0; ; attempt += 1) {
    try {
      return (await client.post<T>(path, body)).data;
    } catch (error) {
      const response = axios.isAxiosError(error) ? error.response : undefined;
      const busy = response !== undefined && [429, 503].includes(response.status) && !response.data?.error;
      if (!busy || attempt >= 4) throw error;
      await wait(500 * 2 ** attempt * (0.5 + Math.random()));
    }
  }
}

export async function uploadFile(file: File, analysisType: AnalysisType): Promise<Job> {
  try {
    const { upload, ...job } = await post<UploadJob>('/jobs', { fileName: file.name, analysisType });
    const form = new FormData();
    Object.entries(upload.fields).forEach(([key, value]) => form.append(key, value));
    form.append('file', file); // S3 needs the file to be the last field
    await axios.post(upload.url, form);
    return job;
  } catch (error) {
    throw friendly(error);
  }
}

export async function fetchFromNCBI(accessionId: string): Promise<Job> {
  try {
    return await post<Job>('/jobs/ncbi', { accessionId });
  } catch (error) {
    throw friendly(error);
  }
}

/** Returns null when the job no longer exists (jobs are deleted after 7 days). */
export async function getJob(jobId: string): Promise<Job | null> {
  try {
    return (await client.get<Job>(`/jobs/${jobId}`)).data;
  } catch (error) {
    if (axios.isAxiosError(error) && error.response?.status === 404) return null;
    throw friendly(error);
  }
}

export async function getFileLink(jobId: string, name: string): Promise<string> {
  try {
    const { data } = await client.get<{ downloadUrl: string }>(
      `/jobs/${jobId}/files/${encodeURIComponent(name)}`
    );
    return data.downloadUrl;
  } catch (error) {
    throw friendly(error);
  }
}
