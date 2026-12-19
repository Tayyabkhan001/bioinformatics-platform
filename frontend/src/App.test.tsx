import { mapApiStatusToFrontend } from './services/api';

describe('mapApiStatusToFrontend', () => {
  test.each([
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
