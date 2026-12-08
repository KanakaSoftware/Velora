import { parseRepoLink } from '@/lib/parseRepoLink';
import type { ChatEntry } from '@/types/api';
import type { AttachmentKind } from '@/types/attachments';

export interface SentSource {
  kind: AttachmentKind;
  name: string;
}

function findRequest(messages: ChatEntry[]): ChatEntry | undefined {
  return messages.find((entry) => entry.kind === 'request');
}

/** The first request's full text, as Setup shows it once the run has started; `''` when there is none. */
export function sentPrompt(messages: ChatEntry[]): string {
  return findRequest(messages)?.content.trim() ?? '';
}

/** The first request's sources, as Setup lists them once the run has started. */
export function sentSources(messages: ChatEntry[], descriptionLabel: string): SentSource[] {
  const request = findRequest(messages);
  if (!request) return [];
  const sources: SentSource[] = [];
  if (request.content.trim()) sources.push({ kind: 'notes', name: descriptionLabel });
  request.attachments?.forEach(({ name }) => sources.push({ kind: 'doc', name }));
  if (request.repo_url) {
    const name = parseRepoLink(request.repo_url)?.name ?? request.repo_url;
    sources.push({ kind: 'repo', name: request.repo_branch ? `${name} @ ${request.repo_branch}` : name });
  }
  return sources;
}
