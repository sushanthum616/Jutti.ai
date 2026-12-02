/**
 * The browser never unloads a page's CSS when you navigate away, so a class
 * that two features style differently leaks between pages: visiting the
 * dashboard (its .jt-ask side card) reframed the Assistant page, whose root was
 * also .jt-ask. This guard fails when a new class block is styled by two features.
 */
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { describe, expect, it } from 'vitest';

const FEATURES = join(__dirname, '../src/features');

// Shared on purpose or not yet reviewed (design-system copies across pages).
// Do not add to this list to make the test pass: rename the new class instead.
const KNOWN_SHARED = new Set([
  'jt-btn',
  'jt-cn-slab',
  'jt-fseg',
  'jt-kpi',
  'jt-mn-slab',
  'jt-panel',
  'jt-pk-btn',
  'jt-pk-row',
  'jt-root',
  'jt-round',
  'jt-slab',
]);

function cssFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return cssFiles(path);
    return path.endsWith('.css') ? [path] : [];
  });
}

function blocksByFeature(): Map<string, Set<string>> {
  const blocks = new Map<string, Set<string>>();
  for (const file of cssFiles(FEATURES)) {
    const feature = relative(FEATURES, file).split(/[\\/]/)[0];
    const css = readFileSync(file, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
    for (const [, selector] of css.matchAll(/([^{}]+)\{/g))
      for (const [, cls] of selector.matchAll(
        /\.(jt-[a-z0-9]+(?:-[a-z0-9]+)*)/g,
      )) {
        const block = cls.split(/__|--/)[0];
        blocks.set(block, (blocks.get(block) ?? new Set()).add(feature));
      }
  }
  return blocks;
}

describe('CSS class names', () => {
  it('are not styled by more than one feature', () => {
    const shared = [...blocksByFeature()]
      .filter(
        ([block, features]) => features.size > 1 && !KNOWN_SHARED.has(block),
      )
      .map(
        ([block, features]) => `${block}: ${[...features].sort().join(', ')}`,
      );
    expect(shared).toEqual([]);
  });

  it("don't style the Assistant page's outer element at all", () => {
    // Its classes are markers only. A class that any CSS styles (even the
    // Assistant's own, like .jt-ask-page on the inner layout) changes the page.
    const page = readFileSync(
      join(FEATURES, 'assistant/AssistantPage.tsx'),
      'utf8',
    );
    const rootClasses = [...page.matchAll(/JuttiRoot[^>]*className="([^"]+)"/g)]
      .flatMap(([, names]) => names.split(/\s+/))
      .filter((name) => name.startsWith('jt-') && name !== 'jt-root');
    expect(rootClasses.length).toBeGreaterThan(0);
    const styled = rootClasses.filter((name) => blocksByFeature().has(name));
    expect(styled).toEqual([]);
  });
});
