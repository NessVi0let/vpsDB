<script lang="ts" module>
	let ytApiPromise: Promise<void> | null = null;
	function loadYouTubeApi(): Promise<void> {
		if (typeof window === 'undefined') return Promise.resolve();
		const w = window as unknown as {
			YT?: { Player?: unknown };
			onYouTubeIframeAPIReady?: () => void;
		};
		if (w.YT?.Player) return Promise.resolve();
		if (ytApiPromise) return ytApiPromise;
		ytApiPromise = new Promise((resolve) => {
			const prev = w.onYouTubeIframeAPIReady;
			w.onYouTubeIframeAPIReady = () => {
				prev?.();
				resolve();
			};
			if (!document.querySelector('script[src="https://www.youtube.com/iframe_api"]')) {
				const tag = document.createElement('script');
				tag.src = 'https://www.youtube.com/iframe_api';
				document.head.appendChild(tag);
			}
		});
		return ytApiPromise;
	}

	let scApiPromise: Promise<void> | null = null;
	function loadSoundCloudApi(): Promise<void> {
		if (typeof window === 'undefined') return Promise.resolve();
		const w = window as unknown as { SC?: { Widget?: unknown } };
		if (w.SC?.Widget) return Promise.resolve();
		if (scApiPromise) return scApiPromise;
		scApiPromise = new Promise((resolve) => {
			const existing = document.querySelector<HTMLScriptElement>(
				'script[src="https://w.soundcloud.com/player/api.js"]'
			);
			if (existing) {
				existing.addEventListener('load', () => resolve(), { once: true });
				return;
			}
			const tag = document.createElement('script');
			tag.src = 'https://w.soundcloud.com/player/api.js';
			tag.onload = () => resolve();
			document.head.appendChild(tag);
		});
		return scApiPromise;
	}
</script>

<script lang="ts">
	import { untrack } from 'svelte';
	import { Platform, type components } from '$lib/schema';
	import {
		evaluatePlaybackPosition,
		getEffectiveSegments,
		getPlatformSegmentSupport,
		type SegmentRange
	} from './segmentController';

	interface Props {
		src: components['schemas']['WorkSourceSchema'];
		width?: number;
		height?: number;
		autoplay?: boolean;
		segmentsOverride?: SegmentRange[];
		segmentsOnly?: boolean;
		activeSegmentId?: string | null;
		enableApi?: boolean;
		onTimeChange?: (ms: number) => void;
	}

	let {
		src,
		width = 560,
		height = 315,
		autoplay = true,
		segmentsOverride,
		segmentsOnly = true,
		activeSegmentId = null,
		enableApi = false,
		onTimeChange
	}: Props = $props();

	let allSegments = $derived<SegmentRange[]>(segmentsOverride ?? src.segments ?? []);
	let effectiveSegments = $derived(getEffectiveSegments(allSegments, activeSegmentId));
	let platformSupport = $derived(getPlatformSegmentSupport(src.platform));
	let useApi = $derived(platformSupport === 'full' && (enableApi || effectiveSegments.length > 0));

	// Track latest playback time and seek cooldown to avoid thrashing while buffering
	let currentTimeMs: number | null = null;
	let lastProgrammaticActionAt = 0;
	const COOLDOWN_MS = 750;

	// YouTube player handle
	interface YTPlayerLike {
		seekTo(seconds: number, allowSeekAhead?: boolean): void;
		playVideo(): void;
		pauseVideo(): void;
		getCurrentTime(): number;
		getPlayerState(): number;
		destroy(): void;
	}
	let ytMountEl: HTMLDivElement | undefined = $state();
	let ytPlayer: YTPlayerLike | null = null;

	// SoundCloud widget handle
	interface SCWidgetLike {
		bind(event: string, listener: (arg?: { currentPosition?: number }) => void): void;
		unbind(event: string): void;
		seekTo(ms: number): void;
		play(): void;
		pause(): void;
	}
	let scIframe: HTMLIFrameElement | undefined = $state();
	let scWidget: SCWidgetLike | null = null;

	// Bilibili dynamic start key
	let biliStartMs = $state(0);
	let biliKey = $state(0);

	$effect(() => {
		const firstStart =
			(segmentsOnly || !!activeSegmentId) && effectiveSegments.length
				? effectiveSegments[0].start_ms
				: 0;
		biliStartMs = firstStart;
	});

	function pauseInternal() {
		lastProgrammaticActionAt = Date.now();
		if (src.platform === Platform.YouTube) {
			ytPlayer?.pauseVideo();
		} else if (src.platform === Platform.SoundCloud) {
			scWidget?.pause();
		}
	}

	export function seekToMs(ms: number, autoPlay = true) {
		const clamped = Math.max(0, ms);
		lastProgrammaticActionAt = Date.now();
		currentTimeMs = clamped;
		onTimeChange?.(clamped);

		if (src.platform === Platform.YouTube) {
			ytPlayer?.seekTo(clamped / 1000, true);
			if (autoPlay) ytPlayer?.playVideo();
		} else if (src.platform === Platform.SoundCloud) {
			scWidget?.seekTo(clamped);
			if (autoPlay) scWidget?.play();
		} else if (src.platform === Platform.Bilibili) {
			biliStartMs = clamped;
			biliKey += 1;
		}
	}

	export function getCurrentTimeMs(): number | null {
		if (src.platform === Platform.YouTube && ytPlayer) {
			try {
				const t = ytPlayer.getCurrentTime();
				if (Number.isFinite(t)) return Math.round(t * 1000);
			} catch {
				// ignore if not ready yet
			}
		}
		return currentTimeMs;
	}

	function handleTimeTick(ms: number, isPlaying: boolean) {
		currentTimeMs = ms;
		onTimeChange?.(ms);
		if (!isPlaying || !segmentsOnly || effectiveSegments.length === 0) return;
		if (Date.now() - lastProgrammaticActionAt < COOLDOWN_MS) return;

		const decision = evaluatePlaybackPosition(ms, effectiveSegments);
		if (decision.action === 'seek') {
			seekToMs(decision.targetMs, true);
		} else if (decision.action === 'pause') {
			pauseInternal();
		}
	}

	// YouTube IFrame Player API lifecycle
	$effect(() => {
		if (src.platform !== Platform.YouTube || !useApi || !ytMountEl || !src.source_id) return;
		let cancelled = false;
		let pollTimer: ReturnType<typeof setInterval> | null = null;
		const videoId = src.source_id;
		const initialSegs = untrack(() => effectiveSegments);
		const shouldStartAtSeg = untrack(() => segmentsOnly || !!activeSegmentId);
		const startMs = shouldStartAtSeg && initialSegs.length ? initialSegs[0].start_ms : 0;
		const startSec = Math.floor(startMs / 1000);

		loadYouTubeApi().then(() => {
			if (cancelled || !ytMountEl) return;
			const w = window as unknown as {
				YT?: {
					Player: new (el: HTMLElement, opts: Record<string, unknown>) => YTPlayerLike;
				};
			};
			if (!w.YT?.Player) return;

			ytPlayer = new w.YT.Player(ytMountEl, {
				host: 'https://www.youtube-nocookie.com',
				width,
				height,
				videoId,
				playerVars: {
					autoplay: autoplay ? 1 : 0,
					enablejsapi: 1,
					...(startSec > 0 ? { start: startSec } : {})
				},
				events: {
					onReady: () => {
						if (cancelled) return;
						if (startMs > 0 && startMs % 1000 !== 0) {
							seekToMs(startMs, autoplay);
						}
					},
					onStateChange: (ev: { data: number }) => {
						if (pollTimer) {
							clearInterval(pollTimer);
							pollTimer = null;
						}
						// YT.PlayerState.PLAYING === 1
						if (ev.data === 1) {
							pollTimer = setInterval(() => {
								if (!ytPlayer) return;
								try {
									const sec = ytPlayer.getCurrentTime();
									if (Number.isFinite(sec)) {
										handleTimeTick(Math.round(sec * 1000), true);
									}
								} catch {
									// player may be tearing down
								}
							}, 200);
						}
					}
				}
			});
		});

		return () => {
			cancelled = true;
			if (pollTimer) clearInterval(pollTimer);
			try {
				ytPlayer?.destroy();
			} catch {
				// ignore
			}
			ytPlayer = null;
		};
	});

	// SoundCloud Widget API lifecycle
	$effect(() => {
		if (src.platform !== Platform.SoundCloud || !useApi || !scIframe) return;
		let cancelled = false;
		const initialSegs = untrack(() => effectiveSegments);
		const shouldStartAtSeg = untrack(() => segmentsOnly || !!activeSegmentId);
		const startMs = shouldStartAtSeg && initialSegs.length ? initialSegs[0].start_ms : 0;

		loadSoundCloudApi().then(() => {
			if (cancelled || !scIframe) return;
			const w = window as unknown as {
				SC?: {
					Widget: ((el: HTMLIFrameElement) => SCWidgetLike) & {
						Events: { READY: string; PLAY_PROGRESS: string };
					};
				};
			};
			if (!w.SC?.Widget) return;
			const widget = w.SC.Widget(scIframe);
			scWidget = widget;

			widget.bind(w.SC.Widget.Events.READY, () => {
				if (startMs > 0) {
					seekToMs(startMs, autoplay);
				}
			});
			widget.bind(w.SC.Widget.Events.PLAY_PROGRESS, (ev) => {
				if (typeof ev?.currentPosition === 'number') {
					handleTimeTick(Math.round(ev.currentPosition), true);
				}
			});
		});

		return () => {
			cancelled = true;
			scWidget = null;
		};
	});
</script>

{#if src.platform === Platform.YouTube}
	{#if useApi}
		{#key src.source_id}
			<div class="embed-host" style="max-width: {width}px; aspect-ratio: {width} / {height};">
				<div bind:this={ytMountEl}></div>
			</div>
		{/key}
	{:else}
		<div class="embed-host" style="max-width: {width}px; aspect-ratio: {width} / {height};">
			<iframe
				{width}
				{height}
				src="https://www.youtube-nocookie.com/embed/{src.source_id}{autoplay ? '?autoplay=1' : ''}"
				title="YouTube video player"
				frameborder="0"
				allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
				referrerpolicy="strict-origin-when-cross-origin"
				allowfullscreen
			></iframe>
		</div>
	{/if}
{:else if src.platform === Platform.Niconico}
	<div class="embed-host" style="max-width: {width}px; aspect-ratio: {width} / {height};">
		<iframe
			{width}
			{height}
			src="https://embed.nicovideo.jp/watch/{src.source_id}{autoplay ? '?autoplay=1' : ''}"
			allowfullscreen
			scrolling="no"
			allow="encrypted-media;"
			title="Niconico Player"
		></iframe>
	</div>
{:else if src.platform === Platform.Bilibili}
	{@const chapter = src.source_id?.match(/_p(\d+)$/)?.[1]}
	{#key biliKey}
		<div class="embed-host" style="max-width: {width}px; aspect-ratio: {width} / {height};">
			<iframe
				{width}
				{height}
				src="//player.bilibili.com/player.html?isOutside=true&bvid={src.source_id?.slice(
					0,
					12
				)}{chapter ? '&p=' + chapter : ''}&autoplay={autoplay ? 1 : 0}{biliStartMs > 0
					? '&t=' + Math.floor(biliStartMs / 1000)
					: ''}"
				scrolling="no"
				frameborder="no"
				allowfullscreen
				title="Bilibili Player"
			></iframe>
		</div>
	{/key}
{:else if src.platform === Platform.SoundCloud}
	<div class="embed-host" style="max-width: {width}px; aspect-ratio: {width} / {height};">
		<iframe
			bind:this={scIframe}
			title="SoundCloud Player"
			{width}
			{height}
			scrolling="no"
			frameborder="no"
			allow="autoplay"
			src="https://w.soundcloud.com/player/?url=https%3A//api.soundcloud.com/tracks/{src.source_id}&visual=true&auto_play={autoplay}"
		></iframe>
	</div>
{:else if src.platform === Platform.Twitter}
	<iframe
		title="Twitter Embed"
		loading="lazy"
		{width}
		height={Math.round(width / (src.work_width! / src.work_height!)) || height}
		src="https://platform.twitter.com/embed/Tweet.html?dnt=true&embedId=twitter-widget-0&frame=false&hideCard=true&hideThread=true&id={src.source_id}&maxWidth={width}px&origin={encodeURIComponent(
			window.location.origin
		)}&width={width}px"
		frameborder="0"
		scrolling="no"
	></iframe>
{:else if src.platform === Platform.AcFun}
	<div class="embed-host" style="max-width: {width}px; aspect-ratio: {width} / {height};">
		<iframe
			title="AcFun Player"
			{width}
			{height}
			src="https://www.acfun.cn/player/{src.source_id}"
			frameborder="no"
			scrolling="no"
			allowfullscreen
		></iframe>
	</div>
{:else if src.platform === Platform.otomad_site}
	<div class="embed-host" style="max-width: {width}px; aspect-ratio: {width} / {height};">
		<iframe
			title="otomad.site Note"
			{width}
			{height}
			src="https://otomad.site/embed/notes/{src.source_id}?rounded=false&border=false"
			allowfullscreen
		></iframe>
	</div>
{:else if src.platform === Platform.Tencent_Video}
	<div class="embed-host" style="max-width: {width}px; aspect-ratio: {width} / {height};">
		<iframe
			title="Tencent Video Player"
			{width}
			{height}
			src="https://v.qq.com/txp/iframe/player.html?vid={src.source_id}&tiny=0&auto={autoplay
				? 1
				: 0}"
			frameborder="0"
			allowfullscreen
		></iframe>
	</div>
{/if}

<style>
	iframe {
		max-width: 100%;
	}
	.embed-host {
		width: 100%;
		max-width: 100%;
	}
	.embed-host :global(iframe) {
		display: block;
		width: 100%;
		height: 100%;
		max-width: 100%;
	}
</style>
