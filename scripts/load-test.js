// Submits many BLAST jobs through the public API, exactly as the website does.
// Usage: node scripts/load-test.js <api-url> [number-of-jobs]
// Every job counts towards the daily limit and costs a fraction of a cent.
const fs = require('fs');
const path = require('path');

const [api, count = '50'] = process.argv.slice(2);
if (!api) {
  console.error('Usage: node scripts/load-test.js <api-url> [number-of-jobs]');
  process.exit(1);
}
const sample = fs.readFileSync(path.join(__dirname, '../frontend/public/samples/sample_sequences.fasta'));
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
let throttled = 0;

async function createJob(number) {
  for (let attempt = 0; attempt < 8; attempt++) {
    const response = await fetch(`${api}/jobs`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ fileName: `load_test_${number}.fasta`, analysisType: 'blast' }),
    });
    if (response.ok) return response.json();
    if (response.status !== 429 && response.status < 500) throw new Error(`${response.status} ${await response.text()}`);
    throttled++;
    await wait(500 * 2 ** attempt * (0.5 + Math.random()));
  }
  throw new Error('gave up after 8 attempts');
}

async function submit(number) {
  const { jobId, upload } = await createJob(number);
  const form = new FormData();
  for (const [key, value] of Object.entries(upload.fields)) form.append(key, value);
  form.append('file', new Blob([sample]), `load_test_${number}.fasta`);
  const response = await fetch(upload.url, { method: 'POST', body: form });
  if (!response.ok) throw new Error(`upload returned ${response.status}`);
  return jobId;
}

(async () => {
  const started = Date.now();
  const results = await Promise.allSettled([...Array(Number(count)).keys()].map(i => submit(i + 1)));
  const failed = results.filter(r => r.status === 'rejected');
  console.log(JSON.stringify({
    startedAt: new Date(started).toISOString(),
    submitted: results.length - failed.length,
    failed: failed.map(r => r.reason.message),
    retriesAfterThrottling: throttled,
    seconds: (Date.now() - started) / 1000,
    jobIds: results.filter(r => r.value).map(r => r.value),
  }));
})();
