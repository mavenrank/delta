import { Alert } from '@/components/ui/alert';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useEffect, useState } from 'react';
import { api } from '../api';
import { Sheet } from './project-sheet';
import { Button } from './ui/button';
import type { Job, JobInput } from '../types';
const titles: Record<JobInput['action'], string> = {
  refresh: 'Refresh local state',
  index: 'Index folders',
  fetch: 'Fetch remote history',
  update: 'Pull source files',
  clone: 'Download source',
  'check-remote': 'Check advertised branches',
};
export default function ActionPlan({
  input,
  onClose,
  onQueued,
}: {
  input: JobInput | null;
  onClose: () => void;
  onQueued: (job: Job) => void;
}) {
  const [preview, setPreview] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [destination, setDestination] = useState(input?.path ?? '');
  useEffect(() => {
    setDestination(input?.path ?? '');
  }, [input]);
  const payload =
    input?.action === 'clone'
      ? {
          ...input,
          path: destination,
        }
      : input;
  const payloadKey = JSON.stringify(payload);
  useEffect(() => {
    if (!payload) return;
    const controller = new AbortController();
    setPreview('');
    setError('');
    const timer = setTimeout(
      () => {
        api<{
          message: string;
        }>('/preview', 'POST', payload, controller.signal)
          .then((p) => setPreview(p.message))
          .catch((e) => {
            if (e.name !== 'AbortError') setError(e.message);
          });
      },
      input?.action === 'clone' ? 250 : 0,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [payloadKey]);
  async function queue() {
    if (!payload) return;
    setBusy(true);
    try {
      const job = await api<Job>('/jobs', 'POST', payload);
      onQueued(job);
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Sheet
      open={!!input}
      onClose={onClose}
      title={input ? titles[input.action] : ''}
      description="Review the current policy and action before queuing it."
    >
      <div className="form-scroll">
        {input?.action === 'clone' && (
          <Label className="field">
            Destination (optional)
            <Input
              value={destination}
              onChange={(e) => setDestination(e.target.value)}
              placeholder="Blank uses the configured source-library root"
            />
            <small>
              Must be under a registered folder or the source-library root.
              Existing folders are never overwritten.
            </small>
          </Label>
        )}
        <Alert className="notice">
          {preview || (!error ? 'Checking local state…' : 'Action blocked')}
        </Alert>
        {input?.action === 'update' && (
          <p>
            Only a clean reference copy can advance with fast-forward. Dirty,
            pinned, detached or divergent copies stay for manual review.
          </p>
        )}
        {input?.action === 'fetch' && (
          <p>
            Downloads history from the selected upstream. Your checked-out files
            stay at their current commit.
          </p>
        )}
        {input?.action === 'check-remote' && (
          <p>
            Contacts the selected remote to list branches. It does not fetch
            objects or create local branches. A later listing may differ.
          </p>
        )}
        <p className="muted">
          Policy is checked again when the worker starts. Running jobs finish or
          time out; waiting jobs can be cancelled.
        </p>
        {error && (
          <Alert role="alert" className="error">
            {error}
          </Alert>
        )}
        <footer className="form-footer">
          <Button
            variant="default"
            disabled={!preview || !!error || busy}
            onClick={queue}
          >
            {busy ? 'Queuing…' : 'Queue action'}
          </Button>
        </footer>
      </div>
    </Sheet>
  );
}
