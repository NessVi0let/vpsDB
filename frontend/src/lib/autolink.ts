import { unified } from 'unified';
import rehypeStringify from 'rehype-stringify';
import rehypeParse from 'rehype-parse';
import { visit, SKIP } from 'unist-util-visit';
import type { Root, Element, Text } from 'hast';

const splitTrailingPunctuation = (url: string): [string, string] => {
	let end = url.length;
	while (end > 0) {
		const c = url[end - 1];
		if (c === ')') {
			const s = url.slice(0, end);
			if ((s.match(/\)/g)?.length ?? 0) <= (s.match(/\(/g)?.length ?? 0)) break;
		} else if (!/[.,!?;:'"\]}>([{]/.test(c)) break;
		end--;
	}
	return [url.slice(0, end), url.slice(end)];
};

function rehypeAutolink(options: { openInNewTab?: boolean } = {}) {
	const { openInNewTab = true } = options;
	return (tree: Root) => {
		visit(tree, (node, index, parent) => {
			if (node.type === 'element' && node.tagName === 'a') return SKIP;
			if (node.type !== 'text' || !parent || index === undefined) return;

			const text = node.value;

			// Restrict URL host/path/query/fragment to printable ASCII URL characters so adjacent
			// Japanese/non-ASCII text is never swallowed into a link, and split directly glued
			// http(s):// URLs while keeping embedded archive/redirect URLs (e.g. /https://, =https://).
			// Niconico video IDs (sm/nm/so) and mylist IDs are capped at 9 digits.
			const LINK_TOKEN_RE =
				/(?:(https?:\/\/)|(?<![\w@/.])(www\.))(?:(?!https?:\/\/)[a-z0-9-])+(?:\.(?:(?!https?:\/\/)[a-z0-9-])+)+(?::\d+)?(?:[/?#](?:(?!(?<![/=])https?:\/\/)[A-Za-z0-9\-._~:/?#[\]@!$&()*+,;=%])*)?|(?<![\w@/.])mylist\/(\d{9}(?=(?:https?:\/\/)|[^A-Za-z_]|$)|\d{1,8}(?=(?:https?:\/\/)|[^A-Za-z0-9_]|$))|(?<![\w@/.])((?:sm|nm|so)(?:\d{9}(?=(?:https?:\/\/)|[^A-Za-z_]|$)|\d{1,8}(?=(?:https?:\/\/)|[^A-Za-z0-9_]|$)))/gi;
			if (!LINK_TOKEN_RE.test(text)) return;
			LINK_TOKEN_RE.lastIndex = 0;

			const children: (Text | Element)[] = [];
			let lastIndex = 0;
			let match;

			while ((match = LINK_TOKEN_RE.exec(text))) {
				if (match.index > lastIndex)
					children.push({
						type: 'text',
						value: text.slice(lastIndex, match.index)
					});

				const [raw, httpPrefix, wwwPrefix, mylistId, nicoVideoId] = match;
				let displayText = raw;
				let href: string;
				let trailing = '';

				if (httpPrefix || wwwPrefix) {
					[displayText, trailing] = splitTrailingPunctuation(raw);
					href = httpPrefix ? displayText : 'https://' + displayText;
				} else if (mylistId) {
					href = `https://www.nicovideo.jp/mylist/${mylistId}`;
				} else {
					href = `https://www.nicovideo.jp/watch/${nicoVideoId.toLowerCase()}`;
				}

				children.push({
					type: 'element',
					tagName: 'a',
					properties: {
						href,
						...(openInNewTab ? { target: '_blank' } : {}),
						rel: ['noopener', 'noreferrer']
					},
					children: [
						{
							type: 'text',
							value: displayText
						}
					]
				});

				if (trailing) children.push({ type: 'text', value: trailing });

				lastIndex = match.index + raw.length;
			}

			if (lastIndex < text.length)
				children.push({
					type: 'text',
					value: text.slice(lastIndex)
				});

			parent.children.splice(index, 1, ...children);
			return index + children.length;
		});
	};
}

const autolinkDescriptionProcessor = unified()
	.use(rehypeParse, { fragment: true })
	.use(rehypeAutolink, { openInNewTab: true })
	.use(rehypeStringify);

const saveDescriptionLinkProcessor = unified()
	.use(rehypeParse, { fragment: true })
	.use(rehypeAutolink, { openInNewTab: false })
	.use(rehypeStringify);

export const autolinkDescription = (description: string) =>
	autolinkDescriptionProcessor.processSync(description).toString();

export const linkifyDescriptionForSave = (description: string) =>
	saveDescriptionLinkProcessor.processSync(description).toString();
