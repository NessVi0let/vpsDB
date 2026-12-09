"""
Strip bulky unused yt-dlp keys from existing WorkSourceInfoPayload rows.
"""

import json

from django.core.management.base import BaseCommand

from otodb.common import slim_info_payload
from otodb.models.work_source import WorkSourceInfoPayload


class Command(BaseCommand):
	help = 'Prune bulky unused yt-dlp keys from existing WorkSourceInfoPayload records'

	def add_arguments(self, parser):
		parser.add_argument(
			'--dry-run',
			action='store_true',
			help='Measure savings without updating the database',
		)
		parser.add_argument(
			'--batch-size',
			type=int,
			default=200,
			help='Number of rows to update per batch (default: 200)',
		)

	def handle(self, *args, **options):
		dry_run: bool = options['dry_run']
		batch_size: int = options['batch_size']

		if dry_run:
			self.stdout.write(
				self.style.WARNING('DRY RUN MODE - No DB rows will be modified')
			)

		total = 0
		pruned = 0
		unchanged = 0
		before_bytes = 0
		after_bytes = 0
		batch: list[WorkSourceInfoPayload] = []

		queryset = WorkSourceInfoPayload.objects.order_by('pk')
		for obj in queryset.iterator(chunk_size=batch_size):
			total += 1
			raw_json = json.dumps(
				obj.payload, separators=(',', ':'), ensure_ascii=False
			)
			before_bytes += len(raw_json.encode('utf-8'))

			slimmed = slim_info_payload(obj.payload)
			slim_json = json.dumps(slimmed, separators=(',', ':'), ensure_ascii=False)
			after_bytes += len(slim_json.encode('utf-8'))

			if slimmed != obj.payload:
				pruned += 1
				if not dry_run:
					obj.payload = slimmed
					batch.append(obj)
					if len(batch) >= batch_size:
						WorkSourceInfoPayload.objects.bulk_update(batch, ['payload'])
						batch.clear()
			else:
				unchanged += 1

		if not dry_run and batch:
			WorkSourceInfoPayload.objects.bulk_update(batch, ['payload'])

		saved_bytes = before_bytes - after_bytes
		pct = (saved_bytes / before_bytes * 100) if before_bytes else 0.0
		self.stdout.write(
			self.style.SUCCESS(
				f'Done: {total} payloads scanned, {pruned} pruned, {unchanged} unchanged.'
			)
		)
		self.stdout.write(
			f'Raw JSON size: {before_bytes / (1024 * 1024):.2f} MiB -> '
			f'{after_bytes / (1024 * 1024):.2f} MiB '
			f'(saved {saved_bytes / (1024 * 1024):.2f} MiB, {pct:.1f}%)'
		)
		if not dry_run and pruned:
			self.stdout.write(
				'Tip: run `VACUUM FULL otodb_worksourceinfopayload;` to reclaim disk space.'
			)
