<script lang="ts">
	import client, { rawClient } from '$lib/api';
	import { WorkTagCategoryMap } from '$lib/enums/workTagCategory';
	import { m } from '$lib/paraglide/messages.js';
	import { WorkTagCategory, type components } from '$lib/schema';
	import TagSuggestionResults from '$lib/TagSuggestionResults.svelte';
	import { clickOutside, debounce, getTagDisplayName, getTagDisplaySlug } from '$lib/ui';

	export interface FilterTagMeta {
		name: string;
		slug: string;
		category: WorkTagCategory;
		lang_prefs: { lang: number; tag: string; slug: string }[];
	}

	interface Props {
		tags: string[];
		tagMeta: Record<string, FilterTagMeta>;
		name?: string;
		id?: string;
		maxTags?: number;
		preserveAlias?: boolean;
		placeholder?: string;
		onadd?: (slug: string) => void;
	}

	let {
		tags = $bindable([]),
		tagMeta = $bindable({}),
		name = '',
		id,
		maxTags,
		preserveAlias = false,
		placeholder = '',
		onadd
	}: Props = $props();

	let inputEl: HTMLInputElement | undefined;
	let inputText = $state('');
	let suggestions = $state<components['schemas']['TagWorkSearchResultSchema'][]>([]);
	let lastQuery = $state('');
	let controller: AbortController | undefined;

	const fetchTagMeta = async (slug: string) => {
		if (Object.hasOwn(tagMeta, slug)) return;
		try {
			const { data } = await rawClient.GET('/api/tag/tag', {
				params: { query: { tag_slug: slug } }
			});
			if (data) {
				tagMeta = {
					...tagMeta,
					[slug]: {
						name: data.name,
						slug: data.slug,
						category: data.category,
						lang_prefs: data.lang_prefs
					}
				};
			}
		} catch {
			// Fallback to raw slug with Uncategorized color
		}
	};

	const addSlug = (raw: string, meta?: FilterTagMeta) => {
		const slug = raw.trim().replace(/^-+/, '');
		if (!slug) return;
		if (meta) {
			tagMeta = { ...tagMeta, [slug]: meta };
		} else {
			void fetchTagMeta(slug);
		}
		if (maxTags === 1) {
			tags = [slug];
		} else if (!tags.includes(slug)) {
			if (!maxTags || tags.length < maxTags) {
				tags = [...tags, slug];
			}
		}
		onadd?.(slug);
	};

	const addFromInput = () => {
		const parts = inputText
			.split(/\s+/)
			.map((s) => s.trim())
			.filter(Boolean);
		if (!parts.length) return;
		for (const part of parts) {
			addSlug(part);
		}
		inputText = '';
		suggestions = [];
		lastQuery = '';
		controller?.abort();
	};

	export function commitPending() {
		addFromInput();
	}

	export function clearPending() {
		inputText = '';
		suggestions = [];
		lastQuery = '';
		controller?.abort();
	}

	const removeTag = (slug: string) => {
		tags = tags.filter((t) => t !== slug);
	};

	const search = debounce(async () => {
		const word = inputText.trim().replace(/^-+/, '');
		if (!word) {
			controller?.abort();
			suggestions = [];
			lastQuery = '';
			return;
		}
		if (word === lastQuery) return;
		lastQuery = word;
		controller?.abort();
		controller = new AbortController();
		const { signal } = controller;
		try {
			const { data } = await client.GET('/api/tag/search', {
				params: {
					query: {
						query: word,
						limit: 10,
						order: 'count',
						autocomplete: true
					}
				},
				signal
			});
			if (signal.aborted || !data) return;
			suggestions = data.items;
		} catch (e) {
			if (signal.aborted) return;
			throw e;
		}
	}, 100);

	const selectTag = (
		tag:
			| components['schemas']['TagWorkSearchResultSchema']
			| components['schemas']['TagSongSearchResultSchema']
	) => {
		const canonical =
			!preserveAlias && 'aliased_to' in tag && tag.aliased_to ? tag.aliased_to : tag;
		const slug = preserveAlias ? tag.slug : getTagDisplaySlug(canonical);
		addSlug(slug, {
			name: canonical.name,
			slug: canonical.slug,
			category: canonical.category as WorkTagCategory,
			lang_prefs: canonical.lang_prefs
		});
		inputText = '';
		suggestions = [];
		lastQuery = '';
		inputEl?.focus();
	};

	const handleKeyDown = (e: KeyboardEvent) => {
		if (e.key === 'Enter') {
			if (suggestions.length > 0) {
				e.preventDefault();
				return;
			}
			if (inputText.trim()) {
				e.preventDefault();
				addFromInput();
			}
		} else if (e.key === ' ' && inputText.trim()) {
			e.preventDefault();
			addFromInput();
		} else if (e.key === 'Backspace' && !inputText && tags.length > 0) {
			tags = tags.slice(0, -1);
		} else if (e.key === 'Escape') {
			suggestions = [];
		}
	};
</script>

<div
	class="relative"
	use:clickOutside
	onoutclick={() => {
		suggestions = [];
	}}
>
	<div
		class="tag-chip-box flex min-h-7 flex-wrap items-center gap-1 px-1 py-0.5"
		role="none"
		onclick={() => inputEl?.focus()}
	>
		{#each tags as slug (slug)}
			{@const meta = tagMeta[slug]}
			{@const category = meta?.category ?? WorkTagCategory.Uncategorized}
			{@const label = meta ? getTagDisplayName(meta) : slug}
			<span
				class="inline-flex items-center gap-1 rounded-xl border-2 border-solid px-2"
				style="border-color: {WorkTagCategoryMap[category].color};"
			>
				<span>{label}</span>
				<button
					type="button"
					class="tag-chip-remove"
					aria-label={m.work_search_remove_tag({ tag: label })}
					onclick={(e) => {
						e.stopPropagation();
						removeTag(slug);
					}}
				>
					×
				</button>
			</span>
		{/each}
		<div class="flex min-w-28 flex-1 items-center gap-1">
			<input
				{id}
				type="text"
				class="w-full border-0! bg-transparent! p-0 outline-none"
				autocomplete="off"
				placeholder={tags.length === 0 ? placeholder : ''}
				bind:this={inputEl}
				bind:value={inputText}
				oninput={search}
				onfocus={search}
				onkeydown={handleKeyDown}
			/>
			{#if inputText.trim()}
				<button
					type="button"
					class="shrink-0 px-1 py-0 text-xs"
					onclick={(e) => {
						e.stopPropagation();
						addFromInput();
						inputEl?.focus();
					}}
				>
					{m.work_search_add_tag()}
				</button>
			{/if}
		</div>
	</div>

	{#if name && tags.length > 0}
		<input type="hidden" {name} value={tags.join(' ')} />
	{/if}

	{#if suggestions.length}
		<ul
			class="bg-otodb-bg-primary absolute left-0 z-10 mt-0.5 max-h-64 w-max max-w-[calc(100vw-2rem)] min-w-full list-none overflow-y-auto p-0 shadow-md"
		>
			<TagSuggestionResults
				{suggestions}
				onselect={selectTag}
				onclose={() => (suggestions = [])}
				type="work"
				query={lastQuery}
			/>
		</ul>
	{/if}
</div>

<style>
	.tag-chip-box {
		border: 1px solid color-mix(in hsl, var(--otodb-color-content-fainter) 60%, transparent);
		background-color: color-mix(in hsl, var(--otodb-color-bg-primary) 80%, transparent);
		cursor: text;
	}

	.tag-chip-remove {
		border: none;
		background: transparent;
		padding: 0 0.2rem;
		line-height: 1;
		opacity: 0.7;
	}

	.tag-chip-remove:hover {
		opacity: 1;
		background: transparent;
	}
</style>
