<script lang="ts" module>
	import type { components } from '$lib/schema.js';

	export interface ExtraSuggestedTag {
		tag:
			| components['schemas']['TagWorkInstanceThinSchema']
			| components['schemas']['TagWorkSchema'];
		sample?: boolean;
		creator_roles?: number[] | null;
		autoChapterKey?: string | null;
	}
</script>

<script lang="ts">
	import TagsField from '$lib/TagsField.svelte';
	import TagEditTable, { type EditableChapterOption } from '$lib/TagEditTable.svelte';
	import WorkTag from '$lib/WorkTag.svelte';
	import { WorkTagCategoryMap } from '$lib/enums/workTagCategory';
	import { m } from '$lib/paraglide/messages';
	import { getTagDisplaySlug, getTagDisplayName } from '$lib/ui.js';
	import type { ComponentProps } from 'svelte';
	import { SvelteMap, SvelteSet } from 'svelte/reactivity';

	interface Props {
		tags: string[];
		cache: Record<string, components['schemas']['TagWorkInstanceThinSchema']>;
		suggestions?: components['schemas']['SourceSuggestionsResponse'] | null;
		extraSuggestions?: ExtraSuggestedTag[];
		chapters?: EditableChapterOption[];
	}

	let {
		tags = $bindable([]),
		cache = $bindable({}),
		suggestions = null,
		extraSuggestions = [],
		chapters = []
	}: Props = $props();

	const tokenOf = (tag: ComponentProps<typeof WorkTag>['tag']) =>
		tag.id === '0' ? getTagDisplayName(tag).replace(/\s+/g, '_') : getTagDisplaySlug(tag);

	const extraByToken = $derived.by(() => {
		const map = new SvelteMap<string, ExtraSuggestedTag>();
		for (const item of extraSuggestions) {
			const tok = tokenOf(item.tag);
			if (!map.has(tok)) map.set(tok, item);
		}
		return map;
	});

	const sortedSuggestions = $derived.by(() => {
		const seen = new SvelteSet<string>();
		const all: components['schemas']['TagWorkInstanceThinSchema'][] = [];
		for (const t of [
			...(suggestions?.source_tags ?? []),
			...(suggestions?.creator_tags ?? []),
			...(suggestions?.new_tags ?? [])
		]) {
			const tok = tokenOf(t);
			if (!seen.has(tok)) {
				seen.add(tok);
				all.push({ ...t, sample: false, creator_roles: null, chapter_assignments: [] });
			}
		}
		for (const item of extraSuggestions) {
			const tok = tokenOf(item.tag);
			if (!seen.has(tok)) {
				seen.add(tok);
				all.push({
					...item.tag,
					sample: item.sample ?? false,
					creator_roles: item.creator_roles ?? null,
					chapter_assignments: []
				});
			}
		}
		return all.sort(
			(a, b) =>
				WorkTagCategoryMap[a.category].order - WorkTagCategoryMap[b.category].order ||
				a.name.localeCompare(b.name)
		);
	});

	$effect(() => {
		for (const t of sortedSuggestions) {
			const token = tokenOf(t);
			if (!cache[token]) {
				const extra = extraByToken.get(token);
				cache[token] = {
					...t,
					sample: extra?.sample ?? false,
					creator_roles: extra?.creator_roles ?? null,
					chapter_assignments: []
				};
			}
		}
	});

	const applyExtraItemMetadata = (token: string, extra: ExtraSuggestedTag) => {
		if (!cache[token]) return;
		if (extra.sample) cache[token].sample = true;
		if (extra.creator_roles?.length && !cache[token].creator_roles?.length) {
			cache[token].creator_roles = [...extra.creator_roles];
		}
		if (extra.autoChapterKey) {
			const list = cache[token].chapter_assignments ?? [];
			if (!list.some((a) => a.chapter_id === extra.autoChapterKey)) {
				cache[token].chapter_assignments = [
					...list,
					{ chapter_id: extra.autoChapterKey, sample: null, creator_roles: null }
				];
			}
		}
	};

	const applyExtraMetadata = (token: string) => {
		for (const item of extraSuggestions) {
			if (tokenOf(item.tag) === token) {
				applyExtraItemMetadata(token, item);
			}
		}
	};

	const uniqueExtraCount = $derived(
		new SvelteSet(extraSuggestions.map((i) => tokenOf(i.tag))).size
	);

	const toggleTag: ComponentProps<typeof WorkTag>['onclick'] = (tag) => {
		const token = tokenOf(tag);
		if (tags.includes(token)) {
			tags = tags.filter((t) => t !== token);
		} else {
			applyExtraMetadata(token);
			tags = [...tags, token];
		}
	};

	const addAllExtraSuggestions = () => {
		const next = [...tags];
		for (const item of extraSuggestions) {
			const token = tokenOf(item.tag);
			if (!cache[token]) {
				cache[token] = {
					...item.tag,
					sample: item.sample ?? false,
					creator_roles: item.creator_roles ?? null,
					chapter_assignments: []
				};
			}
			applyExtraItemMetadata(token, item);
			if (!next.includes(token)) {
				next.push(token);
			}
		}
		tags = next;
	};
</script>

{#if sortedSuggestions.length}
	<div class="text-otodb-content-fainter my-1 flex flex-wrap items-center gap-2 text-sm">
		<span>{m.keen_mild_lark_point()}</span>
		{#if uniqueExtraCount > 0}
			<button type="button" class="border px-1.5 py-0.5 text-xs" onclick={addAllExtraSuggestions}>
				{m.chapter_import_relation_tags()} ({uniqueExtraCount})
			</button>
		{/if}
	</div>
	<div class="my-2 flex flex-wrap gap-1.5">
		{#each sortedSuggestions as t (t.slug)}
			<WorkTag tag={t} selected={tags.includes(tokenOf(t))} onclick={toggleTag} />
		{/each}
	</div>
{/if}
<TagsField type="work" class="w-full" bind:value={tags} />
<TagEditTable {tags} bind:cache {chapters} />
