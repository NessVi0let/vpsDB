<script lang="ts">
	import Banner from '$lib/Banner.svelte';
	import client from '$lib/api';
	import { dirtyEnhance } from '$lib/dirty';
	import DisplayText from '$lib/DisplayText.svelte';
	import DraftRelationEditor, { type DraftRelationRow } from '$lib/DraftRelationEditor.svelte';
	import { enumValues, RatingNames, WorkOriginNames, WorkStatusNames } from '$lib/enums';
	import { m } from '$lib/paraglide/messages.js';
	import { Rating, WorkRelationTypes, type components } from '$lib/schema.js';
	import Section from '$lib/Section.svelte';
	import SourcesViewer from '$lib/SourcesViewer.svelte';
	import type { EditableChapterOption } from '$lib/TagEditTable.svelte';
	import TagsEditor, { type ExtraSuggestedTag } from '$lib/TagsEditor.svelte';
	import TimeRangeInput, {
		emptyRangeParts,
		msToRangeParts,
		rangePartsToMs,
		type TimeRangeParts
	} from '$lib/TimeRangeInput.svelte';
	import { autolinkDescription } from '$lib/ui.js';
	import WorkField from '$lib/WorkField.svelte';
	import { SvelteMap, SvelteSet } from 'svelte/reactivity';

	type ThinWork = components['schemas']['ThinWorkSchema'];
	type FullWork = components['schemas']['WorkSchema'];

	let { data } = $props();

	let mode: 'create' | 'bind' = $state('create');
	let sourceArray = $derived([data.source]);

	let tags = $state<string[]>([]);

	let title = $state(data.suggestions?.title ?? data.source.title ?? '');
	let description = $state(data.suggestions?.description ?? data.source.description ?? '');
	let rating: Rating | null = $state(null);
	let bindWork = $state<components['schemas']['WorkSchema'] | null>(null);

	let cache: Record<string, components['schemas']['TagWorkInstanceThinSchema']> = $state({});

	// Unified chapters & segments (pre-populated from YouTube chapters if detected)
	interface DraftChapter {
		uid: string;
		selected: boolean;
		tr: HTMLTableRowElement | null;
		name: string;
		range: TimeRangeParts;
		linkedWork: ThinWork | null;
		linkPick: ThinWork | null;
	}
	let chapterUidSeq = 0;
	const detectedYtChapters = data.suggestions?.chapters ?? [];
	let draftChapters = $state<DraftChapter[]>(
		detectedYtChapters.slice(0, 20).map((ch) => ({
			uid: `ch-${++chapterUidSeq}`,
			selected: false,
			tr: null,
			name: ch.title,
			range: msToRangeParts(ch.start_ms, ch.end_ms),
			linkedWork: null,
			linkPick: null
		}))
	);

	let ch_last_clicked_index: number | null = $state(null);
	let ch_last_entered_index: number | null = $state(null);
	let ch_last_lo = $derived(
		ch_last_clicked_index !== null ? Math.min(ch_last_clicked_index, ch_last_entered_index!) : null
	);
	let ch_last_hi = $derived(
		ch_last_clicked_index !== null ? Math.max(ch_last_clicked_index, ch_last_entered_index!) : null
	);
	const any_ch_selected = $derived(draftChapters.some((c) => c.selected));
	const all_ch_selected = $derived(
		draftChapters.length > 0 && draftChapters.every((c) => c.selected)
	);

	const moveDraftChapter = (idx: number, delta: -1 | 1) => {
		const target = idx + delta;
		if (target < 0 || target >= draftChapters.length) return;
		const [item] = draftChapters.splice(idx, 1);
		draftChapters.splice(target, 0, item);
	};

	const removeDraftChapter = (index: number) => {
		draftChapters.splice(index, 1);
	};

	const removeSelectedDraftChapters = () => {
		draftChapters = draftChapters.filter((c) => !c.selected);
	};

	const setChapterCount = (nextCount: number) => {
		const clamped = Math.max(0, Math.min(20, Math.floor(nextCount || 0)));
		while (draftChapters.length < clamped) {
			draftChapters.push({
				uid: `ch-${++chapterUidSeq}`,
				selected: false,
				tr: null,
				name: '',
				range: emptyRangeParts(),
				linkedWork: null,
				linkPick: null
			});
		}
		if (draftChapters.length > clamped) {
			draftChapters.splice(clamped);
		}
	};

	let chapterOptions = $derived<EditableChapterOption[]>(
		draftChapters.map((ch, idx) => ({
			key: ch.uid,
			index: idx,
			name: ch.name || ch.linkedWork?.title || `#${idx + 1}`
		}))
	);

	// Relations UI (placed below tags; identical bulk controls to RelationEditor)
	let draftRelations = $state<DraftRelationRow[]>([]);
	let relatedWorkDetails = $state<Record<string, FullWork>>({});

	const ensureWorkDetails = async (workId: string) => {
		if (relatedWorkDetails[workId]) return;
		const { data: full } = await client.GET('/api/work/work', {
			fetch,
			params: { query: { work_id: workId } }
		});
		if (full) {
			relatedWorkDetails[workId] = full;
		}
	};

	const autoFillChapterFromWork = (uid: string, work: ThinWork) => {
		const ch = draftChapters.find((c) => c.uid === uid);
		if (!ch) return;
		ch.linkedWork = work;
		if (!ch.name.trim() && work.title) {
			ch.name = work.title;
		}
	};

	// Derive extra tag suggestions from related works (excluding Respect; filtered by chapter when selected) and chapter linked works
	let extraSuggestions = $derived.by<ExtraSuggestedTag[]>(() => {
		const out: ExtraSuggestedTag[] = [];
		const addedWorkIds = new SvelteSet<string>();

		for (const rel of draftRelations) {
			if (rel.relation === WorkRelationTypes.Respect) continue;
			const full = relatedWorkDetails[rel.item.id];
			if (!full) continue;
			addedWorkIds.add(full.id);

			const isCollab = rel.relation === WorkRelationTypes.Collab_Part;
			const targetChapterId = !isCollab || rel.swapped ? rel.targetChapterId : null;
			const selfChapterUid = !isCollab || !rel.swapped ? rel.chapterUid : null;

			if (targetChapterId) {
				for (const t of full.tags) {
					const ca = (t.chapter_assignments ?? []).find((a) => a.chapter_id === targetChapterId);
					if (!ca) continue;
					out.push({
						tag: t,
						sample: ca.sample ?? t.sample,
						creator_roles: ca.creator_roles ?? t.creator_roles,
						autoChapterKey: selfChapterUid
					});
				}
			} else {
				for (const t of full.tags) {
					out.push({
						tag: t,
						sample: t.sample,
						creator_roles: t.creator_roles,
						autoChapterKey: selfChapterUid
					});
				}
			}
		}

		for (const ch of draftChapters) {
			if (!ch.linkedWork || addedWorkIds.has(ch.linkedWork.id)) continue;
			const full = relatedWorkDetails[ch.linkedWork.id];
			if (!full) continue;
			for (const t of full.tags) {
				out.push({
					tag: t,
					sample: t.sample,
					creator_roles: t.creator_roles,
					autoChapterKey: ch.uid
				});
			}
		}
		return out;
	});

	let uidToIndex = $derived(new SvelteMap(draftChapters.map((c, idx) => [c.uid, idx])));

	let tagsJson = $derived(
		JSON.stringify(
			tags
				.filter((t) => cache[t])
				.map((t) => ({
					slug: cache[t].slug,
					name: cache[t].name,
					sample: cache[t].sample,
					roles: cache[t].creator_roles,
					chapters: (cache[t].chapter_assignments ?? [])
						.map((a) => {
							const idx = uidToIndex.get(a.chapter_id);
							if (idx === undefined) return null;
							return {
								chapter_index: idx,
								sample: a.sample ?? null,
								roles: a.creator_roles ?? null
							};
						})
						.filter((x) => x !== null)
				}))
		)
	);

	let chaptersJson = $derived(
		JSON.stringify(
			draftChapters.map((ch, idx) => {
				const relLinkedId =
					draftRelations.find(
						(r) =>
							!r.swapped && r.relation === WorkRelationTypes.Collab_Part && r.chapterUid === ch.uid
					)?.item.id ?? null;
				return {
					name: (ch.name.trim() || ch.linkedWork?.title || '').slice(0, 500),
					order: idx,
					linked_work_id: ch.linkedWork?.id ?? relLinkedId
				};
			})
		)
	);

	let segmentsJson = $derived(
		JSON.stringify(
			draftChapters
				.map((ch, idx) => {
					const range = rangePartsToMs(ch.range);
					if (!range) return null;
					return {
						start_ms: range.start_ms,
						end_ms: range.end_ms,
						label: (ch.name.trim() || ch.linkedWork?.title || '').slice(0, 200),
						chapter_index: idx
					};
				})
				.filter((x) => x !== null)
		)
	);

	let relationsJson = $derived(
		JSON.stringify(
			draftRelations.map((r) => ({
				other_work_id: r.item.id,
				swapped: r.swapped,
				relation: r.relation,
				target_chapter_id:
					r.relation !== WorkRelationTypes.Collab_Part || r.swapped ? r.targetChapterId : null,
				chapter_index:
					(r.relation !== WorkRelationTypes.Collab_Part || !r.swapped) && r.chapterUid
						? (uidToIndex.get(r.chapterUid) ?? null)
						: null
			}))
		)
	);

	let chapterValidationError = $state<string | null>(null);
</script>

<svelte:window
	onmousemove={(e) => {
		if (e.buttons !== 1 || ch_last_clicked_index === null) return;
		ch_last_entered_index = draftChapters
			.map((el) => el.tr!.getBoundingClientRect().top)
			.findIndex(
				(top, i, arr) => top <= e.clientY && (i + 1 === arr.length || e.clientY < arr[i + 1])
			);
	}}
	onmouseup={() => {
		if (ch_last_clicked_index !== null)
			for (let i = ch_last_lo!; i <= ch_last_hi!; i++)
				draftChapters[i].selected = draftChapters[ch_last_clicked_index].selected;
		ch_last_entered_index = ch_last_clicked_index = null;
	}}
/>

<Section
	title={data.source.title || `#${data.source.id}`}
	type={m.extra_brave_tapir_skip()}
	menuLinks={data.links}
>
	{#if data.source.is_pending}
		<Banner variant="info" title={m.brisk_lucky_heron_mend()} />
	{/if}
	<div class="@container">
		<div class="flex w-full flex-col @[720px]:flex-row">
			<div class="w-full shrink-0 @[720px]:w-[480px]">
				<SourcesViewer
					user={data.user}
					sources={sourceArray}
					thumbnail={data.source.thumbnail}
					thumbnailAlt={data.source.title ?? ''}
				/>
			</div>
			<div class="mt-2 min-w-0 grow @[720px]:mt-0 @[720px]:ml-2">
				<table class="w-full">
					<tbody>
						<tr>
							<th class="w-24">{m.large_factual_octopus_exhale()}</th>
							<td class="wrap-anywhere"><DisplayText value={data.source.title} /></td>
						</tr>
						<tr>
							<th class="w-24">{m.clear_lucky_peacock_pick()}</th>
							<td>
								<div class="description-cell external-link-icon">
									<!-- eslint-disable-next-line svelte/no-at-html-tags -->
									{@html autolinkDescription(data.source.description ?? '')}
								</div>
							</td>
						</tr>
						<tr>
							<th class="w-24">{m.super_agent_pigeon_aim()}</th>
							<td>
								{#if data.source.published_date}
									{data.source.published_date}
								{:else}
									{m.simple_less_marlin_enchant()}
								{/if}
							</td>
						</tr>
						<tr>
							<th class="w-24">{m.large_polite_otter_thrive()}</th>
							<td>{WorkOriginNames[data.source.work_origin]()}</td>
						</tr>
						<tr>
							<th class="w-24">{m.civil_trick_oryx_clap()}</th>
							<td>{WorkStatusNames[data.source.work_status]()}</td>
						</tr>
						<tr>
							<th class="w-24">{m.big_dry_seahorse_succeed()}</th>
							<td>
								{#if data.source.work_width}
									{data.source.work_width}x{data.source.work_height}
								{:else}
									{m.simple_less_marlin_enchant()}
								{/if}
							</td>
						</tr>
						<tr>
							<th class="w-24">{m.nice_tense_mule_grasp()}</th>
							<td>
								{#if data.source.work_duration}
									{Math.floor(data.source.work_duration / 60)}:{(
										'0' +
										(data.source.work_duration % 60)
									).slice(-2)}
								{:else}
									{m.simple_less_marlin_enchant()}
								{/if}
							</td>
						</tr>
						<tr>
							<th class="w-24">URL</th>
							<td class="break-all"
								><a href={data.source.url} target="_blank" rel="noopener">{data.source.url}</a></td
							>
						</tr>
						{#if data.isBound}
							<tr>
								<th class="w-24">{m.grand_merry_fly_succeed()}</th>
								<td
									><a href="/work/{data.source.media}"
										>{data.source.media_title ||
											`${m.grand_merry_fly_succeed()} #${data.source.media}`}</a
									></td
								>
							</tr>
						{/if}
					</tbody>
				</table>
			</div>
		</div>
	</div>

	{#if !data.isBound}
		<div class="mt-4 mb-4 flex flex-wrap gap-2">
			<label
				class={[
					'cursor-pointer border px-4 py-1',
					mode === 'create' ? 'bg-otodb-content-primary text-otodb-bg-primary' : ''
				]}
			>
				<input type="radio" value="create" bind:group={mode} class="hidden" />
				{m.careful_red_cow_evoke()}
			</label>
			<label
				class={[
					'cursor-pointer border px-4 py-1',
					mode === 'bind' ? 'bg-otodb-content-primary text-otodb-bg-primary' : ''
				]}
			>
				<input type="radio" value="bind" bind:group={mode} class="hidden" />
				{m.formal_ok_fly_buzz()}
			</label>
		</div>

		{#if mode === 'create'}
			<form
				method="POST"
				action="?/create"
				onsubmit={(e) => {
					chapterValidationError = null;
					const parsed: { start_ms: number; end_ms: number }[] = [];
					for (let i = 0; i < draftChapters.length; i++) {
						const r = rangePartsToMs(draftChapters[i].range);
						if (!r) {
							e.preventDefault();
							chapterValidationError = `チャプター #${i + 1}: 区間（分:秒 - 分:秒）を正しく入力してください（開始 < 終了、秒は 00〜59）。`;
							return;
						}
						parsed.push(r);
					}
					parsed.sort((a, b) => a.start_ms - b.start_ms || a.end_ms - b.end_ms);
					for (let i = 1; i < parsed.length; i++) {
						if (parsed[i - 1].end_ms > parsed[i].start_ms) {
							e.preventDefault();
							chapterValidationError =
								'チャプターの区間が重複しています。重ならないように修正してください。';
							return;
						}
					}
				}}
				use:dirtyEnhance
			>
				<div class="overflow-x-auto">
					<table class="w-full">
						<tbody>
							<tr>
								<th><label for="title">{m.large_factual_octopus_exhale()}</label></th>
								<td>
									<input id="title" name="title" type="text" class="w-full" bind:value={title} />
								</td>
							</tr>
							<tr>
								<th><label for="description">{m.clear_lucky_peacock_pick()}</label></th>
								<td>
									<textarea
										id="description"
										name="description"
										class="h-32 w-full"
										bind:value={description}
									></textarea>
								</td>
							</tr>
							<tr>
								<th><label>{m.good_dark_bumblebee_spur()}</label></th>
								<td>
									<div class="flex flex-wrap gap-2">
										{#each enumValues(Rating) as r, i (i)}
											<label
												class={[
													'relative cursor-pointer border px-3 py-1',
													rating === r && 'bg-otodb-content-primary text-otodb-bg-primary'
												]}
											>
												<input
													type="radio"
													name="rating"
													value={r}
													bind:group={rating}
													class="absolute inset-0 cursor-pointer opacity-0"
													required
												/>
												{RatingNames[r]()}
											</label>
										{/each}
									</div>
								</td>
							</tr>
							<tr>
								<th>{m.chapter_chapters()}</th>
								<td>
									{#if detectedYtChapters.length > 0}
										<div class="text-otodb-content-fainter mb-1.5">
											{m.chapter_youtube_detected({ count: detectedYtChapters.length })}
										</div>
									{/if}
									<div class="mb-2 flex items-center gap-2">
										<label class="inline-flex items-center gap-1">
											<span>{m.chapter_chapters()}:</span>
											<input
												type="number"
												min="0"
												max="20"
												class="chapter-count-input"
												value={draftChapters.length}
												oninput={(e) => {
													const raw = e.currentTarget.value.trim();
													if (raw !== '') setChapterCount(Number(raw));
												}}
												onchange={(e) => {
													const raw = e.currentTarget.value.trim();
													setChapterCount(raw === '' ? 0 : Number(raw));
													e.currentTarget.value = String(draftChapters.length);
												}}
											/>
										</label>
									</div>
									{#if chapterValidationError}
										<p class="mb-2 text-red-500">{chapterValidationError}</p>
									{/if}
									{#if draftChapters.length > 0}
										<div class="overflow-x-auto">
											<table class="chapter-table w-full">
												<thead>
													<tr>
														<th class="w-px whitespace-nowrap">
															<input
																type="checkbox"
																checked={all_ch_selected}
																indeterminate={!all_ch_selected && any_ch_selected}
																onchange={(e) => {
																	e.stopPropagation();
																	const v = e.currentTarget.checked;
																	draftChapters.forEach((c) => (c.selected = v));
																}}
															/>
														</th>
														<th class="w-px whitespace-nowrap">#</th>
														<th class="w-px whitespace-nowrap">
															{m.segment_col()}<span class="required-mark">*</span>
														</th>
														<th class="w-full">{m.segment_label()}</th>
														<th class="w-px whitespace-nowrap">{m.chapter_standalone()}</th>
														<th class="w-px whitespace-nowrap">
															<button
																type="button"
																disabled={!any_ch_selected}
																onclick={removeSelectedDraftChapters}
															>
																{m.even_alert_grebe_taste()}
															</button>
														</th>
													</tr>
												</thead>
												<tbody>
													{#each draftChapters as ch, ci (ch.uid)}
														<tr bind:this={ch.tr}>
															<td
																class="w-px whitespace-nowrap"
																onmousedown={(e) => {
																	if (e.button !== 0) return;
																	e.preventDefault();
																	if (e.shiftKey) {
																		const lo = draftChapters.findIndex((c) => c.selected);
																		const hi = draftChapters.findLastIndex((c) => c.selected);
																		if (lo !== -1 && hi !== -1) {
																			if (ci < lo)
																				for (let k = ci; k < lo; k++)
																					draftChapters[k].selected = true;
																			else if (ci > hi)
																				for (let k = hi + 1; k <= ci; k++)
																					draftChapters[k].selected = true;
																			else ch.selected = !ch.selected;
																		}
																	} else {
																		ch.selected = !ch.selected;
																	}
																	ch_last_entered_index = ch_last_clicked_index = ci;
																}}
															>
																<input
																	type="checkbox"
																	checked={ch_last_clicked_index !== null &&
																	ch_last_lo! <= ci &&
																	ci <= ch_last_hi!
																		? draftChapters[ch_last_clicked_index].selected
																		: ch.selected}
																	onclick={(e) => e.preventDefault()}
																	onkeydown={(e) => {
																		if (e.key === ' ') {
																			e.preventDefault();
																			ch.selected = !ch.selected;
																		}
																	}}
																/>
															</td>
															<td class="w-px whitespace-nowrap">
																<span class="inline-block w-5 text-right tabular-nums"
																	>{ci + 1}</span
																>
																<button
																	type="button"
																	disabled={ci === 0}
																	onclick={() => moveDraftChapter(ci, -1)}>↑</button
																><button
																	type="button"
																	disabled={ci === draftChapters.length - 1}
																	onclick={() => moveDraftChapter(ci, 1)}>↓</button
																>
															</td>
															<td class="w-px whitespace-nowrap">
																<TimeRangeInput bind:value={ch.range} required={true} />
															</td>
															<td class="w-full">
																<input
																	type="text"
																	class="w-full"
																	placeholder={m.chapter_name_placeholder()}
																	bind:value={ch.name}
																/>
															</td>
															<td class="w-px">
																{#if ch.linkedWork}
																	<div class="flex max-w-48 items-center justify-between gap-1">
																		<a
																			href="/work/{ch.linkedWork.id}"
																			target="_blank"
																			class="min-w-0 truncate"
																		>
																			#{ch.linkedWork.id}{ch.linkedWork.title
																				? ` - ${ch.linkedWork.title}`
																				: ''}
																		</a>
																		<button
																			type="button"
																			class="shrink-0"
																			onclick={() => (ch.linkedWork = null)}
																		>
																			×
																		</button>
																	</div>
																{:else}
																	<div class="standalone-field relative w-fit">
																		<WorkField
																			bind:value={ch.linkPick}
																			oninput={(_el, w) => {
																				if (w) {
																					ch.linkedWork = w;
																					if (!ch.name.trim() && w.title) {
																						ch.name = w.title;
																					}
																					ensureWorkDetails(w.id);
																				}
																				ch.linkPick = null;
																			}}
																		/>
																	</div>
																{/if}
															</td>
															<td class="w-px whitespace-nowrap">
																<button type="button" onclick={() => removeDraftChapter(ci)}>
																	{m.even_alert_grebe_taste()}
																</button>
															</td>
														</tr>
													{/each}
												</tbody>
											</table>
										</div>
									{/if}
									<input type="hidden" name="chapters_json" value={chaptersJson} />
									<input type="hidden" name="segments_json" value={segmentsJson} />
								</td>
							</tr>
							<tr>
								<th><label>{m.empty_legal_chicken_taste()}</label></th>
								<td>
									<TagsEditor
										bind:tags
										bind:cache
										suggestions={data.suggestions}
										{extraSuggestions}
										chapters={chapterOptions}
									/>
									<input type="hidden" name="tags_json" value={tagsJson} />
								</td>
							</tr>
							<tr>
								<th>{m.alive_these_jay_pick()}</th>
								<td>
									<DraftRelationEditor
										bind:relations={draftRelations}
										{draftChapters}
										{relatedWorkDetails}
										onAddWork={(w) => ensureWorkDetails(w.id)}
										onSelectChapterForWork={autoFillChapterFromWork}
									/>
									<input type="hidden" name="relations_json" value={relationsJson} />
								</td>
							</tr>
						</tbody>
					</table>
				</div>
				<input type="submit" class="mt-2" />
			</form>
		{:else}
			<form method="POST" action="?/bind" use:dirtyEnhance>
				<input type="hidden" name="source_url" value={data.source.url} />
				<table>
					<tbody>
						<tr>
							<th><label>{m.grand_merry_fly_succeed()}</label></th>
							<td><WorkField bind:value={bindWork} name="work_id" /></td>
						</tr>
					</tbody>
				</table>
				<input type="submit" class="mt-2" />
			</form>
		{/if}
	{/if}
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
	.chapter-count-input {
		width: 3.25rem;
	}
	.required-mark {
		color: var(--otodb-color-del);
	}
	.standalone-field :global(table) {
		right: 0;
		min-width: max-content;
	}
	.chapter-table th {
		font-weight: normal;
	}
	.chapter-table tbody > tr:has(input[type='checkbox']:checked) {
		background-color: color-mix(
			in hsl,
			var(--otodb-color-bg-faint) 60%,
			var(--otodb-color-content-fainter)
		);

		&:hover {
			background-color: color-mix(
				in hsl,
				var(--otodb-color-bg-faint) 40%,
				var(--otodb-color-content-fainter)
			);
		}
	}
</style>
