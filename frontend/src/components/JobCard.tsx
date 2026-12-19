import React, { useState } from 'react';
import {
  ANALYSES, BlastSummary, FastpSummary, FastqcSummary, getFileLink, Job, mapApiStatusToFrontend, PhyloSummary,
} from '../services/api';
import FastpResult from './FastpResult';
import TreeResult from './TreeResult';

const STATUS_TEXT = { pending: 'Waiting', running: 'Running', completed: 'Done', error: 'Failed' };

const FILE_LABELS: Record<string, string> = {
  'fastqc_report.html': 'Open full report',
  'fastqc_data.zip': 'Download data (ZIP)',
  'blast_report.txt': 'Download alignments (TXT)',
  'blast_hits.tsv': 'Download hits (TSV)',
  'fastp_report.html': 'Open full report',
  'trimmed_reads.fastq.gz': 'Download trimmed reads',
  'alignment.fasta': 'Download alignment (FASTA)',
  'tree.nwk': 'Download tree (Newick)',
};

const JobCard: React.FC<{ job: Job }> = ({ job }) => {
  const [error, setError] = useState('');
  const status = mapApiStatusToFrontend(job.status);

  const openFile = async (name: string) => {
    setError('');
    // Open the tab during the click, or browsers block it as a pop-up.
    const tab = name.endsWith('.html') ? window.open('', '_blank') : null;
    try {
      const url = await getFileLink(job.jobId, name);
      if (tab) {
        tab.opener = null;
        tab.location.href = url;
      } else {
        window.location.assign(url);
      }
    } catch (problem) {
      tab?.close();
      setError(problem instanceof Error ? problem.message : 'The file could not be opened.');
    }
  };

  return (
    <article className="job">
      <div className="job-head">
        <div>
          <h3>{job.fileName}</h3>
          <p className="hint">
            {ANALYSES[job.analysisType]?.name} · {new Date(job.createdAt).toLocaleString()}
          </p>
        </div>
        <span className={`badge ${status}`}>{STATUS_TEXT[status]}</span>
      </div>

      {status === 'pending' && <p className="hint">Waiting for a container to start. This usually takes about a minute.</p>}
      {status === 'error' && <p className="notice error">{job.errorMessage || 'The analysis failed.'}</p>}
      {error && <p className="notice error" role="alert">{error}</p>}

      {status === 'completed' && (
        <>
          {job.summary && job.analysisType === 'fastqc' && <FastqcResult summary={job.summary as FastqcSummary} />}
          {job.summary && job.analysisType === 'blast' && <BlastResult summary={job.summary as BlastSummary} />}
          {job.summary && job.analysisType === 'fastp' && <FastpResult summary={job.summary as FastpSummary} />}
          {job.summary && job.analysisType === 'phylo' && <TreeResult summary={job.summary as PhyloSummary} />}
          <div className="actions">
            {(job.files || []).map(file => (
              <button key={file.name} type="button" className="secondary" onClick={() => openFile(file.name)}>
                {FILE_LABELS[file.name] || file.name}
              </button>
            ))}
          </div>
        </>
      )}
    </article>
  );
};

const FastqcResult: React.FC<{ summary: FastqcSummary }> = ({ summary }) => (
  <>
    <dl className="stats">
      {['Total Sequences', 'Sequence length', '%GC', 'Encoding']
        .filter(name => summary.statistics[name])
        .map(name => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{summary.statistics[name]}</dd>
          </div>
        ))}
    </dl>
    <ul className="modules">
      {summary.modules.map(module => (
        <li key={module.name}>
          <span className={`badge ${module.status.toLowerCase()}`}>{module.status}</span> {module.name}
        </li>
      ))}
    </ul>
  </>
);

const BlastResult: React.FC<{ summary: BlastSummary }> = ({ summary }) =>
  summary.hits.length === 0 ? (
    <p>No similar sequence was found in the reference set.</p>
  ) : (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Query</th><th>Best matches</th><th>Identity</th><th>Coverage</th><th>E-value</th><th>Score</th>
          </tr>
        </thead>
        <tbody>
          {summary.hits.map(hit => (
            <tr key={`${hit.query}-${hit.subject}`}>
              <td>{hit.query}</td>
              <td>{hit.title} <span className="hint">{hit.subject}</span></td>
              <td>{hit.identity.toFixed(1)}%</td>
              <td>{hit.coverage.toFixed(0)}%</td>
              <td>{hit.evalue}</td>
              <td>{hit.bitscore.toFixed(0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

export default JobCard;
