<script lang="ts">
	import { goto } from '$app/navigation';
	import client from '$lib/api.js';
	import { dirtyEnhance } from '$lib/dirty';
	import { m } from '$lib/paraglide/messages';
	import Section from '$lib/Section.svelte';
	import GuidelineWarning from '$lib/GuidelineWarning.svelte';
	import TagsEditor, { type ExtraSuggestedTag } from '$lib/TagsEditor.svelte';
	import type { EditableChapterOption } from '$lib/TagEditTable.svelte';
	import { WorkRelationTypes, type components } from '$lib/schema.js';
	import { getTagDisplaySlug, getMissingCategories } from '$lib/ui.js';
	import Banner from '$lib/Banner.svelte';
	import { WorkTagCategoryMap } from '$lib/enums/workTagCategory.js';
	import { SvelteSet } from 'svelte/reactivity';

	let { data } = $props();

	let tags: string[] = $state(data.tags.map((t) => getTagDisplaySlug(t)));
	let cache: Record<string, components['schemas']['TagWorkInstanceThinSchema']> = $state(
		Object.fromEntries(data.tags.map((t) => [getTagDisplaySlug(t), structuredClone(t)]))
	);

	let chapterOptions = $derived<EditableChapterOption[]>(
		(data.chapters ?? []).map((ch, idx) => ({
			key: ch.id,
			id: ch.id,
			index: idx,
			name: ch.name || ch.linked_work_title || `#${idx + 1}`
		}))
	);

	let extraSuggestions = $derived.by<ExtraSuggestedTag[]>(() => {
		const out: ExtraSuggestedTag[] = [];
		const addedWorkIds = new SvelteSet<string>();
		const details = data.relatedWorkDetails ?? {};

		for (const rel of data.relations?.[0] ?? []) {
			if (rel.relation === WorkRelationTypes.Respect) continue;
			const isA = rel.A_id === data.id;
			const otherId = isA ? rel.B_id : rel.A_id;
			const full = details[otherId];
			if (!full) continue;
			addedWorkIds.add(full.id);

			const targetChapterId = isA ? rel.B_chapter_id : rel.A_chapter_id;
			const selfChapterId = isA ? rel.A_chapter_id : rel.B_chapter_id;

			if (targetChapterId) {
				for (const t of full.tags) {
					const ca = (t.chapter_assignments ?? []).find((a) => a.chapter_id === targetChapterId);
					if (!ca) continue;
					out.push({
						tag: t,
						sample: ca.sample ?? t.sample,
						creator_roles: ca.creator_roles ?? t.creator_roles,
						autoChapterKey: selfChapterId ?? null
					});
				}
			} else {
				for (const t of full.tags) {
					out.push({
						tag: t,
						sample: t.sample,
						creator_roles: t.creator_roles,
						autoChapterKey: selfChapterId ?? null
					});
				}
			}
		}

		for (const ch of data.chapters ?? []) {
			if (!ch.linked_work_id || addedWorkIds.has(ch.linked_work_id)) continue;
			const full = details[ch.linked_work_id];
			if (!full) continue;
			for (const t of full.tags) {
				out.push({
					tag: t,
					sample: t.sample,
					creator_roles: t.creator_roles,
					autoChapterKey: ch.id
				});
			}
		}

		return out;
	});

	let missingCategories = $derived.by(() => getMissingCategories(Object.values(cache)));
</script>

<Section title={data.title} type={m.grand_merry_fly_succeed()} menuLinks={data.links}>
	{#if missingCategories.length > 0}
		<Banner variant="info">
			<div class="text-sm">
				{m.watery_kind_quail_climb({
					missing: missingCategories.map((c) => WorkTagCategoryMap[c].nameFn()).join(', ')
				})}
			</div>
		</Banner>
	{/if}
	<GuidelineWarning />
	<form
		method="POST"
		use:dirtyEnhance={{
			custom_submit: async ({ cancel }) => {
				cancel();
				await client.PUT('/api/work/set_tags', {
					fetch,
					params: { query: { work_id: data.id } },
					body: tags
						.filter((t) => cache[t])
						.map((t) => ({
							slug: cache[t].slug,
							name: cache[t].name,
							roles: cache[t].creator_roles,
							sample: cache[t].sample,
							chapters: (cache[t].chapter_assignments ?? []).map((a) => ({
								chapter_id: a.chapter_id,
								sample: a.sample ?? null,
								roles: a.creator_roles ?? null
							}))
						}))
				});
				await goto(`/work/${data.id}`, { invalidateAll: true });
			}
		}}
	>
		<TagsEditor
			bind:tags
			bind:cache
			suggestions={data.suggestions}
			{extraSuggestions}
			chapters={chapterOptions}
		/>
		<input type="submit" />
	</form>
</Section>
