import hashlib
from io import BytesIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from PIL import Image

from otodb import common
from otodb.common import (
	INFO_PAYLOAD_STRIP_KEYS,
	optimize_thumbnail_bytes,
	process_video_info,
	reset_cookies,
	slim_info_payload,
)
from otodb.models.enums import MimeType, Platform
from otodb.models.work_source import WorkSource, WorkSourceInfoPayload
from otodb.storage_manager import storage_manager


def _make_image_bytes(
	width: int, height: int, fmt: str = 'PNG', mode: str = 'RGB'
) -> bytes:
	img = Image.new(
		mode,
		(width, height),
		color=(120, 180, 220) if mode == 'RGB' else (120, 180, 220, 200),
	)
	buf = BytesIO()
	img.save(buf, format=fmt)
	return buf.getvalue()


class TestOptimizeThumbnailBytes:
	def test_resizes_large_png_to_640_webp(self):
		raw = _make_image_bytes(1280, 720, fmt='PNG')
		out, mime = optimize_thumbnail_bytes(raw, MimeType.PNG)

		assert mime == MimeType.WEBP
		with Image.open(BytesIO(out)) as img:
			assert img.format == 'WEBP'
			assert img.size == (640, 360)

	def test_does_not_upscale_small_image(self):
		raw = _make_image_bytes(320, 180, fmt='JPEG')
		out, mime = optimize_thumbnail_bytes(raw, MimeType.JPEG)

		assert mime == MimeType.WEBP
		with Image.open(BytesIO(out)) as img:
			assert img.format == 'WEBP'
			assert img.size == (320, 180)

	def test_preserves_alpha_channel(self):
		raw = _make_image_bytes(800, 400, fmt='PNG', mode='RGBA')
		out, mime = optimize_thumbnail_bytes(raw, MimeType.PNG)

		assert mime == MimeType.WEBP
		with Image.open(BytesIO(out)) as img:
			assert img.size == (640, 320)
			assert img.mode in ('RGBA', 'RGBa')

	def test_invalid_bytes_fallback_to_original(self):
		corrupt = b'not-an-image'
		out, mime = optimize_thumbnail_bytes(corrupt, MimeType.JPEG)
		assert out == corrupt
		assert mime == MimeType.JPEG


class TestSlimInfoPayload:
	def test_strips_bulky_keys_and_preserves_resolution_and_metadata(self):
		payload = {
			'extractor': 'youtube',
			'id': 'abc12345678',
			'title': 'Test Video',
			'description': 'Hello #tag1',
			'tags': ['beatbox', 'vps'],
			'chapters': [{'start_time': 0, 'end_time': 10, 'title': 'Intro'}],
			'duration': 60,
			'timestamp': 1700000000,
			'uploader_id': 'UCtest',
			'thumbnail': 'https://example.com/thumb.jpg',
			'formats': [
				{'format_id': '18', 'width': 640, 'height': 360},
				{'format_id': '137', 'width': 1920, 'height': 1080},
				{'format_id': '313-sr', 'width': 3840, 'height': 2160},
			],
			'automatic_captions': {'en': [{'url': 'https://example.com/cap'}]},
			'subtitles': {'ja': [{'url': 'https://example.com/sub'}]},
			'thumbnails': [{'url': 'https://example.com/t1.jpg'}],
			'requested_formats': [{'format_id': '137'}],
			'heatmap': [{'start_time': 0, 'end_time': 1, 'value': 0.5}],
		}

		slimmed = slim_info_payload(payload)

		for key in INFO_PAYLOAD_STRIP_KEYS:
			assert key not in slimmed

		assert slimmed['width'] == 1920
		assert slimmed['height'] == 1080
		assert slimmed['tags'] == ['beatbox', 'vps']
		assert slimmed['chapters'] == payload['chapters']

		# process_video_info must continue working cleanly on slimmed payloads
		processed = process_video_info(slimmed, fetch_thumb_mime=False)
		assert processed is not None
		assert processed['work_width'] == 1920
		assert processed['work_height'] == 1080
		assert processed['title'] == 'Test Video'
		assert 'beatbox' in processed['tags']
		assert 'tag1' in processed['tags']

	def test_preserves_niconico_watch_structure(self):
		niconico_payload = {
			'video': {
				'id': 'sm12345',
				'title': 'Nico Title',
				'description': 'Nico Desc',
				'duration': 120,
				'registeredAt': '2025-01-01T00:00:00+09:00',
				'thumbnail': {
					'ogp': 'https://example.com/ogp.jpg',
					'url': 'https://example.com/u.jpg',
				},
			},
			'tags': {'items': [{'name': 'ボイパ対決'}]},
			'media': {'domand': {'videos': [{'width': 1280, 'height': 720}]}},
			'owner': {'id': 999},
		}

		slimmed = slim_info_payload(niconico_payload)
		assert slimmed == niconico_payload

		processed = process_video_info(
			slimmed, link='https://nicovideo.jp/watch/sm12345', fetch_thumb_mime=False
		)
		assert processed is not None
		assert processed['site'] == Platform.NICONICO
		assert processed['tags'] == ['ボイパ対決']
		assert processed['work_width'] == 1280


class TestLazyYtdlp:
	def test_reset_cookies_clears_cached_instances_lazily(self):
		reset_cookies(None)
		assert common._ydl is None
		assert common._jar is None

		jar = common._get_jar()
		assert jar is not None
		assert common._jar is jar

		reset_cookies(None)
		assert common._jar is None
		assert common._ydl is None

	def test_get_ydl_and_playlist_initialize_from_cold_state(self):
		common._platform_extractors = None
		common._ydl_playlist = None
		reset_cookies(None)

		ydl_instance = common._get_ydl()
		assert ydl_instance is not None
		assert common._platform_extractors is not None

		playlist_instance = common._get_ydl_playlist()
		assert playlist_instance is not None


@pytest.mark.django_db
class TestThumbnailStorageAndCommands:
	def test_save_thumbnail_fetches_once_and_stores_webp(self, member, tmp_path):
		raw_jpg = _make_image_bytes(1280, 720, fmt='JPEG')
		src = WorkSource.objects.create(
			platform=Platform.YOUTUBE,
			source_id='thumbtest01',
			url='https://youtube.com/watch?v=thumbtest01',
			title='Thumb Test',
			thumbnail_url='https://example.com/thumb.jpg',
			added_by=member,
		)

		with (
			patch.object(storage_manager, 'cdn_enabled', False),
			patch.object(storage_manager, 'media_path', tmp_path),
			patch(
				'otodb.models.work_source.fetch_thumbnail',
				return_value=(raw_jpg, MimeType.JPEG),
			) as mock_fetch,
		):
			assert src.save_thumbnail() is True
			mock_fetch.assert_called_once()

		src.refresh_from_db()
		assert src.thumbnail_mime == MimeType.WEBP
		assert src.thumbnail_hash is not None
		saved_file = tmp_path / src.thumbnail_path.lstrip('/')
		assert saved_file.exists()
		with Image.open(saved_file) as img:
			assert img.format == 'WEBP'
			assert img.size == (640, 360)

	def test_optimize_thumbnails_command_dry_run_and_apply(self, member, tmp_path):
		raw_jpg = _make_image_bytes(1280, 720, fmt='JPEG')
		old_hash = hashlib.sha256(raw_jpg).hexdigest()
		old_rel = f'/t/{old_hash[:2]}/{old_hash[2:4]}/{old_hash}.jpg'

		src = WorkSource.objects.create(
			platform=Platform.YOUTUBE,
			source_id='optcmd01',
			url='https://youtube.com/watch?v=optcmd01',
			title='Optimize Cmd Test',
			thumbnail_hash=old_hash,
			thumbnail_mime=MimeType.JPEG,
			added_by=member,
		)

		with (
			patch.object(storage_manager, 'cdn_enabled', False),
			patch.object(storage_manager, 'media_path', tmp_path),
		):
			storage_manager.save(raw_jpg, old_rel)
			old_file = tmp_path / old_rel.lstrip('/')
			assert old_file.exists()

			# Dry run leaves DB and disk untouched
			call_command('optimize_thumbnails', '--dry-run')
			src.refresh_from_db()
			assert src.thumbnail_mime == MimeType.JPEG
			assert src.thumbnail_hash == old_hash
			assert old_file.exists()

			# Apply + delete old
			call_command('optimize_thumbnails', '--delete-old')
			src.refresh_from_db()
			assert src.thumbnail_mime == MimeType.WEBP
			assert src.thumbnail_hash != old_hash
			assert not old_file.exists()
			new_file = tmp_path / src.thumbnail_path.lstrip('/')
			assert new_file.exists()

	def test_prune_info_payloads_command(self, member):
		src = WorkSource.objects.create(
			platform=Platform.YOUTUBE,
			source_id='prunecmd01',
			url='https://youtube.com/watch?v=prunecmd01',
			title='Prune Cmd Test',
			added_by=member,
		)
		payload = WorkSourceInfoPayload.objects.create(
			source=src,
			payload={
				'extractor': 'youtube',
				'id': 'prunecmd01',
				'title': 'Prune Cmd Test',
				'formats': [{'format_id': '137', 'width': 1280, 'height': 720}],
				'automatic_captions': {'en': [{'url': 'https://example.com/a'}]},
			},
		)

		call_command('prune_info_payloads', '--dry-run')
		payload.refresh_from_db()
		assert 'automatic_captions' in payload.payload

		call_command('prune_info_payloads')
		payload.refresh_from_db()
		assert 'automatic_captions' not in payload.payload
		assert 'formats' not in payload.payload
		assert payload.payload['width'] == 1280
		assert payload.payload['height'] == 720
