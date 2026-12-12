<script lang="ts">
	import WorkThumbnail from '$lib/WorkThumbnail/WorkThumbnail.svelte';
	import ExternalEmbed from '$lib/ExternalEmbed/ExternalEmbed.svelte';
	import {
		getPlatformSegmentSupport,
		type SegmentRange
	} from '$lib/ExternalEmbed/segmentController';
	import { PlatformNames, WorkOriginNames } from '$lib/enums';
	import { m } from '$lib/paraglide/messages.js';
	import { getLocalPrefs } from '$lib/ui';
	import { Platform, VideoPlatformPref, WorkOrigin, type components } from '$lib/schema';

	type Source = components['schemas']['WorkSourceSchema'];
	type Chapter = components['schemas']['WorkChapterSchema'];

	interface Props {
		sources: Source[];
		chapters?: Chapter[];
		thumbnail?: string | null;
		thumbnailAlt?: string;
		width?: number;
		height?: number;
		user: App.Locals['user'];
		activeSource?: Source | null;
	}

	let {
		sources,
		chapters = [],
		thumbnail = null,
		thumbnailAlt = '',
		width = 480,
		height = 270,
		user,
		activeSource = $bindable(null)
	}: Props = $props();

	// Earliest published_date first; sources without a date sort last
	function byDateAsc(a: Source, b: Source): number {
		const da = a.published_date;
		const db = b.published_date;
		if (da == null && db == null) return 0;
		if (da == null) return 1;
		if (db == null) return -1;
		return da < db ? -1 : da > db ? 1 : 0;
	}

	function selectPreferredSource(
		candidates: Source[],
		platformPref: VideoPlatformPref,
		preferAuthor: boolean
	): number {
		if (candidates.length === 0) return -1;

		const indices = candidates.map((_, i) => i);
		const authors = indices
			.filter((i) => candidates[i].work_origin === WorkOrigin.Author)
			.sort((a, b) => byDateAsc(candidates[a], candidates[b]));
		const reuploads = indices
			.filter((i) => candidates[i].work_origin === WorkOrigin.Reupload)
			.sort((a, b) => byDateAsc(candidates[a], candidates[b]));

		if (platformPref !== VideoPlatformPref.Auto) {
			const platform = platformPref as unknown as Platform;
			const authorOnPlatform = authors.find((i) => candidates[i].platform === platform);
			if (authorOnPlatform !== undefined) return authorOnPlatform;
			if (preferAuthor && authors.length > 0) return authors[0];
			const reuploadOnPlatform = reuploads.find((i) => candidates[i].platform === platform);
			if (reuploadOnPlatform !== undefined) return reuploadOnPlatform;
		}

		if (authors.length > 0) return authors[0];
		if (reuploads.length > 0) return reuploads[0];
		return 0;
	}

	let selected = $state(-1);
	let segmentsOnly = $state(true);
	let activeSegmentId = $state<string | null>(null);
	let currentPlayMs = $state<number | null>(null);
	let embedRef: ExternalEmbed | undefined = $state();

	$effect(() => {
		void sources;
		selected = -1;
		activeSegmentId = null;
		currentPlayMs = null;
	});

	let visibleSources = $derived(sources.filter((s) => s.work_status !== 1));

	let local_prefs = $derived(getLocalPrefs());
	let preferredIndex = $derived(
		selectPreferredSource(
			visibleSources,
			user?.prefs.VIDEO_PLATFORM ?? local_prefs.VIDEO_PLATFORM,
			user?.prefs.PREFER_AUTHOR_UPLOAD ?? local_prefs.PREFER_AUTHOR_UPLOAD
		)
	);

	let currentSource = $derived(
		selected >= 0 && selected < visibleSources.length
			? visibleSources[selected]
			: preferredIndex >= 0
				? visibleSources[preferredIndex]
				: null
	);

	$effect(() => {
		activeSource = currentSource;
	});

	let selectedSource = $derived(
		selected >= 0 && selected < visibleSources.length ? visibleSources[selected] : null
	);
	let selectedSegments = $derived(selectedSource?.segments ?? []);
	let platformSupport = $derived(
		selectedSource ? getPlatformSegmentSupport(selectedSource.platform) : 'none'
	);

	function findSegmentAtMs<T extends SegmentRange>(segs: T[], ms: number): T | null {
		const exact = segs.find((s) => ms >= s.start_ms && ms < s.end_ms);
		if (exact) return exact;
		const near = segs.find((s) => ms >= s.start_ms - 500 && ms <= s.end_ms + 500);
		return near ?? null;
	}

	let playingSegment = $derived.by(() => {
		if (!selectedSegments.length) return null;
		if (currentPlayMs !== null) {
			return findSegmentAtMs(selectedSegments, currentPlayMs);
		}
		if (activeSegmentId) {
			return selectedSegments.find((s) => s.id === activeSegmentId) ?? null;
		}
		return null;
	});

	let playingChapterLabel = $derived.by<string | null>(() => {
		if (!playingSegment) return null;
		if (playingSegment.chapter_id && chapters.length > 0) {
			const idx = chapters.findIndex((c) => c.id === playingSegment.chapter_id);
			if (idx !== -1) {
				const ch = chapters[idx];
				const title = ch.name || ch.linked_work_title || playingSegment.label || '';
				return title ? `#${idx + 1} ${title}` : `#${idx + 1}`;
			}
		}
		const segIdx = selectedSegments.indexOf(playingSegment);
		const label = playingSegment.label?.trim() || '';
		if (segIdx !== -1) {
			return label ? `#${segIdx + 1} ${label}` : `#${segIdx + 1}`;
		}
		return label || null;
	});

	export function playSegment(segment: SegmentRange, sourceId?: string) {
		let targetIdx = selected;
		if (sourceId) {
			const found = visibleSources.findIndex((s) => s.id === sourceId);
			if (found !== -1) targetIdx = found;
		}
		if (targetIdx === -1) {
			const withSeg = visibleSources.findIndex((s) =>
				s.segments?.some((seg) => seg.id === segment.id)
			);
			targetIdx = withSeg !== -1 ? withSeg : preferredIndex;
		}
		if (targetIdx === -1) return;

		activeSegmentId = segment.id ?? null;
		currentPlayMs = segment.start_ms;

		if (selected !== targetIdx) {
			selected = targetIdx;
		} else {
			embedRef?.seekToMs(segment.start_ms, true);
		}
	}
</script>

{#if selected === -1}
	<div class="relative aspect-video w-full max-w-[480px]">
		<WorkThumbnail {thumbnail} alt={thumbnailAlt} class="size-full object-cover" />
		{#if preferredIndex !== -1}
			<button
				type="button"
				class="play_overlay"
				onclick={() => {
					activeSegmentId = null;
					currentPlayMs = null;
					selected = preferredIndex;
				}}
			>
				<span class="play">
					<span class="icon-[gravity-ui--play-fill] size-2.5" aria-hidden="true"></span>
					{m.wise_calm_otter_play()}
				</span>
			</button>
		{/if}
	</div>
{:else if selectedSource}
	<ExternalEmbed
		bind:this={embedRef}
		{width}
		{height}
		src={selectedSource}
		{segmentsOnly}
		{activeSegmentId}
		onTimeChange={(ms) => (currentPlayMs = ms)}
	/>
	{#if selectedSegments.length > 0 && (platformSupport === 'full' || playingChapterLabel)}
		<div class="mt-1 flex max-w-[480px] items-center justify-between gap-3 text-xs">
			{#if platformSupport === 'full'}
				<label class="inline-flex shrink-0 cursor-pointer items-center gap-1">
					<input
						type="checkbox"
						bind:checked={segmentsOnly}
						onchange={() => {
							if (segmentsOnly && currentPlayMs !== null) {
								const cur = findSegmentAtMs(selectedSegments, currentPlayMs);
								if (cur?.id) activeSegmentId = cur.id;
							}
						}}
					/>
					<span>{m.segment_play_only()}</span>
				</label>
			{/if}
			{#if playingChapterLabel}
				<span class="text-otodb-content-faint min-w-0 truncate" title={playingChapterLabel}>
					{playingChapterLabel}
				</span>
			{/if}
		</div>
	{/if}
{/if}
<div class="my-2 flex max-w-[480px] flex-wrap">
	<a
		href={thumbnail}
		target="_blank"
		rel="noopener noreferrer"
		class="cover_select"
		class:selected={selected === -1}
		onclick={(e) => {
			e.preventDefault();
			selected = -1;
			activeSegmentId = null;
			currentPlayMs = null;
		}}
	>
		{m.heroic_ideal_orangutan_aid()}
	</a>{#each visibleSources as s, i (i)}<a
			href={s.url}
			target="_blank"
			rel="noopener noreferrer"
			class="cover_select"
			class:selected={selected === i}
			onclick={(e) => {
				e.preventDefault();
				activeSegmentId = null;
				currentPlayMs = null;
				selected = i;
			}}
		>
			{PlatformNames[s.platform]}{s.work_origin === WorkOrigin.Author
				? ''
				: ' ' + WorkOriginNames[s.work_origin]()}{s.segments?.length ? ' ✂' : ''}
		</a>{/each}
</div>

<style>
	.play_overlay {
		position: absolute;
		inset: 0;
		display: flex;
		align-items: flex-end;
		justify-content: flex-end;
		padding: 0.5rem;
		border: none;
		cursor: pointer;
		background-color: transparent;

		& .play {
			display: flex;
			align-items: center;
			gap: 0.3rem;
			padding: 0.2rem 0.5rem;
			background-color: var(--otodb-color-bg-primary);
			border: 1px solid var(--otodb-color-content-primary);
		}

		&:hover .play,
		&:focus-visible .play {
			background-color: var(--otodb-color-bg-fainter);
		}

		&:active .play {
			background-color: var(--otodb-color-bg-faint);
		}
	}

	.cover_select {
		padding: 0.2rem 0.5rem;
		display: inline-block;
		background-color: var(--otodb-color-bg-primary);
		border: 1px solid var(--otodb-color-content-primary);
		text-decoration: none;
		&:hover {
			background-color: var(--otodb-color-bg-fainter);
		}
		&:active {
			background-color: var(--otodb-color-bg-faint);
		}
		&.selected {
			background-color: var(--otodb-color-content-primary);
			border: 1px solid var(--otodb-color-bg-primary);
			color: var(--otodb-color-bg-primary);
		}
	}
</style>
