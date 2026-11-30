import { Platform } from '$lib/schema';

export interface SegmentRange {
	id?: string;
	start_ms: number;
	end_ms: number;
	label?: string | null;
	chapter_id?: string | null;
}

export type SegmentPlatformSupport = 'full' | 'start-only' | 'none';

export function getPlatformSegmentSupport(platform: Platform): SegmentPlatformSupport {
	switch (platform) {
		case Platform.YouTube:
		case Platform.SoundCloud:
			return 'full';
		case Platform.Bilibili:
			return 'start-only';
		default:
			return 'none';
	}
}

export function formatTimeMs(ms: number): string {
	const safe = Math.max(0, Math.round(ms));
	const totalSec = Math.floor(safe / 1000);
	const tenths = Math.floor((safe % 1000) / 100);
	const hours = Math.floor(totalSec / 3600);
	const minutes = Math.floor((totalSec % 3600) / 60);
	const seconds = totalSec % 60;
	const pad2 = (n: number) => String(n).padStart(2, '0');
	const base =
		hours > 0 ? `${hours}:${pad2(minutes)}:${pad2(seconds)}` : `${minutes}:${pad2(seconds)}`;
	return tenths > 0 ? `${base}.${tenths}` : base;
}

function normalizeTimeInput(input: string): string {
	return input
		.replace(/[０-９]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0xfee0))
		.replace(/：/g, ':')
		.replace(/．/g, '.')
		.trim();
}

export function parseTimeMs(input: string): number | null {
	const trimmed = normalizeTimeInput(input);
	if (!trimmed) return null;
	const parts = trimmed.split(':');
	if (parts.length > 3) return null;

	let seconds = 0;
	if (parts.length === 1) {
		if (!/^\d+(\.\d+)?$/.test(parts[0])) return null;
		seconds = Number(parts[0]);
	} else if (parts.length === 2) {
		if (!/^\d+$/.test(parts[0]) || !/^\d+(\.\d+)?$/.test(parts[1])) return null;
		const m = Number(parts[0]);
		const s = Number(parts[1]);
		if (s >= 60) return null;
		seconds = m * 60 + s;
	} else {
		if (!/^\d+$/.test(parts[0]) || !/^\d+$/.test(parts[1]) || !/^\d+(\.\d+)?$/.test(parts[2])) {
			return null;
		}
		const h = Number(parts[0]);
		const m = Number(parts[1]);
		const s = Number(parts[2]);
		if (m >= 60 || s >= 60) return null;
		seconds = h * 3600 + m * 60 + s;
	}

	if (!Number.isFinite(seconds) || seconds < 0) return null;
	return Math.round(seconds * 1000);
}

const RANGE_SPLIT_RE = /\s*[-–—−－~〜]\s*/;

export function formatTimeRangeMs(startMs: number, endMs: number): string {
	return `${formatTimeMs(startMs)}-${formatTimeMs(endMs)}`;
}

export function parseTimeRangeMs(input: string): { start_ms: number; end_ms: number } | null {
	const normalized = normalizeTimeInput(input);
	if (!normalized) return null;
	const parts = normalized.split(RANGE_SPLIT_RE);
	if (parts.length !== 2) return null;
	const start_ms = parseTimeMs(parts[0]);
	const end_ms = parseTimeMs(parts[1]);
	if (start_ms === null || end_ms === null || end_ms <= start_ms) return null;
	return { start_ms, end_ms };
}

export function updateRangeSide(currentRange: string, side: 'start' | 'end', ms: number): string {
	const formatted = formatTimeMs(ms);
	const parts = normalizeTimeInput(currentRange).split(RANGE_SPLIT_RE);
	const start = parts[0] ?? '';
	const end = parts[1] ?? '';
	return side === 'start' ? `${formatted}-${end}` : `${start}-${formatted}`;
}

export function getEffectiveSegments(
	segments: SegmentRange[] | undefined,
	activeSegmentId?: string | null
): SegmentRange[] {
	if (!segments || segments.length === 0) return [];
	const sorted = [...segments].sort((a, b) => a.start_ms - b.start_ms || a.end_ms - b.end_ms);
	if (activeSegmentId) {
		const match = sorted.find((s) => s.id === activeSegmentId);
		if (match) return [match];
	}
	return sorted;
}

export type SegmentAction =
	| { action: 'none' }
	| { action: 'seek'; targetMs: number }
	| { action: 'pause' };

const START_TOLERANCE_MS = 350;

export function evaluatePlaybackPosition(
	currentMs: number,
	segments: SegmentRange[]
): SegmentAction {
	if (segments.length === 0) return { action: 'none' };

	if (currentMs < segments[0].start_ms - START_TOLERANCE_MS) {
		return { action: 'seek', targetMs: segments[0].start_ms };
	}

	for (let i = 0; i < segments.length; i++) {
		const seg = segments[i];
		if (currentMs >= seg.start_ms - START_TOLERANCE_MS && currentMs < seg.end_ms) {
			return { action: 'none' };
		}
		if (currentMs >= seg.end_ms) {
			const next = segments[i + 1];
			if (!next) {
				return { action: 'pause' };
			}
			if (currentMs < next.start_ms - START_TOLERANCE_MS) {
				return { action: 'seek', targetMs: next.start_ms };
			}
		}
	}

	return { action: 'none' };
}

export function totalSegmentDurationMs(segments: SegmentRange[] | undefined): number {
	if (!segments?.length) return 0;
	return segments.reduce((sum, s) => sum + Math.max(0, s.end_ms - s.start_ms), 0);
}
