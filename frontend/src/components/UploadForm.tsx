import React, { useState } from 'react';
import {
  AnalysisType, checkFile, fetchFromNCBI, FILE_TYPES, isConfigured, Job, MAX_UPLOAD_MB, uploadFile,
} from '../services/api';

const SAMPLES: Record<AnalysisType, string> = {
  fastqc: 'sample_reads.fastq',
  blast: 'sample_sequences.fasta',
};

interface Props {
  onJobCreated: (job: Job) => void;
}

const UploadForm: React.FC<Props> = ({ onJobCreated }) => {
  const [analysisType, setAnalysisType] = useState<AnalysisType>('fastqc');
  const [file, setFile] = useState<File | null>(null);
  const [inputKey, setInputKey] = useState(0);
  const [accession, setAccession] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const run = async (start: () => Promise<Job>) => {
    setBusy(true);
    setError('');
    try {
      onJobCreated(await start());
      setFile(null);
      setInputKey(key => key + 1); // Clears the file picker
      setAccession('');
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Something went wrong.');
    } finally {
      setBusy(false);
    }
  };

  const submitFile = (event: React.FormEvent) => {
    event.preventDefault();
    if (!file) return;
    const problem = checkFile(file, analysisType);
    if (problem) setError(problem);
    else run(() => uploadFile(file, analysisType));
  };

  const runSample = () =>
    run(async () => {
      const name = SAMPLES[analysisType];
      const response = await fetch(`${process.env.PUBLIC_URL}/samples/${name}`);
      if (!response.ok) throw new Error('The sample file could not be loaded.');
      return uploadFile(new File([await response.blob()], name), analysisType);
    });

  const disabled = busy || !isConfigured;

  return (
    <section>
      <h2>Start an analysis</h2>
      {error && <p className="notice error" role="alert">{error}</p>}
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
              setError('');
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
            onChange={event => setFile(event.target.files?.[0] || null)}
          />
          <div className="actions">
            <button type="submit" disabled={disabled || !file}>{busy ? 'Starting…' : 'Analyse file'}</button>
            <button type="button" className="secondary" disabled={disabled} onClick={runSample}>
              Use a sample file
            </button>
          </div>
        </form>

        <form
          className="panel"
          onSubmit={event => {
            event.preventDefault();
            run(() => fetchFromNCBI(accession));
          }}
        >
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
            <button type="submit" disabled={disabled || !accession.trim()}>
              {busy ? 'Starting…' : 'Fetch and analyse'}
            </button>
          </div>
        </form>
      </div>
      <p className="hint">
        BLAST searches a small set of 14 reference sequences: viruses, bacterial 16S and human genes.
      </p>
    </section>
  );
};

export default UploadForm;
