import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import * as api from '../services/api';
import UploadForm from './UploadForm';

jest.mock('../services/api', () => ({
  ...jest.requireActual('../services/api'),
  isConfigured: true,
  uploadFile: jest.fn(),
  fetchFromNCBI: jest.fn(),
}));

const uploadFile = api.uploadFile as jest.Mock;
const fetchFromNCBI = api.fetchFromNCBI as jest.Mock;
const job = { jobId: 'a'.repeat(32) };

test('Analyse file explains that a file is needed, then uploads it', async () => {
  uploadFile.mockResolvedValue(job);
  const onJobCreated = jest.fn();
  render(<UploadForm onJobCreated={onJobCreated} />);

  fireEvent.click(screen.getByRole('button', { name: 'Analyse file' }));
  expect(screen.getByRole('alert')).toHaveTextContent(/Choose a file first/);
  expect(uploadFile).not.toHaveBeenCalled();

  const file = new File(['@r\nA\n+\nI\n'], 'reads.fastq');
  fireEvent.change(screen.getByLabelText(/File, up to/), { target: { files: [file] } });
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Analyse file' }));
  await waitFor(() => expect(onJobCreated).toHaveBeenCalledWith(job));
  expect(uploadFile).toHaveBeenCalledWith(file, 'fastqc');
});

test('Fetch and analyse works straight away with the example accession', async () => {
  fetchFromNCBI.mockResolvedValue(job);
  const onJobCreated = jest.fn();
  render(<UploadForm onJobCreated={onJobCreated} />);

  fireEvent.click(screen.getByRole('button', { name: 'Fetch and analyse' }));
  await waitFor(() => expect(onJobCreated).toHaveBeenCalledWith(job));
  expect(fetchFromNCBI).toHaveBeenCalledWith('NM_000518.5');
});

test('Fetch and analyse explains that an accession is needed', () => {
  render(<UploadForm onJobCreated={jest.fn()} />);
  fireEvent.change(screen.getByLabelText('Nucleotide accession'), { target: { value: ' ' } });
  fireEvent.click(screen.getByRole('button', { name: 'Fetch and analyse' }));
  expect(screen.getByRole('alert')).toHaveTextContent(/Type an accession first/);
  expect(fetchFromNCBI).not.toHaveBeenCalled();
});
