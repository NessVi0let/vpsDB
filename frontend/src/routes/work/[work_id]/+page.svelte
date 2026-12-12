<script lang="ts">
	import { page } from '$app/state';
	import client from '$lib/api';
	import Banner from '$lib/Banner.svelte';
	import CommentTree from '$lib/CommentTree/CommentTree.svelte';
	import { dirtyClick } from '$lib/dirty';
	import DisplayText from '$lib/DisplayText.svelte';
	import {
		PlatformNames,
		RatingNames,
		WorkOriginNames,
		WorkRelationDisplayBackward,
		WorkRelationDisplayForward,
		WorkStatusNames
	} from '$lib/enums';
	import { WorkTagCategoryMap } from '$lib/enums/workTagCategory.js';
	import {
		formatTimeMs,
		getPlatformSegmentSupport,
		totalSegmentDurationMs,
		type SegmentRange
	} from '$lib/ExternalEmbed/segmentController';
	import { merge_paths } from '$lib/merge_paths';
	import { m } from '$lib/paraglide/messages.js';
	import RefreshButton from '$lib/RefreshButton.svelte';
	import {
		ModelsWithComments,
		Status,
		WorkOrigin,
		WorkRelationTypes,
		WorkTagCategory,
		type components
	} from '$lib/schema.js';
	import Section from '$lib/Section.svelte';
	import SourcesViewer from '$lib/SourcesViewer.svelte';
	import { callSavingToast } from '$lib/toast';
	import { autolinkDescription, getDisplayText } from '$lib/ui.js';
	import { getMissingCategories } from '$lib/ui';
	import WorkCard from '$lib/WorkCard.svelte';
	import WorkTagTree from '$lib/WorkTagTree.svelte';
	import WikiView from '$lib/WikiView.svelte';
	import { SvelteMap, SvelteSet } from 'svelte/reactivity';
	import type { PageProps } from './$types.js';

	let { data } = $props();

	let [userLists, userListsFetched]: [[components['schemas']['ListSchema'], boolean][], boolean] =
			$derived(data && [[], false]),
		userListsShown = $state(false);
	const showLists = async () => {
		if (!userListsFetched) {
			const { data: lists } = await client.GET('/api/user/work_in_my_lists', {
				fetch,
				params: { query: { work_id: data.id } }
			});
			userLists = lists!;
			userListsFetched = true;
			userListsShown = true;
		} else {
			userListsShown = !userListsShown;
		}
	};
	const toggleWork = async (list_id: string) => {
		const p = client.PUT('/api/list/toggle_work', {
			fetch,
			params: { query: { list_id, work_id: data.id } }
		});
		callSavingToast(p);
		const { error } = await p;
		if (!error) {
			const list = userLists.find((el) => el[0].id === list_id)!;
			list[1] = !list[1];
		}
	};

	let sourcesViewerRef: SourcesViewer | undefined = $state();
	let activeSource = $state<components['schemas']['WorkSourceSchema'] | null>(null);
	let chapters = $derived(data.chapters ?? []);

	function resolveChapterIdFromUrl(
		chapterParam: string | null,
		list: typeof chapters
	): string | null {
		if (!chapterParam || !/^[1-9]\d*$/.test(chapterParam)) return null;
		const num = Number(chapterParam);
		const byOrder = list.find((c) => c.order + 1 === num);
		return (byOrder ?? list[num - 1])?.id ?? null;
	}

	let urlChapterParam = $derived(page.url.searchParams.get('chapter'));
	let urlChapterId = $derived(resolveChapterIdFromUrl(urlChapterParam, chapters));
	let chapterSelectionKey = $derived(`${data.id}:${urlChapterParam ?? ''}`);
	let manualChapterSelection = $state<{ key: string; id: string | null } | null>(null);
	let selectedChapterId = $derived(
		manualChapterSelection?.key === chapterSelectionKey ? manualChapterSelection.id : urlChapterId
	);

	function selectChapter(id: string | null) {
		manualChapterSelection = { key: chapterSelectionKey, id };
	}

	let chapterLinkedWorkIds = $derived(
		new Set(chapters.map((c) => c.linked_work_id).filter((id): id is string => !!id))
	);

	// Find the matching segment for a chapter on the active source (or fallback to first source having it)
	function findChapterSegment(
		chapterId: string
	): { segment: SegmentRange; sourceId: string; playable: boolean } | null {
		if (activeSource?.segments?.length) {
			const match = activeSource.segments.find((s) => s.chapter_id === chapterId);
			if (match) {
				return {
					segment: match,
					sourceId: activeSource.id,
					playable: getPlatformSegmentSupport(activeSource.platform) !== 'none'
				};
			}
		}
		for (const src of data.sources ?? []) {
			if (src.work_status === 1) continue;
			const match = src.segments?.find((s) => s.chapter_id === chapterId);
			if (match) {
				return {
					segment: match,
					sourceId: src.id,
					playable: getPlatformSegmentSupport(src.platform) !== 'none'
				};
			}
		}
		return null;
	}

	type TagItem = PageProps['data']['tags'][number];

	const tagDisplay = $derived.by(() => {
		const grouped = new SvelteMap<WorkTagCategory, TagItem[]>();
		const dimmedByCat = new SvelteMap<WorkTagCategory, SvelteSet<string>>();

		const pushTag = (cat: WorkTagCategory, item: TagItem, dimmed: boolean) => {
			const list = grouped.get(cat) ?? [];
			list.push(item);
			grouped.set(cat, list);
			if (dimmed) {
				const set = dimmedByCat.get(cat) ?? new SvelteSet<string>();
				set.add(item.slug);
				dimmedByCat.set(cat, set);
			}
		};

		for (const t of data.tags) {
			const assignments = t.chapter_assignments ?? [];
			const canSample = WorkTagCategoryMap[t.category].canSetAsSource;
			const hasChapterSampleTrue = canSample && assignments.some((a) => a.sample === true);
			const hasChapterSampleFalse = canSample && assignments.some((a) => a.sample === false);

			if (selectedChapterId === null) {
				// "All" mode: union of work-level + all chapter roles; support host+source dual display
				let mergedRoles = t.creator_roles ? [...t.creator_roles] : [];
				for (const a of assignments) {
					if (a.creator_roles) {
						for (const r of a.creator_roles) {
							if (!mergedRoles.includes(r)) mergedRoles.push(r);
						}
					}
				}
				const baseItem: TagItem = {
					...t,
					creator_roles: mergedRoles.length ? mergedRoles : null
				};
				const baseCat = canSample && t.sample ? WorkTagCategory.Source : t.category;
				pushTag(baseCat, baseItem, false);

				// Also show in Source if used as source in any chapter while native category at work level
				if (!t.sample && hasChapterSampleTrue) {
					pushTag(WorkTagCategory.Source, { ...t, sample: true, creator_roles: null }, false);
				} else if (t.sample && hasChapterSampleFalse) {
					pushTag(t.category, { ...baseItem, sample: false }, false);
				}
			} else {
				const ca = assignments.find((a) => a.chapter_id === selectedChapterId);
				if (ca) {
					const effSample = canSample ? (ca.sample ?? t.sample) : false;
					const effRoles =
						t.category === WorkTagCategory.Creator
							? (ca.creator_roles ?? t.creator_roles)
							: t.creator_roles;
					const cat = canSample && effSample ? WorkTagCategory.Source : t.category;
					pushTag(cat, { ...t, sample: effSample, creator_roles: effRoles }, false);

					// Keep dual-category entry dimmed if it belonged to the other category at work level
					const workCat = canSample && t.sample ? WorkTagCategory.Source : t.category;
					if (workCat !== cat) {
						pushTag(workCat, t, true);
					}
				} else {
					const baseCat = canSample && t.sample ? WorkTagCategory.Source : t.category;
					pushTag(baseCat, t, true);
					if (!t.sample && hasChapterSampleTrue) {
						pushTag(WorkTagCategory.Source, { ...t, sample: true, creator_roles: null }, true);
					}
				}
			}
		}

		const sorted: [WorkTagCategory, TagItem[]][] = [...grouped.entries()].toSorted(
			([a], [b]) => WorkTagCategoryMap[a].order - WorkTagCategoryMap[b].order
		);
		return { groupedTags: sorted, dimmedByCat };
	});

	const groupedTags = $derived(tagDisplay.groupedTags);

	const missingCategories = $derived.by(() => getMissingCategories(data.tags));

	const filteredRelations = $derived(
		data.relations[0].filter(
			(r) =>
				!(
					r.relation === WorkRelationTypes.Collab_Part &&
					r.B_id === data.id &&
					chapterLinkedWorkIds.has(r.A_id)
				)
		)
	);

	type WorkRelationItem = components['schemas']['WorkRelationSchema'];

	const relTree = $derived(
		filteredRelations.length > 0
			? ([...Map.groupBy(filteredRelations, (r) => +(r.A_id === data.id)).entries()].map((d) => [
					+d[0],
					[...Map.groupBy(d[1]!, (r) => r.relation).entries()]
				]) as [0 | 1, [WorkRelationTypes, WorkRelationItem[]][]][])
			: null
	);
</script>

<Section type={m.grand_merry_fly_succeed()} title={data.title} menuLinks={data.links}>
	{#if missingCategories.length > 0}
		<Banner variant="info">
			<div class="text-sm">
				{m.watery_kind_quail_climb({
					missing: missingCategories.map((c) => WorkTagCategoryMap[c].nameFn()).join(', ')
				})}
			</div>
			<div class="mt-1 text-sm">
				<a href="/wiki/editing_guidelines" class="underline">
					{m.arable_direct_cougar_win()}
				</a>
			</div>
		</Banner>
	{/if}
	{#if data.status === Status.Pending}
		<Banner variant="info" title={m.broad_inner_boar_devour()} />
	{:else if data.status === Status.Delisted && data?.pending_appeal}
		<Banner variant="caution" title={m.quiet_tasty_earthworm_trip()}>
			{#if data.pending_appeal.reason}
				<div class="mt-1 text-sm">
					{m.mild_loud_shad_enchant({
						type: m.weary_spicy_fly_attend(),
						name: data.pending_appeal.reason
					})}
				</div>
			{/if}
			{#if data.pending_appeal.by}
				<div class="mt-1 text-sm">
					{m.mild_loud_shad_enchant({
						type: m.any_light_lamb_gaze(),
						name: data.pending_appeal.by.username
					})}
				</div>
			{/if}
		</Banner>
	{:else if data.status === Status.Delisted}
		<Banner variant="danger" title={m.livid_main_bat_lift()} />
	{/if}
	{#if data.sources.some((s) => s.is_pending)}
		<Banner variant="info" title={m.proud_zesty_otter_gleam()} />
	{/if}
	{#if data?.pending_flag}
		<Banner variant="warning" title={m.small_red_finch_lock()}>
			{#if data.pending_flag.reason}
				<div class="mt-1 text-sm">
					{m.mild_loud_shad_enchant({
						type: m.weary_spicy_fly_attend(),
						name: data.pending_flag.reason
					})}
				</div>
			{/if}
			{#if data.pending_flag.by}
				<div class="mt-1 text-sm">
					{m.mild_loud_shad_enchant({
						type: m.arable_keen_rook_nail(),
						name: data.pending_flag.by.username
					})}
				</div>
			{/if}
		</Banner>
	{/if}
	{#if data.user && (data.status === Status.Pending || data?.pending_flag || data?.pending_appeal)}
		<div class="mb-3 flex flex-wrap gap-2">
			{#if data.user.level >= 40}
				<button
					class="border border-green-600 px-3 py-1 text-green-600"
					{@attach dirtyClick(async () => {
						const { error } = await client.POST('/api/work/approve', {
							fetch,
							params: { query: { work_id: data.id } }
						});
						if (!error) location.reload();
					})}
				>
					{m.lucky_bold_hornet_push()}
				</button>
				<button
					class="border px-3 py-1"
					{@attach dirtyClick(async () => {
						const reason = prompt(m.honest_tangy_butterfly_dream());
						if (!reason) return;
						await client.POST('/api/work/disapprove', {
							fetch,
							params: { query: { work_id: data.id, reason: reason } }
						});
					})}
				>
					{m.alive_blue_marlin_push()}
				</button>
			{/if}
			{#if data.user.level >= 50}
				<button
					class="border border-red-600 px-3 py-1 text-red-600"
					{@attach dirtyClick(async () => {
						if (!confirm(m.cool_house_barbel_cheer())) return;
						const { error } = await client.POST('/api/work/resolve', {
							fetch,
							params: { query: { work_id: data.id } }
						});
						if (!error) location.reload();
					})}
				>
					{m.proof_deft_reindeer_smile()}
				</button>
			{/if}
		</div>
	{/if}
	<div class="@container">
		<div class="flex w-full flex-col @[720px]:flex-row">
			<div class="w-full shrink-0 @[720px]:w-[480px]">
				<SourcesViewer
					bind:this={sourcesViewerRef}
					bind:activeSource
					user={data.user}
					sources={data.sources ?? []}
					{chapters}
					thumbnail={data.thumbnail}
					thumbnailAlt={getDisplayText(data.title)}
				/>
			</div>
			<div class="mt-2 min-w-0 grow @[720px]:mt-0 @[720px]:ml-2">
				<div>
					<table class="w-full">
						<tbody>
							<tr>
								<th class="w-24">{m.large_factual_octopus_exhale()}</th>
								<td class="wrap-anywhere"><DisplayText value={data.title} /></td>
							</tr>
							<tr>
								<th class="w-24">{m.clear_lucky_peacock_pick()}</th>
								<td
									><div class="description-cell external-link-icon">
										<!-- eslint-disable-next-line svelte/no-at-html-tags -->
										{@html autolinkDescription(data.description ?? '')}
									</div></td
								>
							</tr>
							{#if relTree || chapters.length > 0}
								<tr>
									<th>{m.alive_these_jay_pick()}</th>
									<td>
										<ul>
											{#if chapters.length > 0}
												<li>
													{m.chapter_chapters()}:
													<ul class="ml-2 list-none space-y-0.5">
														<li class="flex items-start gap-1.5">
															<input
																type="radio"
																name="work_chapter_filter"
																id="chapter-radio-all"
																class="mt-1 shrink-0"
																checked={selectedChapterId === null}
																onchange={() => selectChapter(null)}
															/>
															<label for="chapter-radio-all" class="cursor-pointer no-underline">
																{m.chapter_all()}
															</label>
														</li>
														{#each chapters as ch, ci (ch.id)}
															{@const segInfo = findChapterSegment(ch.id)}
															{@const chNum = (ch.order ?? ci) + 1}
															{@const chLabel = ch.name?.trim() || ch.linked_work_title || ''}
															<li class="flex items-start gap-1.5">
																<input
																	type="radio"
																	name="work_chapter_filter"
																	id="chapter-radio-{ch.id}"
																	class="mt-1 shrink-0"
																	checked={selectedChapterId === ch.id}
																	onchange={() => selectChapter(ch.id)}
																/>
																<span class="min-w-0">
																	<label
																		for="chapter-radio-{ch.id}"
																		class="cursor-pointer no-underline"
																	>
																		{#if chLabel}
																			<span class="text-otodb-content-fainter">#{chNum}</span>
																			{chLabel}
																		{:else}
																			#{chNum}
																		{/if}
																	</label>
																	{#if segInfo}
																		{#if segInfo.playable}
																			<button
																				type="button"
																				class="chapter-play-btn"
																				title="{formatTimeMs(
																					segInfo.segment.start_ms
																				)}–{formatTimeMs(segInfo.segment.end_ms)}"
																				onclick={() =>
																					sourcesViewerRef?.playSegment(
																						segInfo.segment,
																						segInfo.sourceId
																					)}
																			>
																				▶ {formatTimeMs(segInfo.segment.start_ms)}–{formatTimeMs(
																					segInfo.segment.end_ms
																				)}
																			</button>
																		{:else}
																			<span
																				class="text-otodb-content-fainter text-xs whitespace-nowrap"
																			>
																				({formatTimeMs(segInfo.segment.start_ms)}–{formatTimeMs(
																					segInfo.segment.end_ms
																				)})
																			</span>
																		{/if}
																	{/if}
																	{#if ch.linked_work_id}
																		<a
																			href="/work/{ch.linked_work_id}"
																			class="whitespace-nowrap"
																			title={ch.linked_work_title
																				? `#${ch.linked_work_id} - ${ch.linked_work_title}`
																				: `#${ch.linked_work_id}`}
																		>
																			[{m.chapter_standalone()}: #{ch.linked_work_id}]
																		</a>
																	{/if}
																</span>
															</li>
														{/each}
													</ul>
												</li>
											{/if}
											{#if relTree}
												{#each relTree as [dir, rels], i (i)}
													{#each rels as [tp, relations], j (j)}
														<li>
															{m.mild_loud_shad_enchant({
																type: [WorkRelationDisplayBackward, WorkRelationDisplayForward][
																	dir
																][tp](),
																name: ''
															})}
															<ul class="ml-2">
																{#each relations as r, j (j)}
																	{@const isA = r.A_id === data.id}
																	{@const w = data.relations[1].find(
																		(w) => w.id === (isA ? r.B_id : r.A_id)
																	)!}
																	{@const thisChId = isA ? r.A_chapter_id : r.B_chapter_id}
																	{@const thisChName = isA ? r.A_chapter_name : r.B_chapter_name}
																	{@const thisChOrder = isA ? r.A_chapter_order : r.B_chapter_order}
																	{@const otherChId = isA ? r.B_chapter_id : r.A_chapter_id}
																	{@const otherChName = isA ? r.B_chapter_name : r.A_chapter_name}
																	{@const otherChOrder = isA
																		? r.B_chapter_order
																		: r.A_chapter_order}
																	<li>
																		{#if thisChId && thisChOrder != null}
																			<span
																				class="text-otodb-content-fainter whitespace-nowrap"
																				title={thisChName
																					? `#${thisChOrder + 1} ${thisChName}`
																					: `#${thisChOrder + 1}`}
																			>
																				[#{thisChOrder + 1}]
																			</span>
																		{/if}
																		<a
																			href="/work/{w.id}{otherChId && otherChOrder != null
																				? `?chapter=${otherChOrder + 1}`
																				: ''}"
																		>
																			#{w.id} - {w.title}
																		</a>
																		{#if otherChId && otherChOrder != null}
																			<span
																				class="text-otodb-content-fainter"
																				title={otherChName
																					? `#${otherChOrder + 1} ${otherChName}`
																					: `#${otherChOrder + 1}`}
																			>
																				(#{otherChOrder + 1}{otherChName ? ` ${otherChName}` : ''})
																			</span>
																		{/if}
																	</li>
																{/each}
															</ul>
														</li>
													{/each}
												{/each}
											{/if}
										</ul>
									</td>
								</tr>
							{/if}
							<tr>
								<th class="w-24">{m.good_dark_bumblebee_spur()}</th>
								<td>{RatingNames[data.rating]()}</td>
							</tr>
						</tbody>
					</table>
				</div>
				{#if data.user}
					<div class="mt-2 w-full">
						<h2>{m.watery_sunny_seal_heal()}</h2>
						<table class="w-full">
							<tbody>
								<tr>
									<th class="w-24">{m.stale_loose_squid_cut()}</th>
									<td class="relative">
										<button onclick={showLists}>
											{m.proud_every_goat_affirm()}
										</button>
										{#if userListsShown}
											<table class="bg-otodb-bg-primary absolute left-0 z-20 max-w-full border">
												<tbody>
													{#each userLists as list, i (i)}
														<tr>
															<td class="p-0">
																<label class="flex cursor-pointer items-center gap-2 px-1 py-0.5">
																	<input
																		type="checkbox"
																		checked={list[1]}
																		oninput={() => {
																			toggleWork(list[0].id);
																		}}
																	/>
																	{list[0].name}
																</label>
															</td>
															<td class="p-0">
																<a
																	class="flex h-full items-center justify-center px-1"
																	href="/list/{list[0].id}">»</a
																>
															</td>
														</tr>
													{/each}
													<tr>
														<td colspan="2">
															<a class="flex items-center px-1 py-0.5" href="/list/new"
																>{m.plane_inner_chipmunk_race()}</a
															>
														</td>
													</tr>
												</tbody>
											</table>
										{/if}
									</td>
								</tr>
								{#if data.status === Status.Approved && !data?.pending_flag}
									<tr>
										<th class="w-24">{m.nimble_gaudy_scallop_fold()}</th>
										<td>
											<button
												{@attach dirtyClick(async () => {
													const reason = prompt(m.royal_big_chipmunk_absorb());
													if (!reason?.trim()) {
														// Show message
														alert(
															m.fun_bland_llama_twirl({
																thing: m.royal_big_chipmunk_absorb()
															})
														);
														return;
													}
													const { error } = await client.POST('/api/work/flag', {
														fetch,
														params: {
															query: { work_id: data.id, reason }
														}
													});
													if (!error) location.reload();
												})}
											>
												{m.nimble_gaudy_scallop_fold()}
											</button>
										</td>
									</tr>
								{/if}
								{#if data.status === Status.Delisted && !data?.pending_appeal}
									<tr>
										<th class="w-24">{m.key_last_racoon_clasp()}</th>
										<td>
											<button
												{@attach dirtyClick(async () => {
													const reason = prompt(m.zippy_dark_mayfly_cut());
													if (!reason?.trim()) {
														// Show message
														alert(
															m.fun_bland_llama_twirl({
																thing: m.zippy_dark_mayfly_cut()
															})
														);
														return;
													}
													const { error } = await client.POST('/api/work/appeal', {
														fetch,
														params: {
															query: { work_id: data.id, reason }
														}
													});
													if (!error) location.reload();
												})}
											>
												{m.key_last_racoon_clasp()}
											</button>
										</td>
									</tr>
								{/if}
							</tbody>
						</table>
					</div>
				{/if}
			</div>
		</div>
		<div class={['mt-2 flex flex-row flex-wrap gap-x-3 border-t', { hidden: !data.tags.length }]}>
			{#each groupedTags as [cat, tags] (cat)}
				<span
					class="mt-4 border-l-2 px-3 pb-2"
					style="border-color: {WorkTagCategoryMap[cat]
						.color};background-color: color-mix(in hsl, {WorkTagCategoryMap[cat]
						.color}, transparent 85%);"
				>
					<h5 class="my-2 font-bold">
						{WorkTagCategoryMap[cat].nameFn()}
					</h5>
					<ul class="flex list-none flex-wrap gap-2">
						{#each merge_paths(tags) as tree, j (j)}
							<li class="m-0">
								<WorkTagTree {tree} dimmedSlugs={tagDisplay.dimmedByCat.get(cat)} />
							</li>
						{/each}
					</ul>
				</span>
			{/each}
		</div>
		{#if data.wiki_page.length > 0}
			<hr class="my-2" />
			<WikiView wiki_page={data.wiki_page} />
		{/if}
	</div>
</Section>

<Section
	title={m.extra_brave_tapir_skip()}
	menuLinks={data.user
		? [{ pathname: `upload/add?for_work=${data.id}`, title: m.helpful_away_jay_succeed() }]
		: []}
>
	<div class="mt-2 flex w-full flex-col gap-y-4">
		{#each data.sources as src, i (i)}
			<div
				class={[
					'w-full border px-4 py-2',
					src.work_status !== 0 ? 'bg-otodb-bg-fainter text-otodb-content-fainter' : '',
					{ 'outline-4 outline-sky-600': src.is_pending }
				]}
			>
				<div class="flex items-start justify-between gap-2">
					<div class="min-w-0 text-lg wrap-anywhere">
						<strong>
							<a
								href={src.url}
								target="_blank"
								rel="noopener noreferrer"
								class={[src.work_status !== 0 ? 'text-otodb-content-fainter' : '']}
							>
								{PlatformNames[src.platform]}
								{src.work_origin === WorkOrigin.Author
									? ''
									: ' ' + WorkOriginNames[src.work_origin]()}
								-
								{src.title || src.url}
							</a>
						</strong>
						<a href="/upload/{src.id}" class="ml-2 text-sm">»</a>
					</div>
					{#if data.user}
						<span class="shrink-0">
							<RefreshButton source={src} />
						</span>
					{/if}
				</div>

				<div class="mt-2 flex flex-wrap gap-x-2">
					<div>
						{m.super_agent_pigeon_aim()}:
						<strong>
							<date>
								{#if src.published_date}
									{src.published_date}
								{:else}
									{m.simple_less_marlin_enchant()}
								{/if}
							</date>
						</strong>
					</div>
					<div>
						{m.large_polite_otter_thrive()}:
						<strong>
							{WorkOriginNames[src.work_origin]()}
						</strong>
					</div>
					<div>
						{m.civil_trick_oryx_clap()}:
						<strong>{WorkStatusNames[src.work_status]()}</strong>
					</div>
					<div>
						{m.big_dry_seahorse_succeed()}:
						<strong>
							{#if src.work_width}
								{src.work_width}x{src.work_height}
							{:else}
								{m.simple_less_marlin_enchant()}
							{/if}
						</strong>
					</div>
					<div>
						{m.nice_tense_mule_grasp()}:
						<strong>
							{#if src.work_duration}
								{Math.floor(src.work_duration / 60)}:{('0' + (src.work_duration % 60)).slice(-2)}
							{:else}
								{m.simple_less_marlin_enchant()}
							{/if}
						</strong>
					</div>
					{#if src.segments?.length}
						<div>
							{m.segment_segments()}:
							<strong>
								{src.segments
									.map((s) => `${formatTimeMs(s.start_ms)}–${formatTimeMs(s.end_ms)}`)
									.join(', ')}
								({formatTimeMs(totalSegmentDurationMs(src.segments))})
							</strong>
						</div>
					{/if}
				</div>
				<div class="my-2">
					<details>
						<summary>{m.clear_lucky_peacock_pick()}</summary>
						<div class="external-link-icon wrap-anywhere whitespace-pre-wrap">
							<!-- eslint-disable-next-line svelte/no-at-html-tags -->
							{@html autolinkDescription(src.description ?? '')}
						</div>
					</details>
				</div>
			</div>
		{/each}
	</div>
</Section>

{#await data.similar}
	<!-- Blank -->
{:then similar}
	{#if similar?.length}
		<Section title={m.topical_main_beaver_walk()}>
			<div class="grid grid-cols-[repeat(auto-fill,minmax(192px,1fr))] gap-x-4 gap-y-4">
				{#each similar as s, i (i)}
					<WorkCard work={s} />
				{/each}
			</div>
		</Section>
	{/if}
{/await}

<Section title={m.same_broad_haddock_pinch()}>
	<CommentTree
		comments={data.comments}
		user={data.user ?? null}
		model={ModelsWithComments.mediawork}
		pk={data.id}
	/>
</Section>

<style>
	.description-cell {
		white-space: pre-wrap;
		max-height: 15em;
		overflow-y: auto;
		overflow-wrap: anywhere;
	}
	th {
		white-space: nowrap;
	}
	.chapter-play-btn {
		display: inline-flex;
		align-items: center;
		padding: 0 0.35rem;
		font-size: 0.75rem;
		line-height: 1.25;
		vertical-align: 0.08em;
		white-space: nowrap;
		border: 1px solid var(--otodb-color-content-faint);
		background-color: var(--otodb-color-bg-primary);
		cursor: pointer;
		&:hover {
			background-color: var(--otodb-color-bg-fainter);
		}
	}
</style>
