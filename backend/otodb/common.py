import asyncio
import html
import ipaddress
import json
import logging
import re
import socket
import struct
import threading
import unicodedata
from datetime import datetime
from http.cookiejar import MozillaCookieJar
from io import BytesIO
from time import mktime
from typing import TYPE_CHECKING, Any
from urllib.parse import urljoin, urlparse

import nh3
import requests
from django.conf import settings
from django.utils.text import slugify
from furl import furl

from .models.enums import MimeType, Platform

if TYPE_CHECKING:
	from yt_dlp import YoutubeDL
	from yt_dlp.extractor.common import InfoExtractor

logger = logging.getLogger(__name__)

# https://qa.nicovideo.jp/faq/show/821
# https://qa.nicovideo.jp/faq/show/822
# Older Niconico uploads used <font> instead of <span style="...">
# and <b> instead of <strong>
ALLOWED_TAGS = {'a', 'b', 'br', 'font', 'strong', 'i', 's', 'u', 'span'}
ALLOWED_ATTRIBUTES = {'a': {'href'}, 'font': {'color', 'size'}, 'span': {'style'}}
ALLOWED_STYLE_PROPERTIES = {'color', 'font-size'}


def clean_description(text: str) -> str:
	"""Sanitize video HTML description using `nh3`"""
	return nh3.clean(
		text,
		tags=ALLOWED_TAGS,
		attributes=ALLOWED_ATTRIBUTES,
		filter_style_properties=ALLOWED_STYLE_PROPERTIES,
	)


def NFKC(s: str):
	return unicodedata.normalize('NFKC', s)


def NFC(s: str):
	return unicodedata.normalize('NFC', s)


def process_tag_for_display(s: str):
	return NFC(s).strip()


def canonicalize_tag(s: str):
	return NFKC(s).strip().lower().replace(' ', '_')


def slugify_tag(s: str):
	return slugify(canonicalize_tag(s), allow_unicode=True)


_UNSET = object()
_ydl_lock = threading.RLock()
_ydl: YoutubeDL | None = None
_ydl_playlist: YoutubeDL | None = None
_jar: MozillaCookieJar | None = None
_cookie_file: Any = _UNSET
_platform_extractors: list[tuple[Platform, type[InfoExtractor]]] | None = None


def _effective_cookie_file():
	return settings.COOKIES_FILE if _cookie_file is _UNSET else _cookie_file


def reset_cookies(cookie_file=_UNSET):
	"""Reset cached yt-dlp/cookie instances so they reload lazily on next use."""
	global _ydl, _jar, _cookie_file
	with _ydl_lock:
		_cookie_file = settings.COOKIES_FILE if cookie_file is _UNSET else cookie_file
		_ydl = None
		_jar = None


def _get_jar() -> MozillaCookieJar:
	global _jar
	if _jar is not None:
		return _jar
	with _ydl_lock:
		if _jar is None:
			cookie_file = _effective_cookie_file()
			jar = MozillaCookieJar(cookie_file) if cookie_file else MozillaCookieJar()
			if cookie_file:
				try:
					jar.load()
				except OSError:
					pass
			_jar = jar
		return _jar


def get_platform_extractors() -> list[tuple[Platform, type[InfoExtractor]]]:
	global _platform_extractors
	if _platform_extractors is not None:
		return _platform_extractors
	with _ydl_lock:
		if _platform_extractors is None:
			from yt_dlp.extractor.acfun import AcFunVideoIE
			from yt_dlp.extractor.bilibili import BiliBiliIE
			from yt_dlp.extractor.soundcloud import SoundcloudIE
			from yt_dlp.extractor.youtube import YoutubeIE

			from otodb.ytdlp_custom import (
				NiconicoIECustom,
				OtomadSiteIE,
				TencentVideoIECustom,
				TwitterIECustom,
			)

			_platform_extractors = [
				(Platform.YOUTUBE, YoutubeIE),
				(Platform.NICONICO, NiconicoIECustom),
				(Platform.BILIBILI, BiliBiliIE),
				(Platform.SOUNDCLOUD, SoundcloudIE),
				(Platform.TWITTER, TwitterIECustom),
				(Platform.ACFUN, AcFunVideoIE),
				(Platform.OTOMAD_SITE, OtomadSiteIE),
				(Platform.TENCENT_VIDEO, TencentVideoIECustom),
			]  # type: ignore
		return _platform_extractors


def _get_ydl() -> YoutubeDL:
	global _ydl
	if _ydl is not None:
		return _ydl
	with _ydl_lock:
		if _ydl is None:
			from yt_dlp import YoutubeDL

			cookie_file = _effective_cookie_file()
			opts: dict[str, Any] = {
				'http_headers': {'Accept-Language': 'ja'},
				'noplaylist': True,
				# YouTube: always request web_embedded in addition to the default
				# Motivated by https://github.com/yt-dlp/yt-dlp/issues/17389
				'extractor_args': {
					'youtube': {'player_client': ['default', 'web_embedded']}
				},
			}
			if cookie_file:
				opts['cookiefile'] = cookie_file
			ydl_instance = YoutubeDL(opts, auto_init=False)
			for _, extractor_cls in get_platform_extractors():
				# Register the instance, not the class
				ydl_instance.add_info_extractor(extractor_cls())
			_ydl = ydl_instance
		return _ydl


def _get_ydl_playlist() -> YoutubeDL:
	global _ydl_playlist
	if _ydl_playlist is not None:
		return _ydl_playlist
	with _ydl_lock:
		if _ydl_playlist is None:
			from yt_dlp import YoutubeDL
			from yt_dlp.extractor.bilibili import BilibiliFavoritesListIE
			from yt_dlp.extractor.niconico import NiconicoPlaylistIE
			from yt_dlp.extractor.soundcloud import SoundcloudPlaylistIE
			from yt_dlp.extractor.youtube import YoutubeTabIE

			ydl_pl = YoutubeDL(
				{'http_headers': {'Accept-Language': 'ja'}, 'extract_flat': True},
				auto_init=True,
			)
			for e in (
				YoutubeTabIE,
				NiconicoPlaylistIE,
				BilibiliFavoritesListIE,
				SoundcloudPlaylistIE,
			):
				ydl_pl.add_info_extractor(e)
			_ydl_playlist = ydl_pl
		return _ydl_playlist


make_video_url = {
	Platform.YOUTUBE: lambda s, uid=None: f'https://youtube.com/watch?v={s}',
	Platform.NICONICO: lambda s, uid=None: f'https://nicovideo.jp/watch/{s}',
	Platform.BILIBILI: lambda s, uid=None: (
		f'https://www.bilibili.com/video/{s + "/" if "_p" not in s else s[: s.index("_p")] + "/" + "?p=" + s[s.index("_p") + 2 :]}'
	),
	# TODO
	# Platform.SOUNDCLOUD: lambda s, uid=None: s,
	Platform.TWITTER: lambda s, uid=None: (
		f'https://twitter.com/{uid}/status/{s}'
		if uid
		else f'https://twitter.com/i/status/{s}'
	),
	Platform.ACFUN: lambda s, uid=None: (
		f'https://www.acfun.cn/v/{s if s.startswith("ac") else "ac" + s}'
	),
	Platform.OTOMAD_SITE: lambda s, uid=None: f'https://otomad.site/notes/{s}',
	Platform.TENCENT_VIDEO: lambda s, uid=None: f'https://v.qq.com/x/page/{s}.html',
}

niconico_meta_re = re.compile(
	r'<meta name=\"server-response\" content=\"([ -~]*?)\" \/>'
)
hashtag_re = re.compile(r'#(\w+)')


def _niconico_thumb_is_goptim(thumbnail):
	# goptim endpoint ogp thumbnails have a play button baked in or a blurred fill since October 2026
	return 'goptim.video.nimg.jp' in (thumbnail.get('ogp') or '')


def get_niconico_geoblocked(sm):
	clean_url = make_video_url[Platform.NICONICO](sm)
	r = requests.get(
		clean_url,
		headers={'User-Agent': 'Twitterbot/1.0', 'Accept-Language': 'ja'},
		cookies=_get_jar(),
	)
	if r.ok and (match := niconico_meta_re.search(r.text)):
		res = json.loads(html.unescape(match.group(1)))['data']['response']
		res = res['$watchV4']['data'] if '$watchV4' in res else res
		thumbnail = res['video']['thumbnail']
		# The goal here is to acquire the biggest thumbnail with no black bars added
		# by the resize (bars baked into Niconico's stored file stay either way).
		# `player` is bigger (960x540), but pads a non-16:9 file with bars.
		# `nHdUrl` (nvapi only) is smaller (fits to 640x360), but never pads.
		# Nothing in the payload says what shape the stored file is,
		# so download nHd and check: 640x360 means it's 16:9 and player is safe,
		# anything else means player would pad, so keep nHdUrl to use it instead.
		if _niconico_thumb_is_goptim(thumbnail) and not thumbnail.get('short'):
			nv = requests.get(
				'https://nvapi.nicovideo.jp/v1/videos',
				params={'watchIds': sm},
				headers={'X-Frontend-Id': '6', 'X-Frontend-Version': '0'},
				timeout=10,
			)
			video = nv.json()['data']['items'][0]['video'] if nv.ok else None
			if video and (nhd := video['thumbnail'].get('nHdUrl')):
				img = requests.get(nhd, headers={'Range': 'bytes=0-2047'}, timeout=10)
				if img.ok:
					# Read the size from the JPEG SOF marker; segments after SOI are
					# FF, marker, 2-byte length, payload.
					# (Heavily adapted from imagesize_py)
					data, size, i = img.content, None, 2
					while i + 9 <= len(data) and data[i] == 0xFF:
						marker = data[i + 1]
						if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
							height, width = struct.unpack_from('>HH', data, i + 5)
							size = (width, height)
							break
						i += 2 + struct.unpack_from('>H', data, i + 2)[0]
					if size != (640, 360):
						thumbnail['nHdUrl'] = nhd
		return res
	return None


INFO_PAYLOAD_STRIP_KEYS = frozenset(
	{
		'automatic_captions',
		'subtitles',
		'formats',
		'requested_formats',
		'requested_subtitles',
		'requested_downloads',
		'thumbnails',
		'heatmap',
		'http_headers',
		'downloader_options',
		'fragments',
		'fragment_base_url',
		'manifest_url',
		'_format_sort_fields',
	}
)


def _extract_max_resolution(formats: Any) -> tuple[int, int] | None:
	if not isinstance(formats, list):
		return None
	resolutions = [
		(f['width'], f['height'])
		for f in formats
		if isinstance(f, dict)
		and 'width' in f
		and f['width'] is not None
		# Exclude super-resolution (AI upscaled) formats
		and not f.get('format_id', '').endswith('-sr')
	]
	if not resolutions:
		return None
	return max(resolutions, key=lambda s: s[0])


def slim_info_payload(payload: Any) -> Any:
	"""Strip bulky unused yt-dlp keys from a source info payload before DB storage.

	Uses a blacklist so platform-specific fields (e.g. Niconico watch responses,
	tags, chapters, uploader metadata) are preserved intact.
	"""
	if not isinstance(payload, dict):
		return payload

	max_res = _extract_max_resolution(payload.get('formats'))
	slimmed = {k: v for k, v in payload.items() if k not in INFO_PAYLOAD_STRIP_KEYS}
	if max_res is not None:
		slimmed['width'], slimmed['height'] = max_res

	if slimmed.get('_type') == 'playlist' and isinstance(slimmed.get('entries'), list):
		slimmed['entries'] = [
			slim_info_payload(entry) if isinstance(entry, dict) else entry
			for entry in slimmed['entries']
		]
	return slimmed


def process_video_info(full_info, link=None, *, fetch_thumb_mime: bool = True):
	"""
	Process raw video info from yt-dlp or niconico API into standardized format.

	Args:
	    full_info: Raw info dict from extractor
	    link: Original URL (optional, used for niconico processing)

	Returns:
	    Processed info dict or None if processing fails
	"""
	keys = {
		'extractor': 'site',
		'title': 'title',
		'description': 'description',
		'tags': 'tags',
		'width': 'work_width',
		'height': 'work_height',
		'duration': 'work_duration',
		'webpage_url': 'url',
		'id': 'id',
		'thumbnail': 'thumb',
		'thumbnail_mime': 'thumb_mime',
		'timestamp': 'timestamp',
		'uploader_id': 'uploader_id',
		'channel_id': 'channel_id',
	}

	try:
		# Handle niconico special case
		if 'video' in full_info and ('tags' in full_info or 'tag' in full_info):
			# This is a niconico geoblocked response
			if not link:
				return None
			link = (
				make_video_url[Platform.NICONICO](link)
				if not link.startswith('http')
				else link
			)
			# Old payloads predate Niconico's $watchV4 format, which renamed
			# tag -> tags, media.domand -> media.contents, and moved owner into jsonLd
			tags = full_info.get('tags') or full_info['tag']
			videos = (
				full_info['media'].get('contents') or full_info['media']['domand']
			)['videos']
			owner = (
				full_info['owner']
				if 'owner' in full_info
				else full_info['metadata']['jsonLd'].get('owner')
			)
			thumbnail = full_info['video']['thumbnail']
			max_res = max(videos, key=lambda s: s['width'])
			# ogp unless it's goptim, else short (vertical), else nHdUrl (only set when
			# player would add black bars), else player
			thumb = (
				thumbnail.get('short') or thumbnail.get('nHdUrl')
				if _niconico_thumb_is_goptim(thumbnail)
				else thumbnail.get('ogp')
			)
			thumb = thumb or thumbnail.get('player') or thumbnail['url']
			info = {
				'extractor': 'niconico',
				'title': full_info['video']['title'],
				'description': full_info['video']['description'],
				'tags': [x['name'] for x in tags['items']],
				'width': max_res['width'],
				'height': max_res['height'],
				'duration': full_info['video']['duration'],
				'webpage_url': link,
				'id': full_info['video']['id'],
				'thumbnail': thumb,
				'timestamp': int(
					mktime(
						datetime.fromisoformat(
							full_info['video']['registeredAt']
						).timetuple()
					)
				),
				'uploader_id': owner['id'] if owner else 0,
			}
		else:
			# Standard yt-dlp response, deep copied to avoid mutating original
			info = json.loads(json.dumps(full_info))

			if info.get('_type') == 'playlist':
				info = info['entries'][0]  # TODO need some work...
			max_res = _extract_max_resolution(info.get('formats'))
			if max_res is not None:
				info['width'], info['height'] = max_res

		# Tolerate legacy payloads with int extractor -- see PR #467
		info['extractor'] = (
			Platform(info['extractor'])
			if isinstance(info['extractor'], int)
			else Platform.from_str(info['extractor'])
		)
		if info['extractor'] in make_video_url:
			info['webpage_url'] = make_video_url[info['extractor']](
				info['display_id']
				if info['extractor'] in [Platform.TWITTER]
				else info['id'],
				uid=info.get('uploader_id')
				if info['extractor'] in [Platform.TWITTER]
				else None,
			)

		# Platform-specific processing
		match info['extractor']:
			case Platform.YOUTUBE:
				info['tags'].extend(hashtag_re.findall(info['description']))
			case Platform.BILIBILI:
				if 'p' not in furl(info['webpage_url']).args:
					info['id'] = _clean_bilibili_source_id(info['id'])
					title_chapter_mark = info['title'].find(' p01')
					if title_chapter_mark != -1:
						info['title'] = info['title'][:title_chapter_mark]
					info['webpage_url'] = make_video_url[info['extractor']](info['id'])
				if 'tags' in info:
					info['tags'] = [
						tag[3:-1]
						if tag.startswith('发现《') and tag.endswith('》')
						else tag
						for tag in info['tags']
					]
			case Platform.NICONICO:
				pass  # webpage_url already set
			case Platform.SOUNDCLOUD:
				# TODO
				tags = info.get('tags') or []
				genre = info.get('genre')
				genres = info.get('genres') or []
				info['tags'] = list(
					dict.fromkeys(tags + ([genre] if genre else []) + genres)
				)
			case Platform.TWITTER:
				info['id'] = info['display_id']
				info['title'] = None
			case Platform.ACFUN:
				info['id'] = 'ac' + info['id']
			case Platform.OTOMAD_SITE:
				info['title'] = None
			case Platform.TENCENT_VIDEO:
				pass
			case _:
				return None

		# Clean up ID
		for c in ['?', '/']:  # drop query strings and subdirectories
			i = info['id'].find(c)
			if i != -1:
				info['id'] = info['id'][:i]

		# Process tags
		if 'tags' in info:
			info['tags'] = list(
				dict.fromkeys(filter(None, map(process_tag_for_display, info['tags'])))
			)

		# Clean description
		info['description'] = clean_description(info['description'])

		# Get thumbnail mime type
		if fetch_thumb_mime and info.get('thumbnail'):
			info['thumbnail_mime'] = fetch_thumbnail_mime_type(info['thumbnail'])
		else:
			info['thumbnail_mime'] = None

		return {keys[key]: info[key] for key in keys if key in info}
	except Exception:
		logger.exception('Error processing video info')
		return None


def _video_info_sync(link, expected_unavailable=False):
	from yt_dlp.extractor.youtube import YoutubeIE, YoutubeTabIE
	from yt_dlp.utils import DownloadError

	from otodb.ytdlp_custom import NiconicoIECustom

	try:
		if NiconicoIECustom.suitable(link):
			full_info = get_niconico_geoblocked(NiconicoIECustom.get_temp_id(link))
			if full_info:
				info = process_video_info(full_info, link, fetch_thumb_mime=False)
				return info, full_info
			else:
				return None, None
		else:
			if not YoutubeIE.suitable(link) and YoutubeTabIE.suitable(link):
				f = furl(link)
				f.remove(['list'])
				link = f.url
				assert YoutubeIE.suitable(link)

			full_info = _get_ydl().extract_info(link, download=False)
			info = process_video_info(full_info, fetch_thumb_mime=False)
			return info, full_info
	except DownloadError as e:
		if expected_unavailable:
			logger.info(
				f'yt-dlp (expected) DownloadError extracting video info from {link}: {e}'
			)
		else:
			logger.error(f'yt-dlp DownloadError extracting video info from {link}: {e}')
		return None, None
	except Exception:
		logger.exception(f'Error extracting video info from {link}')
		return None, None


async def video_info(link, expected_unavailable=False):
	return await asyncio.to_thread(_video_info_sync, link, expected_unavailable)


async def playlist_info(link):
	keys = {
		'title': 'title',
		'description': 'description',
		'entries': 'entries',
	}
	info = await asyncio.to_thread(
		_get_ydl_playlist().extract_info, link, download=False
	)
	if info.get('_type') != 'playlist':
		return None

	match info['extractor_key']:
		# Note: a platform may have multiple sorts of playlists that call different extractors
		case 'YoutubeTab':
			pass
		case 'NiconicoPlaylist':
			pass
		case 'BilibiliFavoritesList':
			pass
		case 'SoundcloudPlaylist':
			pass
		case _:
			return None

	info['entries'] = [entry['url'] for entry in info['entries']]

	return {keys[key]: info[key] for key in keys if key in info}


def _clean_bilibili_source_id(source_id: str) -> str:
	chapter_mark = source_id.find('_')
	return source_id[:chapter_mark] if chapter_mark != -1 else source_id


MAX_THUMBNAIL_BYTES = 10 * 1024 * 1024  # 10 MiB
MAX_THUMBNAIL_REDIRECTS = 5
THUMBNAIL_MAX_WIDTH = 640
THUMBNAIL_WEBP_QUALITY = 80


def _is_public_ip(raw_ip: str) -> bool:
	ip = ipaddress.ip_address(raw_ip)
	if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
		ip = ip.ipv4_mapped
	return ip.is_global and not ip.is_multicast


def validate_public_http_url(url: str) -> str:
	"""Ensure a URL uses http(s) and resolves exclusively to public IP addresses."""
	parsed = urlparse(url)
	if parsed.scheme not in ('http', 'https') or not parsed.hostname:
		raise ValueError('URL must use http or https with a valid hostname')

	port = parsed.port or (443 if parsed.scheme == 'https' else 80)
	try:
		addrinfo = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
	except socket.gaierror as exc:
		raise ValueError('Unable to resolve thumbnail host') from exc

	if not addrinfo:
		raise ValueError('Unable to resolve thumbnail host')

	for _family, _socktype, _proto, _canonname, sockaddr in addrinfo:
		if not _is_public_ip(sockaddr[0]):
			raise ValueError('URL resolves to a non-public IP address')

	return url


def _safe_thumbnail_get(
	url: str, *, timeout: int, max_redirects: int = MAX_THUMBNAIL_REDIRECTS
) -> requests.Response:
	"""Perform a streaming HTTP GET while validating each hop against SSRF."""
	current_url = url
	for _ in range(max_redirects + 1):
		validate_public_http_url(current_url)
		response = requests.get(
			current_url, allow_redirects=False, timeout=timeout, stream=True
		)
		if response.status_code in (301, 302, 303, 307, 308) and (
			location := response.headers.get('Location')
		):
			response.close()
			current_url = urljoin(current_url, location)
			continue
		return response
	raise ValueError('Too many redirects while fetching thumbnail')


def fetch_thumbnail_mime_type(thumbnail_url: str):
	"""
	Fetch the MIME type of a thumbnail from its URL.

	Args:
	    thumbnail_url: URL of the thumbnail

	Returns:
	    MimeType enum value or None if fetch fails
	"""
	try:
		with _safe_thumbnail_get(thumbnail_url, timeout=5) as response:
			response.raise_for_status()
			return MimeType.from_str(response.headers.get('Content-Type'))
	except Exception:
		logger.exception('Error fetching thumbnail mime type')
		return None


def fetch_thumbnail(
	thumbnail_url: str, *, timeout: int = 10, max_bytes: int = MAX_THUMBNAIL_BYTES
) -> tuple[bytes, MimeType | None]:
	"""Download a thumbnail image and its MIME type in a single HTTP request."""
	with _safe_thumbnail_get(thumbnail_url, timeout=timeout) as response:
		response.raise_for_status()
		mime = MimeType.from_str(response.headers.get('Content-Type'))
		content_length = response.headers.get('Content-Length')
		if content_length is not None:
			try:
				if int(content_length) > max_bytes:
					raise ValueError('Thumbnail exceeds maximum allowed size')
			except ValueError as exc:
				if 'exceeds' in str(exc):
					raise

		buf = bytearray()
		for chunk in response.iter_content(chunk_size=65536):
			if not chunk:
				continue
			buf.extend(chunk)
			if len(buf) > max_bytes:
				raise ValueError('Thumbnail exceeds maximum allowed size')
		return bytes(buf), mime


def fetch_thumbnail_bytes(
	thumbnail_url: str, *, timeout: int = 10, max_bytes: int = MAX_THUMBNAIL_BYTES
) -> bytes:
	"""Download a thumbnail image safely with SSRF checks and a size ceiling."""
	content, _ = fetch_thumbnail(thumbnail_url, timeout=timeout, max_bytes=max_bytes)
	return content


def optimize_thumbnail_bytes(
	content: bytes,
	mime: MimeType | None,
	*,
	max_width: int = THUMBNAIL_MAX_WIDTH,
	quality: int = THUMBNAIL_WEBP_QUALITY,
) -> tuple[bytes, MimeType | None]:
	"""Resize a thumbnail to at most `max_width` pixels wide and encode as WebP.

	Preserves aspect ratio, never upscales, handles EXIF orientation, and falls
	back safely to the original `(content, mime)` if decoding/encoding fails.
	"""
	if not content:
		return content, mime

	try:
		from PIL import Image, ImageOps

		with Image.open(BytesIO(content)) as img:
			img = ImageOps.exif_transpose(img)
			orig_width, orig_height = img.size
			resized = orig_width > max_width
			if resized:
				new_height = max(1, round(orig_height * max_width / orig_width))
				img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

			if img.mode in ('RGBA', 'LA') or (
				img.mode == 'P' and 'transparency' in img.info
			):
				img = img.convert('RGBA')
			elif img.mode != 'RGB':
				img = img.convert('RGB')

			out = BytesIO()
			img.save(out, format='WEBP', quality=quality, method=4)
			optimized = out.getvalue()

		if mime == MimeType.WEBP and not resized and len(content) <= len(optimized):
			return content, MimeType.WEBP

		return optimized, MimeType.WEBP
	except Exception:
		logger.warning(
			'Failed to optimize thumbnail to WebP; keeping original bytes',
			exc_info=True,
		)
		return content, mime
