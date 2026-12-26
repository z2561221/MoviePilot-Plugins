// Shared, read-only presentation rules. Unknown status remains unknown.
export const radarLabels = { in_library: '已入库', watched: '已看过', subscribed: '已订阅', observing: '待定中' }
export const radarLetters = { in_library: '库', watched: '看', subscribed: '订', observing: '待' }

export function observationProgress(item) {
  const days = Number(item?.observe_days) || 0
  const ratio = item?.progress_ratio ?? (days > 0 ? (Number(item?.elapsed_days) || 0) / days : 0)
  return Math.max(0, Math.min(1, Number(ratio) || 0))
}

export function mediaIdentity(item) {
  const type = ['tv', '电视剧', '剧集'].includes(item?.media_type || item?.type) ? 'tv' : 'movie'
  const season = type === 'tv' && item?.season !== undefined && item?.season !== null && String(item.season).trim() !== ''
    ? String(item.season).trim() : ''
  let identity
  if (item?.media_source && item?.media_id) identity = type + ':' + item.media_source + ':' + item.media_id
  else if (item?.tmdbid || item?.tmdb_id) identity = type + ':tmdb:' + (item.tmdbid || item.tmdb_id)
  else if (item?.douban_id || item?.subject_id) identity = type + ':douban:' + (item.douban_id || item.subject_id)
  else identity = type + ':title:' + (item?.title || item?.subject_name || '') + ':' + (item?.year || '')
  return identity + (season ? ':season:' + season : '')
}
