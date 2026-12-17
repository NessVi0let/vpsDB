<script lang="ts" module>
	export interface EditableChapterOption {
		key: string;
		id?: string;
		index?: number;
		name: string;
	}
</script>

<script lang="ts">
	import WorkTag from '$lib/WorkTag.svelte';
	import { rawClient } from '$lib/api';
	import { allCreatorRoles, creatorRole } from '$lib/enums/creatorRole';
	import { WorkTagCategoryMap } from '$lib/enums/workTagCategory';
	import { m } from '$lib/paraglide/messages.js';
	import { WorkTagCategory, type components } from './schema';

	type TagEntry = components['schemas']['TagWorkInstanceThinSchema'];
	type TagCache = Record<string, TagEntry>;

	let {
		tags,
		cache = $bindable(),
		chapters = []
	}: {
		tags: string[];
		cache: TagCache;
		chapters?: EditableChapterOption[];
	} = $props();

	let expandedDetails = $state<Record<string, boolean>>({});

	$effect(() => {
		void tags;
		const timeout = setTimeout(() => {
			tags
				.filter((t) => !Object.hasOwn(cache, t))
				.forEach(async (t) => {
					let { data } = await rawClient.GET('/api/tag/tag', {
						params: { query: { tag_slug: t } }
					});
					if (data?.aliased_to) {
						({ data } = await rawClient.GET('/api/tag/tag', {
							params: { query: { tag_slug: data.aliased_to.slug } }
						}));
					}
					cache[t] = data
						? { ...data, sample: false, creator_roles: null, chapter_assignments: [] }
						: {
								aliased_to: null,
								category: 0,
								creator_roles: null,
								chapter_assignments: [],
								deprecated: false,
								id: '-1',
								lang_prefs: [],
								name: t.replace(/_/g, ' '),
								sample: false,
								slug: t
							};
				});
		}, 750);

		return () => clearTimeout(timeout);
	});

	// Prune chapter assignments pointing to removed chapters
	$effect(() => {
		const validKeys = new Set(chapters.map((c) => c.key));
		for (const slug of tags) {
			const tag = cache[slug];
			if (!tag?.chapter_assignments?.length) continue;
			const filtered = tag.chapter_assignments.filter((a) => validKeys.has(a.chapter_id));
			if (filtered.length !== tag.chapter_assignments.length) {
				tag.chapter_assignments = filtered;
			}
		}
	});

	const toggle_sample = (tag_slug: string) => {
		cache[tag_slug].sample = !cache[tag_slug].sample;
	};

	const toggle_creator_role = (tag_slug: string, role_value: number) => {
		const tag = cache[tag_slug];
		const current_roles = tag.creator_roles || [];
		const new_roles = current_roles.includes(role_value)
			? current_roles.filter((r: number) => r !== role_value)
			: [...current_roles, role_value];
		tag.creator_roles = new_roles.length ? new_roles : null;
	};

	const hasChapter = (tag: TagEntry, key: string) =>
		(tag.chapter_assignments ?? []).some((a) => a.chapter_id === key);

	const hasAnyChapterOverride = (tag: TagEntry) =>
		(tag.chapter_assignments ?? []).some(
			(a) => a.sample != null || (a.creator_roles != null && a.creator_roles.length > 0)
		);

	const toggle_chapter = (tag_slug: string, chapter_key: string) => {
		const tag = cache[tag_slug];
		const list = tag.chapter_assignments ?? [];
		if (list.some((a) => a.chapter_id === chapter_key)) {
			tag.chapter_assignments = list.filter((a) => a.chapter_id !== chapter_key);
		} else {
			tag.chapter_assignments = [
				...list,
				{ chapter_id: chapter_key, sample: null, creator_roles: null }
			];
		}
	};

	const toggle_all_chapters = (tag_slug: string) => {
		const tag = cache[tag_slug];
		const list = tag.chapter_assignments ?? [];
		const allSelected = chapters.length > 0 && chapters.every((c) => hasChapter(tag, c.key));
		if (allSelected) {
			tag.chapter_assignments = [];
		} else {
			const existing = new Map(list.map((a) => [a.chapter_id, a]));
			tag.chapter_assignments = chapters.map(
				(c) => existing.get(c.key) ?? { chapter_id: c.key, sample: null, creator_roles: null }
			);
		}
	};

	const set_chapter_sample = (tag_slug: string, chapter_key: string, value: string) => {
		const tag = cache[tag_slug];
		const assignment = (tag.chapter_assignments ?? []).find((a) => a.chapter_id === chapter_key);
		if (!assignment) return;
		assignment.sample = value === 'inherit' ? null : value === 'true';
	};

	const toggle_chapter_role = (tag_slug: string, chapter_key: string, role_value: number) => {
		const tag = cache[tag_slug];
		const assignment = (tag.chapter_assignments ?? []).find((a) => a.chapter_id === chapter_key);
		if (!assignment) return;
		const current = assignment.creator_roles ?? [];
		const next = current.includes(role_value)
			? current.filter((r) => r !== role_value)
			: [...current, role_value];
		assignment.creator_roles = next.length ? next : null;
	};

	const clear_chapter_roles = (tag_slug: string, chapter_key: string) => {
		const tag = cache[tag_slug];
		const assignment = (tag.chapter_assignments ?? []).find((a) => a.chapter_id === chapter_key);
		if (assignment) assignment.creator_roles = null;
	};
</script>

<div class="w-0 min-w-full overflow-x-auto">
	<table>
		<thead>
			<tr>
				<th>{m.empty_legal_chicken_taste()}</th>
				<th>{m.acidic_brave_halibut_heart()}</th>
				<th>{m.broad_wide_lemming_hint()}</th>
				{#if chapters.length > 0}
					<th>{m.chapter_chapters()}</th>
				{/if}
			</tr>
		</thead>
		<tbody>
			{#each tags as slug, i (i)}
				{#if cache[slug]}
					{@const tag = cache[slug]}
					{@const canOverridePerChapter =
						chapters.length > 0 &&
						(tag.chapter_assignments?.length ?? 0) > 0 &&
						(tag.category === WorkTagCategory.Creator ||
							WorkTagCategoryMap[tag.category].canSetAsSource)}
					<tr>
						<td><WorkTag {tag} /></td>
						<td>
							{#if WorkTagCategoryMap[tag.category].canSetAsSource}
								<input type="checkbox" onclick={() => toggle_sample(slug)} checked={tag.sample} />
							{:else}{m.simple_less_marlin_enchant()}{/if}
						</td>
						<td>
							{#if tag.category === WorkTagCategory.Creator}
								{#each allCreatorRoles as k (k)}
									<label class="role-label">
										<input
											class="hidden"
											type="checkbox"
											checked={tag.creator_roles?.includes(creatorRole[k].id) || false}
											onchange={() => toggle_creator_role(slug, creatorRole[k].id)}
										/>{creatorRole[k].nameFn()}
									</label>
								{/each}
							{:else}
								{m.simple_less_marlin_enchant()}
							{/if}
						</td>
						{#if chapters.length > 0}
							<td>
								<div class="flex flex-wrap items-center gap-0.5">
									<button
										type="button"
										class="chapter-btn"
										class:active={chapters.every((c) => hasChapter(tag, c.key))}
										onclick={() => toggle_all_chapters(slug)}
									>
										{m.chapter_select_all()}
									</button>
									{#each chapters as ch, ci (ch.key)}
										<label class="role-label" title={ch.name || `#${ci + 1}`}>
											<input
												class="hidden"
												type="checkbox"
												checked={hasChapter(tag, ch.key)}
												onchange={() => toggle_chapter(slug, ch.key)}
											/>{ci + 1}
										</label>
									{/each}
									{#if canOverridePerChapter}
										<button
											type="button"
											class="chapter-btn ml-1"
											class:active={expandedDetails[slug] || hasAnyChapterOverride(tag)}
											onclick={() => (expandedDetails[slug] = !expandedDetails[slug])}
										>
											{m.chapter_per_chapter_details()}
										</button>
									{/if}
								</div>
							</td>
						{/if}
					</tr>
					{#if canOverridePerChapter && expandedDetails[slug]}
						<tr class="chapter-details-row">
							<td colspan="4" class="chapter-details-cell">
								<div class="w-0 min-w-full overflow-x-auto">
									<table class="chapter-details-table w-full text-sm">
										<thead>
											<tr>
												<th class="text-left">{m.chapter_virtual_edge()}</th>
												{#if WorkTagCategoryMap[tag.category].canSetAsSource}
													<th class="w-px whitespace-nowrap">
														{m.acidic_brave_halibut_heart()}
													</th>
												{/if}
												{#if tag.category === WorkTagCategory.Creator}
													<th class="w-px whitespace-nowrap">
														{m.broad_wide_lemming_hint()}
													</th>
												{/if}
											</tr>
										</thead>
										<tbody>
											{#each chapters as ch, ci (ch.key)}
												{@const assignment = (tag.chapter_assignments ?? []).find(
													(a) => a.chapter_id === ch.key
												)}
												{#if assignment}
													{@const chapterLabel = ch.name && ch.name !== `#${ci + 1}` ? ch.name : ''}
													<tr>
														<td class="chapter-name-cell">
															<div class="flex items-baseline gap-1.5">
																<span
																	class={[
																		'shrink-0 font-bold tabular-nums',
																		chapters.length >= 10 ? 'min-w-7' : 'min-w-5'
																	]}
																>
																	#{ci + 1}
																</span>
																{#if chapterLabel}
																	<span>{chapterLabel}</span>
																{/if}
															</div>
														</td>
														{#if WorkTagCategoryMap[tag.category].canSetAsSource}
															<td class="w-px text-center whitespace-nowrap">
																<select
																	aria-label={m.acidic_brave_halibut_heart()}
																	value={assignment.sample == null
																		? 'inherit'
																		: assignment.sample
																			? 'true'
																			: 'false'}
																	onchange={(e) =>
																		set_chapter_sample(slug, ch.key, e.currentTarget.value)}
																>
																	<option value="inherit">{m.chapter_inherit()}</option>
																	<option value="false">{m.great_lucky_goldfish_sail()}</option>
																	<option value="true">{m.broad_large_squid_zoom()}</option>
																</select>
															</td>
														{/if}
														{#if tag.category === WorkTagCategory.Creator}
															<td class="w-px whitespace-nowrap">
																<div class="inline-flex flex-nowrap items-center">
																	<button
																		type="button"
																		class="chapter-btn"
																		class:active={!assignment.creator_roles?.length}
																		onclick={() => clear_chapter_roles(slug, ch.key)}
																	>
																		{m.chapter_inherit()}
																	</button>
																	{#each allCreatorRoles as k (k)}
																		<label class="role-label">
																			<input
																				class="hidden"
																				type="checkbox"
																				checked={assignment.creator_roles?.includes(
																					creatorRole[k].id
																				) || false}
																				onchange={() =>
																					toggle_chapter_role(slug, ch.key, creatorRole[k].id)}
																			/>{creatorRole[k].nameFn()}
																		</label>
																	{/each}
																</div>
															</td>
														{/if}
													</tr>
												{/if}
											{/each}
										</tbody>
									</table>
								</div>
							</td>
						</tr>
					{/if}
				{/if}
			{/each}
		</tbody>
	</table>
</div>

<style>
	label.role-label {
		padding: 0 0.3rem;
		margin: 0.1rem;
		border: 1px solid var(--otodb-color-content-primary);
		cursor: pointer;
		&:has(input:checked) {
			background-color: var(--otodb-color-content-primary);
			color: var(--color-otodb-bg-primary);
		}
		color: var(--otodb-color-content-primary);
		background-color: var(--otodb-color-bg-primary);
	}
	button.chapter-btn {
		padding: 0 0.3rem;
		margin: 0.1rem;
		border: 1px solid var(--otodb-color-content-faint);
		cursor: pointer;
		color: var(--otodb-color-content-primary);
		background-color: var(--otodb-color-bg-primary);
		&.active {
			background-color: var(--otodb-color-content-primary);
			color: var(--color-otodb-bg-primary);
		}
	}
	tr.chapter-details-row,
	tr.chapter-details-row:hover {
		background-color: var(--otodb-color-bg-fainter);
	}
	td.chapter-details-cell {
		padding: 0.5rem 0.75rem;
		border-left: 3px solid var(--otodb-color-content-faint);
	}
	table.chapter-details-table {
		border-collapse: collapse;
		background-color: var(--otodb-color-bg-primary);
	}
	table.chapter-details-table th {
		padding: 0.25rem 0.5rem;
		color: var(--otodb-color-content-faint);
		background-color: var(--otodb-color-bg-primary);
	}
	table.chapter-details-table td {
		padding: 0.25rem 0.5rem;
		vertical-align: middle;
	}
	td.chapter-name-cell {
		min-width: 10rem;
		overflow-wrap: anywhere;
	}
</style>
