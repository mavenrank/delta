let session: Promise<string> | undefined;
function token() {
  return (session ??= fetch('/api/session')
    .then(async (r) => {
      if (!r.ok) throw new Error('Cannot open a local Delta session');
      return (await r.json()).token as string;
    })
    .catch((e) => {
      session = undefined;
      throw e;
    }));
}
export async function api<T>(
  path: string,
  method = 'GET',
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const key = await token();
  const response = await fetch('/api' + path, {
    method,
    signal,
    headers: {
      'X-Delta-Session': key,
      ...(body ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const error = await response
      .json()
      .catch(() => ({ detail: response.statusText }));
    throw new Error(
      typeof error.detail === 'string'
        ? error.detail
        : 'Some form values are invalid',
    );
  }
  return (
    response.headers.get('content-type')?.includes('application/json')
      ? response.json()
      : response.text()
  ) as Promise<T>;
}
export function query(values: Record<string, string>) {
  return '?' + new URLSearchParams(values).toString();
}
export function download(text: string, name: string) {
  const url = URL.createObjectURL(
    new Blob([text], { type: 'text/plain;charset=utf-8' }),
  );
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}
