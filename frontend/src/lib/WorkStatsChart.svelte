<script lang="ts">
	import { m } from '$lib/paraglide/messages.js';

	export interface WorkStatsPoint {
		label: string;
		year: number;
		month?: number | null;
		count: number;
	}

	export type StatsGranularity = 'yearly' | 'monthly' | 'year_monthly';

	interface Props {
		points: WorkStatsPoint[];
		granularity: StatsGranularity;
		includeTags: string[];
	}

	let { points, granularity, includeTags }: Props = $props();

	let activeIndex = $state<number | null>(null);

	const pad2 = (n: number) => String(n).padStart(2, '0');
	const daysInMonth = (year: number, month: number) => new Date(year, month, 0).getDate();

	export function formatPointPeriod(point: WorkStatsPoint): string {
		if (point.month == null) {
			return m.work_search_year_option({ year: point.year });
		}
		return m.work_stats_year_month_label({
			year: point.year,
			month: pad2(point.month)
		});
	}

	export function buildWorkSearchUrl(point: WorkStatsPoint): string {
		const entries: [string, string][] = [
			['sort', 'published'],
			['dir', 'desc'],
			['date_mode', 'pinpoint']
		];
		if (point.month == null) {
			entries.push(['published_from', `${point.year}-01-01`]);
			entries.push(['published_to', `${point.year}-12-31`]);
		} else {
			const last = daysInMonth(point.year, point.month);
			entries.push(['published_from', `${point.year}-${pad2(point.month)}-01`]);
			entries.push(['published_to', `${point.year}-${pad2(point.month)}-${pad2(last)}`]);
		}
		if (includeTags.length > 0) {
			entries.push(['include_tags', includeTags.join(' ')]);
		}
		return `/work?${new URLSearchParams(entries).toString()}`;
	}

	const maxCount = $derived(points.reduce((acc, p) => Math.max(acc, p.count), 0));

	const yScale = $derived.by(() => {
		if (maxCount <= 0) {
			return { max: 4, ticks: [0, 1, 2, 3, 4] };
		}
		const targetSteps = 4;
		const rawStep = maxCount / targetSteps;
		const mag = 10 ** Math.floor(Math.log10(rawStep));
		const norm = rawStep / mag;
		let step: number;
		if (norm <= 1) step = 1 * mag;
		else if (norm <= 2) step = 2 * mag;
		else if (norm <= 5) step = 5 * mag;
		else step = 10 * mag;
		step = Math.max(1, Math.round(step));
		const max = Math.ceil(maxCount / step) * step;
		const ticks: number[] = [];
		for (let v = 0; v <= max; v += step) {
			ticks.push(v);
		}
		return { max, ticks };
	});

	const CHART_HEIGHT = 320;
	const MARGIN_TOP = 28;
	const MARGIN_RIGHT = 16;
	const MARGIN_BOTTOM = 40;

	const marginLeft = $derived(Math.max(44, String(yScale.max).length * 9 + 20));
	const plotHeight = CHART_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM;

	const isDenseMonthly = $derived(granularity === 'monthly' && points.length > 18);
	const needsScroll = $derived(points.length > 24);

	const svgWidth = $derived.by(() => {
		if (points.length === 0) return 720;
		if (granularity === 'monthly') {
			const perSlot = points.length <= 24 ? 32 : points.length <= 60 ? 20 : 14;
			return Math.max(720, marginLeft + MARGIN_RIGHT + points.length * perSlot);
		}
		const perSlot = 48;
		return Math.max(720, marginLeft + MARGIN_RIGHT + points.length * perSlot);
	});

	const plotWidth = $derived(svgWidth - marginLeft - MARGIN_RIGHT);
	const slotWidth = $derived(points.length > 0 ? plotWidth / points.length : plotWidth);
	const barWidth = $derived.by(() => {
		if (isDenseMonthly) return Math.max(6, Math.min(18, slotWidth - 2));
		return Math.max(12, Math.min(44, slotWidth * 0.62));
	});
	const showBarValueLabels = $derived(slotWidth >= 30 && !isDenseMonthly);

	const xTickStep = $derived.by(() => {
		if (granularity !== 'yearly') return 1;
		return points.length > 24 ? 2 : 1;
	});

	const activePoint = $derived(
		activeIndex !== null && activeIndex >= 0 && activeIndex < points.length
			? points[activeIndex]
			: null
	);

	const yToPx = (val: number) => MARGIN_TOP + plotHeight - (val / yScale.max) * plotHeight;
	const slotCenterX = (i: number) => marginLeft + slotWidth * (i + 0.5);
	const barX = (i: number) => slotCenterX(i) - barWidth / 2;

	const shouldShowMonthlyYearLabel = (point: WorkStatsPoint, index: number): boolean => {
		if (point.month === 1) return true;
		if (index === 0) {
			// Avoid overlapping the first year's label with the next January label if very close
			const nextJanIndex = points.findIndex((p, idx) => idx > 0 && p.month === 1);
			if (nextJanIndex === -1) return true;
			return nextJanIndex * slotWidth >= 42;
		}
		return false;
	};
</script>

<div class="border-otodb-content-faint bg-otodb-bg-primary/60 border p-3">
	<div class="mb-2 flex min-h-6 flex-wrap items-center justify-between gap-2">
		{#if activePoint}
			<div class="flex flex-wrap items-center gap-3 tabular-nums">
				<span class="font-bold">{formatPointPeriod(activePoint)}</span>
				<span>{m.work_stats_count_value({ count: activePoint.count })}</span>
				{#if activePoint.count > 0}
					<a href={buildWorkSearchUrl(activePoint)}>{m.work_stats_view_works()}</a>
				{/if}
			</div>
		{:else}
			<span class="text-otodb-content-faint">{m.work_stats_chart_hint()}</span>
		{/if}
	</div>

	<div
		class="w-0 min-w-full overflow-x-auto"
		onmouseleave={() => {
			activeIndex = null;
		}}
		role="region"
		aria-label={m.work_stats_title()}
	>
		<svg
			width={needsScroll ? svgWidth : undefined}
			viewBox="0 0 {svgWidth} {CHART_HEIGHT}"
			class={needsScroll ? 'block h-[320px]' : 'block h-auto w-full min-w-[480px]'}
			role="img"
			aria-label={m.work_stats_title()}
		>
			<!-- Horizontal gridlines and Y-axis ticks -->
			{#each yScale.ticks as tick (tick)}
				{@const y = yToPx(tick)}
				<line
					x1={marginLeft}
					x2={marginLeft + plotWidth}
					y1={y}
					y2={y}
					stroke="var(--otodb-color-content-faint)"
					stroke-opacity={tick === 0 ? 0.7 : 0.25}
					stroke-width="1"
				/>
				<text
					x={marginLeft - 8}
					y={y + 4}
					text-anchor="end"
					fill="var(--otodb-color-content-faint)"
					font-size="12"
					class="tabular-nums"
				>
					{tick}
				</text>
			{/each}

			<!-- Year divider lines for dense monthly charts -->
			{#if isDenseMonthly}
				{#each points as point, i (point.label)}
					{#if point.month === 1 && i > 0}
						{@const dividerX = marginLeft + i * slotWidth}
						<line
							x1={dividerX}
							x2={dividerX}
							y1={MARGIN_TOP}
							y2={MARGIN_TOP + plotHeight}
							stroke="var(--otodb-color-content-faint)"
							stroke-opacity="0.25"
							stroke-dasharray="3 3"
							stroke-width="1"
						/>
					{/if}
				{/each}
			{/if}

			<!-- Bars -->
			{#each points as point, i (point.label)}
				{@const barHeight =
					point.count > 0 ? Math.max(2, (point.count / yScale.max) * plotHeight) : 0}
				{@const y = MARGIN_TOP + plotHeight - barHeight}
				{@const cx = slotCenterX(i)}
				{@const isActive = activeIndex === i}
				{@const periodText = formatPointPeriod(point)}

				{#if point.count > 0}
					<a
						href={buildWorkSearchUrl(point)}
						class="bar-link"
						aria-label={m.work_stats_bar_aria({ period: periodText, count: point.count })}
						onmouseenter={() => {
							activeIndex = i;
						}}
						onfocus={() => {
							activeIndex = i;
						}}
					>
						<rect
							x={marginLeft + i * slotWidth}
							y={MARGIN_TOP}
							width={slotWidth}
							height={plotHeight}
							fill="var(--otodb-color-bg-fainter)"
							fill-opacity={isActive ? 0.5 : 0}
						/>
						<rect
							x={barX(i)}
							{y}
							width={barWidth}
							height={barHeight}
							fill={isActive
								? 'var(--otodb-color-highlight-secondary)'
								: 'var(--otodb-color-highlight-primary)'}
							stroke={isActive ? 'var(--otodb-color-content-primary)' : 'none'}
							stroke-width={isActive ? 1 : 0}
						/>
						{#if showBarValueLabels}
							<text
								x={cx}
								y={y - 6}
								text-anchor="middle"
								fill="var(--otodb-color-content-primary)"
								font-size="12"
								class="tabular-nums"
							>
								{point.count}
							</text>
						{/if}
						<title>{periodText}: {m.work_stats_count_value({ count: point.count })}</title>
					</a>
				{:else}
					<g
						role="presentation"
						onmouseenter={() => {
							activeIndex = i;
						}}
					>
						<rect
							x={marginLeft + i * slotWidth}
							y={MARGIN_TOP}
							width={slotWidth}
							height={plotHeight}
							fill="var(--otodb-color-bg-fainter)"
							fill-opacity={isActive ? 0.4 : 0}
						/>
						<title>{periodText}: {m.work_stats_count_value({ count: 0 })}</title>
					</g>
				{/if}

				<!-- X-axis labels -->
				{#if granularity === 'yearly'}
					{#if i % xTickStep === 0 || i === points.length - 1}
						<text
							x={cx}
							y={MARGIN_TOP + plotHeight + 20}
							text-anchor="middle"
							fill="var(--otodb-color-content-faint)"
							font-size="12"
							class="tabular-nums"
						>
							{point.year}
						</text>
					{/if}
				{:else if granularity === 'year_monthly'}
					<text
						x={cx}
						y={MARGIN_TOP + plotHeight + 20}
						text-anchor="middle"
						fill="var(--otodb-color-content-faint)"
						font-size="12"
						class="tabular-nums"
					>
						{m.work_stats_month_short({ month: point.month ?? 1 })}
					</text>
				{:else if isDenseMonthly}
					{#if shouldShowMonthlyYearLabel(point, i)}
						<text
							x={marginLeft + i * slotWidth + 2}
							y={MARGIN_TOP + plotHeight + 20}
							text-anchor="start"
							fill="var(--otodb-color-content-faint)"
							font-size="12"
							class="tabular-nums"
						>
							{point.year}
						</text>
					{/if}
				{:else}
					<text
						x={cx}
						y={MARGIN_TOP + plotHeight + 20}
						text-anchor="middle"
						fill="var(--otodb-color-content-faint)"
						font-size="11"
						class="tabular-nums"
					>
						{point.month === 1 || i === 0
							? `${point.year}/${pad2(point.month ?? 1)}`
							: pad2(point.month ?? 1)}
					</text>
				{/if}
			{/each}

			<!-- Y-axis spine -->
			<line
				x1={marginLeft}
				x2={marginLeft}
				y1={MARGIN_TOP}
				y2={MARGIN_TOP + plotHeight}
				stroke="var(--otodb-color-content-faint)"
				stroke-opacity="0.7"
				stroke-width="1"
			/>
		</svg>
	</div>
</div>

<style>
	.bar-link {
		cursor: pointer;
		outline: none;
		text-decoration: none;
	}
</style>
