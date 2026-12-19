"""下载中心通知类型及静态样本；声明过程不读取任何运行态。"""

from . import notification_format as fmt


def build_notification_types():
    """模板页随时可调用，旧宿主返回空声明。"""
    if fmt.PluginNotificationType is None or not fmt.supports_rich_plugin_notice():
        return []
    samples = [
        ('transfer', '转移做种结果', '转移批次结束后汇总实际结果',
         fmt.Card('⚠️ 下载中心 · 转移做种完成（有失败）', (), ('示例剧集 S01E03：目标下载器空间不足',),
                  notice_type='transfer', details_title='失败明细',
                  fields=(('链路', 'qB主下载 → TR做种', True), ('触发', '手动', False),
                          ('成功', 3, False), ('失败', 1, False), ('跳过', 2, False),
                          ('去重', 1, False), ('共计', 7, False)),
                  variables={'status': 'partial', 'trigger': '手动', 'source_downloader': 'qB主下载',
                                 'target_downloader': 'TR做种', 'success': 3, 'failed': 1, 'skipped': 2, 'deduplicated': 1, 'total': 7})),
        ('reseed', '辅种任务结果', '有新增或失败时汇总辅种任务',
         fmt.Card('✅ 下载中心 · 辅种完成', (), ('示例站点：新增 2 个任务',),
                  notice_type='reseed', details_title='辅种明细',
                  fields=(('模式', 'IYUU', False), ('状态', '完成', False), ('新增', 2, False),
                          ('失败', 0, False), ('跳过', 5, False), ('扫描', 12, False)),
                  variables={'status': 'completed', 'mode': 'IYUU', 'added': 2, 'failed': 0, 'skipped': 5, 'scanned': 12,
                             'pending': 0, 'cause_counts': {'success': 2, 'already_present': 5}})),
        ('auto_delete', '自动删除结果', '自动删除实际结算，待复核项保留人工处置',
         fmt.Card('⚠️ 下载中心 · 自动删除待复核', (), ('示例电影：引用关系待确认',),
                  notice_type='auto_delete', details_title='任务明细',
                  fields=(('待复核', 1, False), ('暂停', 2, False), ('移除', 0, False),
                          ('命中规则', '低分享率清理、Tracker失效', True)),
                  blocks=(('待复核提示', '1 个任务需复核，未继续删除其数据。', False),),
                  variables={'status': 'review', 'reviewed': 1, 'paused': 2, 'removed': 0, 'rule_count': 2})),
        ('sync_delete', '同步删除结果', '同步删除结束后仅统计已确认的实际处置',
         fmt.Card('✅ 下载中心 · 同步删除完成', (), ('路径：/媒体/示例电影/正片.mkv',),
                  notice_type='sync_delete', details_title='原因与路径',
                  fields=(('媒体', '示例电影 (2026)', True), ('网盘删除', 1, False),
                          ('源文件删除', 1, False), ('种子移除', 1, False), ('保留暂停', 0, False),
                          ('记录清理', 1, False)),
                  variables={'status': 'completed', 'media_name': '示例电影 (2026)', 'cloud_deleted': 1,
                                 'source_deleted': 1, 'torrents_removed': 1, 'torrents_paused': 0, 'records_cleaned': 1})),
        ('upload_limit', '上传限速告警与恢复', '连续失败触发告警，恢复后处置原消息',
         fmt.Card('🚨 下载中心 · 上传限速异常', (), ('下载器连接超时，未确认写入结果',),
                  notice_type='upload_limit', details_title='报错详情',
                  fields=(('下载器', 'qB主下载', False), ('连续失败', '3 次', False),
                          ('限速概览', '全局上限 10240 KiB/s', True)),
                  variables={'status': 'alert', 'downloader': 'qB主下载', 'failure_count': 3, 'retract_status': ''})),
        ('speed_monitor', '下载速度监控告警与恢复', '速度异常告警与恢复，删除操作需再次确认',
         fmt.Card('🚨 下载中心 · 速度异常告警', (), ('完整任务：示例剧集 S01E03 2160p',),
                  '删除会同时清理该种子的全部数据且不可恢复。', '0123456789abcdef0123456789abcdef01234567',
                  notice_type='speed_monitor', details_title='任务身份',
                  fields=(('下载器', 'qB主下载', False), ('任务', '示例剧集 S01E03', True),
                          ('当前速度', '128 KiB/s', False), ('参考速度', '8 MiB/s', False),
                          ('进度', '35.0%', False), ('持续时长', '20分0秒', False)),
                  variables={'status': 'alert', 'downloader': 'qB主下载', 'task_name': '示例剧集 S01E03',
                                 'current_speed': '128 KiB/s', 'reference_speed': '8 MiB/s', 'progress': '35.0%',
                                 'duration': '20分0秒', 'retract_status': ''})),
    ]
    result = []
    for notice_type, name, description, card in samples:
        content = card.content()
        result.append(fmt.PluginNotificationType(
            type=notice_type, name=name, description=description,
            sample=fmt.PluginNotificationSample(title=card.title, text=content.plain_text(), content=content,
                                                 variables=fmt.sanitize_template_vars(card.variables)),
        ))
    return result
