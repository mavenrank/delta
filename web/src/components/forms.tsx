import { Alert } from '@/components/ui/alert';
import { Textarea } from '@/components/ui/textarea';
import { Checkbox } from '@/components/ui/checkbox';
import {
  NativeSelect,
  NativeSelectOption,
} from '@/components/ui/native-select';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  cloneElement,
  isValidElement,
  useId,
  useState,
  type FormEvent,
  type ReactElement,
  type ReactNode,
} from 'react';
import { Button } from './ui/button';
import { api } from '../api';
import type { Category, Folder, Project, Target } from '../types';
export function Field({
  label,
  children,
  hint,
}: {
  label: string;
  children: ReactNode;
  hint?: string;
}) {
  const generatedId = useId();
  const control = isValidElement(children)
    ? (children as ReactElement<{
        id?: string;
        'aria-describedby'?: string;
        'aria-labelledby'?: string;
        role?: string;
      }>)
    : null;
  const id = control?.props.id ?? generatedId;
  const group = control?.type === 'div';
  const hintId = id + '-hint';
  return (
    <div className="field">
      <Label id={id + '-label'} htmlFor={group ? undefined : id}>
        {label}
      </Label>
      {control
        ? cloneElement(control, {
            id,
            'aria-describedby':
              [control.props['aria-describedby'], hint ? hintId : undefined]
                .filter(Boolean)
                .join(' ') || undefined,
            ...(group
              ? { role: 'group', 'aria-labelledby': id + '-label' }
              : {}),
          })
        : children}
      {hint && <small id={hintId}>{hint}</small>}
    </div>
  );
}
export const categories: Category[] = [
  'unclassified',
  'public',
  'reference',
  'local',
  'adopted',
  'sensitive',
];
const presets: Record<Category, string> = {
  unclassified: 'local',
  public: 'planned',
  reference: 'local',
  local: 'local',
  adopted: 'review',
  sensitive: 'local',
};
export function ProjectForm({
  project,
  initialCategory = 'unclassified',
  onSaved,
}: {
  project?: Project;
  initialCategory?: Category;
  onSaved: () => void;
}) {
  const [name, setName] = useState(project?.name ?? '');
  const [category, setCategory] = useState<Category>(
    project?.category ?? initialCategory,
  );
  const [path, setPath] = useState('');
  const [machine, setMachine] = useState('');
  const [upstream, setUpstream] = useState(project?.upstream ?? '');
  const [remote, setRemote] = useState(project?.upstream_remote ?? 'origin');
  const [branch, setBranch] = useState(project?.branch ?? '');
  const [pin, setPin] = useState(project?.pin ?? '');
  const [publication, setPublication] = useState(
    project?.publication ?? presets[initialCategory],
  );
  const [update, setUpdate] = useState(project?.update ?? 'manual');
  const [tags, setTags] = useState(project?.tags.join(', ') ?? '');
  const [notes, setNotes] = useState(project?.notes ?? '');
  const [review, setReview] = useState(project?.review ?? {});
  const [targets, setTargets] = useState<Target[]>(project?.targets ?? []);
  const [declassify, setDeclassify] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const common = {
        name,
        category,
        upstream,
        notes,
        tags: tags
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
      };
      await api(
        project ? '/projects/' + project.id : '/projects',
        project ? 'PUT' : 'POST',
        project
          ? {
              ...common,
              revision: project.revision,
              declassify,
              upstream_remote: remote,
              branch,
              pin,
              publication,
              update,
              review,
              targets,
            }
          : {
              ...common,
              path,
              machine,
            },
      );
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="form-scroll" onSubmit={save}>
      <Field label="Project name">
        <Input
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={200}
        />
      </Field>
      <Field
        label="Ownership and privacy"
        hint="Folder restrictions still apply. Classification never creates a Git repository or publishes it."
      >
        <NativeSelect
          value={category}
          onChange={(e) => {
            const value = e.target.value as Category;
            setCategory(value);
            setPublication(presets[value]);
            setUpdate('manual');
          }}
        >
          {categories.map((c) => (
            <NativeSelectOption key={c} value={c}>
              {c}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </Field>
      {project?.sensitive && category !== 'sensitive' && (
        <Label className="check">
          <Checkbox
            checked={declassify}
            onCheckedChange={(e) => setDeclassify(e === true)}
          />
          I reviewed removing this project's sensitive policy
        </Label>
      )}
      {!project && (
        <>
          <Field
            label="Existing checkout path (optional)"
            hint="Register a copy in place. Leave empty for a source you want to download later."
          >
            <Input
              value={path}
              placeholder="C:\Users\you\Repos\project"
              onChange={(e) => setPath(e.target.value)}
            />
          </Field>
          <Field
            label="Device (optional)"
            hint="Blank means this device. Another device requires its own absolute path; it will not be inspected here."
          >
            <Input
              value={machine}
              onChange={(e) => setMachine(e.target.value)}
            />
          </Field>
        </>
      )}
      <Field
        label="Source repository URL (optional)"
        hint="Native Git uses your existing SSH keys or credential helper."
      >
        <Input
          value={upstream}
          onChange={(e) => setUpstream(e.target.value)}
          placeholder="https://github.com/owner/project.git"
        />
      </Field>
      {project && (
        <>
          <div className="form-grid">
            <Field label="Selected upstream remote">
              <Input
                value={remote}
                onChange={(e) => setRemote(e.target.value)}
              />
            </Field>
            <Field label="Expected source branch">
              <Input
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
                placeholder="optional"
              />
            </Field>
          </div>
          <Field label="Pinned tag or commit">
            <Input
              value={pin}
              onChange={(e) => {
                setPin(e.target.value);
                if (e.target.value) setUpdate('manual');
              }}
            />
          </Field>
          <div className="form-grid">
            <Field label="Publication stage">
              <NativeSelect
                disabled={!['public', 'adopted'].includes(category)}
                value={publication}
                onChange={(e) => setPublication(e.target.value)}
              >
                {['local', 'planned', 'review', 'ready', 'published'].map(
                  (p) => (
                    <NativeSelectOption
                      key={p}
                      disabled={category === 'public' && p === 'local'}
                    >
                      {p}
                    </NativeSelectOption>
                  ),
                )}
              </NativeSelect>
            </Field>
            <Field label="Source update preference">
              <NativeSelect
                value={update}
                onChange={(e) => setUpdate(e.target.value)}
              >
                <NativeSelectOption value="manual">Manual</NativeSelectOption>
                <NativeSelectOption
                  value="ff-only"
                  disabled={category !== 'reference' || !!pin}
                >
                  Opt into CLI batch ff-only updates
                </NativeSelectOption>
              </NativeSelect>
            </Field>
          </div>
          {category === 'adopted' && (
            <fieldset>
              <legend>Publication review</legend>
              {Object.entries(review).map(([key, value]) => (
                <Label className="check" key={key}>
                  <Checkbox
                    checked={value}
                    onCheckedChange={(e) =>
                      setReview({
                        ...review,
                        [key]: e === true,
                      })
                    }
                  />
                  {key}
                </Label>
              ))}
            </fieldset>
          )}
          {(category === 'adopted' || category === 'public') && (
            <fieldset>
              <legend>Publication destinations</legend>
              <p className="muted">
                Account labels document intent. Credentials stay in Git. Saving
                a target never changes a remote or pushes.
              </p>
              {targets.map((t, i) => (
                <div className="target-form" key={i}>
                  {(['name', 'remote', 'url', 'account'] as const).map(
                    (key) => (
                      <Field label={key} key={key}>
                        <Input
                          required
                          value={t[key]}
                          onChange={(e) =>
                            setTargets(
                              targets.map((target, index) =>
                                index === i
                                  ? {
                                      ...target,
                                      [key]: e.target.value,
                                    }
                                  : target,
                              ),
                            )
                          }
                        />
                      </Field>
                    ),
                  )}
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      setTargets(targets.filter((_, n) => n !== i))
                    }
                  >
                    Remove destination
                  </Button>
                </div>
              ))}
              <Button
                type="button"
                size="sm"
                onClick={() =>
                  setTargets([
                    ...targets,
                    {
                      name: '',
                      remote: 'origin',
                      url: '',
                      account: '',
                    },
                  ])
                }
              >
                Add destination
              </Button>
            </fieldset>
          )}
          {category === 'sensitive' && targets.length > 0 && (
            <Button type="button" onClick={() => setTargets([])}>
              Clear publication destinations
            </Button>
          )}
        </>
      )}
      <Field label="Tags">
        <Input
          value={tags}
          onChange={(e) => setTags(e.target.value)}
          placeholder="python, tools"
        />
      </Field>
      <Field
        label="Local notes"
        hint="Notes and device paths are omitted from portable exports."
      >
        <Textarea
          rows={4}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
      </Field>
      {error && (
        <Alert role="alert" className="error">
          {error}
        </Alert>
      )}
      <footer className="form-footer">
        <Button type="submit" variant="default" disabled={busy}>
          {busy ? 'Saving…' : 'Save project'}
        </Button>
      </footer>
    </form>
  );
}
export function FolderForm({
  folder,
  onSaved,
}: {
  folder?: Folder;
  onSaved: () => void;
}) {
  const [path, setPath] = useState(folder?.path ?? '');
  const [label, setLabel] = useState(folder?.label ?? '');
  const [privacy, setPrivacy] = useState(folder?.privacy ?? 'standard');
  const [exclude, setExclude] = useState(folder?.exclude_export ?? false);
  const [review, setReview] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api(
        folder?.id ? '/folders/' + folder.id : '/folders',
        folder?.id ? 'PUT' : 'POST',
        {
          path,
          label,
          privacy,
          exclude_export: exclude,
          review_relax: review,
        },
      );
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="form-scroll" onSubmit={save}>
      <Field
        label="Folder path"
        hint="Delta reads this folder only when you choose Index folders. Existing projects stay in place."
      >
        <Input
          required
          disabled={!!folder?.id}
          value={path}
          onChange={(e) => {
            setPath(e.target.value);
            if (
              e.target.value
                .replace(/\\/g, '/')
                .replace(/\/$/, '')
                .split('/')
                .pop()
                ?.toLowerCase() === 'non-git-code'
            ) {
              setPrivacy('local');
              setExclude(true);
            }
          }}
          placeholder="C:\Users\you\Repos"
        />
      </Field>
      <Field label="Display label">
        <Input
          value={label}
          onChange={(e) => setLabel(e.target.value)}
          placeholder="Repos"
        />
      </Field>
      <Field
        label="Inherited privacy"
        hint="The strictest overlapping folder, project and known shared Git store policy wins."
      >
        <NativeSelect
          value={privacy}
          onChange={(e) => {
            setPrivacy(e.target.value);
            if (e.target.value !== 'standard') setExclude(true);
          }}
        >
          <NativeSelectOption value="standard">
            Use each project's explicit classification
          </NativeSelectOption>
          <NativeSelectOption value="local">
            Keep local · block remote operations
          </NativeSelectOption>
          <NativeSelectOption value="sensitive">
            Sensitive · local inspection only
          </NativeSelectOption>
        </NativeSelect>
      </Field>
      <Label className="check">
        <Checkbox
          checked={exclude || privacy === 'sensitive'}
          disabled={privacy === 'sensitive'}
          onCheckedChange={(e) => setExclude(e === true)}
        />
        Exclude entries and known shared-store aliases from portable export
      </Label>
      {folder && (
        <Label className="check">
          <Checkbox
            checked={review}
            onCheckedChange={(e) => setReview(e === true)}
          />
          I reviewed any reduction of this folder's restrictions
        </Label>
      )}
      {error && (
        <Alert role="alert" className="error">
          {error}
        </Alert>
      )}
      <footer className="form-footer">
        <Button variant="default" disabled={busy}>
          {busy ? 'Saving…' : 'Save folder rule'}
        </Button>
      </footer>
    </form>
  );
}
