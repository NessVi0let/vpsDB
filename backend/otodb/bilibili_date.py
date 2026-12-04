from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal

import requests
from django.core.cache import cache

logger = logging.getLogger(__name__)

# Bilibili BV <-> AV conversion constants (standard bijection algorithm)
_XOR_CODE = 23442827791579
_MASK_CODE = (1 << 51) - 1
_MAX_AID = 1 << 51
_BASE = 58
_ALPHABET = 'FcwAPNKTMug3GV5Lj7EJnHpWsx4tb8haYeviqBz6rkCy12mUSDQX9RdoZf'
_CHAR_TO_INDEX = {ch: idx for idx, ch in enumerate(_ALPHABET)}

# Sequential av IDs ran up to ~1 billion before Bilibili switched to 100-trillion+ IDs in 2024.
MAX_SEQUENTIAL_AID = 10_000_000_000

# Bilibili added `ctime` in mid-2017 and backfilled older videos with the migration timestamp.
# Only treat `pubdate - ctime > 24h` as a scheduled-post outlier when `ctime <= pubdate`.
_SCHEDULED_POST_THRESHOLD_SEC = 86400

# Fibonacci-like offsets: probe immediate neighbors first (+-1, +-2, +-3), then widen gently.
DEFAULT_SEARCH_OFFSETS: tuple[int, ...] = (1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233)

_ESTIMATE_CACHE_PREFIX = 'bilibili:date_estimate:v1:'
_ESTIMATE_CACHE_TTL = 86400  # 24 hours
_SPI_CACHE_KEY = 'bilibili:spi_cookies:v1'
_SPI_CACHE_TTL = 3600  # 1 hour

_BILIBILI_HEADERS = {
	'User-Agent': (
		'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
		'AppleWebKit/537.36 (KHTML, like Gecko) '
		'Chrome/131.0.0.0 Safari/537.36'
	),
	'Referer': 'https://www.bilibili.com/',
	'Accept': 'application/json, text/plain, */*',
}

_AV_URL_RE = re.compile(
	r'(?:^|(?:https?://)?(?:www\.|m\.)?bilibili\.com/(?:video|s/video)/)av(\d+)(?:[/?#_]|$)',
	re.IGNORECASE,
)
_BV_URL_RE = re.compile(
	r'(?:^|(?:https?://)?(?:www\.|m\.)?bilibili\.com/(?:video|s/video)/)(BV1[0-9A-Za-z]{9})(?:[/?#_]|$)',
	re.IGNORECASE,
)

EstimateStatus = Literal[
	'ok',
	'invalid_url',
	'non_sequential',
	'not_found',
	'upstream_error',
]


@dataclass(frozen=True)
class BilibiliVideoMeta:
	aid: int
	bvid: str | None
	pubdate: int
	ctime: int | None = None
	title: str | None = None

	@property
	def published_date(self) -> date:
		return datetime.fromtimestamp(self.pubdate, tz=UTC).date()

	@property
	def is_likely_scheduled(self) -> bool:
		return (
			self.ctime is not None
			and 0 < self.ctime <= self.pubdate
			and (self.pubdate - self.ctime) > _SCHEDULED_POST_THRESHOLD_SEC
		)


@dataclass(frozen=True)
class BilibiliNeighbor:
	aid: int
	bvid: str | None
	published_date: date
	timestamp: int


@dataclass(frozen=True)
class BilibiliDateEstimate:
	status: EstimateStatus
	target_aid: int | None = None
	estimated_date: date | None = None
	exact: bool = False
	source_available: bool = False
	lower: BilibiliNeighbor | None = None
	upper: BilibiliNeighbor | None = None


class BilibiliUpstreamError(Exception):
	"""Raised when Bilibili API returns a network error or anti-bot block."""


def bvid_to_aid(bvid: str) -> int | None:
	"""Convert a Bilibili BV ID (BV1...) to its numeric av ID (aid)."""
	if not bvid or len(bvid) != 12:
		return None
	if bvid[:2].upper() != 'BV' or bvid[2] != '1':
		return None

	chars = list(bvid)
	chars[3], chars[9] = chars[9], chars[3]
	chars[4], chars[7] = chars[7], chars[4]

	tmp = 0
	for ch in chars[3:]:
		idx = _CHAR_TO_INDEX.get(ch)
		if idx is None:
			return None
		tmp = tmp * _BASE + idx

	aid = (tmp & _MASK_CODE) ^ _XOR_CODE
	return aid if aid > 0 else None


def aid_to_bvid(aid: int) -> str:
	"""Convert a numeric Bilibili av ID (aid) to its canonical BV ID."""
	if aid <= 0 or aid >= _MAX_AID:
		raise ValueError(f'Invalid Bilibili aid: {aid}')

	chars = ['B', 'V', '1', '', '', '', '', '', '', '', '', '']
	tmp = (_MAX_AID | aid) ^ _XOR_CODE
	for i in range(11, 2, -1):
		chars[i] = _ALPHABET[tmp % _BASE]
		tmp //= _BASE

	chars[3], chars[9] = chars[9], chars[3]
	chars[4], chars[7] = chars[7], chars[4]
	return ''.join(chars)


def extract_bilibili_aid(url_or_id: str) -> int | None:
	"""Extract a numeric Bilibili aid from an av/BV URL or bare video ID."""
	if not url_or_id:
		return None
	raw = url_or_id.strip()

	av_match = _AV_URL_RE.search(raw)
	if av_match:
		aid = int(av_match.group(1))
		return aid if aid > 0 else None

	bv_match = _BV_URL_RE.search(raw)
	if bv_match:
		bvid = 'BV' + bv_match.group(1)[2:]
		return bvid_to_aid(bvid)

	return None


class BilibiliViewClient:
	"""Lightweight HTTP client for Bilibili's public web-interface view endpoint."""

	def __init__(self, *, timeout: float = 10.0, use_cache: bool = True) -> None:
		self.timeout = timeout
		self.use_cache = use_cache
		self.session = requests.Session()
		self.session.headers.update(_BILIBILI_HEADERS)
		self._cookies_loaded = False

	def _load_spi_cookies(self, *, force_refresh: bool = False) -> None:
		if not force_refresh and self.use_cache:
			cached = cache.get(_SPI_CACHE_KEY)
			if isinstance(cached, dict) and cached.get('b_3'):
				self.session.cookies.set(
					'buvid3', cached['b_3'], domain='.bilibili.com'
				)
				if cached.get('b_4'):
					self.session.cookies.set(
						'buvid4', cached['b_4'], domain='.bilibili.com'
					)
				self._cookies_loaded = True
				return

		try:
			resp = self.session.get(
				'https://api.bilibili.com/x/frontend/finger/spi',
				timeout=self.timeout,
			)
			resp.raise_for_status()
			payload = resp.json()
		except (requests.RequestException, ValueError) as exc:
			raise BilibiliUpstreamError(
				f'Failed to fetch Bilibili SPI cookies: {exc}'
			) from exc

		data = payload.get('data') if isinstance(payload, dict) else None
		if not isinstance(data, dict) or not data.get('b_3'):
			raise BilibiliUpstreamError('Bilibili SPI response missing buvid3')

		self.session.cookies.set('buvid3', data['b_3'], domain='.bilibili.com')
		if data.get('b_4'):
			self.session.cookies.set('buvid4', data['b_4'], domain='.bilibili.com')
		self._cookies_loaded = True

		if self.use_cache:
			cache.set(
				_SPI_CACHE_KEY,
				{'b_3': data['b_3'], 'b_4': data.get('b_4', '')},
				timeout=_SPI_CACHE_TTL,
			)

	def fetch_video_meta(self, aid: int) -> BilibiliVideoMeta | None:
		"""Fetch lightweight video metadata by aid. Returns None if video is unavailable."""
		if not self._cookies_loaded:
			self._load_spi_cookies()

		for attempt in range(2):
			try:
				resp = self.session.get(
					'https://api.bilibili.com/x/web-interface/view',
					params={'aid': aid},
					timeout=self.timeout,
				)
			except requests.RequestException as exc:
				raise BilibiliUpstreamError(
					f'Bilibili API request failed: {exc}'
				) from exc

			if resp.status_code == 412 and attempt == 0:
				# Refresh SPI cookies once on anti-bot 412
				self._load_spi_cookies(force_refresh=True)
				continue

			if resp.status_code != 200:
				raise BilibiliUpstreamError(
					f'Bilibili API returned HTTP {resp.status_code}'
				)

			try:
				payload = resp.json()
			except ValueError as exc:
				raise BilibiliUpstreamError(
					f'Invalid JSON from Bilibili API: {exc}'
				) from exc

			code = payload.get('code')
			if code == 0 and isinstance(payload.get('data'), dict):
				data = payload['data']
				pubdate = data.get('pubdate')
				if isinstance(pubdate, int) and pubdate > 0:
					ctime = data.get('ctime')
					return BilibiliVideoMeta(
						aid=int(data.get('aid', aid)),
						bvid=data.get('bvid'),
						pubdate=pubdate,
						ctime=ctime if isinstance(ctime, int) else None,
						title=data.get('title'),
					)
				return None

			# Known "video does not exist / deleted / invisible / under review" codes
			if code in (-404, 62002, 62004, 62012, -403):
				return None

			# Risk-control / rate-limit codes
			if code in (-412, -352, -799):
				raise BilibiliUpstreamError(f'Bilibili API rate-limited (code {code})')

			return None

		raise BilibiliUpstreamError(
			'Bilibili API returned HTTP 412 after cookie refresh'
		)


def _to_neighbor(meta: BilibiliVideoMeta) -> BilibiliNeighbor:
	return BilibiliNeighbor(
		aid=meta.aid,
		bvid=meta.bvid,
		published_date=meta.published_date,
		timestamp=meta.pubdate,
	)


def _search_side(
	target_aid: int,
	direction: int,
	offsets: tuple[int, ...],
	fetch_fn: Callable[[int], BilibiliVideoMeta | None],
	delay_sec: float,
) -> BilibiliVideoMeta | None:
	fallback: BilibiliVideoMeta | None = None
	for idx, offset in enumerate(offsets):
		candidate_aid = target_aid + direction * offset
		if candidate_aid <= 0:
			break
		if idx > 0 and delay_sec > 0:
			time.sleep(delay_sec)

		meta = fetch_fn(candidate_aid)
		if meta is None:
			continue

		if not meta.is_likely_scheduled:
			return meta
		if fallback is None:
			fallback = meta

	return fallback


def _serialize_estimate(est: BilibiliDateEstimate) -> dict:
	def _ser_neighbor(n: BilibiliNeighbor | None) -> dict | None:
		if n is None:
			return None
		return {
			'aid': n.aid,
			'bvid': n.bvid,
			'published_date': n.published_date.isoformat(),
			'timestamp': n.timestamp,
		}

	return {
		'status': est.status,
		'target_aid': est.target_aid,
		'estimated_date': est.estimated_date.isoformat()
		if est.estimated_date
		else None,
		'exact': est.exact,
		'source_available': est.source_available,
		'lower': _ser_neighbor(est.lower),
		'upper': _ser_neighbor(est.upper),
	}


def _deserialize_estimate(data: dict) -> BilibiliDateEstimate:
	def _deser_neighbor(raw: dict | None) -> BilibiliNeighbor | None:
		if not isinstance(raw, dict):
			return None
		return BilibiliNeighbor(
			aid=int(raw['aid']),
			bvid=raw.get('bvid'),
			published_date=date.fromisoformat(raw['published_date']),
			timestamp=int(raw['timestamp']),
		)

	est_date_raw = data.get('estimated_date')
	return BilibiliDateEstimate(
		status=data['status'],
		target_aid=data.get('target_aid'),
		estimated_date=date.fromisoformat(est_date_raw) if est_date_raw else None,
		exact=bool(data.get('exact', False)),
		source_available=bool(data.get('source_available', False)),
		lower=_deser_neighbor(data.get('lower')),
		upper=_deser_neighbor(data.get('upper')),
	)


def estimate_bilibili_published_date(
	url_or_id: str,
	*,
	use_cache: bool = True,
	offsets: tuple[int, ...] = DEFAULT_SEARCH_OFFSETS,
	delay_sec: float = 0.15,
	client: BilibiliViewClient | None = None,
	fetch_fn: Callable[[int], BilibiliVideoMeta | None] | None = None,
) -> BilibiliDateEstimate:
	"""Estimate the published date (YYYY-MM-DD, UTC) of a deleted Bilibili video
	by bracketing its numeric av ID with the nearest surviving neighbors."""
	target_aid = extract_bilibili_aid(url_or_id)
	if target_aid is None:
		return BilibiliDateEstimate(status='invalid_url')

	cache_key = f'{_ESTIMATE_CACHE_PREFIX}{target_aid}'
	if use_cache and fetch_fn is None:
		cached = cache.get(cache_key)
		if isinstance(cached, dict) and cached.get('status') == 'ok':
			try:
				return _deserialize_estimate(cached)
			except KeyError, ValueError, TypeError:
				pass

	if fetch_fn is None:
		view_client = client or BilibiliViewClient(use_cache=use_cache)
		fetch_fn = view_client.fetch_video_meta

	try:
		# Probe target itself first in case the video is still live
		target_meta = fetch_fn(target_aid)
		if target_meta is not None:
			result = BilibiliDateEstimate(
				status='ok',
				target_aid=target_aid,
				estimated_date=target_meta.published_date,
				exact=True,
				source_available=True,
			)
			if use_cache and client is None:
				cache.set(
					cache_key, _serialize_estimate(result), timeout=_ESTIMATE_CACHE_TTL
				)
			return result

		if target_aid > MAX_SEQUENTIAL_AID:
			return BilibiliDateEstimate(
				status='non_sequential',
				target_aid=target_aid,
			)

		if delay_sec > 0:
			time.sleep(delay_sec)
		lower_meta = _search_side(target_aid, -1, offsets, fetch_fn, delay_sec)

		if delay_sec > 0:
			time.sleep(delay_sec)
		upper_meta = _search_side(target_aid, 1, offsets, fetch_fn, delay_sec)
	except BilibiliUpstreamError as exc:
		logger.warning('Bilibili date estimation failed for av%s: %s', target_aid, exc)
		return BilibiliDateEstimate(
			status='upstream_error',
			target_aid=target_aid,
		)

	if lower_meta is None and upper_meta is None:
		return BilibiliDateEstimate(
			status='not_found',
			target_aid=target_aid,
		)

	lower = _to_neighbor(lower_meta) if lower_meta is not None else None
	upper = _to_neighbor(upper_meta) if upper_meta is not None else None

	if lower is not None and upper is not None:
		if lower.timestamp <= upper.timestamp:
			span = upper.aid - lower.aid
			ratio = (target_aid - lower.aid) / span if span > 0 else 0.5
			est_ts = lower.timestamp + (upper.timestamp - lower.timestamp) * ratio
			estimated_date = datetime.fromtimestamp(est_ts, tz=UTC).date()
			exact = lower.published_date == upper.published_date
		else:
			# Rare moderation/re-release inversion: prefer closer neighbor by aid distance
			closer = (
				lower if (target_aid - lower.aid) <= (upper.aid - target_aid) else upper
			)
			estimated_date = closer.published_date
			exact = False
	else:
		only = lower if lower is not None else upper
		assert only is not None
		estimated_date = only.published_date
		exact = False

	result = BilibiliDateEstimate(
		status='ok',
		target_aid=target_aid,
		estimated_date=estimated_date,
		exact=exact,
		source_available=False,
		lower=lower,
		upper=upper,
	)

	if use_cache:
		cache.set(cache_key, _serialize_estimate(result), timeout=_ESTIMATE_CACHE_TTL)

	return result
