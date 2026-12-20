const dimensionLabels = {
  type: '媒体类型', type_weight: '媒体类型', media_type: '媒体类型',
  theme: '题材风格', theme_weight: '题材风格', genre: '题材风格', tag: '题材风格',
  actor: '演员', director: '主创', region: '地区',
  year: '年代', year_weight: '年代', rating: '评分', rating_weight: '评分',
  heat: '热度', freshness: '新鲜感', similarity: '相似性', any: '偏好特征',
}

export function evidenceDimension(value) {
  return dimensionLabels[String(value ?? '').trim().toLowerCase()] || '偏好特征'
}

function mediaValue(value, fallback) {
  const text = String(value ?? '').trim()
  return ({ tv: '剧集', movie: '电影', anime: '动漫' })[text.toLowerCase()] || text || fallback
}

export function evidenceText(evidence, counter = evidence?.direction === 'counter') {
  const dimension = evidenceDimension(evidence?.dimension)
  const user = mediaValue(evidence?.user_value, '偏好未注明')
  const candidate = mediaValue(evidence?.candidate_value, '作品特征未注明')
  const same = user.toLowerCase() === candidate.toLowerCase()
  if (same) return `${dimension} · ${counter ? `你对「${candidate}」曾有弃看或负向记录` : `命中你常看的「${candidate}」偏好`}`
  return `${dimension} · 偏好「${user}」与本片「${candidate}」${counter ? '存在分歧' : '相符'}`
}

export function supportText(raw) {
  if (!['number', 'string'].includes(typeof raw) || !String(raw).trim()) return '—'
  const value = Number(raw)
  return Number.isFinite(value) ? value + '%' : '—'
}
