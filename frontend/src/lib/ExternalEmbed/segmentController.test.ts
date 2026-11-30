import { describe, expect, it } from 'vitest';
import {
	evaluatePlaybackPosition,
	formatTimeMs,
	formatTimeRangeMs,
	getEffectiveSegments,
	parseTimeMs,
	parseTimeRangeMs,
	totalSegmentDurationMs,
	updateRangeSide
} from './segmentController';

describe('segmentController', () => {
	it('formats milliseconds into human-readable timestamps', () => {
		expect(formatTimeMs(0)).toBe('0:00');
		expect(formatTimeMs(145000)).toBe('2:25');
		expect(formatTimeMs(3661000)).toBe('1:01:01');
		expect(formatTimeMs(12500)).toBe('0:12.5');
	});

	it('parses valid timestamps and rejects invalid inputs', () => {
		expect(parseTimeMs('0:00')).toBe(0);
		expect(parseTimeMs('2:25')).toBe(145000);
		expect(parseTimeMs('1:01:01')).toBe(3661000);
		expect(parseTimeMs('0:12.5')).toBe(12500);
		expect(parseTimeMs('90')).toBe(90000);
		expect(parseTimeMs('')).toBeNull();
		expect(parseTimeMs('1:75')).toBeNull();
		expect(parseTimeMs('abc')).toBeNull();
	});

	it('parses and updates x:xx-x:xx time range strings', () => {
		expect(parseTimeRangeMs('0:00-2:25')).toEqual({ start_ms: 0, end_ms: 145000 });
		expect(parseTimeRangeMs('1:10 - 3:05')).toEqual({ start_ms: 70000, end_ms: 185000 });
		expect(parseTimeRangeMs('０：３０〜１：４５')).toEqual({ start_ms: 30000, end_ms: 105000 });
		expect(parseTimeRangeMs('2:25-0:00')).toBeNull();
		expect(parseTimeRangeMs('2:25')).toBeNull();
		expect(formatTimeRangeMs(0, 145000)).toBe('0:00-2:25');
		expect(updateRangeSide('0:00-2:25', 'start', 30000)).toBe('0:30-2:25');
		expect(updateRangeSide('0:30-', 'end', 150000)).toBe('0:30-2:30');
	});

	it('evaluates playback actions across multiple segments', () => {
		const segments = getEffectiveSegments([
			{ id: '2', start_ms: 300000, end_ms: 420000 },
			{ id: '1', start_ms: 10000, end_ms: 140000 }
		]);
		expect(segments.map((s) => s.id)).toEqual(['1', '2']);
		expect(evaluatePlaybackPosition(0, segments)).toEqual({ action: 'seek', targetMs: 10000 });
		expect(evaluatePlaybackPosition(10000, segments)).toEqual({ action: 'none' });
		expect(evaluatePlaybackPosition(139999, segments)).toEqual({ action: 'none' });
		expect(evaluatePlaybackPosition(140000, segments)).toEqual({
			action: 'seek',
			targetMs: 300000
		});
		expect(evaluatePlaybackPosition(350000, segments)).toEqual({ action: 'none' });
		expect(evaluatePlaybackPosition(420000, segments)).toEqual({ action: 'pause' });
	});

	it('restricts to a single active segment when activeSegmentId is set', () => {
		const all = [
			{ id: '1', start_ms: 0, end_ms: 60000 },
			{ id: '2', start_ms: 120000, end_ms: 180000 }
		];
		const single = getEffectiveSegments(all, '2');
		expect(single).toHaveLength(1);
		expect(evaluatePlaybackPosition(10000, single)).toEqual({ action: 'seek', targetMs: 120000 });
		expect(evaluatePlaybackPosition(180000, single)).toEqual({ action: 'pause' });
		expect(totalSegmentDurationMs(all)).toBe(120000);
	});
});
