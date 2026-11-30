<script lang="ts" module>
	import { parseTimeRangeMs } from '$lib/ExternalEmbed/segmentController';

	export interface TimeRangeParts {
		startMin: string;
		startSec: string;
		endMin: string;
		endSec: string;
	}

	export function emptyRangeParts(): TimeRangeParts {
		return { startMin: '', startSec: '', endMin: '', endSec: '' };
	}

	export function msToRangeParts(startMs: number, endMs: number): TimeRangeParts {
		const startTotal = Math.max(0, Math.round(startMs / 1000));
		const endTotal = Math.max(0, Math.round(endMs / 1000));
		return {
			startMin: String(Math.floor(startTotal / 60)),
			startSec: String(startTotal % 60).padStart(2, '0'),
			endMin: String(Math.floor(endTotal / 60)),
			endSec: String(endTotal % 60).padStart(2, '0')
		};
	}

	export function rangePartsToMs(
		parts: TimeRangeParts
	): { start_ms: number; end_ms: number } | null {
		const sm = String(parts.startMin ?? '').trim();
		const ss = String(parts.startSec ?? '').trim();
		const em = String(parts.endMin ?? '').trim();
		const es = String(parts.endSec ?? '').trim();
		if (!sm || !ss || !em || !es) return null;
		if (!/^\d+$/.test(sm) || !/^\d+$/.test(ss) || !/^\d+$/.test(em) || !/^\d+$/.test(es)) {
			return null;
		}
		const sMin = Number(sm);
		const sSec = Number(ss);
		const eMin = Number(em);
		const eSec = Number(es);
		if (sSec >= 60 || eSec >= 60) return null;
		const start_ms = (sMin * 60 + sSec) * 1000;
		const end_ms = (eMin * 60 + eSec) * 1000;
		if (end_ms <= start_ms) return null;
		return { start_ms, end_ms };
	}
</script>

<script lang="ts">
	import { m } from '$lib/paraglide/messages.js';

	interface Props {
		value: TimeRangeParts;
		required?: boolean;
		disabled?: boolean;
	}

	let { value = $bindable(), required = true, disabled = false }: Props = $props();

	let startMinEl: HTMLInputElement | undefined = $state();
	let startSecEl: HTMLInputElement | undefined = $state();
	let endMinEl: HTMLInputElement | undefined = $state();
	let endSecEl: HTMLInputElement | undefined = $state();

	const isPartialOrInvalid = $derived.by(() => {
		if (disabled) return false;
		const anyFilled = !!(
			String(value.startMin ?? '').trim() ||
			String(value.startSec ?? '').trim() ||
			String(value.endMin ?? '').trim() ||
			String(value.endSec ?? '').trim()
		);
		if (!anyFilled) return false;
		return rangePartsToMs(value) === null;
	});

	function handlePaste(e: ClipboardEvent) {
		const text = e.clipboardData?.getData('text') ?? '';
		const parsed = parseTimeRangeMs(text);
		if (parsed) {
			e.preventDefault();
			const parts = msToRangeParts(parsed.start_ms, parsed.end_ms);
			value.startMin = parts.startMin;
			value.startSec = parts.startSec;
			value.endMin = parts.endMin;
			value.endSec = parts.endSec;
		}
	}

	function onKeyJump(e: KeyboardEvent, nextEl: HTMLInputElement | undefined, triggers: string[]) {
		if (triggers.includes(e.key)) {
			e.preventDefault();
			nextEl?.focus();
			nextEl?.select();
		}
	}

	function clampSec(field: 'startSec' | 'endSec') {
		const raw = String(value[field] ?? '').trim();
		if (!raw) {
			value[field] = '';
			return;
		}
		const n = Math.max(0, Math.min(59, Math.floor(Number(raw) || 0)));
		value[field] = String(n).padStart(2, '0');
	}
</script>

<span
	class={[
		'inline-flex items-center gap-0.5 whitespace-nowrap',
		isPartialOrInvalid && 'outline outline-red-500'
	]}
>
	<input
		bind:this={startMinEl}
		type="number"
		min="0"
		max="999"
		step="1"
		class="time-num min-box"
		placeholder="0"
		{required}
		{disabled}
		value={value.startMin}
		oninput={(e) => (value.startMin = e.currentTarget.value)}
		onkeydown={(e) => onKeyJump(e, startSecEl, [':', '：'])}
		onpaste={handlePaste}
		aria-label={m.time_range_start_minutes()}
	/><span>:</span><input
		bind:this={startSecEl}
		type="number"
		min="0"
		max="59"
		step="1"
		class="time-num sec-box"
		placeholder="00"
		{required}
		{disabled}
		value={value.startSec}
		oninput={(e) => (value.startSec = e.currentTarget.value)}
		onblur={() => clampSec('startSec')}
		onkeydown={(e) => onKeyJump(e, endMinEl, ['-', '－', '~', '〜'])}
		onpaste={handlePaste}
		aria-label={m.time_range_start_seconds()}
	/><span class="mx-1">-</span><input
		bind:this={endMinEl}
		type="number"
		min="0"
		max="999"
		step="1"
		class="time-num min-box"
		placeholder="0"
		{required}
		{disabled}
		value={value.endMin}
		oninput={(e) => (value.endMin = e.currentTarget.value)}
		onkeydown={(e) => onKeyJump(e, endSecEl, [':', '：'])}
		onpaste={handlePaste}
		aria-label={m.time_range_end_minutes()}
	/><span>:</span><input
		bind:this={endSecEl}
		type="number"
		min="0"
		max="59"
		step="1"
		class="time-num sec-box"
		placeholder="00"
		{required}
		{disabled}
		value={value.endSec}
		oninput={(e) => (value.endSec = e.currentTarget.value)}
		onblur={() => clampSec('endSec')}
		onpaste={handlePaste}
		aria-label={m.time_range_end_seconds()}
	/>
</span>

<style>
	.time-num {
		font-variant-numeric: tabular-nums;
	}
	.min-box {
		width: 3.5rem;
	}
	.sec-box {
		width: 3.25rem;
	}
</style>
