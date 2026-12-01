import json
import logging
import re

from yt_dlp.extractor.common import InfoExtractor
from yt_dlp.extractor.niconico import NiconicoIE
from yt_dlp.extractor.tencent import VQQVideoIE
from yt_dlp.extractor.twitter import TwitterIE
from yt_dlp.postprocessor.common import PostProcessingError
from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor
from yt_dlp.utils import (
	ExtractorError,
	determine_ext,
	float_or_none,
	int_or_none,
	mimetype2ext,
	parse_iso8601,
	traverse_obj,
)

logger = logging.getLogger(__name__)

_MEDIA_TCO_RE = re.compile(r'\s*https?://t\.co/[0-9a-zA-Z]{10}$')


class NiconicoIECustom(NiconicoIE):
	# Support nico.ms short URLs and /shorts/ URLs
	_VALID_URL = r'https?://(?:(?:embed|sp|www\.)?nicovideo\.jp/(?:watch|shorts)|nico\.ms)/(?P<id>(?:[a-z]{2})?\d+)'


class TwitterIECustom(TwitterIE):
	"""Twitter extractor that preserves long-tweet text and cleans descriptions.

	yt-dlp truncates long tweets to the legacy 280-char ``full_text`` and leaves
	every link as a raw ``t.co`` shortlink. This override surfaces the
	``note_tweet`` payload for long tweets and rebuilds ``description`` with
	newlines preserved, links expanded, and the trailing media ``t.co`` stripped.
	"""

	@staticmethod
	def _clean_tweet_text(text, entities):
		text = text or ''
		# Expand t.co shortlinks using data already in the GraphQL response
		for url in traverse_obj(entities, ('urls', ..., {dict})):
			short, expanded = url.get('url'), url.get('expanded_url')
			if short and expanded:
				text = text.replace(short, expanded)
		# Drop trailing media t.co (the only t.co left after expansion)
		return _MEDIA_TCO_RE.sub('', text)

	# Surface note_tweet (full text + entity_set) for long tweets
	def _graphql_to_legacy(self, data, twid):
		status = super()._graphql_to_legacy(data, twid)
		if isinstance(status, dict):
			result = traverse_obj(data, ('tweetResult', 'result', {dict})) or {}
			if result.get('__typename') == 'TweetWithVisibilityResults':
				result = traverse_obj(result, ('tweet', {dict})) or {}
			note = traverse_obj(
				result, ('note_tweet', 'note_tweet_results', 'result', {dict})
			)
			if note:
				status['note_tweet'] = note
		return status

	# Stash raw status so _real_extract can rebuild description from it.
	# Keyed by tweet id
	_statuses = {}

	def _extract_status(self, twid):
		status = super()._extract_status(twid)
		if isinstance(status, dict):
			self._statuses[twid] = status
		return status

	# Rebuild description with newlines preserved, links expanded, media t.co stripped
	def _real_extract(self, url):
		twid = self._match_id(url)
		try:
			info = super()._real_extract(url)
		finally:
			status = self._statuses.pop(twid, None)
		if isinstance(info, dict) and 'description' in info and status:
			note = status.get('note_tweet')
			if note:
				text, entities = note.get('text'), note.get('entity_set')
			else:
				text = status.get('full_text') or status.get('text')
				entities = status.get('entities')
			info['description'] = self._clean_tweet_text(text, entities)
		return info


def probe_media(ie, url: str) -> tuple[int | None, int | None, float | None]:
	"""
	Probe a remote media URL with ffprobe, returning (width, height, duration).
	"""
	try:
		pp = FFmpegPostProcessor(ie._downloader)
		metadata = pp.get_metadata_object(
			url, opts=['-v', 'error', '-rw_timeout', '15000000']
		)
	except (PostProcessingError, ValueError, OSError) as e:
		logger.warning(f'ffprobe failed for {url}: {e}')
		return None, None, None

	video = (
		traverse_obj(
			metadata,
			('streams', lambda _, s: s.get('codec_type') == 'video'),
			get_all=False,
		)
		or {}
	)
	duration = traverse_obj(
		metadata,
		('format', 'duration', {float_or_none}),
		('streams', ..., 'duration', {float_or_none}),
		get_all=False,
	)
	return int_or_none(video.get('width')), int_or_none(video.get('height')), duration


class MisskeyBaseIE(InfoExtractor):
	"""
	Shared extractor for Misskey instances.
	Subclasses set _VALID_URL with a `host` and an `id` group.
	"""

	_VALID_URL = False

	def _real_extract(self, url):
		host, note_id = self._match_valid_url(url).group('host', 'id')
		note = self._download_json(
			f'https://{host}/api/notes/show',
			note_id,
			data=json.dumps({'noteId': note_id}).encode(),
			headers={'Content-Type': 'application/json'},
		)

		user = note.get('user') or {}
		if user.get('host') is not None:
			raise ExtractorError('Remote notes are not supported', expected=True)

		file = next(
			(
				f
				for f in (note.get('files') or [])
				if (f.get('type') or '').startswith(('video/', 'audio/'))
			),
			None,
		)
		if file is None:  # fail early if no MIME found
			raise ExtractorError('Note has no video or audio attachment', expected=True)

		mime = file['type']
		is_audio = mime.startswith('audio/')
		width, height, duration = probe_media(self, file['url'])

		description = '\n\n'.join(
			part for part in (note.get('cw'), note.get('text')) if part
		)
		return {
			'id': note_id,
			'title': None,
			'description': description,
			'tags': note.get('tags') or [],
			'timestamp': parse_iso8601(note.get('createdAt')),
			'uploader_id': user['username'],
			'uploader': user.get('name'),
			'thumbnail': file.get('thumbnailUrl'),
			'duration': round(duration) if duration is not None else None,
			'webpage_url': f'https://{host}/notes/{note_id}',
			'formats': [
				{
					'url': file['url'],
					'format_id': file['id'],
					'ext': mimetype2ext(mime) or determine_ext(file['url']),
					'width': width,
					'height': height,
					'vcodec': 'none' if is_audio else None,
					'acodec': None,
					'filesize': int_or_none(file.get('size')),
				}
			],
		}


class OtomadSiteIE(MisskeyBaseIE):
	IE_NAME = 'otomad.site'
	_VALID_URL = r'https?://(?P<host>otomad\.site)/notes/(?P<id>\w+)'


class TencentVideoIECustom(VQQVideoIE):
	"""Tencent Video (v.qq.com) extractor using getvinfo metadata directly.

	Stock VQQVideoIE relies on SSR Pinia/OG tags that v.qq.com no longer serves
	to non-JS clients. Tencent's getvinfo endpoint still returns title, duration,
	dimensions, and upload timestamp reliably, and cover thumbnails are served
	from puui.qpic.cn.
	"""

	IE_NAME = 'tencent video'
	_VALID_URL = (
		r'https?://(?:(?:www|m)\.)?v\.qq\.com/'
		r'(?:'
		r'x/(?:page|cover/(?P<series_id>\w+))/(?P<id>[A-Za-z0-9]+)'
		r'|(?:x/m/play|play\.html|txp/iframe/player\.html)\?(?:[^#]*&)?vid=(?P<q_id>[A-Za-z0-9]+)'
		r')'
	)

	@classmethod
	def _extract_vid_and_series(cls, url: str) -> tuple[str, str | None]:
		m = cls._match_valid_url(url)
		return (m.group('id') or m.group('q_id')), m.group('series_id')

	@classmethod
	def _match_id(cls, url):
		vid, _ = cls._extract_vid_and_series(url)
		return vid

	@classmethod
	def get_temp_id(cls, url):
		m = cls._match_valid_url(url)
		return (m.group('id') or m.group('q_id')) if m else None

	def _real_extract(self, url):
		video_id, series_id = self._extract_vid_and_series(url)
		canonical_url = f'https://v.qq.com/x/page/{video_id}.html'

		api_resp = self._get_video_api_response(
			canonical_url, video_id, series_id, 'vtt', 'mp4', 'shd'
		)
		vi = traverse_obj(api_resp, ('vl', 'vi', 0, {dict}))
		if not vi:
			api_resp = self._get_video_api_response(
				canonical_url, video_id, series_id, 'vtt', 'mp4', 'sd'
			)
			vi = traverse_obj(api_resp, ('vl', 'vi', 0, {dict}))
		if not vi:
			raise ExtractorError(
				'Unable to extract Tencent Video metadata', expected=True
			)

		width = int_or_none(vi.get('vw'))
		height = int_or_none(vi.get('vh'))
		duration_sec = float_or_none(vi.get('td'))
		if duration_sec is None:
			total_ms = int_or_none(vi.get('totalduration'))
			if total_ms is not None:
				duration_sec = total_ms / 1000
		timestamp = int_or_none(vi.get('uptime'))
		title = vi.get('ti') or None
		thumbnail = f'https://puui.qpic.cn/vpic_cover/{video_id}/{video_id}_hz.jpg/0'

		return {
			'id': video_id,
			'title': title,
			'description': '',
			'tags': [],
			'timestamp': timestamp,
			'uploader_id': None,
			'thumbnail': thumbnail,
			'duration': round(duration_sec) if duration_sec is not None else None,
			'width': width,
			'height': height,
			'webpage_url': canonical_url,
			'formats': [
				{
					'url': canonical_url,
					'format_id': 'vinfo',
					'ext': 'mp4',
					'width': width,
					'height': height,
				}
			],
		}
