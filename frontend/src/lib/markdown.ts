import WorkTag from '$lib/WorkTag.svelte';
import { PostEntities } from '$lib/schema';
import type { Root as HastRoot } from 'hast';
import type { Parent, PhrasingContent, Root } from 'mdast';
import { findAndReplace } from 'mdast-util-find-and-replace';
import { toString as mdastToString } from 'mdast-util-to-string';
import rehypeAutolinkHeadings from 'rehype-autolink-headings';
import rehypeRaw from 'rehype-raw';
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize';
import rehypeSlug from 'rehype-slug';
import rehypeStringify from 'rehype-stringify';
import remarkBreaks from 'remark-breaks';
import remarkGfm from 'remark-gfm';
import remarkParse from 'remark-parse';
import remarkRehype from 'remark-rehype';
import { unmount } from 'svelte';
import { unified, type Plugin } from 'unified';
import { visit } from 'unist-util-visit';
import { rawClient } from '$lib/api';
import { mount } from 'svelte';

const ENTITIES = [
	{ shortPrefix: 'w', longLabel: 'work', urlPath: 'work' },
	{ shortPrefix: 'l', longLabel: 'list', urlPath: 'list' },
	{ shortPrefix: 'r', longLabel: 'revision', urlPath: 'revision' },
	{ shortPrefix: 'u', longLabel: 'upload', urlPath: 'upload' }
] as const;

const short_prefix_re_gen = (short_prefix: string) =>
	new RegExp(`(?<![/\\w])${short_prefix}(\\d+)(?!\\w)`, 'gi');
const long_label_re_gen = (long_label: string) =>
	new RegExp(`(?<!\\w)${long_label}\\s+#(\\d+)(?!\\w)`, 'gi');
const MENTION_RE =
	/(?<![\p{L}\p{N}\p{M}_/.])@([\p{L}\p{N}\p{M}\-_.~]+)(?![\p{L}\p{N}\p{M}\-_.~])/gu;
const TAGWORK_NO_DISPLAY_RE = /\[\[([^\]|]+)\]\]/g;
const TAGWORK_RE = /\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/g;
const SEARCH_RE = /\{\{([^}]+?)\}\}/g;
const POST_REF_RE = /(?<![/\w])t(\d+)\.(\d+)(?!\w)/g;
const WORK_SHORT_RE = /(?<![/\w])w(\d+)(?:\.([1-9]\d*))?(?!\w)(?!\.\w)/gi;
const WORK_LONG_RE = /(?<!\w)work\s+#(\d+)(?:\.([1-9]\d*))?(?!\w)(?!\.\w)/gi;

const LinkableEntities: [PostEntities, RegExp][] = [
	[PostEntities.mediawork, WORK_SHORT_RE],
	[PostEntities.mediawork, WORK_LONG_RE],
	[PostEntities.worksource, short_prefix_re_gen(ENTITIES[3].shortPrefix)],
	[PostEntities.worksource, long_label_re_gen(ENTITIES[3].longLabel)],
	[PostEntities.account, MENTION_RE],
	[PostEntities.tagwork, TAGWORK_NO_DISPLAY_RE]
];

function link(href: string, text: string): PhrasingContent {
	return {
		type: 'link',
		url: href,
		children: [{ type: 'text', value: text }]
	};
}

function postRef(thread: string, num: string): PhrasingContent {
	return {
		type: 'link',
		url: `/thread/${thread}.${num}`,
		data: {
			hProperties: {
				dataPostrefThread: thread,
				dataPostrefNum: num,
				dataSveltekitNoscroll: ''
			}
		},
		children: [{ type: 'text', value: `t${thread}.${num}` }]
	};
}

function remarkStripImages() {
	return (tree: Root) => {
		function stripImages(parent: Parent): void {
			for (const child of parent.children) {
				if ('children' in child) {
					stripImages(child as Parent);
				}
			}

			for (let i = 0; i < parent.children.length; ) {
				const node = parent.children[i];
				if (node.type === 'image' || node.type === 'imageReference') {
					parent.children.splice(i, 1);
					continue;
				}
				i++;
			}
		}

		stripImages(tree);
	};
}

const OtodbReplacements: [RegExp, (...args: string[]) => PhrasingContent | false][] = [
	// Post references (t{thread}.{num}) are resolved first.
	[POST_REF_RE, (_, thread, num) => postRef(thread, num)],
	// Work and work-chapter references: w123, w123.2, work #123, work #123.2
	[
		WORK_SHORT_RE,
		(_, id, ch) =>
			link(ch ? `/work/${id}?chapter=${ch}` : `/work/${id}`, ch ? `w${id}.${ch}` : `w${id}`)
	],
	[
		WORK_LONG_RE,
		(_, id, ch) =>
			link(
				ch ? `/work/${id}?chapter=${ch}` : `/work/${id}`,
				ch ? `work #${id}.${ch}` : `work #${id}`
			)
	],
	...ENTITIES.slice(1).flatMap(({ shortPrefix, longLabel, urlPath }) => [
		// Short form: l42, r99, u15
		[
			short_prefix_re_gen(shortPrefix),
			(_, num) => link(`/${urlPath}/${num}`, `${shortPrefix}${num}`)
		] as [RegExp, (...args: string[]) => PhrasingContent | false],
		// Long form: list #42, revision #99, upload #15
		[
			long_label_re_gen(longLabel),
			(_, num) => link(`/${urlPath}/${num}`, `${longLabel} #${num}`)
		] as [RegExp, (...args: string[]) => PhrasingContent | false]
	]),
	// Tag wiki links: [[slug]] or [[slug|Display Text]]
	[
		TAGWORK_RE,
		(_, slug, display) =>
			link(`/tag/${encodeURIComponent(slug.trim())}`, display?.trim() || slug.trim())
	],
	// Simple user mention: @username
	[MENTION_RE, (_, username) => link(`/user/${encodeURIComponent(username)}`, `@${username}`)],
	// Work search: {{tags...}}
	[SEARCH_RE, (_, query) => link(`/work?tags=${encodeURIComponent(query.trim())}`, query.trim())]
];

function remarkOtodb() {
	return (tree: Root) => {
		findAndReplace(tree, OtodbReplacements, { ignore: ['link', 'linkReference'] });
	};
}

export const string_link_entities = (s: string) => {
	let parts: (string | { url: string; text: string })[] = [s];
	for (const [regex, tf] of OtodbReplacements) {
		parts = parts.flatMap((v) => {
			if (typeof v === 'string') {
				const result = [];
				let lastIndex = 0;
				let match;
				while ((match = regex.exec(v)) !== null) {
					if (match.index > lastIndex) result.push(v.slice(lastIndex, match.index));
					const l = tf(...match) as {
						url: string;
						children: { value: string }[];
					};
					result.push({ url: l.url, text: l.children[0].value });
					lastIndex = regex.lastIndex;
				}
				if (lastIndex < v.length) result.push(v.slice(lastIndex));
				return result;
			} else return [v];
		});
	}
	return parts;
};

export const get_entity = (
	s: string
): null | {
	id: string;
	entity: PostEntities;
} => {
	for (const [p, re] of LinkableEntities) {
		const m = s.matchAll(re).next();
		if (m.value)
			return {
				entity: p,
				id: m.value[1]
			};
	}
	return null;
};

const entityShorthands: Record<string, (id: string) => string> = {
	mediawork: (id) => `${ENTITIES[0].shortPrefix}${id}`,
	revision: (id) => `${ENTITIES[2].shortPrefix}${id}`,
	worksource: (id) => `${ENTITIES[3].shortPrefix}${id}`,
	tagwork: (id) => `[[${id}]]`,
	account: (id) => `@${id}`
};

export const entity_to_shorthand = (entity: string, id: string): string =>
	entityShorthands[entity]?.(id) ?? `${entity}/${id}`;

const sanitizeSchema = {
	...defaultSchema,
	attributes: {
		...defaultSchema.attributes,
		a: [
			...(defaultSchema.attributes?.a ?? []),
			'dataWorktagSlug',
			'dataPostrefThread',
			'dataPostrefNum',
			'dataSveltekitNoscroll'
		]
	}
};

// <otodb-worktag slug="x"> (raw HTML) -> a plain /tag link, which hydrateMarkdown()
// upgrades to a rich WorkTag on the client
const rehypeWorktagLinks: Plugin<[], HastRoot> = () => (tree: HastRoot) => {
	visit(tree, 'element', (node) => {
		const slug = node.properties?.slug;
		if (node.tagName === 'otodb-worktag' && typeof slug === 'string') {
			node.tagName = 'a';
			node.properties = {
				href: `/tag/${encodeURIComponent(slug)}`,
				dataWorktagSlug: slug
			};
			node.children = [{ type: 'text', value: slug }];
		}
	});
};

const remarkDecodeSimpleLinks: Plugin<[], Root> = () => (tree: Root) => {
	visit(tree, 'link', (node) => {
		if (node.children.length === 1 && node.children[0].type === 'text') {
			const textNode = node.children[0];
			try {
				textNode.value = decodeURIComponent(textNode.value);
			} catch {
				// Ignore
			}
		}
	});
};

const processor = unified()
	.use(remarkParse)
	.use(remarkGfm)
	.use(remarkDecodeSimpleLinks)
	.use(remarkBreaks)
	.use(remarkOtodb)
	.use(remarkStripImages)
	.use(remarkRehype, { allowDangerousHtml: true })
	.use(rehypeRaw)
	.use(rehypeWorktagLinks)
	.use(rehypeSanitize, sanitizeSchema)
	.use(rehypeSlug)
	.use(rehypeAutolinkHeadings, { behavior: 'wrap' })
	.use(rehypeStringify);

/**
 * Render markdown text to HTML with otoDB extensions.
 */
export const renderMarkdown = (text: string) => String(processor.processSync(text));

/**
 * Reduce markdown to a plain-text excerpt for meta descriptions,
 * truncated to `length` characters.
 */
export const markdownExcerpt = (text: string, length = 160): string | null => {
	const plain = processor
		.parse(text)
		.children.map((node) => mdastToString(node))
		.join(' ')
		.replace(TAGWORK_RE, (_, slug, display) => display ?? slug)
		.replace(/\s+/g, ' ')
		.trim();
	if (!plain) return null;
	return plain.length <= length ? plain : plain.slice(0, length - 1) + '…';
};

/**
 * Extract unique @mentions from markdown source text.
 * Returns list of mentioned usernames.
 */
export const parseMentions = (text: string) => [
	...new Set(text.matchAll(MENTION_RE).map((n) => n[1]))
];

/**
 * Hydrate otoDB markdown
 *
 *  - `<a data-worktag-slug="...">` (a tag link, SSR'd from `<otodb-worktag>`) is upgraded
 *    in place to a rich `WorkTag` element fetched via `/api/tag/tag`
 *  - `<a data-postref-num>` (a `t{thread}.{num}` reference) becomes
 *    "#num by <author>" (same thread) / "t{thread}.{num} by <author>" (cross-thread),
 *    with the author fetched via `/api/thread/post`
 */
export function hydrate(root: HTMLElement, thread?: string): () => void {
	const mounted: ReturnType<typeof mount>[] = [];
	const hidden: HTMLElement[] = [];
	let cancelled = false;

	for (const link of root.querySelectorAll<HTMLAnchorElement>('a[data-worktag-slug]')) {
		rawClient
			.GET('/api/tag/tag', {
				fetch,
				params: { query: { tag_slug: link.dataset.worktagSlug! } }
			})
			.then((r) => {
				const parent = link.parentElement;
				if (cancelled || !r.data || !parent) return;
				mounted.push(
					mount(WorkTag, {
						target: parent,
						anchor: link,
						props: { tag: r.data }
					})
				);
				link.style.display = 'none';
				hidden.push(link);
			});
	}

	for (const a of root.querySelectorAll<HTMLAnchorElement>('a[data-postref-num]')) {
		const t = a.dataset.postrefThread!;
		const n = a.dataset.postrefNum!;
		rawClient
			.GET('/api/thread/post', {
				fetch,
				params: { query: { thread_id: t, num: +n } }
			})
			.then((r) => {
				if (!cancelled && r.data)
					a.textContent = `${t === thread ? `#${n}` : `t${t}.${n}`} by ${r.data.user.username}`;
			});
	}

	return () => {
		cancelled = true;
		mounted.forEach((c) => unmount(c));
		hidden.forEach((l) => (l.style.display = ''));
	};
}
