import { importShared } from './__federation_fn_import-JrT3xvdd.js';
import { g as getPluginApi, i as isApiRequestCancellation, p as postPluginApi } from './host-D0BJb-ZJ.js';

const BUILTIN_RANK_ROUTES = {
  coming: '/douban/tv/coming',
  tv_real_time: '/douban/list/tv_real_time_hotest',
  tv_chinese: '/douban/list/tv_chinese_best_weekly',
  tv_global: '/douban/list/tv_global_best_weekly',
  movie_weekly: '/douban/list/movie_weekly_best',
  bangumi: '/bangumi.tv/anime/followrank',
};

function stringValue(value) {
  return String(value || '').trim()
}

function isDoubanHost(value) {
  try {
    const host = new URL(stringValue(value)).hostname.toLowerCase();
    return host === 'douban.com' || host.endsWith('.douban.com')
  } catch {
    return false
  }
}

function isBangumiLink(value) {
  return /(?:^|\/\/)(?:www\.)?(?:bgm\.tv|bangumi\.tv)(?:\/|$)/i.test(stringValue(value))
}

function routePath(value) {
  const raw = stringValue(value);
  if (!raw) return ''
  try {
    return new URL(raw, 'https://rsshub.local').pathname
  } catch {
    return raw.split(/[?#]/, 1)[0]
  }
}

function isDoubanRoute(value) {
  return /^\/douban(?:\/|$)/i.test(routePath(value))
}

function rankRouteOf(rankKey, item, config) {
  if (item?.rank_route || item?.route) return stringValue(item.rank_route || item.route)
  const custom = (config?.custom_ranks || []).find(entry => entry?.key === rankKey);
  return stringValue(custom?.route || BUILTIN_RANK_ROUTES[rankKey])
}

function isCustomRank(rankKey, config) {
  return stringValue(rankKey).startsWith('custom_') || (config?.custom_ranks || []).some(entry => entry?.key === rankKey)
}

function doubanSubjectUrl(subjectId) {
  return `https://movie.douban.com/subject/${encodeURIComponent(stringValue(subjectId))}/`
}

function mediaSubtypeOf(rankKey, item, config) {
  const rawType = stringValue(item?.media_type || item?.mtype || item?.type).toLowerCase();
  if (rawType === 'movie' || rawType === '电影') return 'movie'
  if (rawType === 'tv' || rawType === '电视剧') return 'tv'
  const custom = (config?.custom_ranks || []).find(entry => entry?.key === rankKey);
  const route = stringValue(item?.rank_route || item?.route || custom?.route);
  if (/\/movie(?:[/?#]|_|$)/i.test(route)) return 'movie'
  return rankKey === 'movie_weekly' ? 'movie' : 'tv'
}

function doubanDispatchUrl(subjectId, mediaType = 'tv') {
  const id = stringValue(subjectId);
  if (!id) return ''
  const subtype = mediaType === 'movie' || mediaType === '电影' ? 'movie' : 'tv';
  const uri = subtype === 'movie'
    ? `/movie/${encodeURIComponent(id)}?from=mdouban&open=app`
    : `/subject/${encodeURIComponent(id)}?subtype=tv&from=mdouban&open=app`;
  // 豆瓣原生榜单使用未编码的 uri 参数，dispatch 页面才能继续唤起 douban:// 深链。
  return `https://www.douban.com/doubanapp/dispatch?uri=${uri}`
}

function doubanSearchUrl(item) {
  const title = stringValue(item?.title || item?.name);
  const year = stringValue(item?.year);
  const query = [title, year].filter(Boolean).join(' ');
  return query ? `https://m.douban.com/search/?query=${encodeURIComponent(query)}` : ''
}

function isDoubanSubjectLink(value) {
  if (!isDoubanHost(value)) return false
  try {
    return /^\/subject\/\d+(?:\/|$)/i.test(new URL(stringValue(value)).pathname)
  } catch {
    return false
  }
}

function subjectIdOf(item) {
  const subjectId = item?.douban_id || item?.doubanid;
  if (subjectId) return stringValue(subjectId)
  if (stringValue(item?.media_source).toLowerCase() === 'douban') return stringValue(item?.media_id)
  const link = stringValue(item?.link);
  const match = link.match(/\/subject\/(\d+)/i);
  return match ? match[1] : ''
}

function doubanSourceUrl(item) {
  const subjectId = subjectIdOf(item);
  if (subjectId) return doubanSubjectUrl(subjectId)
  const link = stringValue(item?.link);
  if (isDoubanSubjectLink(link)) return link
  return doubanSearchUrl(item)
}

function doubanAppUrl(rankKey, item, config) {
  const subjectId = subjectIdOf(item);
  return subjectId ? doubanDispatchUrl(subjectId, mediaSubtypeOf(rankKey, item, config)) : ''
}

function sourceDescriptor(rankKey, item, config) {
  const link = stringValue(item?.link);
  const sourceLink = stringValue(item?.source_link);
  const route = rankRouteOf(rankKey, item, config);
  const customRank = isCustomRank(rankKey, config);
  const isBangumi = stringValue(item?.media_source).toLowerCase() === 'bangumi' || rankKey === 'bangumi' || isBangumiLink(link) || isBangumiLink(sourceLink) || /(?:^|\/)bangumi(?:\.tv)?(?:\/|$)/i.test(route);
  if (isBangumi) {
    return { label: 'Bgm', icon: 'mdi-link-variant', color: '#F838A0', url: link || sourceLink }
  }

  const isDouban = stringValue(item?.media_source).toLowerCase() === 'douban' || Boolean(item?.douban_id || item?.doubanid) || isDoubanHost(link) || isDoubanHost(sourceLink) || isDoubanRoute(route);
  if (isDouban || customRank) {
    return {
      label: '豆瓣',
      icon: 'mdi-open-in-new',
      color: '#08B810',
      url: doubanSourceUrl(item),
      appUrl: doubanAppUrl(rankKey, item, config),
    }
  }

  return { label: '详情', icon: 'mdi-link-variant', color: 'primary', url: link || sourceLink }
}

const {ref: ref$1,watch: watch$1,onScopeDispose} = await importShared('vue');

// 显示权限按当前API与实例读取，服务端仍逐次授权每个管理操作。
function useManagementPermissions(api, pluginId) {
  const canManage = ref$1(false);
  const permissionError = ref$1('');
  let alive = true;
  let generation = 0;
  watch$1(() => [api(), pluginId()], async ([client, id]) => {
    const current = ++generation;
    const owns = () => alive && current === generation && client === api() && id === pluginId();
    canManage.value = false;
    permissionError.value = '';
    try {
      const result = await getPluginApi(client, id, 'permissions', { feedback: 'silent' });
      if (owns()) canManage.value = result?.success === true && result.data?.can_manage === true;
    } catch (error) {
      if (owns() && !isApiRequestCancellation(error)) permissionError.value = '权限读取失败，请重新打开页面。';
    }
  }, { immediate: true, flush: 'sync' });
  onScopeDispose(() => { alive = false; generation++; });
  return { canManage, permissionError }
}

function currentValue(value) {
  return typeof value === 'function' ? value() : value
}


function useRankMediaActions({ api, pluginId, rankNameOf }) {
  function queryString(params) {
    return Object.entries(params || {})
      .filter(([, value]) => value !== undefined && value !== null && value !== '')
      .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
      .join('&')
  }

  function normalizeApiData(value) {
    if (value && typeof value === 'object' && Object.prototype.hasOwnProperty.call(value, 'success')) {
      return value.success === false ? value : value.data
    }
    return value
  }

  function mediaIdOf(media) {
    if (media?.media_source && media?.media_id) return `${media.media_source}:${media.media_id}`
    if (media?.tmdb_id) return `tmdb:${media.tmdb_id}`
    if (media?.douban_id) return `douban:${media.douban_id}`
    if (media?.bangumi_id) return `bangumi:${media.bangumi_id}`
    if (media?.media_id && media?.mediaid_prefix) return `${media.mediaid_prefix}:${media.media_id}`
    return ''
  }

  function tmdbIdOf(media) {
    if (media?.tmdb_id || media?.tmdbid) return media.tmdb_id || media.tmdbid
    return ['themoviedb', 'tmdb'].includes(String(media?.media_source || '').toLowerCase()) ? media?.media_id || '' : ''
  }

  function bangumiIdOf(rk, item) {
    if (item?.bangumi_id || item?.bangumiid) return item.bangumi_id || item.bangumiid
    if (String(item?.media_source || '').toLowerCase() === 'bangumi') return item?.media_id || ''
    if (rk === 'bangumi' && item?.douban_id) return item.douban_id
    const match = String(item?.link || '').match(/(?:bgm\.tv|bangumi\.tv)\/subject\/(\d+)/);
    return match ? match[1] : ''
  }

  function mediaTypeOf(rk, item) {
    const type = item?.media_type || item?.mtype || item?.type || '';
    if (type === '电影' || type === 'movie') return 'movie'
    if (type === '电视剧' || type === 'tv') return 'tv'
    return rk === 'movie_weekly' ? 'movie' : 'tv'
  }

  async function resolveRankMedia(rk, item) {
    const mediaType = mediaTypeOf(rk, item);
    const params = queryString({
      media_source: item?.media_source || '',
      media_id: item?.media_id || '',
      tmdb_id: item?.tmdbid || item?.tmdb_id || '',
      bangumi_id: bangumiIdOf(rk, item),
      media_type: mediaType,
      title: item?.title || item?.name || '',
      year: item?.year || '',
      season: item?.season ?? '',
    });
    const res = normalizeApiData(
      await getPluginApi(currentValue(api), currentValue(pluginId), `resolve_media?${params}`),
    );
    if (res?.success === false) throw new Error(res?.message || '媒体识别失败')
    const media = res?.data && !Array.isArray(res.data) ? res.data : res;
    if (!media || typeof media !== 'object') throw new Error('媒体识别失败')
    const merged = { ...item, ...media };
    merged.title = media.title || media.name || item?.title || item?.name || '';
    merged.name = media.name || media.title || item?.name || item?.title || '';
    merged.year = media.year || item?.year || '';
    merged.type = media.type || (mediaType === 'movie' ? '电影' : '电视剧');
    merged.media_source = media.media_source || item?.media_source || null;
    merged.media_id = media.media_id || item?.media_id || null;
    merged.tmdb_id = media.tmdb_id || media.tmdbid || item?.tmdb_id || item?.tmdbid || null;
    merged.tmdbid = media.tmdbid || media.tmdb_id || item?.tmdbid || item?.tmdb_id || null;
    merged.douban_id = media.douban_id || media.doubanid || item?.douban_id || item?.doubanid || null;
    merged.doubanid = media.doubanid || media.douban_id || item?.doubanid || item?.douban_id || null;
    merged.bangumi_id = media.bangumi_id || media.bangumiid || bangumiIdOf(rk, item) || null;
    merged.bangumiid = media.bangumiid || media.bangumi_id || bangumiIdOf(rk, item) || null;
    if (!merged.media_source || !merged.media_id) {
      const mediaId = mediaIdOf(merged);
      if (mediaId) {
        const [prefix, id] = mediaId.split(':');
        merged.media_source = merged.media_source || prefix;
        merged.media_id = merged.media_id || id;
      }
    }
    return merged
  }

  async function requestRankSubscription(rk, item) {
    const params = queryString({
      media_source: item?.media_source || '',
      media_id: item?.media_id || '',
      tmdb_id: item?.tmdbid || item?.tmdb_id || '',
      bangumi_id: bangumiIdOf(rk, item),
      media_type: mediaTypeOf(rk, item),
      title: item?.title || item?.name || '',
      year: item?.year || '',
      rank_key: rk,
      rank_name: item?.rank_name || rankNameOf(rk, item),
      source_link: item?.link || '',
      season: item?.season ?? '',
    });
    return postPluginApi(currentValue(api), currentValue(pluginId), `subscribe?${params}`, {})
  }

  return {
    bangumiIdOf,
    mediaIdOf,
    mediaTypeOf,
    normalizeApiData,
    queryString,
    requestRankSubscription,
    resolveRankMedia,
    tmdbIdOf,
  }
}

const {ref,watch} = await importShared('vue');


function useRankDialog({ requestScope, resolveRankMedia, tmdbIdOf }) {
  const dialogItem = ref(null);
  const showDialog = ref(false);
  const dialogResolving = ref(false);
  const dialogResolveError = ref('');
  const dialogResolveToken = ref(0);

  watch(showDialog, open => {
    if (!open) {
      dialogResolveToken.value += 1;
      dialogResolving.value = false;
    }
  }, { flush: 'sync' });

  async function showActionDialog(rk, item) {
    const scope = requestScope();
    if (!scope.isActive()) return
    const current = scope.capture();
    const token = ++dialogResolveToken.value;
    dialogItem.value = { rk, item: { ...(item || {}) } };
    dialogResolveError.value = '';
    dialogResolving.value = false;
    showDialog.value = true;
    if (tmdbIdOf(item)) return
    dialogResolving.value = true;
    try {
      const media = await resolveRankMedia(rk, item);
      if (!current() || token !== dialogResolveToken.value) return
      dialogItem.value = { rk, item: media };
      if (!tmdbIdOf(media)) dialogResolveError.value = '未找到对应的 TMDB 条目';
    } catch (error) {
      if (current() && token === dialogResolveToken.value) dialogResolveError.value = error?.message || 'TMDB 识别失败';
    } finally {
      if (current() && token === dialogResolveToken.value) dialogResolving.value = false;
    }
  }

  return { dialogItem, showDialog, dialogResolving, dialogResolveError, dialogResolveToken, showActionDialog }
}

const rankNames = {
  coming: '即将上映',
  tv_real_time: '实时热门',
  tv_chinese: '华语口碑',
  tv_global: '全球口碑',
  movie_weekly: '电影口碑',
  bangumi: 'BangumiTV',
  douban_wish: '豆瓣想看',
  unknown: '未归类',
};

const rankIconColors = {
  coming: 'rgb(var(--v-theme-warning))',
  tv_real_time: 'rgb(var(--v-theme-info))',
  tv_chinese: 'rgb(var(--v-theme-warning))',
  tv_global: 'rgb(var(--v-theme-error))',
  movie_weekly: 'rgb(var(--v-theme-primary))',
  bangumi: 'rgb(var(--v-theme-secondary))',
  douban_wish: 'rgb(var(--v-theme-success))',
  unknown: 'rgb(var(--v-theme-on-surface))',
};

// Shared, read-only presentation rules. Unknown status remains unknown.
const radarLabels = { in_library: '已入库', watched: '已看过', subscribed: '已订阅', observing: '待定中' };
const radarLetters = { in_library: '库', watched: '看', subscribed: '订', observing: '待' };

function observationProgress(item) {
  const days = Number(item?.observe_days) || 0;
  const ratio = item?.progress_ratio ?? (days > 0 ? (Number(item?.elapsed_days) || 0) / days : 0);
  return Math.max(0, Math.min(1, Number(ratio) || 0))
}

function mediaIdentity(item) {
  const type = ['tv', '电视剧', '剧集'].includes(item?.media_type || item?.type) ? 'tv' : 'movie';
  const season = type === 'tv' && item?.season !== undefined && item?.season !== null && String(item.season).trim() !== ''
    ? String(item.season).trim() : '';
  let identity;
  if (item?.media_source && item?.media_id) identity = type + ':' + item.media_source + ':' + item.media_id;
  else if (item?.tmdbid || item?.tmdb_id) identity = type + ':tmdb:' + (item.tmdbid || item.tmdb_id);
  else if (item?.douban_id || item?.subject_id) identity = type + ':douban:' + (item.douban_id || item.subject_id);
  else identity = type + ':title:' + (item?.title || item?.subject_name || '') + ':' + (item?.year || '');
  return identity + (season ? ':season:' + season : '')
}

export { useRankDialog as a, rankNames as b, useRankMediaActions as c, doubanDispatchUrl as d, radarLetters as e, rankIconColors as f, mediaIdentity as m, observationProgress as o, radarLabels as r, sourceDescriptor as s, useManagementPermissions as u };
