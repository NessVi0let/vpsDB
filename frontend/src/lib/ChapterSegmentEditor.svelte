<script lang="ts">
	import client from '$lib/api';
	import ExternalEmbed from '$lib/ExternalEmbed/ExternalEmbed.svelte';
	import { getPlatformSegmentSupport } from '$lib/ExternalEmbed/segmentController';
	import TimeRangeInput, {
		emptyRangeParts,
		msToRangeParts,
		rangePartsToMs,
		type TimeRangeParts
	} from '$lib/TimeRangeInput.svelte';
	import { PlatformNames, WorkOriginNames } from '$lib/enums';
	import { m } from '$lib/paraglide/messages';
	import { Platform, WorkOrigin, WorkStatus, type components } from '$lib/schema';
	import WorkField from '$lib/WorkField.svelte';

	type Chapter = components['schemas']['WorkChapterSchema'];
	type Source = components['schemas']['WorkSourceSchema'];
	type ThinWork = components['schemas']['ThinWorkSchema'];

	interface Props {
		workId: string;
		initChapters: Chapter[];
		sources: Source[];
	}

	let { workId, initChapters, sources }: Props = $props();

	interface UnifiedChapterRow {
		uid: string;
		selected: boolean;
		tr: HTMLTableRowElement | null;
		id: string | null;
		name: string;
		linked_work_id: string | null;
		linked_work_title: string | null;
		linkPick: ThinWork | null;
		range: TimeRangeParts;
	}

	let uidSeq = 0;
	let selectedSourceIdx = $state(0);
	let selectedSource = $derived(sources[selectedSourceIdx] ?? null);
	let canEmbedSource = $derived(
		!!selectedSource && selectedSource.work_status !== WorkStatus.Down && !!selectedSource.source_id
	);
	let canSeekSource = $derived(
		canEmbedSource &&
			selectedSource !== null &&
			getPlatformSegmentSupport(selectedSource.platform) !== 'none'
	);

	// Allow copying segments from other sources whose duration matches (within 2s for platform encoding/rounding differences)
	const DURATION_MATCH_TOLERANCE_SEC = 2;
	let copyableSources = $derived.by(() => {
		if (!selectedSource || selectedSource.work_duration == null) return [];
		const targetDuration = selectedSource.work_duration;
		return sources.filter(
			(s) =>
				s.id !== selectedSource.id &&
				(s.segments?.length ?? 0) > 0 &&
				s.work_duration != null &&
				Math.abs(s.work_duration - targetDuration) <= DURATION_MATCH_TOLERANCE_SEC
		);
	});
	let copySourceId = $state('');

	$effect(() => {
		if (!copyableSources.some((s) => s.id === copySourceId)) {
			copySourceId = copyableSources[0]?.id ?? '';
		}
	});

	function formatSourceLabel(s: Source, allList: Source[] = sources): string {
		const base = `${PlatformNames[s.platform]}${
			s.work_origin === WorkOrigin.Author ? '' : ' ' + WorkOriginNames[s.work_origin]()
		}`;
		const dupCount = allList.filter(
			(other) => other.platform === s.platform && other.work_origin === s.work_origin
		).length;
		return dupCount > 1 ? `${base} (#${s.id})` : base;
	}

	let rootEl: HTMLDivElement | undefined = $state();
	let showPreview = $state(false);
	let embedRef: ExternalEmbed | undefined = $state();
	let skipSegmentsForSource = $state(false);
	let rows = $state<UnifiedChapterRow[]>([]);
	let formError = $state<string | null>(null);
	let dirty = $state(false);

	let lastSyncKey = '';

	function buildRows(chList: Chapter[], src: Source | null): UnifiedChapterRow[] {
		const segs = src?.segments ?? [];
		const segByChapterId = Object.fromEntries(
			segs.filter((s) => s.chapter_id).map((s) => [s.chapter_id!, s])
		);

		if (chList.length > 0) {
			return chList.map((ch, idx) => {
				const matchedSeg =
					segByChapterId[ch.id] ?? (segs[idx] && !segs[idx].chapter_id ? segs[idx] : undefined);
				return {
					uid: `uch-${++uidSeq}`,
					selected: false,
					tr: null,
					id: ch.id,
					name: ch.name ?? '',
					linked_work_id: ch.linked_work_id ?? null,
					linked_work_title: ch.linked_work_title ?? null,
					linkPick: null,
					range: matchedSeg
						? msToRangeParts(matchedSeg.start_ms, matchedSeg.end_ms)
						: emptyRangeParts()
				};
			});
		}

		if (segs.length > 0) {
			return segs.map((seg) => ({
				uid: `uch-${++uidSeq}`,
				selected: false,
				tr: null,
				id: null,
				name: seg.label ?? '',
				linked_work_id: null,
				linked_work_title: null,
				linkPick: null,
				range: msToRangeParts(seg.start_ms, seg.end_ms)
			}));
		}

		return [];
	}

	$effect(() => {
		const key = `${initChapters.map((c) => `${c.id}:${c.name}:${c.linked_work_id}`).join('|')}__${selectedSource?.id ?? ''}:${(selectedSource?.segments ?? []).map((s) => `${s.id}:${s.start_ms}-${s.end_ms}:${s.chapter_id}`).join('|')}`;
		if (key !== lastSyncKey) {
			lastSyncKey = key;
			rows = buildRows(initChapters, selectedSource);
			const anotherHasSegments = sources.some(
				(s) => s.id !== selectedSource?.id && (s.segments?.length ?? 0) > 0
			);
			skipSegmentsForSource =
				initChapters.length > 0 &&
				(selectedSource?.segments?.length ?? 0) === 0 &&
				anotherHasSegments;
			formError = null;
			dirty = false;
			if (!canEmbedSource) showPreview = false;
		}
	});

	let last_clicked_index: number | null = $state(null);
	let last_entered_index: number | null = $state(null);
	let last_lo = $derived(
		last_clicked_index !== null ? Math.min(last_clicked_index, last_entered_index!) : null
	);
	let last_hi = $derived(
		last_clicked_index !== null ? Math.max(last_clicked_index, last_entered_index!) : null
	);

	const any_selected = $derived(rows.some((r) => r.selected));
	const all_selected = $derived(rows.length > 0 && rows.every((r) => r.selected));

	const markDirty = (el?: HTMLElement) => {
		dirty = true;
		(rootEl ?? el)?.dispatchEvent(new Event('change', { bubbles: true }));
	};

	const setChapterCount = (nextCount: number, el?: HTMLElement) => {
		const clamped = Math.max(0, Math.min(20, Math.floor(nextCount || 0)));
		if (rows.length < clamped) {
			const added: UnifiedChapterRow[] = [];
			for (let i = rows.length; i < clamped; i++) {
				added.push({
					uid: `uch-${++uidSeq}`,
					selected: false,
					tr: null,
					id: null,
					name: '',
					linked_work_id: null,
					linked_work_title: null,
					linkPick: null,
					range: emptyRangeParts()
				});
			}
			rows = [...rows, ...added];
			markDirty(el);
		} else if (rows.length > clamped) {
			rows = rows.slice(0, clamped);
			markDirty(el);
		}
	};

	const moveRow = (idx: number, delta: -1 | 1, el?: HTMLElement) => {
		const target = idx + delta;
		if (target < 0 || target >= rows.length) return;
		const copy = [...rows];
		const [item] = copy.splice(idx, 1);
		copy.splice(target, 0, item);
		rows = copy;
		markDirty(el);
	};

	const removeRow = (idx: number, el?: HTMLElement) => {
		rows = rows.filter((_, i) => i !== idx);
		markDirty(el);
	};

	const removeSelectedRows = (el?: HTMLElement) => {
		rows = rows.filter((r) => !r.selected);
		markDirty(el);
	};

	const previewRow = (row: UnifiedChapterRow) => {
		if (!canSeekSource) return;
		const range = rangePartsToMs(row.range);
		if (!range) return;
		if (!showPreview) {
			showPreview = true;
			setTimeout(() => embedRef?.seekToMs(range.start_ms, true), 400);
		} else {
			embedRef?.seekToMs(range.start_ms, true);
		}
	};

	const copySegmentsFromSource = (fromSource: Source, el?: HTMLElement) => {
		const fromSegs = fromSource.segments ?? [];
		if (fromSegs.length === 0) return;

		formError = null;
		skipSegmentsForSource = false;

		if (rows.length > 0) {
			const segByChapterId = Object.fromEntries(
				fromSegs.filter((s) => s.chapter_id).map((s) => [s.chapter_id!, s])
			);
			for (let idx = 0; idx < rows.length; idx++) {
				const row = rows[idx];
				const matched = (row.id ? segByChapterId[row.id] : undefined) ?? fromSegs[idx];
				if (matched) {
					row.range = msToRangeParts(matched.start_ms, matched.end_ms);
				}
			}
		} else {
			rows = fromSegs.slice(0, 20).map((seg) => ({
				uid: `uch-${++uidSeq}`,
				selected: false,
				tr: null,
				id: null,
				name: seg.label ?? '',
				linked_work_id: null,
				linked_work_title: null,
				linkPick: null,
				range: msToRangeParts(seg.start_ms, seg.end_ms)
			}));
		}

		markDirty(el);
	};

	const loadYouTubeChapters = async (el?: HTMLElement) => {
		if (!selectedSource) return;
		formError = null;
		const { data: ytCh } = await client.GET('/api/upload/source_chapters', {
			fetch,
			params: { query: { source_id: selectedSource.id } }
		});
		if (!ytCh?.length) {
			formError = 'このソースに YouTube チャプター情報が見つかりませんでした。';
			return;
		}
		skipSegmentsForSource = false;
		rows = ytCh.slice(0, 20).map((c, idx) => ({
			uid: `uch-${++uidSeq}`,
			selected: false,
			tr: null,
			id: rows[idx]?.id ?? null,
			name: c.title,
			linked_work_id: rows[idx]?.linked_work_id ?? null,
			linked_work_title: rows[idx]?.linked_work_title ?? null,
			linkPick: null,
			range: msToRangeParts(c.start_ms, c.end_ms)
		}));
		markDirty(el);
	};

	function parseAndValidateSegments():
		| { rowIdx: number; start_ms: number; end_ms: number; label: string }[]
		| null {
		formError = null;
		if (!selectedSource || skipSegmentsForSource) return [];

		const parsedSegments: {
			rowIdx: number;
			start_ms: number;
			end_ms: number;
			label: string;
		}[] = [];

		for (let i = 0; i < rows.length; i++) {
			const range = rangePartsToMs(rows[i].range);
			if (!range) {
				formError = `#${i + 1}: セグメント（分:秒 - 分:秒）を正しく入力してください（開始 < 終了、秒は 00〜59）。`;
				return null;
			}
			parsedSegments.push({
				rowIdx: i,
				start_ms: range.start_ms,
				end_ms: range.end_ms,
				label: rows[i].name.trim() || rows[i].linked_work_title || ''
			});
		}

		const sorted = [...parsedSegments].sort(
			(a, b) => a.start_ms - b.start_ms || a.end_ms - b.end_ms
		);
		for (let i = 1; i < sorted.length; i++) {
			if (sorted[i - 1].end_ms > sorted[i].start_ms) {
				formError = 'セグメントが重複しています。重ならないように修正してください。';
				return null;
			}
		}
		return parsedSegments;
	}

	export function validate(): boolean {
		if (!dirty) return true;
		return parseAndValidateSegments() !== null;
	}

	export async function save(): Promise<boolean> {
		if (!dirty) return true;
		const parsedSegments = parseAndValidateSegments();
		if (parsedSegments === null) return false;

		const { data: savedChapters, error: chErr } = await client.PUT('/api/work/chapters', {
			fetch,
			params: { query: { work_id: workId } },
			body: rows.map((r, idx) => ({
				id: r.id,
				name: (r.name.trim() || r.linked_work_title || '').slice(0, 500),
				order: idx,
				linked_work_id: r.linked_work_id
			}))
		});
		if (chErr || !savedChapters) {
			formError = 'チャプターの保存に失敗しました。';
			return false;
		}

		if (rows.length === 0) {
			for (const src of sources) {
				if ((src.segments?.length ?? 0) === 0) continue;
				const { error: segErr } = await client.PUT('/api/upload/segments', {
					fetch,
					params: { query: { source_id: src.id } },
					body: []
				});
				if (segErr) {
					formError = 'セグメントの保存に失敗しました。';
					return false;
				}
			}
		} else if (selectedSource) {
			const segBody = skipSegmentsForSource
				? []
				: parsedSegments.map((s) => ({
						start_ms: s.start_ms,
						end_ms: s.end_ms,
						label: s.label,
						chapter_id: savedChapters[s.rowIdx]?.id ?? null
					}));
			const { error: segErr } = await client.PUT('/api/upload/segments', {
				fetch,
				params: { query: { source_id: selectedSource.id } },
				body: segBody
			});
			if (segErr) {
				formError =
					'セグメントの保存に失敗しました（動画の総尺を超えていないか確認してください）。';
				return false;
			}
		}

		dirty = false;
		lastSyncKey = '';
		return true;
	}
</script>

<svelte:window
	onmousemove={(e) => {
		if (e.buttons !== 1 || last_clicked_index === null) return;
		last_entered_index = rows
			.map((el) => el.tr!.getBoundingClientRect().top)
			.findIndex(
				(top, i, arr) => top <= e.clientY && (i + 1 === arr.length || e.clientY < arr[i + 1])
			);
	}}
	onmouseup={() => {
		if (last_clicked_index !== null)
			for (let i = last_lo!; i <= last_hi!; i++)
				rows[i].selected = rows[last_clicked_index].selected;
		last_entered_index = last_clicked_index = null;
	}}
/>

<div bind:this={rootEl} class="mt-4 border-t pt-3">
	<h3 class="mb-2 font-bold">{m.chapter_chapters()}</h3>

	{#if sources.length > 1}
		<div class="mb-2 flex flex-wrap items-center gap-1">
			{#each sources as s, si (s.id)}
				<button
					type="button"
					class={[
						'border px-2 py-0.5',
						selectedSourceIdx === si
							? 'bg-otodb-content-primary text-otodb-bg-primary'
							: 'bg-otodb-bg-primary'
					]}
					onclick={() => (selectedSourceIdx = si)}
				>
					{PlatformNames[s.platform]}{s.work_origin === WorkOrigin.Author
						? ''
						: ' ' + WorkOriginNames[s.work_origin]()}{s.segments?.length ? ' ✂' : ''}
				</button>
			{/each}
		</div>
	{/if}

	<div class="mb-2 flex flex-wrap items-center gap-3">
		<label class="inline-flex items-center gap-1">
			<span>{m.chapter_chapters()}:</span>
			<input
				type="number"
				min="0"
				max="20"
				class="chapter-count-input"
				value={rows.length}
				oninput={(e) => {
					const raw = e.currentTarget.value.trim();
					if (raw !== '') setChapterCount(Number(raw), e.currentTarget);
				}}
				onchange={(e) => {
					const raw = e.currentTarget.value.trim();
					setChapterCount(raw === '' ? 0 : Number(raw), e.currentTarget);
					e.currentTarget.value = String(rows.length);
				}}
			/>
		</label>
		{#if selectedSource?.platform === Platform.YouTube}
			<button type="button" onclick={(e) => loadYouTubeChapters(e.currentTarget)}>
				{m.segment_load_youtube()}
			</button>
		{/if}
		{#if copyableSources.length === 1}
			<button
				type="button"
				onclick={(e) => copySegmentsFromSource(copyableSources[0], e.currentTarget)}
			>
				{m.segment_copy_from_source({ source: formatSourceLabel(copyableSources[0]) })}
			</button>
		{:else if copyableSources.length > 1}
			<span class="inline-flex items-center gap-1">
				<select bind:value={copySourceId}>
					{#each copyableSources as cs (cs.id)}
						<option value={cs.id}>{formatSourceLabel(cs, copyableSources)}</option>
					{/each}
				</select>
				<button
					type="button"
					onclick={(e) => {
						const src = copyableSources.find((s) => s.id === copySourceId) ?? copyableSources[0];
						if (src) copySegmentsFromSource(src, e.currentTarget);
					}}
				>
					{m.segment_copy_from_selected()}
				</button>
			</span>
		{/if}
		{#if selectedSource}
			<button type="button" disabled={!canEmbedSource} onclick={() => (showPreview = !showPreview)}>
				{m.segment_test_play()}
				{showPreview && canEmbedSource ? '▲' : '▼'}
			</button>
		{/if}
		{#if sources.length > 1 && selectedSource}
			<label class="inline-flex cursor-pointer items-center gap-1">
				<input
					type="checkbox"
					bind:checked={skipSegmentsForSource}
					onchange={(e) => markDirty(e.currentTarget)}
				/>
				<span>{m.segment_skip_for_source()}</span>
			</label>
		{/if}
	</div>

	{#if showPreview && selectedSource && canEmbedSource}
		<div class="mb-3">
			{#key selectedSource.id}
				<ExternalEmbed
					bind:this={embedRef}
					src={selectedSource}
					width={480}
					height={270}
					autoplay={false}
					enableApi={canSeekSource}
					segmentsOnly={false}
				/>
			{/key}
		</div>
	{/if}

	{#if formError}
		<p class="mb-2 text-red-500">{formError}</p>
	{/if}

	{#if rows.length > 0}
		<div class="overflow-x-auto">
			<table class="chapter-table mb-3 w-full">
				<thead>
					<tr>
						<th class="w-px whitespace-nowrap">
							<input
								type="checkbox"
								checked={all_selected}
								indeterminate={!all_selected && any_selected}
								onchange={(e) => {
									e.stopPropagation();
									const v = e.currentTarget.checked;
									rows.forEach((r) => (r.selected = v));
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
								disabled={!any_selected}
								onclick={(e) => removeSelectedRows(e.currentTarget)}
							>
								{m.even_alert_grebe_taste()}
							</button>
						</th>
					</tr>
				</thead>
				<tbody>
					{#each rows as row, idx (row.uid)}
						<tr bind:this={row.tr}>
							<td
								class="w-px whitespace-nowrap"
								onmousedown={(e) => {
									if (e.button !== 0) return;
									e.preventDefault();
									if (e.shiftKey) {
										const lo = rows.findIndex((r) => r.selected);
										const hi = rows.findLastIndex((r) => r.selected);
										if (lo !== -1 && hi !== -1) {
											if (idx < lo) for (let k = idx; k < lo; k++) rows[k].selected = true;
											else if (idx > hi)
												for (let k = hi + 1; k <= idx; k++) rows[k].selected = true;
											else row.selected = !row.selected;
										}
									} else {
										row.selected = !row.selected;
									}
									last_entered_index = last_clicked_index = idx;
								}}
							>
								<input
									type="checkbox"
									checked={last_clicked_index !== null && last_lo! <= idx && idx <= last_hi!
										? rows[last_clicked_index].selected
										: row.selected}
									onclick={(e) => e.preventDefault()}
									onkeydown={(e) => {
										if (e.key === ' ') {
											e.preventDefault();
											row.selected = !row.selected;
										}
									}}
								/>
							</td>
							<td class="w-px whitespace-nowrap">
								<span class="inline-block w-5 text-right tabular-nums">{idx + 1}</span>
								<button
									type="button"
									disabled={idx === 0}
									onclick={(e) => moveRow(idx, -1, e.currentTarget)}>↑</button
								><button
									type="button"
									disabled={idx === rows.length - 1}
									onclick={(e) => moveRow(idx, 1, e.currentTarget)}>↓</button
								>
							</td>
							<td class="w-px whitespace-nowrap" oninput={() => (dirty = true)}>
								<TimeRangeInput
									bind:value={row.range}
									required={!skipSegmentsForSource}
									disabled={skipSegmentsForSource}
								/>
								{#if selectedSource}
									<button
										type="button"
										class="ml-1"
										disabled={!canSeekSource || skipSegmentsForSource}
										title={m.segment_test_play()}
										onclick={() => previewRow(row)}
									>
										▶
									</button>
								{/if}
							</td>
							<td class="w-full">
								<input
									type="text"
									class="w-full"
									placeholder={m.chapter_name_placeholder()}
									bind:value={row.name}
									oninput={() => (dirty = true)}
								/>
							</td>
							<td class="w-px">
								{#if row.linked_work_id}
									<div class="flex max-w-48 items-center justify-between gap-1">
										<a href="/work/{row.linked_work_id}" target="_blank" class="min-w-0 truncate">
											#{row.linked_work_id}{row.linked_work_title
												? ` - ${row.linked_work_title}`
												: ''}
										</a>
										<button
											type="button"
											class="shrink-0"
											onclick={(e) => {
												row.linked_work_id = null;
												row.linked_work_title = null;
												markDirty(e.currentTarget);
											}}
										>
											×
										</button>
									</div>
								{:else}
									<div class="standalone-field relative w-fit">
										<WorkField
											bind:value={row.linkPick}
											oninput={(el, w) => {
												if (w && w.id !== workId) {
													row.linked_work_id = w.id;
													row.linked_work_title = w.title ?? null;
													if (!row.name.trim() && w.title) {
														row.name = w.title;
													}
													markDirty(el);
												}
												row.linkPick = null;
											}}
										/>
									</div>
								{/if}
							</td>
							<td class="w-px whitespace-nowrap">
								<button type="button" onclick={(e) => removeRow(idx, e.currentTarget)}>
									{m.even_alert_grebe_taste()}
								</button>
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{/if}
</div>

<style>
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
