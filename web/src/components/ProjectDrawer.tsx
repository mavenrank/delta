import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { Card } from '@/components/ui/card';
import {
  Table,
  TableHeader,
  TableRow,
  TableHead,
  TableBody,
  TableCell,
} from '@/components/ui/table';
import {
  NativeSelect,
  NativeSelectOption,
} from '@/components/ui/native-select';
import { Badge } from '@/components/ui/badge';
import { Alert } from '@/components/ui/alert';
import { useEffect, useState, type RefObject } from 'react';
import {
  Download,
  GitBranch,
  GitPullRequestArrow,
  RefreshCw,
  ExternalLink,
  FileText,
  LockKeyhole,
  SlidersHorizontal,
} from 'lucide-react';
import { api, query } from '../api';
import type { Branch, Detail, JobInput, Project } from '../types';
import { Button } from './ui/button';
import { Sheet } from './project-sheet';
import { Tabs, TabsContent, TabsList, TabsTrigger } from './ui/tabs';
import { Field, ProjectForm } from './forms';
import History from './History';
const tabs = [
  'Overview',
  'Branches',
  'History',
  'Changes',
  'Remotes',
  'Docs',
  'Skills',
];
export default function ProjectDrawer({
  project,
  onClose,
  onAction,
  onChanged,
  refreshVersion,
  onTabChange,
  initialTab = 'Overview',
  focusRef,
}: {
  project: Project | null;
  onClose: () => void;
  onAction: (input: JobInput) => void;
  onChanged: () => void;
  refreshVersion: number;
  onTabChange: (tab: string) => void;
  initialTab?: string;
  focusRef: RefObject<HTMLElement | null>;
}) {
  const [path, setPath] = useState('');
  const [remote, setRemote] = useState('');
  const [tab, setTab] = useState(initialTab);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [edit, setEdit] = useState(false);
  const [locationForm, setLocationForm] = useState(false);
  const [note, setNote] = useState<Branch | null>(null);
  const [file, setFile] = useState<{
    path: string;
    content: string;
  } | null>(null);
  useEffect(() => {
    setPath(project?.copies.find((c) => c.here)?.path ?? '');
    setRemote(project?.upstream_remote ?? '');
    setTab(initialTab);
    setDetail(null);
    setFile(null);
    setError('');
  }, [project?.id]);
  useEffect(() => setTab(initialTab), [initialTab]);
  useEffect(() => {
    if (!project) return;
    const controller = new AbortController();
    setBusy(true);
    setError('');
    api<Detail>(
      '/projects/' +
        project.id +
        query({
          path,
          remote,
        }),
      'GET',
      undefined,
      controller.signal,
    )
      .then(setDetail)
      .catch((e) => {
        if (e.name !== 'AbortError') setError(e.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setBusy(false);
      });
    return () => controller.abort();
  }, [project?.id, path, remote, refreshVersion]);
  const e = detail?.evidence ?? {};
  const current = detail?.project ?? project;
  const network = !!detail?.network_allowed;
  const git = e.git === true;
  const selectedFetch = (e.remotes ?? []).some(
    (r) => r.name === current?.upstream_remote && r.direction === 'fetch',
  );
  const listedRemote = (e.remotes ?? []).some(
    (r) => r.name === remote && r.direction === 'fetch',
  );
  function action(action: JobInput['action']) {
    if (project)
      onAction({
        action,
        project_id: project.id,
        path: action === 'clone' ? '' : path,
        remote: action === 'check-remote' ? remote : undefined,
      });
  }
  async function readFile(relative: string) {
    if (!project) return;
    try {
      setFile({
        path: relative,
        content: 'Reading…',
      });
      const result = await api<{
        content: string;
      }>(
        '/projects/' +
          project.id +
          '/file' +
          query({
            path,
            relative,
          }),
      );
      setFile({
        path: relative,
        content: result.content,
      });
    } catch (error) {
      setFile({
        path: relative,
        content: (error as Error).message,
      });
    }
  }
  return (
    <>
      <Sheet
        open={!!project}
        onClose={onClose}
        title={project?.name ?? 'Project'}
        description={path || 'No checkout registered on this device'}
        focusRef={focusRef}
        wide
      >
        {e.status?.error && (
          <Alert className="error" role="alert">
            {e.status.error}
          </Alert>
        )}
        {error && (
          <Alert className="error" role="alert">
            {error}
          </Alert>
        )}
        {current && (
          <>
            <div className="drawer-controls">
              <div className="drawer-meta">
                <Badge
                  className={
                    'badge badge-' + (detail?.category ?? project?.category)
                  }
                >
                  {detail?.category ?? project?.category}
                </Badge>
                <span>{current.publication}</span>
                {busy && (
                  <span className="muted" role="status">
                    Reading local state…
                  </span>
                )}
                <Button
                  size="icon"
                  variant="ghost"
                  aria-label="Edit project metadata"
                  onClick={() => setEdit(true)}
                >
                  <SlidersHorizontal size={16} />
                </Button>
              </div>
              {(project?.copies.filter((c) => c.here).length ?? 0) > 1 && (
                <Field label="Checkout on this device">
                  <NativeSelect
                    value={path}
                    onChange={(event) => {
                      setPath(event.target.value);
                      setFile(null);
                    }}
                  >
                    {project?.copies
                      .filter((c) => c.here)
                      .map((c) => (
                        <NativeSelectOption key={c.path} value={c.path}>
                          {c.path}
                        </NativeSelectOption>
                      ))}
                  </NativeSelect>
                </Field>
              )}
              <Alert className={'notice ' + (!network ? 'notice-private' : '')}>
                <GitBranch size={16} />
                <span>
                  {network
                    ? 'Remote actions use the selected upstream and are queued.'
                    : detail?.reason || 'Reading project policy…'}
                </span>
              </Alert>
              <div className="action-bar">
                <Button
                  size="sm"
                  disabled={!path || busy}
                  onClick={() => action('refresh')}
                >
                  <RefreshCw size={14} />
                  Refresh local
                </Button>
                <Button
                  size="sm"
                  disabled={!network || !git || !selectedFetch || busy}
                  onClick={() => action('fetch')}
                >
                  <Download size={14} />
                  Fetch
                </Button>
                <Button
                  size="sm"
                  disabled={
                    !network || !git || current.kind !== 'reference' || busy
                  }
                  onClick={() => action('update')}
                >
                  <GitPullRequestArrow size={14} />
                  Pull ff-only
                </Button>
                {!git && current.kind === 'reference' && (
                  <Button
                    size="sm"
                    disabled={!network || busy}
                    onClick={() => action('clone')}
                  >
                    <Download size={14} />
                    Download source
                  </Button>
                )}
              </div>
            </div>
            <Tabs
              value={tab}
              onValueChange={(value) => {
                setTab(value);
                setFile(null);
                onTabChange(value);
              }}
              className="drawer-tabs"
            >
              <TabsList
                variant="line"
                className="tabs-list"
                aria-label="Project detail sections"
              >
                {tabs.map((t) => (
                  <TabsTrigger key={t} value={t} className="tab-trigger">
                    {t}
                  </TabsTrigger>
                ))}
              </TabsList>
              <div className="drawer-body">
                <TabsContent value="Overview">
                  <div className="section-title">
                    <h3>This project</h3>
                    <span className="muted">
                      {e.inspected
                        ? 'Local inspection ' +
                          new Date(e.inspected).toLocaleTimeString()
                        : ''}
                    </span>
                  </div>
                  <div className="facts">
                    <div>
                      <span>Branch / state</span>
                      <strong>
                        <code>
                          {e.status?.detached
                            ? 'Detached HEAD'
                            : (e.status?.branch ?? 'No local Git copy')}
                        </code>{' '}
                        · {e.status?.health ?? 'unavailable'}
                      </strong>
                    </div>
                    <div>
                      <span>Selected upstream</span>
                      <strong>{current.upstream_remote}</strong>
                    </div>
                    <div>
                      <span>Pin</span>
                      <strong>{current.pin || 'None'}</strong>
                    </div>
                    <div>
                      <span>Source update</span>
                      <strong>{current.update}</strong>
                    </div>
                  </div>
                  <div className="section-title">
                    <h3>Device locations</h3>
                    <Button size="sm" onClick={() => setLocationForm(true)}>
                      Register copy
                    </Button>
                  </div>
                  <div className="location-list">
                    {project?.copies.length ? (
                      project.copies.map((c) => (
                        <div key={c.machine + c.path}>
                          <div>
                            <strong>{c.machine}</strong>
                            <Badge className="badge">
                              {c.here
                                ? c.present
                                  ? 'On this device'
                                  : 'Folder missing'
                                : 'Other device · not probed'}
                            </Badge>
                          </div>
                          <code>{c.path}</code>
                          <small>
                            {c.last_fetch
                              ? 'Last fetch ' +
                                new Date(c.last_fetch).toLocaleString()
                              : 'No fetch recorded by Delta'}
                          </small>
                        </div>
                      ))
                    ) : (
                      <p className="muted">
                        This source is catalogued but has no registered
                        checkout.
                      </p>
                    )}
                  </div>
                  {(e.shallow || e.partial || e.sparse) && (
                    <Alert className="notice">
                      {[
                        e.shallow && 'Shallow history',
                        e.partial && 'Partial clone',
                        e.sparse && 'Sparse checkout',
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                      . A present tip does not prove all ancestors, blobs or
                      files are available.
                    </Alert>
                  )}
                  {current.tags.length > 0 && (
                    <div className="tag-list">
                      {current.tags.map((tag) => (
                        <Badge className="badge" key={tag}>
                          {tag}
                        </Badge>
                      ))}
                    </div>
                  )}
                  {current.notes && (
                    <>
                      <h3>Local notes</h3>
                      <p className="literal">{current.notes}</p>
                    </>
                  )}
                  {current.kind === 'adopted' && (
                    <>
                      <h3>Publication review</h3>
                      <div className="review-list">
                        {Object.entries(current.review).map(
                          ([checkpoint, done]) => (
                            <div key={checkpoint}>
                              <span
                                className={
                                  'status-dot ' + (done ? 'dot-success' : '')
                                }
                              />
                              {checkpoint}
                              <span>{done ? 'Reviewed' : 'Pending'}</span>
                            </div>
                          ),
                        )}
                      </div>
                      <p className="muted">
                        Edit metadata to record review and intended account
                        destinations. Publishing remains a reviewed manual
                        operation in the CLI.
                      </p>
                    </>
                  )}
                </TabsContent>
                <TabsContent value="Branches">
                  <div className="section-title">
                    <h3>Branch availability</h3>
                    <Button
                      size="sm"
                      disabled={!network || !git || !listedRemote || busy}
                      onClick={() => action('check-remote')}
                    >
                      Check remote
                    </Button>
                  </div>
                  <Field label="Remote evidence">
                    <NativeSelect
                      value={remote}
                      onChange={(event) => setRemote(event.target.value)}
                    >
                      {Array.from(
                        new Set([
                          remote,
                          ...(e.remotes ?? [])
                            .filter((r) => r.direction === 'fetch')
                            .map((r) => r.name),
                        ]),
                      ).map((name) => (
                        <NativeSelectOption key={name}>
                          {name}
                        </NativeSelectOption>
                      ))}
                    </NativeSelect>
                  </Field>
                  <p className="muted">
                    {e.advertisement?.checked
                      ? 'Advertised ' +
                        new Date(e.advertisement.checked).toLocaleString() +
                        ' · may have changed'
                      : 'Remote branches unknown until an explicit check.'}{' '}
                    Cached refs can be stale. Absence from a listing does not
                    prove deletion.
                  </p>
                  <div className="table-scroll">
                    <Table className="branch-table">
                      <TableHeader>
                        <TableRow>
                          <TableHead>Branch</TableHead>
                          <TableHead>Local ref</TableHead>
                          <TableHead>Cached remote ref</TableHead>
                          <TableHead>Advertised tip</TableHead>
                          <TableHead>Lifecycle</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {(e.branches ?? []).map((branch) => (
                          <TableRow key={branch.name}>
                            <TableCell>
                              <code>{branch.name}</code>
                              {branch.local?.current && (
                                <small>Current checkout</small>
                              )}
                              {branch.local?.worktree &&
                                !branch.local.current && (
                                  <small title={branch.local.worktree}>
                                    Other worktree
                                  </small>
                                )}
                            </TableCell>
                            <TableCell>
                              {branch.local ? (
                                <>
                                  <code>{branch.local.tip.slice(0, 8)}</code>
                                  <small>
                                    {branch.local.track ||
                                      (branch.local.tracking_tip &&
                                      branch.local.tip ===
                                        branch.local.tracking_tip
                                        ? 'Up to date (cached)'
                                        : 'Comparison unknown')}
                                    {branch.local.tracking && (
                                      <span className="comparison-base">
                                        {branch.local.tracking} ·{' '}
                                        {branch.local.tracking_tip?.slice(
                                          0,
                                          8,
                                        ) || 'tip unavailable'}
                                      </span>
                                    )}
                                  </small>
                                </>
                              ) : (
                                'Absent'
                              )}
                            </TableCell>
                            <TableCell>
                              {branch.cached ? (
                                <>
                                  <code>{branch.cached.tip.slice(0, 8)}</code>
                                  <small>{branch.cached.ref}</small>
                                </>
                              ) : (
                                'Absent'
                              )}
                            </TableCell>
                            <TableCell>
                              {branch.advertised ? (
                                <>
                                  <code>{branch.advertised.slice(0, 8)}</code>
                                  <small>
                                    {branch.tip_present
                                      ? 'Commit object available'
                                      : 'Commit object not fetched'}
                                  </small>
                                </>
                              ) : (
                                'Unknown / not listed'
                              )}
                            </TableCell>
                            <TableCell>
                              <Button
                                variant="ghost"
                                size="sm"
                                disabled={!branch.local}
                                onClick={() => setNote(branch)}
                              >
                                {branch.lifecycle === 'not-set'
                                  ? 'Not labelled'
                                  : branch.lifecycle}
                              </Button>
                              {branch.note && (
                                <small title={branch.note}>{branch.note}</small>
                              )}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                  {!e.branches?.length && (
                    <p className="empty-small">
                      No locally known branches in this copy.
                    </p>
                  )}
                  <p className="muted">
                    A missing local ref does not mean its history is missing.
                    Deprecated labels retain branches; Delta does not delete
                    them.
                  </p>
                </TabsContent>
                <TabsContent value="History">
                  <h3>Commit history</h3>
                  <History commits={e.history ?? []} />
                </TabsContent>
                <TabsContent value="Changes">
                  <h3>Working copy</h3>
                  <pre className="document">
                    {e.changes || 'No local changes reported.'}
                  </pre>
                  <h3>Unstaged diff</h3>
                  <pre className="document">
                    {e.diff || 'No unstaged diff.'}
                  </pre>
                  <h3>Staged diff</h3>
                  <pre className="document">
                    {e.staged || 'No staged diff.'}
                  </pre>
                  <p className="muted">
                    Diff previews stop at 400 lines each. External diff tools
                    and text converters are disabled.
                  </p>
                </TabsContent>
                <TabsContent value="Remotes">
                  <h3>Remote endpoints</h3>
                  <p className="muted">
                    GitHub, Codeberg and custom Forgejo hosts use native Git.
                    Credentials stay in your Git/SSH configuration.
                  </p>
                  <div className="remote-list">
                    {(e.remotes ?? []).map((r, i) => (
                      <div key={i}>
                        <div>
                          <strong>{r.name}</strong>
                          <Badge className="badge">{r.direction}</Badge>
                          {r.web_url && (
                            <a
                              href={r.web_url}
                              target="_blank"
                              rel="noreferrer"
                              aria-label={'Open ' + r.name + ' source'}
                            >
                              <ExternalLink size={15} />
                            </a>
                          )}
                        </div>
                        <code>{r.url}</code>
                      </div>
                    ))}
                  </div>
                  <h3>Intended publication destinations</h3>
                  {current.targets.length ? (
                    current.targets.map((target) => (
                      <Card className="card" key={target.name}>
                        <strong>
                          {target.name} · {target.account}
                        </strong>
                        <p>
                          <code>
                            {target.remote}: {target.url}
                          </code>
                        </p>
                      </Card>
                    ))
                  ) : (
                    <p className="muted">
                      No publication destinations recorded.
                    </p>
                  )}
                </TabsContent>
                {['Docs', 'Skills'].map((kind) => (
                  <TabsContent value={kind} key={kind}>
                    <h3>
                      {kind === 'Docs' ? 'Documentation' : 'Agent skills'}
                    </h3>
                    <p className="muted">
                      {kind === 'Skills'
                        ? 'Browse only. Skills are never installed or executed.'
                        : 'Literal text previews. External images and scripts stay inactive.'}
                    </p>
                    <div className="file-list">
                      {(e.files ?? [])
                        .filter(
                          (f) => f.kind === (kind === 'Docs' ? 'doc' : 'skill'),
                        )
                        .map((f) => (
                          <Button
                            key={f.path}
                            variant="ghost"
                            onClick={() => readFile(f.path)}
                          >
                            <FileText size={16} />
                            <span>
                              {f.path}
                              <small>{Math.ceil(f.size / 1024)} KiB</small>
                            </span>
                          </Button>
                        ))}
                    </div>
                    {file && (
                      <>
                        <div className="section-title">
                          <strong>{file.path}</strong>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setFile(null)}
                          >
                            Close preview
                          </Button>
                        </div>
                        <pre className="document">{file.content}</pre>
                      </>
                    )}
                    {!(e.files ?? []).some(
                      (f) => f.kind === (kind === 'Docs' ? 'doc' : 'skill'),
                    ) && (
                      <p className="empty-small">
                        No approved {kind.toLowerCase()} found in this checkout.
                      </p>
                    )}
                  </TabsContent>
                ))}
              </div>
            </Tabs>
          </>
        )}
      </Sheet>
      <Sheet
        open={edit && !!current}
        onClose={() => setEdit(false)}
        title="Project metadata"
        description="Explicit ownership, review and local policy."
      >
        {current && (
          <ProjectForm
            key={current.id + detail?.revision}
            project={{
              ...current,
              category: detail?.category ?? project!.category,
              revision: detail?.revision ?? project!.revision,
            }}
            onSaved={() => {
              setEdit(false);
              onChanged();
            }}
          />
        )}
      </Sheet>
      <Sheet
        open={locationForm}
        onClose={() => setLocationForm(false)}
        title="Register another copy"
        description="Save an existing location. No files are moved or cloned."
      >
        {project && (
          <LocationForm
            save={async (path, machine) => {
              await api('/projects/' + project.id + '/locations', 'POST', {
                path,
                machine,
              });
              setLocationForm(false);
              onChanged();
            }}
          />
        )}
      </Sheet>
      <Sheet
        open={!!note}
        onClose={() => setNote(null)}
        title={'Branch label · ' + (note?.name ?? '')}
        description="Device-local metadata. Saving never renames or deletes a Git branch."
      >
        {note && project && (
          <BranchForm
            branch={note}
            save={async (lifecycle, text) => {
              await api('/projects/' + project.id + '/branch', 'PUT', {
                path,
                name: note.name,
                lifecycle,
                note: text,
              });
              setNote(null);
              onChanged();
            }}
          />
        )}
      </Sheet>
    </>
  );
}
function BranchForm({
  branch,
  save,
}: {
  branch: Branch;
  save: (lifecycle: string, note: string) => Promise<void>;
}) {
  const [lifecycle, setLifecycle] = useState(branch.lifecycle);
  const [note, setNote] = useState(branch.note);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  return (
    <form
      className="form-scroll"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          await save(lifecycle, note);
        } catch (e) {
          setError((e as Error).message);
        } finally {
          setBusy(false);
        }
      }}
    >
      <Field label="Lifecycle">
        <NativeSelect
          value={lifecycle}
          onChange={(e) => setLifecycle(e.target.value)}
        >
          {['not-set', 'active', 'deprecated'].map((v) => (
            <NativeSelectOption key={v}>{v}</NativeSelectOption>
          ))}
        </NativeSelect>
      </Field>
      <Field label="Retention note">
        <Textarea
          rows={5}
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </Field>
      <p className="muted">
        Age never changes this label automatically. Git history stays intact.
      </p>
      {error && (
        <Alert className="error" role="alert">
          {error}
        </Alert>
      )}
      <Button variant="default" disabled={busy}>
        {busy ? 'Saving…' : 'Save label'}
      </Button>
    </form>
  );
}
function LocationForm({
  save,
}: {
  save: (path: string, machine: string) => Promise<void>;
}) {
  const [path, setPath] = useState('');
  const [machine, setMachine] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  return (
    <form
      className="form-scroll"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          await save(path, machine);
        } catch (e) {
          setError((e as Error).message);
        } finally {
          setBusy(false);
        }
      }}
    >
      <Field label="Absolute checkout path">
        <Input
          required
          value={path}
          onChange={(e) => setPath(e.target.value)}
        />
      </Field>
      <Field
        label="Device name"
        hint="Blank means this device. Other devices are recorded without probing their paths."
      >
        <Input value={machine} onChange={(e) => setMachine(e.target.value)} />
      </Field>
      {error && (
        <Alert className="error" role="alert">
          {error}
        </Alert>
      )}
      <Button variant="default" disabled={busy}>
        {busy ? 'Saving\u2026' : 'Register copy'}
      </Button>
    </form>
  );
}
