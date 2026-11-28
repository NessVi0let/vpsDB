import pytest

from otodb.api.common import make_alt_value_parser, profile_connection_parsers
from otodb.api.tag import (
	creator_tag_connection_parser,
	media_connection_parser,
	song_connection_parser,
	tag_work_connection_parser,
)
from otodb.api.user import user_router
from otodb.models import (
	MediaSong,
	MediaSongConnection,
	ProfileConnection,
	TagWork,
	TagWorkConnection,
	TagWorkCreatorConnection,
	TagWorkMediaConnection,
)
from otodb.models.enums import (
	MediaConnectionTypes,
	ProfileConnectionTypes,
	SongConnectionTypes,
	TagWorkConnectionTypes,
	WorkTagCategory,
)
from tests.conftest import AuthenticatedTestClient

profile_parser = make_alt_value_parser(*profile_connection_parsers)


class TestConnectionParsers:
	@pytest.mark.parametrize(
		'url,expected',
		[
			# Niconico
			(
				'https://www.nicovideo.jp/user/33437227?rf=nvpc&rp=tag&ra=main',
				(ProfileConnectionTypes.NICONICO, '33437227'),
			),
			(
				'https://www.nicovideo.jp/user/33437227/',
				(ProfileConnectionTypes.NICONICO, '33437227'),
			),
			(
				'https://nicovideo.jp/user/33437227/video?ref=pc',
				(ProfileConnectionTypes.NICONICO, '33437227'),
			),
			(
				'https://sp.nicovideo.jp/user/33437227#top',
				(ProfileConnectionTypes.NICONICO, '33437227'),
			),
			(
				'HTTPS://WWW.NICOVIDEO.JP/user/33437227?rf=nvpc',
				(ProfileConnectionTypes.NICONICO, '33437227'),
			),
			(
				'www.nicovideo.jp/user/33437227?rf=nvpc',
				(ProfileConnectionTypes.NICONICO, '33437227'),
			),
			(
				'https://www.nicolog.jp/user/33437227?foo=1',
				(ProfileConnectionTypes.NICONICO, '33437227'),
			),
			(
				'https://www.nicovideo.jp/user/56950469/follow/follower?ref=pc_userpage_top',
				(ProfileConnectionTypes.NICONICO, '56950469'),
			),
			(
				'https://www.nicovideo.jp/user/56950469/follow/user',
				(ProfileConnectionTypes.NICONICO, '56950469'),
			),
			(
				'https://www.nicovideo.jp/user/33437227/mylist/999',
				(ProfileConnectionTypes.NICONICO, '33437227'),
			),
			(
				'https://www.nicovideo.jp/user/33437227/series/12345?ref=pc_userpage',
				(ProfileConnectionTypes.NICONICO, '33437227'),
			),
			# Standalone mylist / watch URLs without /user/<id> stay Website
			(
				'https://www.nicovideo.jp/mylist/999',
				(
					ProfileConnectionTypes.WEBSITE,
					'https://www.nicovideo.jp/mylist/999',
				),
			),
			# YouTube
			(
				'https://www.youtube.com/channel/UCInXAc7Xiy2PwDjNELGQGKQ?sub_confirmation=1',
				(ProfileConnectionTypes.YOUTUBE, 'channel/UCInXAc7Xiy2PwDjNELGQGKQ'),
			),
			(
				'https://www.youtube.com/channel/UCInXAc7Xiy2PwDjNELGQGKQ/videos?view=0',
				(ProfileConnectionTypes.YOUTUBE, 'channel/UCInXAc7Xiy2PwDjNELGQGKQ'),
			),
			(
				'https://www.youtube.com/channel/UCInXAc7Xiy2PwDjNELGQGKQ/channels/featured',
				(ProfileConnectionTypes.YOUTUBE, 'channel/UCInXAc7Xiy2PwDjNELGQGKQ'),
			),
			(
				'https://youtube.com/@SomeCreator?si=abc123',
				(ProfileConnectionTypes.YOUTUBE, '@SomeCreator'),
			),
			(
				'https://m.youtube.com/@SomeCreator/shorts#tab',
				(ProfileConnectionTypes.YOUTUBE, '@SomeCreator'),
			),
			(
				'https://www.youtube.com/@SomeCreator/playlists/featured?view=1',
				(ProfileConnectionTypes.YOUTUBE, '@SomeCreator'),
			),
			(
				'https://www.youtube.com/%40EncodedHandle',
				(ProfileConnectionTypes.YOUTUBE, '@EncodedHandle'),
			),
			(
				'https://www.youtube.com/c/CustomChannel/featured?app=desktop',
				(ProfileConnectionTypes.YOUTUBE, 'c/CustomChannel'),
			),
			(
				'https://www.youtube.com/user/OldUser/videos',
				(ProfileConnectionTypes.YOUTUBE, 'user/OldUser'),
			),
			(
				'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
				(
					ProfileConnectionTypes.WEBSITE,
					'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
				),
			),
			(
				'https://www.youtube.com/playlist?list=PL12345',
				(
					ProfileConnectionTypes.WEBSITE,
					'https://www.youtube.com/playlist?list=PL12345',
				),
			),
			# Bilibili
			(
				'https://space.bilibili.com/12345?spm_id_from=333.337.0.0',
				(ProfileConnectionTypes.BILIBILI, '12345'),
			),
			(
				'https://space.bilibili.com/12345/video',
				(ProfileConnectionTypes.BILIBILI, '12345'),
			),
			(
				'https://space.bilibili.com/12345/fans/follow?spm_id_from=333.999.0.0',
				(ProfileConnectionTypes.BILIBILI, '12345'),
			),
			(
				'https://space.bilibili.com/12345/relation/fans',
				(ProfileConnectionTypes.BILIBILI, '12345'),
			),
			(
				'https://m.bilibili.com/space/12345?from=search',
				(ProfileConnectionTypes.BILIBILI, '12345'),
			),
			# Twitter / X
			(
				'https://x.com/User_Name?s=21&t=abc',
				(ProfileConnectionTypes.TWITTER, 'User_Name'),
			),
			(
				'https://mobile.twitter.com/User_Name/media?lang=ja',
				(ProfileConnectionTypes.TWITTER, 'User_Name'),
			),
			(
				'https://x.com/User_Name/followers',
				(ProfileConnectionTypes.TWITTER, 'User_Name'),
			),
			(
				'https://x.com/User_Name/following',
				(ProfileConnectionTypes.TWITTER, 'User_Name'),
			),
			(
				'https://x.com/i/user/987654321?s=20',
				(ProfileConnectionTypes.TWITTER, 'i/user/987654321'),
			),
			(
				'https://x.com/User_Name/status/123456',
				(
					ProfileConnectionTypes.WEBSITE,
					'https://x.com/User_Name/status/123456',
				),
			),
			# Bluesky, SoundCloud, otomad.site
			(
				'https://bsky.app/profile/alice.bsky.social?utm_source=x#top',
				(ProfileConnectionTypes.BLUESKY, 'alice.bsky.social'),
			),
			(
				'https://bsky.app/profile/alice.bsky.social/followers',
				(ProfileConnectionTypes.BLUESKY, 'alice.bsky.social'),
			),
			(
				'https://bsky.app/profile/alice.bsky.social/post/3kabc123',
				(
					ProfileConnectionTypes.WEBSITE,
					'https://bsky.app/profile/alice.bsky.social/post/3kabc123',
				),
			),
			(
				'https://soundcloud.com/dj_test/tracks?si=xyz',
				(ProfileConnectionTypes.SOUNDCLOUD, 'dj_test'),
			),
			(
				'https://soundcloud.com/dj_test/followers',
				(ProfileConnectionTypes.SOUNDCLOUD, 'dj_test'),
			),
			(
				'https://otomad.site/@creator_1?tab=media',
				(ProfileConnectionTypes.OTOMAD_SITE, 'creator_1'),
			),
			(
				'https://otomad.site/@creator_1/followers',
				(ProfileConnectionTypes.OTOMAD_SITE, 'creator_1'),
			),
			# Generic website preserves query string
			(
				'https://example.com/profile?id=42#bio',
				(
					ProfileConnectionTypes.WEBSITE,
					'https://example.com/profile?id=42#bio',
				),
			),
		],
	)
	def test_profile_parsers(self, url, expected):
		assert profile_parser(url) == expected

	def test_dead_link_parser_handles_whitespace_and_query(self):
		assert creator_tag_connection_parser(
			' - https://www.nicovideo.jp/user/33437227?rf=nvpc '
		) == (ProfileConnectionTypes.NICONICO, (True, '33437227'))

	@pytest.mark.parametrize(
		'url,expected',
		[
			(
				'https://otomad.wiki/Example_Page?uselang=ja#Section',
				(TagWorkConnectionTypes.OTOMADWIKI, 'Example_Page'),
			),
			(
				'https://dic.nicovideo.jp/a/test_article?rf=nvpc&rp=watch',
				(TagWorkConnectionTypes.NICOPEDIA, 'a/test_article'),
			),
			(
				'https://en.m.wikipedia.org/wiki/Fate/stay_night?oldid=123#Plot',
				(TagWorkConnectionTypes.WIKIPEDIA, 'Fate/stay_night'),
			),
			(
				'https://knowyourmeme.com/memes/example-meme/?foo=bar',
				(TagWorkConnectionTypes.KNOWYOURMEME, 'memes/example-meme'),
			),
		],
	)
	def test_tag_work_parsers(self, url, expected):
		assert tag_work_connection_parser(url) == expected

	@pytest.mark.parametrize(
		'url,expected',
		[
			(
				'https://vocadb.net/S/12345?albumId=99',
				(SongConnectionTypes.VOCADB, '12345'),
			),
			(
				'https://www.discogs.com/master/12345-Artist-Title?redirect=1',
				(SongConnectionTypes.DISCOGS, '12345'),
			),
			(
				'https://remywiki.com/Song_Name?action=history#Links',
				(SongConnectionTypes.REMYWIKI, 'Song_Name'),
			),
			(
				'https://zenius-i-vanisher.com/v5.2/songdb.php?songid=5432&foo=bar',
				(SongConnectionTypes.ZENIUS, '5432'),
			),
			(
				'https://modarchive.org/index.php?request=view_by_moduleid&query=99999',
				(SongConnectionTypes.MODARCHIVE, '99999'),
			),
		],
	)
	def test_song_parsers(self, url, expected):
		assert song_connection_parser(url) == expected

	@pytest.mark.parametrize(
		'url,expected',
		[
			(
				'https://www.imdb.com/title/tt0123456/?ref_=nv_sr_srsg_0',
				(MediaConnectionTypes.IMDB, 'tt0123456'),
			),
			(
				'https://myanimelist.net/anime/16498/Shingeki_no_Kyojin?q=attack',
				(MediaConnectionTypes.MYANIMELIST, '16498'),
			),
			(
				'https://anilist.co/anime/16498/Shingeki-no-Kyojin/#overview',
				(MediaConnectionTypes.ANILIST, '16498'),
			),
			(
				'https://kitsu.app/anime/attack-on-titan?lang=en',
				(MediaConnectionTypes.KITSU, 'attack-on-titan'),
			),
			(
				'https://erogamescape.dyndns.org/~ap2/ero/toukei_kaiseki/game.php?game=12345',
				(MediaConnectionTypes.EROGAMESCAPE, '12345'),
			),
		],
	)
	def test_media_parsers(self, url, expected):
		assert media_connection_parser(url) == expected


@pytest.mark.django_db
class TestConnectionEndpoints:
	def test_tag_edit_connections_normalizes_query_and_crlf(self, editor, tag_client):
		tag = TagWork.objects.create(
			name='creator_test', category=WorkTagCategory.CREATOR
		)
		urls = (
			'https://www.nicovideo.jp/user/56950469/follow/follower?ref=pc_userpage_top\r\n'
			'https://www.youtube.com/channel/UCInXAc7Xiy2PwDjNELGQGKQ/videos?si=123\r\n'
			'https://dic.nicovideo.jp/a/creator_test?rf=nvpc\r\n'
		)
		res = tag_client.put(
			'/connection',
			query_params={'tag_slug': tag.slug, 'urls': urls},
			user=editor,
		)
		assert res.status_code == 200

		creator_conns = list(
			TagWorkCreatorConnection.objects.filter(tag=tag).values_list(
				'site', 'content_id', 'dead'
			)
		)
		assert set(creator_conns) == {
			(ProfileConnectionTypes.NICONICO, '56950469', False),
			(ProfileConnectionTypes.YOUTUBE, 'channel/UCInXAc7Xiy2PwDjNELGQGKQ', False),
		}
		assert list(
			TagWorkConnection.objects.filter(tag=tag).values_list('site', 'content_id')
		) == [(TagWorkConnectionTypes.NICOPEDIA, 'a/creator_test')]

		# query_connection also finds the tag using a URL with subpaths and tracking params
		q_res = tag_client.get(
			'/query_connection',
			query_params={
				'url': 'https://www.nicovideo.jp/user/56950469/follow/follower?ref=pc_userpage_top'
			},
		)
		assert q_res.status_code == 200
		assert q_res.json()['entities'][0]['slug'] == tag.slug

	def test_tag_edit_connections_song_and_media_with_queries(self, editor, tag_client):
		song_tag = TagWork.objects.create(
			name='song_test', category=WorkTagCategory.SONG
		)
		song = MediaSong.objects.create(
			work_tag=song_tag, title='Song', author='Author'
		)
		res = tag_client.put(
			'/connection',
			query_params={
				'tag_slug': song_tag.slug,
				'urls': 'https://vocadb.net/S/9876?albumId=1\r\n',
			},
			user=editor,
		)
		assert res.status_code == 200
		assert list(
			MediaSongConnection.objects.filter(song=song).values_list(
				'site', 'content_id'
			)
		) == [(SongConnectionTypes.VOCADB, '9876')]

		media_tag = TagWork.objects.create(
			name='media_test', category=WorkTagCategory.MEDIA
		)
		res = tag_client.put(
			'/connection',
			query_params={
				'tag_slug': media_tag.slug,
				'urls': 'https://www.imdb.com/title/tt1234567/?ref_=fn_al_tt_1',
			},
			user=editor,
		)
		assert res.status_code == 200
		assert list(
			TagWorkMediaConnection.objects.filter(tag=media_tag).values_list(
				'site', 'content_id'
			)
		) == [(MediaConnectionTypes.IMDB, 'tt1234567')]

	def test_user_edit_connections_deduplicates_and_strips_crlf(self, member):
		user_client = AuthenticatedTestClient(user_router, member)
		urls = (
			'https://www.nicovideo.jp/user/33437227?rf=nvpc\r\n'
			'https://sp.nicovideo.jp/user/33437227/\r\n'
		)
		res = user_client.put('/connection', query_params={'urls': urls})
		assert res.status_code == 200
		assert list(
			ProfileConnection.objects.filter(profile=member).values_list(
				'site', 'content_id'
			)
		) == [(ProfileConnectionTypes.NICONICO, '33437227')]
