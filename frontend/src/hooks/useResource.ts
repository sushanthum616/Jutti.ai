import { useEffect, useState } from 'react';
export function useResource<T>(loader: (signal: AbortSignal) => Promise<T>) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<{
    loader: typeof loader | null;
    revision: number;
    data: T | null;
    error: string | null;
  }>({ loader: null, revision: -1, data: null, error: null });
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    loader(controller.signal)
      .then((data) => {
        if (active) setResult({ loader, revision, data, error: null });
      })
      .catch((error) => {
        if (active)
          setResult({
            loader,
            revision,
            data: null,
            error:
              error instanceof Error ? error.message : 'Something went wrong.',
          });
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [loader, revision]);
  const loading = result.loader !== loader || result.revision !== revision;
  return {
    data: loading ? null : result.data,
    error: loading ? null : result.error,
    loading,
    retry: () => setRevision((value) => value + 1),
  };
}
