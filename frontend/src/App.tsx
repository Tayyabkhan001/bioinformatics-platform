import React, { useEffect, useRef, useState } from 'react';
import JobCard from './components/JobCard';
import UploadForm from './components/UploadForm';
import { getJob, isConfigured, Job, mapApiStatusToFrontend } from './services/api';

const STORAGE_KEY = 'bioplatform-jobs';
const POLL_MS = 5000;
const REPO_URL = 'https://github.com/Tayyabkhan001/bioinformatics-platform';

const loadSavedJobs = (): Job[] => {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
    return Array.isArray(saved) ? saved : [];
  } catch {
    return [];
  }
};

const isActive = (job: Job) => ['pending', 'running'].includes(mapApiStatusToFrontend(job.status));

function App() {
  const [jobs, setJobs] = useState<Job[]>(loadSavedJobs);
  const jobsRef = useRef(jobs);

  useEffect(() => {
    jobsRef.current = jobs;
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(jobs.slice(0, 20)));
    } catch {
      // Private browsing can block storage. The page still works without it.
    }
  }, [jobs]);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;

    const poll = async () => {
      const updates = await Promise.all(
        jobsRef.current.filter(isActive).map(async job => {
          try {
            return { id: job.jobId, job: await getJob(job.jobId) };
          } catch {
            return { id: job.jobId, job }; // Keep the old state and try again next time
          }
        })
      );
      if (stopped) return;
      if (updates.length > 0) {
        setJobs(current =>
          current.flatMap(job => {
            const update = updates.find(item => item.id === job.jobId);
            if (!update) return [job];
            return update.job ? [update.job] : [];
          })
        );
      }
      timer = setTimeout(poll, POLL_MS);
    };

    timer = setTimeout(poll, 0);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, []);

  return (
    <>
      <header className="site-header">
        <div className="container">
          <h1>Bioinformatics Analysis Platform</h1>
          <p>Check and trim sequencing reads, search sequences with BLAST+ and build phylogenetic trees, in your browser.</p>
          <p><a href="/architecture.html">How it works, what it costs and how it is secured</a></p>
        </div>
      </header>

      <main className="container">
        {!isConfigured && (
          <p className="notice error" role="alert">
            This copy of the site is not connected to its API yet.
          </p>
        )}
        <UploadForm onJobCreated={job => setJobs(current => [job, ...current])} />

        <section aria-live="polite">
          <h2>Your analyses</h2>
          {jobs.length === 0 ? (
            <p className="empty">Nothing here yet. Try a sample file above. It takes a minute or two.</p>
          ) : (
            jobs.map(job => <JobCard key={job.jobId} job={job} />)
          )}
        </section>
      </main>

      <footer className="container site-footer">
        Files and results are deleted after 7 days. Please do not upload private or patient data.{' '}
        <a href="/architecture.html">How it works</a> · <a href={REPO_URL}>Source code</a>
      </footer>
    </>
  );
}

export default App;
