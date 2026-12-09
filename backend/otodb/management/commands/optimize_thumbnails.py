"""
Convert existing stored thumbnails to resized WebP files safely.

1. Groups WorkSource rows by (thumbnail_hash, thumbnail_mime) so deduplicated
   files are processed once.
2. Reads each file via storage_manager, resizes to max width (default 640px)
   and encodes to WebP via optimize_thumbnail_bytes().
3. Saves the new file first, then updates WorkSource rows atomically in one
   system revision.
4. Optionally deletes unreferenced old files when --delete-old is passed.
"""

import hashlib
from collections import defaultdict

from django.core.management.base import BaseCommand

from otodb.common import (
	THUMBNAIL_MAX_WIDTH,
	THUMBNAIL_WEBP_QUALITY,
	optimize_thumbnail_bytes,
)
from otodb.models.enums import MimeType
from otodb.models.work_source import WorkSource
from otodb.revision_db import db_revision
from otodb.storage_manager import storage_manager


def _thumb_path(thumb_hash: str, thumb_mime: int) -> str:
	ext = MimeType.extension(thumb_mime)
	return f'/t/{thumb_hash[:2]}/{thumb_hash[2:4]}/{thumb_hash}.{ext}'


class Command(BaseCommand):
	help = 'Resize existing WorkSource thumbnails and convert them to WebP'

	def add_arguments(self, parser):
		parser.add_argument(
			'--dry-run',
			action='store_true',
			help='Measure savings without writing files or updating the database',
		)
		parser.add_argument(
			'--max-width',
			type=int,
			default=THUMBNAIL_MAX_WIDTH,
			help=f'Maximum thumbnail width in pixels (default: {THUMBNAIL_MAX_WIDTH})',
		)
		parser.add_argument(
			'--quality',
			type=int,
			default=THUMBNAIL_WEBP_QUALITY,
			help=f'WebP quality 1-100 (default: {THUMBNAIL_WEBP_QUALITY})',
		)
		parser.add_argument(
			'--delete-old',
			action='store_true',
			help='Delete old thumbnail files no longer referenced by any WorkSource',
		)

	def handle(self, *args, **options):
		dry_run: bool = options['dry_run']
		max_width: int = options['max_width']
		quality: int = options['quality']
		delete_old: bool = options['delete_old']

		if dry_run:
			self.stdout.write(
				self.style.WARNING(
					'DRY RUN MODE - No files or DB rows will be modified'
				)
			)

		groups: dict[tuple[str, int], list[int]] = defaultdict(list)
		rows = WorkSource.objects.filter(
			thumbnail_hash__isnull=False, thumbnail_mime__isnull=False
		).values_list('pk', 'thumbnail_hash', 'thumbnail_mime')
		for pk, thumb_hash, thumb_mime in rows.iterator():
			groups[(thumb_hash, thumb_mime)].append(pk)

		self.stdout.write(
			f'Found {len(groups)} unique thumbnail files across '
			f'{sum(len(v) for v in groups.values())} WorkSource rows'
		)

		before_bytes = 0
		after_bytes = 0
		converted = 0
		skipped = 0
		missing = 0
		errors = 0
		sources_updated = 0
		pending_updates: list[tuple[list[int], str, int, str, int, str]] = []

		for (old_hash, old_mime), source_ids in groups.items():
			old_path = _thumb_path(old_hash, old_mime)
			raw = storage_manager.read(old_path)
			if raw is None:
				missing += 1
				self.stdout.write(
					self.style.WARNING(
						f'Missing file for {len(source_ids)} source(s): {old_path}'
					)
				)
				continue

			before_bytes += len(raw)
			try:
				optimized, new_mime = optimize_thumbnail_bytes(
					raw, old_mime, max_width=max_width, quality=quality
				)
				if not new_mime:
					errors += 1
					after_bytes += len(raw)
					continue

				new_hash = hashlib.sha256(optimized).hexdigest()
				if new_hash == old_hash and new_mime == old_mime:
					skipped += 1
					after_bytes += len(raw)
					continue

				new_path = _thumb_path(new_hash, new_mime)
				if not dry_run and not storage_manager.exists(new_path):
					saved = storage_manager.save(optimized, new_path)
					if not saved:
						errors += 1
						after_bytes += len(raw)
						continue

				after_bytes += len(optimized)
				converted += 1
				sources_updated += len(source_ids)
				pending_updates.append(
					(source_ids, old_hash, old_mime, new_hash, new_mime, old_path)
				)
			except Exception as exc:
				errors += 1
				after_bytes += len(raw)
				self.stdout.write(
					self.style.ERROR(f'Failed to optimize {old_path}: {exc}')
				)

		if not dry_run and pending_updates:
			with db_revision(message='Optimize thumbnails to WebP'):
				for source_ids, _oh, _om, new_hash, new_mime, _op in pending_updates:
					WorkSource.objects.filter(pk__in=source_ids).update(
						thumbnail_hash=new_hash,
						thumbnail_mime=new_mime,
					)

		deleted_old = 0
		if delete_old and not dry_run and pending_updates:
			referenced = set(
				WorkSource.objects.filter(
					thumbnail_hash__isnull=False, thumbnail_mime__isnull=False
				).values_list('thumbnail_hash', 'thumbnail_mime')
			)
			for _ids, old_hash, old_mime, _nh, _nm, old_path in pending_updates:
				if (old_hash, old_mime) not in referenced and storage_manager.delete(
					old_path
				):
					deleted_old += 1

		saved_bytes = before_bytes - after_bytes
		pct = (saved_bytes / before_bytes * 100) if before_bytes else 0.0
		self.stdout.write(
			self.style.SUCCESS(
				f'Done: {converted} files converted ({sources_updated} sources), '
				f'{skipped} unchanged, {missing} missing, {errors} errors.'
			)
		)
		self.stdout.write(
			f'Size: {before_bytes / (1024 * 1024):.2f} MiB -> '
			f'{after_bytes / (1024 * 1024):.2f} MiB '
			f'(saved {saved_bytes / (1024 * 1024):.2f} MiB, {pct:.1f}%)'
		)
		if delete_old and not dry_run:
			self.stdout.write(f'Deleted {deleted_old} unreferenced old thumbnail files')
