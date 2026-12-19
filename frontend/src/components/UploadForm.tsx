import React, { useState } from 'react';
import {
  AnalysisType, checkFile, fetchFromNCBI, FILE_TYPES, isConfigured, Job, MAX_UPLOAD_MB, uploadFile,
} from '../services/api';

const SAMPLES: Record<AnalysisType, string> = {
  fastqc: 'sample_reads.fastq',
  blast: 'sample_sequences.fasta',
};

type Panel = 'upload' | 'ncbi';

interface Props {
  onJobCreated: (job: Job) => void;
}

const UploadForm: React.FC<Props> = ({ onJobCreated }) => {
  const [analysisType, setAnalysisType] = useState<AnalysisType>('fastqc');
  const [file, setFile] = useState<File | null>(null);
  const [inputKey, setInputKey] = useState(0);
  const [accession, setAccession] = useState('NM_000518.5');
  const [busy, setBusy] = useState<Panel | null>(null);
  const [error, setError] = useState<{ panel: Panel; message: string } | null>(null);

  const run = async (panel: Panel, start: () => Promise<Job>) => {
    setBusy(panel);
    setError(null);
    try {
      onJobCreated(await start());
      setFile(null);
      setInputKey(key => key + 1); // Clears the file picker
    } catch (problem) {
      setError({ panel, message: problem instanceof Error ? problem.message : 'Something went wrong.' });
    } finally {
      setBusy(null);
    }
  };

  const submitFile = (event: React.FormEvent) => {
    event.preventDefault();
    if (!file) {
      setError({ panel: 'upload', message: 'Choose a file first, or click "Use a sample file".' });
      return;
    }
    const problem = checkFile(file, analysisType);
    if (problem) setError({ panel: 'upload', message: problem });
    else run('upload', () => uploadFile(file, analysisType));
  };

  const submitAccession = (event: React.FormEvent) => {
    event.preventDefault();
    if (!accession.trim()) {
      setError({ panel: 'ncbi', message: 'Type an accession first, such as NM_000518.5.' });
      return;
    }
    run('ncbi', () => fetchFromNCBI(accession));
  };

  const runSample = () =>
    run('upload', async () => {
      const name = SAMPLES[analysisType];
      const response = await fetch(`${process.env.PUBLIC_URL}/samples/${name}`);
      if (!response.ok) throw new Error('The sample file could not be loaded.');
      return uploadFile(new File([await response.blob()], name), analysisType);
    });

  const disabled = busy !== null || !isConfigured;
  const showError = (panel: Panel) =>
    error?.panel === panel && <p className="notice error" role="alert">{error.message}</p>;

  return (
    <section>
      <h2>Start an analysis</h2>
      <div className="panels">
        <form className="panel" onSubmit={submitFile}>
          <h3>Upload a file</h3>
          <label htmlFor="analysis">Analysis</label>
          <select
            id="analysis"
            value={analysisType}
            onChange={event => {
              setAnalysisType(event.target.value as AnalysisType);
              setFile(null);
              setInputKey(key => key + 1);
              setError(null);
            }}
          >
            <option value="fastqc">FastQC: quality of FASTQ reads</option>
            <option value="blast">BLAST: search a FASTA sequence</option>
          </select>
          <label htmlFor="file">File, up to {MAX_UPLOAD_MB} MB</label>
          <input
            key={inputKey}
            id="file"
            type="file"
            accept={[...FILE_TYPES[analysisType], '.gz'].join(',')}
            onChange={event => {
              setFile(event.target.files?.[0] || null);
              setError(null);
            }}
          />
          <div className="actions">
            <button type="submit" disabled={disabled}>{busy === 'upload' ? 'Starting…' : 'Analyse file'}</button>
            <button type="button" className="secondary" disabled={disabled} onClick={runSample}>
              Use a sample file
            </button>
          </div>
          {showError('upload')}
        </form>

        <form className="panel" onSubmit={submitAccession}>
          <h3>Fetch from NCBI</h3>
          <label htmlFor="accession">Nucleotide accession</label>
          <input
            id="accession"
            type="text"
            placeholder="NM_000518.5"
            value={accession}
            onChange={event => setAccession(event.target.value)}
          />
          <p className="hint">
            Downloads the real sequence from NCBI and runs BLAST on it. Try{' '}
            {['NM_000518.5', 'MN908947.3'].map((example, index) => (
              <React.Fragment key={example}>
                {index > 0 && ' or '}
                <button type="button" className="link" onClick={() => setAccession(example)}>{example}</button>
              </React.Fragment>
            ))}
            .
          </p>
          <div className="actions">
            <button type="submit" disabled={disabled}>
              {busy === 'ncbi' ? 'Starting…' : 'Fetch and analyse'}
            </button>
          </div>
          {showError('ncbi')}
        </form>
      </div>
      <p className="hint">
        BLAST searches a small set of 14 reference sequences: viruses, bacterial 16S and human genes.
      </p>
    </section>
  );
};

export default UploadForm;
