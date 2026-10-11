import {
  NativeSelect,
  NativeSelectOption,
} from '@/components/ui/native-select';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Card } from '@/components/ui/card';
import { Alert } from '@/components/ui/alert';
import { useEffect, useState } from 'react';
import {
  BookOpen,
  Download,
  ExternalLink,
  FolderOpen,
  LockKeyhole,
  Plus,
  RefreshCw,
  SlidersHorizontal,
} from 'lucide-react';
import { api, download } from '../api';
import type { Catalogue, Folder, Job, Project, QueueSettings } from '../types';
import { Button } from './ui/button';
import { Field } from './forms';
export function FoldersPage({
  catalogue,
  onEdit,
  onIndex,
}: {
  catalogue: Catalogue;
  onEdit: (folder?: Folder) => void;
  onIndex: () => void;
}) {
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Folders & rules</h1>
          <p>
            Keep every collection in place. Add roots with an explicit inherited
            policy.
          </p>
        </div>
        <div className="action-bar">
          <Button onClick={onIndex}>
            <RefreshCw size={15} />
            Index folders
          </Button>
          <Button variant="default" onClick={() => onEdit()}>
            <Plus size={16} />
            Add folder
          </Button>
        </div>
      </div>
      <Alert className="notice">
        <LockKeyhole size={17} />
        <span>
          GitHub, Codeberg and Repos do not imply ownership. For non-git-code,
          the suggested rule keeps nested Git projects local and excludes them
          from export.
        </span>
      </Alert>
      <div className="folder-grid">
        {catalogue.folders.map((folder) => (
          <Card className="card folder-card" key={folder.machine + folder.path}>
            <div className="section-title">
              <FolderOpen size={20} />
              <Button
                variant="ghost"
                size="icon"
                aria-label={'Edit folder ' + folder.label}
                onClick={() => onEdit(folder)}
              >
                <SlidersHorizontal size={16} />
              </Button>
            </div>
            <h3>{folder.label || folder.path}</h3>
            <code>{folder.path}</code>
            <div className="tag-list">
              <Badge
                className={
                  'badge ' +
                  (folder.privacy !== 'standard' ? 'badge-sensitive' : '')
                }
              >
                {folder.privacy}
              </Badge>
              <Badge className="badge">
                {folder.exclude_export || folder.privacy === 'sensitive'
                  ? 'Excluded from export'
                  : 'Classified metadata can export'}
              </Badge>
            </div>
            <small>
              {folder.machine}
              {folder.legacy ? ' · legacy scan root; add a privacy rule' : ''}
            </small>
          </Card>
        ))}
      </div>
      {!catalogue.folders.length && (
        <div className="empty-state">
          <FolderOpen size={32} />
          <h2>Add your existing folders</h2>
          <p>
            Register GitHub, Codeberg, Repos, non-git-code or any custom
            collection. Indexing reads local folders and adds unclassified
            entries.
          </p>
          <Button onClick={() => onEdit()} variant="default">
            Add a folder
          </Button>
        </div>
      )}
    </>
  );
}
export function JobsPage({
  jobs,
  settings,
  onSettings,
  onCancel,
}: {
  jobs: Job[];
  settings: QueueSettings;
  onSettings: (values: Partial<QueueSettings>) => Promise<void>;
  onCancel: (id: string) => Promise<void>;
}) {
  const [delay, setDelay] = useState(settings.host_delay);
  useEffect(() => setDelay(settings.host_delay), [settings.host_delay]);
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Jobs</h1>
          <p>
            One worker. Local refresh stays separate from remote history and
            file updates.
          </p>
        </div>
        <Button
          onClick={() =>
            onSettings({
              paused: !settings.paused,
            })
          }
        >
          {settings.paused ? 'Resume queue' : 'Pause queue'}
        </Button>
      </div>
      <Card className="card queue-controls">
        <div>
          <strong>{settings.paused ? 'Queue paused' : 'Queue ready'}</strong>
          <p className="muted">
            Pausing stops new starts. Active work finishes or times out.
          </p>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            onSettings({
              host_delay: delay,
            });
          }}
        >
          <Field label="Delay between starts on the same host">
            <div className="inline-input">
              <Input
                aria-label="Host delay in seconds"
                type="number"
                min="0"
                max="300"
                step="1"
                value={delay}
                onChange={(e) => setDelay(Number(e.target.value))}
              />
              <span>seconds</span>
              <Button size="sm">Apply</Button>
            </div>
          </Field>
        </form>
      </Card>
      <div className="limit-strip">
        <span>
          <strong>1</strong> queued worker
        </span>
        <span>
          <strong>2</strong> Git processes in this service
        </span>
        <span>
          <strong>100</strong> waiting jobs
        </span>
        <span>
          <strong>200</strong> retained outcomes
        </span>
      </div>
      <p className="muted">
        These limits control Delta's competing work, not an OS CPU/RAM cap.
        Separate CLI/TUI processes have their own admission budgets and share
        Git-store mutation locks.
      </p>
      <div className="job-list">
        {jobs.map((job) => (
          <Card className="card job-card" key={job.id}>
            <div>
              <Badge className={'badge badge-job-' + job.state}>
                {job.state}
              </Badge>
              <strong>
                {job.action === 'update' ? 'pull ff-only' : job.action}
              </strong>
              <code>{job.project_id || 'Catalogue'}</code>
              {job.state === 'queued' && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => onCancel(job.id)}
                >
                  Cancel waiting
                </Button>
              )}
            </div>
            <p>
              {job.message ||
                'Waiting for admission and current policy checks.'}
            </p>
            {job.result.before && (
              <div className="commit-transition">
                <code>{job.result.before.slice(0, 10)}</code>
                <span>→</span>
                <code>{job.result.after?.slice(0, 10) || 'unknown'}</code>
                <span className="muted">
                  {job.result.before === job.result.after
                    ? 'Checked-out commit unchanged'
                    : 'Checked-out commit advanced'}
                </span>
              </div>
            )}
            <small>
              {new Date(job.created).toLocaleString()}
              {job.finished
                ? ' · finished ' + new Date(job.finished).toLocaleTimeString()
                : ''}
            </small>
          </Card>
        ))}
      </div>
      {!jobs.length && (
        <div className="empty-state">
          <RefreshCw size={30} />
          <h2>No queued work yet</h2>
          <p>
            Refresh local state, index folders, or review a project's remote
            action to add a job.
          </p>
        </div>
      )}
    </>
  );
}
export function SettingsPage({
  catalogue,
  palette,
  mode,
  onAppearance,
  onError,
}: {
  catalogue: Catalogue;
  palette: string;
  mode: string;
  onAppearance: (palette: string, mode: string) => void;
  onError: (error: string) => void;
}) {
  const [sourceRoot, setSourceRoot] = useState('');
  const [host, setHost] = useState('');
  const [url, setUrl] = useState('');
  const [mappings, setMappings] = useState<Record<string, string>>({});
  useEffect(() => {
    api<{
      source_root: string;
    }>('/source-root')
      .then((data) => setSourceRoot(data.source_root))
      .catch((e) => onError(e.message));
    api<Record<string, string>>('/host-mappings')
      .then(setMappings)
      .catch((e) => onError(e.message));
  }, []);
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Settings</h1>
          <p>Appearance, source link mappings and this device's catalogue.</p>
        </div>
      </div>
      <Card className="card settings-card">
        <h2>Appearance</h2>
        <p className="muted">
          All theme controls live here. Motion follows your system's
          reduced-motion preference.
        </p>
        <div className="form-grid">
          <Field label="Colour theme">
            <NativeSelect
              id="palette"
              value={palette}
              onChange={(e) => onAppearance(e.target.value, mode)}
            >
              <NativeSelectOption value="github">GitHub</NativeSelectOption>
              <NativeSelectOption value="slate">Delta slate</NativeSelectOption>
            </NativeSelect>
          </Field>
          <Field label="Colour mode">
            <NativeSelect
              value={mode}
              onChange={(e) => onAppearance(palette, e.target.value)}
            >
              <NativeSelectOption value="dark">Dark</NativeSelectOption>
              <NativeSelectOption value="light">Light</NativeSelectOption>
              <NativeSelectOption value="system">System</NativeSelectOption>
            </NativeSelect>
          </Field>
        </div>
        <div className="theme-preview">
          <span />
          <span />
          <span />
          <span />
          <span />
          <p>Quiet surfaces. Clear state. One accent.</p>
        </div>
      </Card>
      <Card className="card settings-card">
        <h2>Source library location</h2>
        <p className="muted">
          Default destination for new reference copies. Existing folders and
          copies stay in place.
        </p>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              const result = await api<{
                source_root: string;
              }>('/source-root', 'PUT', {
                path: sourceRoot,
              });
              setSourceRoot(result.source_root);
            } catch (e) {
              onError((e as Error).message);
            }
          }}
        >
          <Field label="Default source-library root">
            <Input
              required
              value={sourceRoot}
              onChange={(e) => setSourceRoot(e.target.value)}
            />
          </Field>
          <Button size="sm">Save source root</Button>
        </form>
      </Card>
      <Card className="card settings-card">
        <h2>Custom forge and SSH aliases</h2>
        <p className="muted">
          Map a remote hostname or SSH alias to its web base, such as
          forge.local → http://forge.local. Git credentials and transport are
          unchanged.
        </p>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              setMappings(
                await api('/host-mappings', 'PUT', {
                  host,
                  base_url: url,
                }),
              );
              setHost('');
              setUrl('');
            } catch (e) {
              onError((e as Error).message);
            }
          }}
        >
          <div className="form-grid">
            <Field label="Remote host / SSH alias">
              <Input
                required
                value={host}
                onChange={(e) => setHost(e.target.value)}
                placeholder="my-forge"
              />
            </Field>
            <Field label="Web base URL">
              <Input
                required
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="http://forge.local"
              />
            </Field>
          </div>
          <Button size="sm">Save mapping</Button>
        </form>
        {Object.entries(mappings).map(([host, url]) => (
          <div className="mapping" key={host}>
            <code>{host}</code>
            <span>→</span>
            <code>{url}</code>
          </div>
        ))}
      </Card>
      <Card className="card settings-card">
        <h2>Device & portable catalogue</h2>
        <p>
          This session runs on <strong>{catalogue.machine}</strong>. Other
          devices are recorded locations and are never scanned by this server.
        </p>
        <p className="muted">
          Portable exports omit sensitive/protected entries, unclassified
          entries, checkout paths and notes. Review remaining source/account
          metadata before sharing.
        </p>
        <Button
          onClick={async () => {
            try {
              download(await api<string>('/export'), 'delta-catalogue.yaml');
            } catch (e) {
              onError((e as Error).message);
            }
          }}
        >
          <Download size={15} />
          Export portable metadata
        </Button>
        <p className="muted">
          Import with the retained CLI:{' '}
          <code>uv run delta catalogue import delta-catalogue.yaml</code>, then
          register each device's own checkout paths.
        </p>
      </Card>
    </>
  );
}
export function DocsPage({
  projects,
  onOpen,
  onError,
}: {
  projects: Project[];
  onOpen: (project: Project, tab: string) => void;
  onError: (error: string) => void;
}) {
  const [prompt, setPrompt] = useState('');
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    api<string>('/setup-prompt')
      .then(setPrompt)
      .catch((e) => onError(e.message));
  }, []);
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Docs & skills</h1>
          <p>
            Read local project documentation and agent instructions. Skills stay
            inactive.
          </p>
        </div>
      </div>
      <Card className="card settings-card">
        <div className="section-title">
          <h2>Your development conventions</h2>
          <Button
            size="sm"
            disabled={!prompt}
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(prompt);
                setCopied(true);
              } catch {
                onError(
                  'Clipboard unavailable; select the prompt text to copy it.',
                );
              }
            }}
          >
            {copied ? 'Copied' : 'Copy setup prompt'}
          </Button>
        </div>
        <details>
          <summary>View reusable setup prompt</summary>
          <pre className="document">{prompt || 'Reading prompt…'}</pre>
        </details>
      </Card>
      <Card className="card doc-projects">
        {projects.map((project) => (
          <div key={project.id}>
            <BookOpen size={16} />
            <strong>{project.name}</strong>
            <Badge className={'badge badge-' + project.category}>
              {project.category}
            </Badge>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => onOpen(project, 'Docs')}
            >
              Docs
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => onOpen(project, 'Skills')}
            >
              Skills
            </Button>
          </div>
        ))}
      </Card>
      {!projects.length && (
        <p className="empty-small">
          Add or index projects to browse their documentation.
        </p>
      )}
    </>
  );
}
