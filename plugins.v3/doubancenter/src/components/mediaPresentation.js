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
  if (item?.media_source && item?.media_id) return `${type}:${item.media_source}:${item.media_id}`
  if (item?.tmdbid || item?.tmdb_id) return `${type}:tmdb:${item.tmdbid || item.tmdb_id}`
  if (item?.douban_id || item?.subject_id) return `${type}:douban:${item.douban_id || item.subject_id}`
  return `${type}:title:${item?.title || item?.subject_name || ''}:${item?.year || ''}`
}
