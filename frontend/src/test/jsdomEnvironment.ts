import { builtinEnvironments, type Environment } from 'vitest/environments';

/**
 * jsdom, but with Node's fetch-related globals. RTK Query calls Node's `fetch`, which rejects
 * jsdom's `AbortSignal` and can't serialise jsdom's `FormData` (or `File`s in it).
 */
const NODE_GLOBALS = ['AbortController', 'AbortSignal', 'FormData', 'Blob', 'File'] as const;

const jsdomWithNodeFetch: Environment = {
  name: 'jsdom-node-fetch',
  transformMode: 'web',
  async setup(global, options) {
    const nodeGlobals = Object.fromEntries(NODE_GLOBALS.map((name) => [name, global[name]]));
    const environment = await builtinEnvironments.jsdom.setup(global, options);
    Object.assign(global, nodeGlobals);
    return environment;
  },
};

export default jsdomWithNodeFetch;
