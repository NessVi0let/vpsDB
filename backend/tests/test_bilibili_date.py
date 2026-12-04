from datetime import UTC, date, datetime

import pytest

from otodb.bilibili_date import (
	BilibiliUpstreamError,
	BilibiliVideoMeta,
	aid_to_bvid,
	bvid_to_aid,
	estimate_bilibili_published_date,
	extract_bilibili_aid,
)


def _ts(year: int, month: int, day: int, hour: int = 12, minute: int = 0) -> int:
	return int(datetime(year, month, day, hour, minute, tzinfo=UTC).timestamp())


class TestBilibiliIdConversion:
	@pytest.mark.parametrize(
		('aid', 'bvid'),
		[
			(2588117, 'BV1Es411S7m4'),
			(2588119, 'BV1Es411S7ms'),
			(170001, 'BV17x411w7KC'),
		],
	)
	def test_bv_av_roundtrip(self, aid: int, bvid: str):
		assert bvid_to_aid(bvid) == aid
		assert aid_to_bvid(aid) == bvid

	@pytest.mark.parametrize(
		('raw', 'expected'),
		[
			('https://www.bilibili.com/video/av2931080/', 2931080),
			('https://m.bilibili.com/video/av2931080?p=2', 2931080),
			('https://www.bilibili.com/video/BV1Es411S7m4/?spm_id_from=333', 2588117),
			('av2588118', 2588118),
			('BV1Es411S7ms', 2588119),
			('https://www.youtube.com/watch?v=dQw4w9WgXcQ', None),
			('https://www.nicovideo.jp/watch/sm9', None),
			('', None),
		],
	)
	def test_extract_bilibili_aid(self, raw: str, expected: int | None):
		assert extract_bilibili_aid(raw) == expected


class TestEstimateBilibiliPublishedDate:
	def test_invalid_url(self):
		res = estimate_bilibili_published_date(
			'https://www.youtube.com/watch?v=dQw4w9WgXcQ', use_cache=False
		)
		assert res.status == 'invalid_url'
		assert res.estimated_date is None

	def test_live_video_returns_exact(self):
		def fake_fetch(aid: int) -> BilibiliVideoMeta | None:
			if aid == 2588117:
				return BilibiliVideoMeta(
					aid=2588117,
					bvid='BV1Es411S7m4',
					pubdate=_ts(2015, 7, 17, 14, 52),
				)
			return None

		res = estimate_bilibili_published_date(
			'https://www.bilibili.com/video/av2588117/',
			use_cache=False,
			delay_sec=0,
			fetch_fn=fake_fetch,
		)
		assert res.status == 'ok'
		assert res.source_available is True
		assert res.exact is True
		assert res.estimated_date == date(2015, 7, 17)

	def test_same_day_neighbors_are_exact(self):
		videos = {
			2588117: BilibiliVideoMeta(
				aid=2588117,
				bvid='BV1Es411S7m4',
				pubdate=_ts(2015, 7, 17, 14, 52),
				ctime=_ts(2017, 6, 14, 10, 0),  # old backfilled ctime > pubdate
			),
			2588119: BilibiliVideoMeta(
				aid=2588119,
				bvid='BV1Es411S7ms',
				pubdate=_ts(2015, 7, 17, 14, 53),
				ctime=_ts(2017, 6, 14, 10, 0),
			),
		}

		res = estimate_bilibili_published_date(
			'https://www.bilibili.com/video/av2588118/',
			use_cache=False,
			delay_sec=0,
			fetch_fn=lambda aid: videos.get(aid),
		)
		assert res.status == 'ok'
		assert res.exact is True
		assert res.source_available is False
		assert res.estimated_date == date(2015, 7, 17)
		assert res.lower is not None and res.lower.aid == 2588117
		assert res.upper is not None and res.upper.aid == 2588119

	def test_skips_scheduled_post_outlier(self):
		videos = {
			# Immediate lower neighbor is a scheduled post (+10 days after upload)
			5000009: BilibiliVideoMeta(
				aid=5000009,
				bvid=None,
				ctime=_ts(2020, 5, 1, 10, 0),
				pubdate=_ts(2020, 5, 11, 10, 0),
			),
			# Next lower neighbor is normal
			5000008: BilibiliVideoMeta(
				aid=5000008,
				bvid=None,
				ctime=_ts(2020, 5, 1, 9, 55),
				pubdate=_ts(2020, 5, 1, 9, 58),
			),
			5000011: BilibiliVideoMeta(
				aid=5000011,
				bvid=None,
				ctime=_ts(2020, 5, 1, 10, 5),
				pubdate=_ts(2020, 5, 1, 10, 6),
			),
		}

		res = estimate_bilibili_published_date(
			'av5000010',
			use_cache=False,
			delay_sec=0,
			fetch_fn=lambda aid: videos.get(aid),
		)
		assert res.status == 'ok'
		assert res.exact is True
		assert res.estimated_date == date(2020, 5, 1)
		assert res.lower is not None and res.lower.aid == 5000008

	def test_cross_midnight_interpolates_by_aid_distance(self):
		videos = {
			3000000: BilibiliVideoMeta(
				aid=3000000, bvid=None, pubdate=_ts(2016, 1, 1, 23, 50)
			),
			3000009: BilibiliVideoMeta(
				aid=3000009, bvid=None, pubdate=_ts(2016, 1, 2, 0, 20)
			),
		}
		# Target 3000001 is very close to 3000000 -> stays on 2016-01-01
		res = estimate_bilibili_published_date(
			'av3000001',
			use_cache=False,
			delay_sec=0,
			offsets=(1, 2, 8),
			fetch_fn=lambda aid: videos.get(aid),
		)
		assert res.status == 'ok'
		assert res.exact is False
		assert res.estimated_date == date(2016, 1, 1)

	def test_non_sequential_modern_aid(self):
		res = estimate_bilibili_published_date(
			'https://www.bilibili.com/video/av113000000000001/',
			use_cache=False,
			delay_sec=0,
			fetch_fn=lambda _aid: None,
		)
		assert res.status == 'non_sequential'
		assert res.estimated_date is None

	def test_upstream_error_handled(self):
		def broken_fetch(_aid: int) -> BilibiliVideoMeta | None:
			raise BilibiliUpstreamError('HTTP 412')

		res = estimate_bilibili_published_date(
			'av2931080',
			use_cache=False,
			delay_sec=0,
			fetch_fn=broken_fetch,
		)
		assert res.status == 'upstream_error'
		assert res.estimated_date is None
