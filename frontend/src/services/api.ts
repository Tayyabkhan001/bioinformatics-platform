import axios from 'axios';

export type AnalysisType = 'fastqc' | 'blast';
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
  summary?: FastqcSummary | BlastSummary;
}

interface UploadJob extends Job {
  upload: { url: string; fields: Record<string, string> };
}

export const MAX_UPLOAD_MB = 10;

export const FILE_TYPES: Record<AnalysisType, string[]> = {
  fastqc: ['.fastq', '.fq', '.fastq.gz', '.fq.gz'],
  blast: ['.fasta', '.fa', '.fas', '.fna'],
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
  const allowed = FILE_TYPES[analysisType];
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
