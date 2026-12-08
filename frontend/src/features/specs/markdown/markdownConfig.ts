import type { Components, Options } from 'react-markdown';
import rehypeRaw from 'rehype-raw';
import rehypeSanitize from 'rehype-sanitize';
import rehypeSlug from 'rehype-slug';
import remarkGfm from 'remark-gfm';
import { CodeBlock } from './CodeBlock';
import { TableBlock } from './TableBlock';

// Order matters: sanitize right after raw, slug after sanitize.
export const REMARK_PLUGINS: Options['remarkPlugins'] = [remarkGfm];
export const REHYPE_PLUGINS: Options['rehypePlugins'] = [rehypeRaw, rehypeSanitize, rehypeSlug];
export const MARKDOWN_COMPONENTS: Components = { pre: CodeBlock, table: TableBlock };
