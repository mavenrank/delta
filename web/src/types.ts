export type Category =
  'unclassified' | 'public' | 'reference' | 'local' | 'adopted' | 'sensitive';
export interface Status {
  branch: string;
  health: string;
  detached?: boolean;
  error?: string;
  ahead?: number;
  behind?: number;
  status?: {
    modified: number;
    staged: number;
    untracked: number;
    is_clean: boolean;
  };
}
export interface Checkout {
  machine: string;
  path: string;
  last_fetch: string;
  last_update: string;
  last_error: string;
}
export interface Copy extends Checkout {
  here: boolean;
  present: boolean | null;
  status?: Status;
  inspected: string;
}
export interface Target {
  name: string;
  remote: string;
  url: string;
  account: string;
}
export interface Project {
  id: string;
  name: string;
  category: Category;
  kind: string;
  publication: string;
  sensitive: boolean;
  upstream: string;
  upstream_remote: string;
  branch: string;
  pin: string;
  update: string;
  tags: string[];
  notes: string;
  review: Record<string, boolean>;
  targets: Target[];
  checkouts: Checkout[];
  copies: Copy[];
  protected: boolean;
  duplicate: boolean;
  revision: string;
}
export interface Folder {
  id: string;
  path: string;
  label: string;
  machine: string;
  privacy: string;
  exclude_export: boolean;
  legacy?: boolean;
}
export interface QueueSettings {
  paused: boolean;
  host_delay: number;
  workers: number;
  git_budget: number;
  max_pending: number;
}
export interface Catalogue {
  projects: Project[];
  folders: Folder[];
  machine: string;
  queue: QueueSettings;
  version: string;
  session_label?: string;
}
export interface JobInput {
  action: 'refresh' | 'index' | 'fetch' | 'update' | 'check-remote' | 'clone';
  project_id?: string;
  path?: string;
  remote?: string;
}
export interface Job extends JobInput {
  id: string;
  state: string;
  created: string;
  started: string;
  finished: string;
  message: string;
  result: {
    before?: string;
    after?: string;
    fetched?: boolean;
    message?: string;
  };
}
export interface Ref {
  ref: string;
  name: string;
  tip: string;
  local: boolean;
  cached: boolean;
  tracking: string;
  tracking_tip?: string;
  track: string;
  current: boolean;
  worktree: string;
}
export interface Branch {
  name: string;
  local: Ref | null;
  cached: Ref | null;
  advertised: string | null;
  tip_present: boolean;
  lifecycle: string;
  note: string;
}
export interface Commit {
  hash: string;
  parents: string[];
  subject: string;
  author: string;
  date: string;
  decoration: string;
  web_url: string;
}
export interface Remote {
  name: string;
  direction: string;
  url: string;
  web_url: string;
}
export interface File {
  path: string;
  kind: 'doc' | 'skill';
  size: number;
}
export interface Evidence {
  git?: boolean;
  status?: Status;
  branches?: Branch[];
  remotes?: Remote[];
  history?: Commit[];
  advertisement?: {
    checked: string;
    url: string;
    branches: Record<string, string>;
  };
  selected_remote?: string;
  files?: File[];
  changes?: string;
  diff?: string;
  staged?: string;
  inspected?: string;
  shallow?: boolean;
  partial?: boolean;
  sparse?: boolean;
}
export interface Detail {
  project: Project;
  category: Category;
  revision: string;
  selected_path: string;
  machine: string;
  network_allowed: boolean;
  reason: string;
  evidence: Evidence;
}
