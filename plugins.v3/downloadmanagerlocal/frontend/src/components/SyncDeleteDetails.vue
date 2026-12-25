<script setup>
import { formatHistoryTime } from './historyTime'
defineProps({ job: { type: Object, required: true } })
const labels = { pending: '待执行', deleted: '已删除', absent: '已不存在', removed: '已移除', paused: '保留并暂停' }
const label = state => labels[state] || state
const dateText = formatHistoryTime
</script>

<template>
  <div class="dm-sync-details dm-history-detail">
    <div v-if="job.resolution" class="dm-history-entry-meta">{{ job.resolution.actor }} · {{ dateText(job.resolution.resolved_at) }}<span v-if="job.resolution.reason && job.resolution.reason !== '用户忽略'"> · {{ job.resolution.reason }}</span></div>
    <div v-if="job.state === 'skipped' && (job.skip_reason || job.plan?.skip_reason)" class="dm-history-entry-meta">无需处理原因：{{ job.skip_reason || job.plan?.skip_reason }}</div>
    <dl class="dm-history-facts mt-2">
      <template v-for="(path, index) in job.event?.paths || []" :key="`source:${index}`">
        <dt>事件路径</dt><dd>{{ path }}</dd>
        <template v-if="job.event?.original_paths?.[index] && job.event.original_paths[index] !== path"><dt>历史源路径</dt><dd>{{ job.event.original_paths[index] }} → {{ path }}</dd></template>
      </template>
      <template v-for="file in [...(job.plan?.cloud_files || []), ...(job.plan?.source_files || [])]" :key="`${file.storage}:${file.path}`"><dt>{{ file.storage || '文件' }}</dt><dd>{{ label(file.status) }} · {{ file.path }}</dd></template>
      <template v-for="task in job.plan?.tasks || []" :key="`${task.downloader}:${task.id}`"><dt>{{ task.downloader }}</dt><dd>{{ label(task.status) }} · {{ task.id }}</dd></template>
      <dt>整理记录</dt><dd>已处理 {{ job.records_done?.length || 0 }} / {{ job.plan?.records?.length || 0 }}</dd>
      <template v-if="job.plan?.download_records?.length"><dt>旧下载记录</dt><dd>已标记 {{ job.download_records_done?.length || 0 }} / {{ job.plan.download_records.length }}</dd></template>
    </dl>
  </div>
</template>
