import { takeawaySchema } from './schema';

export async function getForecast(signal?: AbortSignal) {
  const response = await fetch('/takeaway/summary.json', {
    signal,
    credentials: 'omit',
    cache: 'no-store',
  });
  if (!response.ok)
    throw new Error(
      'Takeaway results are not available locally. Prepare the dataset and export the active model results using the ML setup guide.',
    );
  const parsed = takeawaySchema.safeParse(await response.json());
  if (!parsed.success)
    throw new Error(
      'The takeaway results are invalid or incompatible. Export them again from the active model.',
    );
  return parsed.data;
}
