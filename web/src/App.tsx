import { Badge } from '@/components/ui/badge';
import {
  Table,
  TableHeader,
  TableRow,
  TableHead,
  TableBody,
  TableCell,
} from '@/components/ui/table';
import { Checkbox } from '@/components/ui/checkbox';
import { Label } from '@/components/ui/label';
import {
  NativeSelect,
  NativeSelectOption,
} from '@/components/ui/native-select';
import { Input } from '@/components/ui/input';
import {
  Link,
  NavLink,
  Navigate,
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router-dom';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  BookOpen,
  ChevronRight,
  FolderOpen,
  GitBranch,
  LayoutGrid,
  Library,
  ListChecks,
  ListOrdered,
  LockKeyhole,
  Plus,
  RefreshCw,
  Search,
  Settings,
  X,
} from 'lucide-react';
import { api } from './api';
import type {
  Catalogue,
  Category,
  Folder,
  Job,
  JobInput,
  Project,
  QueueSettings,
} from './types';
import { Button } from './components/ui/button';
import { Sheet } from './components/project-sheet';
import { FolderForm, ProjectForm, categories } from './components/forms';
import {
  DocsPage,
  FoldersPage,
  JobsPage,
  SettingsPage,
} from './components/pages';
import ProjectDrawer from './components/ProjectDrawer';
import ActionPlan from './components/ActionPlan';
const nav = [
  {
    id: 'projects',
    label: 'Projects',
    icon: LayoutGrid,
  },
  {
    id: 'sources',
    label: 'Source library',
    icon: Library,
  },
  {
    id: 'review',
    label: 'Publication review',
    icon: ListChecks,
  },
  {
    id: 'local',
    label: 'Local-only',
    icon: LockKeyhole,
  },
  {
    id: 'jobs',
    label: 'Jobs',
    icon: ListOrdered,
  },
  {
    id: 'folders',
    label: 'Folders & rules',
    icon: FolderOpen,
  },
  {
    id: 'docs',
    label: 'Docs & skills',
    icon: BookOpen,
  },
  {
    id: 'settings',
    label: 'Settings',
    icon: Settings,
  },
];
const descriptions: Record<string, string> = {
  projects: 'One catalogue across folders, remotes and computers.',
  sources:
    "Other people's code you want nearby. Fetch history, then update clean copies.",
  review:
    'Adopted projects and intended publication destinations, with an explicit review trail.',
  local:
    'Owned local projects, sensitive work and inherited keep-local folder rules.',
};
function saved(key: string, fallback: string) {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}
export default function App() {
  const { page = 'projects' } = useParams();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [folder, setFolder] = useState('');
  const [duplicates, setDuplicates] = useState(false);
  const [sort, setSort] = useState('name');
  const [limit, setLimit] = useState(100);
  const [selected, setSelected] = useState<Project | null>(null);
  const [initialTab, setInitialTab] = useState('Overview');
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [addProject, setAddProject] = useState(false);
  const [folderForm, setFolderForm] = useState<Folder | undefined>();
  const [addingFolder, setAddingFolder] = useState(false);
  const [action, setAction] = useState<JobInput | null>(null);
  const [palette, setPalette] = useState(saved('delta.palette', 'github'));
  const [mode, setMode] = useState(saved('delta.mode', 'dark'));
  const rowRef = useRef<HTMLElement | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const signatures = useRef(new Map<string, string>());
  const load = useCallback(async () => {
    try {
      const data = await api<Catalogue>('/projects');
      setCatalogue(data);
      setSelected((old) =>
        old ? (data.projects.find((p) => p.id === old.id) ?? null) : null,
      );
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  const loadJobs = useCallback(async () => {
    try {
      const result = await api<{
        jobs: Job[];
        settings: QueueSettings;
      }>('/jobs');
      const changed = result.jobs.some(
        (job) =>
          signatures.current.has(job.id) &&
          signatures.current.get(job.id) !== job.state &&
          !['queued', 'running'].includes(job.state),
      );
      signatures.current = new Map(result.jobs.map((j) => [j.id, j.state]));
      setJobs(result.jobs);
      setCatalogue((old) =>
        old
          ? {
              ...old,
              queue: result.settings,
            }
          : old,
      );
      if (changed) {
        await load();
        setRefreshVersion((v) => v + 1);
      }
    } catch (e) {
      setError((e as Error).message);
    }
  }, [load]);
  useEffect(() => {
    load();
    loadJobs();
  }, [load, loadJobs]);
  const projectParam = params.get('project');
  const tabParam = params.get('tab') || 'Overview';
  useEffect(() => {
    if (!catalogue) return;
    setSelected(
      projectParam
        ? (catalogue.projects.find((p) => p.id === projectParam) ?? null)
        : null,
    );
    setInitialTab(
      [
        'Overview',
        'Branches',
        'History',
        'Changes',
        'Remotes',
        'Docs',
        'Skills',
      ].includes(tabParam)
        ? tabParam
        : 'Overview',
    );
  }, [catalogue, projectParam, tabParam]);
  const pending = jobs.filter((j) =>
    ['queued', 'running'].includes(j.state),
  ).length;
  useEffect(() => {
    if (!pending) return;
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') loadJobs();
    }, 2000);
    const visible = () => {
      if (document.visibilityState === 'visible') loadJobs();
    };
    document.addEventListener('visibilitychange', visible);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', visible);
    };
  }, [pending, loadJobs]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (
        e.key === '/' &&
        !['INPUT', 'TEXTAREA', 'SELECT'].includes(
          (e.target as HTMLElement).tagName,
        ) &&
        !selected
      ) {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, [selected]);
  useEffect(() => {
    const media = matchMedia('(prefers-color-scheme: dark)');
    const apply = () => {
      document.documentElement.dataset.palette = palette;
      document.documentElement.dataset.mode =
        mode === 'system' ? (media.matches ? 'dark' : 'light') : mode;
    };
    apply();
    media.addEventListener('change', apply);
    try {
      localStorage.setItem('delta.palette', palette);
      localStorage.setItem('delta.mode', mode);
    } catch {}
    return () => media.removeEventListener('change', apply);
  }, [palette, mode]);
  const filtered = useMemo(() => {
    const roots = catalogue?.folders ?? [];
    return (catalogue?.projects ?? [])
      .filter(
        (p) =>
          (page === 'sources'
            ? p.category === 'reference'
            : page === 'review'
              ? p.category === 'adopted'
              : page === 'local'
                ? ['local', 'sensitive'].includes(p.category) || p.protected
                : true) &&
          (!category || p.category === category) &&
          (!duplicates || p.duplicate) &&
          (!folder ||
            p.copies.some(
              (c) =>
                c.here &&
                c.path
                  .replaceAll('\\', '/')
                  .toLowerCase()
                  .startsWith(folder.replaceAll('\\', '/').toLowerCase()),
            )) &&
          [
            p.name,
            p.id,
            p.category,
            p.upstream,
            p.notes,
            ...p.tags,
            ...p.copies.map((c) => c.path),
            ...p.targets.map((t) => t.account),
            ...roots
              .filter((r) => p.copies.some((c) => c.path.startsWith(r.path)))
              .map((r) => r.label),
          ]
            .join(' ')
            .toLowerCase()
            .includes(search.toLowerCase()),
      )
      .sort((a, b) =>
        sort === 'category'
          ? a.category.localeCompare(b.category) || a.name.localeCompare(b.name)
          : sort === 'device'
            ? Number(b.copies.some((c) => c.here && c.present)) -
                Number(a.copies.some((c) => c.here && c.present)) ||
              a.name.localeCompare(b.name)
            : a.name.localeCompare(b.name),
      );
  }, [catalogue, page, category, duplicates, folder, search, sort]);
  useEffect(
    () => setLimit(100),
    [page, category, folder, duplicates, search, sort],
  );
  async function changed() {
    await load();
    setRefreshVersion((v) => v + 1);
  }
  async function queued(job: Job) {
    // A fast local job may already be terminal in the submit response.
    signatures.current.set(job.id, 'queued');
    setNotice('Queued ' + job.action + '. View progress in Jobs.');
    await loadJobs();
  }
  async function queueLocal(action: 'refresh' | 'index') {
    try {
      await queued(
        await api<Job>('/jobs', 'POST', {
          action,
        }),
      );
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function queueSettings(values: Partial<QueueSettings>) {
    try {
      const settings = await api<QueueSettings>('/queue', 'PUT', values);
      setCatalogue((old) =>
        old
          ? {
              ...old,
              queue: settings,
            }
          : old,
      );
      await loadJobs();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  const open = (project: Project, tab = 'Overview') => {
    setInitialTab(tab);
    setSelected(project);
    setParams({
      project: project.id,
      tab,
    });
  };
  const closeProject = () => {
    setSelected(null);
    setParams({});
  };
  const cataloguePage = ['projects', 'sources', 'review', 'local'].includes(
    page,
  );
  if (!nav.some((item) => item.id === page))
    return <Navigate to="/projects" replace />;
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Link className="brand" to="/projects">
          <span className="brand-mark">Δ</span>
          <div>
            <strong>delta</strong>
            <small>Project catalogue</small>
          </div>
        </Link>
        <nav aria-label="Main navigation">
          <span className="nav-label">Catalogue</span>
          {nav.map((item, i) => {
            const Icon = item.icon;
            const count =
              item.id === 'projects'
                ? catalogue?.projects.length
                : item.id === 'sources'
                  ? catalogue?.projects.filter(
                      (p) => p.category === 'reference',
                    ).length
                  : item.id === 'review'
                    ? catalogue?.projects.filter(
                        (p) => p.category === 'adopted',
                      ).length
                    : item.id === 'local'
                      ? catalogue?.projects.filter(
                          (p) =>
                            ['local', 'sensitive'].includes(p.category) ||
                            p.protected,
                        ).length
                      : item.id === 'jobs'
                        ? pending
                        : undefined;
            return (
              <div key={item.id}>
                {i === 4 && <span className="nav-label">Manage</span>}
                <NavLink
                  aria-label={item.label}
                  to={'/' + item.id}
                  className={page === item.id ? 'nav-item active' : 'nav-item'}
                  aria-current={page === item.id ? 'page' : undefined}
                >
                  <Icon size={18} />
                  <span>{item.label}</span>
                  {count !== undefined && <small>{count}</small>}
                </NavLink>
              </div>
            );
          })}
        </nav>
        <div className="device-status">
          <span className="status-dot dot-success" />
          <div>
            {catalogue?.machine || 'This device'}
            <small>Local session</small>
          </div>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="search-box">
            <Search size={17} />
            <Input
              ref={searchRef}
              aria-label="Search projects"
              placeholder="Search projects, paths, tags…"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                if (!cataloguePage) navigate('/projects');
              }}
            />
            <kbd>/</kbd>
          </div>
          <span className="session-label">
            <LockKeyhole size={13} />
            {catalogue?.session_label || 'On this device'}
          </span>
        </header>
        <main id="content">
          {error && (
            <div className="feedback error" role="alert">
              <span>{error}</span>
              <Button
                size="icon"
                variant="ghost"
                aria-label="Dismiss error"
                onClick={() => setError('')}
              >
                <X size={16} />
              </Button>
            </div>
          )}
          {notice && (
            <div className="feedback" role="status">
              <span>{notice}</span>
              <Button
                size="icon"
                variant="ghost"
                aria-label="Dismiss message"
                onClick={() => setNotice('')}
              >
                <X size={16} />
              </Button>
            </div>
          )}
          {!catalogue && (
            <div className="empty-state">
              <RefreshCw size={24} />
              <h2>
                {error ? 'Could not open Delta' : 'Opening local catalogue…'}
              </h2>
              <Button
                onClick={() => {
                  setError('');
                  load();
                  loadJobs();
                }}
              >
                Retry connection
              </Button>
            </div>
          )}
          {catalogue && cataloguePage && (
            <>
              <div className="page-heading">
                <div>
                  <h1>{nav.find((n) => n.id === page)?.label}</h1>
                  <p>{descriptions[page]}</p>
                </div>
                <div className="action-bar">
                  <Button onClick={() => queueLocal('refresh')}>
                    <RefreshCw size={15} />
                    Refresh local
                  </Button>
                  <Button variant="default" onClick={() => setAddProject(true)}>
                    <Plus size={16} />
                    {page === 'sources' ? 'Add source' : 'Add project'}
                  </Button>
                </div>
              </div>
              <div className="filters">
                <NativeSelect
                  aria-label="Filter category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                >
                  <NativeSelectOption value="">
                    All categories
                  </NativeSelectOption>
                  {categories.map((c) => (
                    <NativeSelectOption key={c}>{c}</NativeSelectOption>
                  ))}
                </NativeSelect>
                <NativeSelect
                  aria-label="Filter folder"
                  value={folder}
                  onChange={(e) => setFolder(e.target.value)}
                >
                  <NativeSelectOption value="">All folders</NativeSelectOption>
                  {catalogue.folders
                    .filter((f) => f.machine === catalogue.machine)
                    .map((f) => (
                      <NativeSelectOption key={f.path} value={f.path}>
                        {f.label || f.path}
                      </NativeSelectOption>
                    ))}
                </NativeSelect>
                <NativeSelect
                  aria-label="Sort projects"
                  value={sort}
                  onChange={(e) => setSort(e.target.value)}
                >
                  <NativeSelectOption value="name">Name</NativeSelectOption>
                  <NativeSelectOption value="category">
                    Category
                  </NativeSelectOption>
                  <NativeSelectOption value="device">
                    On this device first
                  </NativeSelectOption>
                </NativeSelect>
                <Label className="check duplicate-filter">
                  <Checkbox
                    checked={duplicates}
                    onCheckedChange={(e) => setDuplicates(e === true)}
                  />
                  Duplicate candidates
                </Label>
              </div>
              {filtered.length ? (
                <div className="table-scroll catalogue-table">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Project</TableHead>
                        <TableHead>Branch / state</TableHead>
                        <TableHead>Availability</TableHead>
                        <TableHead>Origin</TableHead>
                        <TableHead aria-label="Open details" />
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {filtered.slice(0, limit).map((project) => {
                        const copy =
                          project.copies.find((c) => c.here && c.present) ??
                          project.copies.find((c) => c.here);
                        const root = catalogue.folders.find(
                          (r) =>
                            r.machine === catalogue.machine &&
                            copy?.path
                              .replaceAll('\\', '/')
                              .toLowerCase()
                              .startsWith(
                                r.path.replaceAll('\\', '/').toLowerCase(),
                              ),
                        );
                        return (
                          <TableRow key={project.id}>
                            <TableCell>
                              <Button
                                variant="ghost"
                                className="project-open"
                                onClick={(e) => {
                                  rowRef.current = e.currentTarget;
                                  open(project);
                                }}
                              >
                                <GitBranch size={17} />
                                <span>
                                  <strong>{project.name}</strong>
                                  <small>
                                    <Badge
                                      className={
                                        'badge badge-' + project.category
                                      }
                                    >
                                      {project.category}
                                    </Badge>
                                    {root?.label || ''}
                                    {project.protected && (
                                      <LockKeyhole size={12} />
                                    )}
                                  </small>
                                </span>
                              </Button>
                            </TableCell>
                            <TableCell>
                              <code>{copy?.status?.branch ?? '—'}</code>
                              <small>
                                {copy?.status?.health ??
                                  (copy?.present
                                    ? 'Not inspected'
                                    : 'No local copy')}
                                {copy?.status?.status &&
                                !copy.status.status.is_clean
                                  ? ' · ' +
                                    (copy.status.status.modified +
                                      copy.status.status.staged +
                                      copy.status.status.untracked) +
                                    ' changes'
                                  : ''}
                              </small>
                            </TableCell>
                            <TableCell>
                              <span className="availability">
                                <span
                                  className={
                                    'status-dot ' +
                                    (copy?.present ? 'dot-success' : '')
                                  }
                                />
                                {copy?.present
                                  ? 'On this device'
                                  : copy
                                    ? 'Folder missing'
                                    : project.copies.length
                                      ? 'Other device'
                                      : 'Not downloaded'}
                              </span>
                              <small>
                                {project.copies.length} registered{' '}
                                {project.copies.length === 1
                                  ? 'copy'
                                  : 'copies'}
                              </small>
                            </TableCell>
                            <TableCell>
                              <span>
                                {project.upstream
                                  ? hostLabel(project.upstream)
                                  : 'Local'}
                              </span>
                              {project.duplicate && (
                                <small>Duplicate candidate</small>
                              )}
                            </TableCell>
                            <TableCell>
                              <ChevronRight size={15} className="muted" />
                            </TableCell>
                          </TableRow>
                        );
                      })}
                    </TableBody>
                  </Table>
                </div>
              ) : (
                <div className="empty-state">
                  <FolderOpen size={34} />
                  <h2>
                    {catalogue.projects.length
                      ? 'No matching projects'
                      : 'Bring your projects into view'}
                  </h2>
                  <p>
                    {catalogue.projects.length
                      ? 'Try another category, folder or search.'
                      : 'Add existing folders, then index them in place. Every new entry starts unclassified.'}
                  </p>
                  {!catalogue.projects.length && (
                    <Button
                      variant="default"
                      onClick={() => navigate('/folders')}
                    >
                      Set up folders
                    </Button>
                  )}
                </div>
              )}
              <div className="table-footer">
                <span>{filtered.length} projects · local cached state</span>
                {filtered.length > limit && (
                  <Button size="sm" onClick={() => setLimit((v) => v + 100)}>
                    Show 100 more
                  </Button>
                )}
              </div>
              <p className="muted">
                Matching upstreams are duplicate candidates. Files and histories
                are never merged automatically.
              </p>
            </>
          )}
          {catalogue && page === 'folders' && (
            <FoldersPage
              catalogue={catalogue}
              onEdit={(folder) => {
                setFolderForm(folder);
                setAddingFolder(true);
              }}
              onIndex={() =>
                setAction({
                  action: 'index',
                })
              }
            />
          )}
          {catalogue && page === 'jobs' && (
            <JobsPage
              jobs={jobs}
              settings={catalogue.queue}
              onSettings={queueSettings}
              onCancel={async (id) => {
                try {
                  await api('/jobs/' + id, 'DELETE');
                  await loadJobs();
                } catch (e) {
                  setError((e as Error).message);
                }
              }}
            />
          )}
          {catalogue && page === 'settings' && (
            <SettingsPage
              catalogue={catalogue}
              palette={palette}
              mode={mode}
              onAppearance={(palette, mode) => {
                setPalette(palette);
                setMode(mode);
              }}
              onError={setError}
            />
          )}
          {catalogue && page === 'docs' && (
            <DocsPage
              projects={catalogue.projects}
              onOpen={open}
              onError={setError}
            />
          )}
        </main>
        <footer className="queue-footer">
          <span
            className={
              'status-dot ' + (!catalogue?.queue.paused ? 'dot-success' : '')
            }
          />
          <Link to="/jobs">
            {pending
              ? pending + ' active / waiting'
              : catalogue?.queue.paused
                ? 'Queue paused'
                : 'Queue idle'}
          </Link>
          <span>1 worker · {catalogue?.queue.host_delay ?? 5}s host delay</span>
          <Button
            size="sm"
            variant="ghost"
            onClick={() =>
              queueSettings({
                paused: !catalogue?.queue.paused,
              })
            }
          >
            {catalogue?.queue.paused ? 'Resume' : 'Pause queue'}
          </Button>
          <small>v{catalogue?.version ?? '—'}</small>
        </footer>
      </div>
      <ProjectDrawer
        project={selected}
        onClose={closeProject}
        onTabChange={(tab) => {
          if (selected)
            setParams(
              {
                project: selected.id,
                tab,
              },
              {
                replace: true,
              },
            );
        }}
        onAction={setAction}
        onChanged={changed}
        refreshVersion={refreshVersion}
        initialTab={initialTab}
        focusRef={rowRef}
      />
      <Sheet
        open={addProject}
        onClose={() => setAddProject(false)}
        title={page === 'sources' ? 'Add source' : 'Add project'}
        description="Register metadata or an existing checkout. Nothing is published."
      >
        <ProjectForm
          initialCategory={page === 'sources' ? 'reference' : 'unclassified'}
          onSaved={() => {
            setAddProject(false);
            changed();
          }}
        />
      </Sheet>
      <Sheet
        open={addingFolder}
        onClose={() => setAddingFolder(false)}
        title={folderForm ? 'Folder privacy rule' : 'Add folder'}
        description="Device-local discovery and inherited restrictions."
      >
        <FolderForm
          key={folderForm?.id || folderForm?.path || 'new'}
          folder={folderForm}
          onSaved={() => {
            setAddingFolder(false);
            changed();
          }}
        />
      </Sheet>
      <ActionPlan
        input={action}
        onClose={() => setAction(null)}
        onQueued={queued}
      />
    </div>
  );
}
function hostLabel(url: string) {
  try {
    const host = new URL(url).hostname;
    if (host === 'github.com') return 'GitHub';
    if (host === 'codeberg.org') return 'Codeberg';
    return host || 'Remote';
  } catch {
    return url.includes('@') ? url.split('@')[1].split(':')[0] : 'Local source';
  }
}
