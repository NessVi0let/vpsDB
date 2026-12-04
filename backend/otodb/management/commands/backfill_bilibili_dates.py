"""Backfill missing published_date for deleted Bilibili WorkSources by estimating
from nearby surviving av IDs."""

from __future__ import annotations

import time

from django.core.management.base import BaseCommand

from otodb.bilibili_date import (
	BilibiliViewClient,
	estimate_bilibili_published_date,
)
from otodb.models import WorkSource
from otodb.models.enums import Platform, Route, WorkStatus
from otodb.revisions import revision


class Command(BaseCommand):
	help = (
		'Estimate and backfill published_date for Bilibili WorkSources '
		'that have no published_date'
	)

	def add_arguments(self, parser):
		parser.add_argument(
			'--dry-run',
			action='store_true',
			help='Estimate dates without writing changes to the database',
		)
		parser.add_argument(
			'--limit',
			type=int,
			default=0,
			help='Maximum number of sources to process (0 = no limit)',
		)
		parser.add_argument(
			'--delay',
			type=float,
			default=0.25,
			help='Delay in seconds between Bilibili API probes (default: 0.25)',
		)
		parser.add_argument(
			'--include-available',
			action='store_true',
			help='Also process non-deleted Bilibili sources missing published_date',
		)

	def handle(self, *args, **options):
		dry_run: bool = options['dry_run']
		limit: int = options['limit']
		delay: float = options['delay']
		include_available: bool = options['include_available']

		qs = WorkSource.objects.filter(
			platform=Platform.BILIBILI,
			published_date__isnull=True,
		).order_by('id')
		if not include_available:
			qs = qs.filter(work_status=WorkStatus.DOWN)
		if limit > 0:
			qs = qs[:limit]

		sources = list(qs)
		if not sources:
			self.stdout.write(
				self.style.SUCCESS(
					'No Bilibili WorkSources missing published_date found.'
				)
			)
			return

		mode_label = ' (DRY RUN)' if dry_run else ''
		self.stdout.write(
			f'Found {len(sources)} Bilibili WorkSource(s) missing published_date{mode_label}'
		)

		client = BilibiliViewClient(use_cache=True)
		updated = 0
		failed = 0

		for idx, src in enumerate(sources, start=1):
			target = src.url or src.source_id or ''
			est = estimate_bilibili_published_date(
				target,
				use_cache=True,
				delay_sec=delay,
				client=client,
			)

			if est.status != 'ok' or est.estimated_date is None:
				failed += 1
				self.stdout.write(
					self.style.WARNING(
						f'[{idx}/{len(sources)}] source#{src.id} ({src.source_id}): '
						f'skipped ({est.status})'
					)
				)
				continue

			bounds = []
			if est.lower is not None:
				bounds.append(f'prev=av{est.lower.aid}({est.lower.published_date})')
			if est.upper is not None:
				bounds.append(f'next=av{est.upper.aid}({est.upper.published_date})')
			bounds_str = ', '.join(bounds) if bounds else 'direct'
			precision = 'exact' if est.exact else 'interpolated'

			if not dry_run:
				with revision(
					message=(
						f'Backfill Bilibili published_date ({est.estimated_date}, '
						f'{precision}, {bounds_str})'
					),
					route=Route.SYSTEM,
				):
					src.published_date = est.estimated_date
					src.save(update_fields=['published_date'])

			updated += 1
			self.stdout.write(
				self.style.SUCCESS(
					f'[{idx}/{len(sources)}] source#{src.id} ({src.source_id}) -> '
					f'{est.estimated_date} [{precision}; {bounds_str}]'
				)
			)

			if idx < len(sources) and delay > 0:
				time.sleep(delay)

		self.stdout.write(
			f'Done{mode_label}: updated={updated}, failed={failed}, total={len(sources)}'
		)
