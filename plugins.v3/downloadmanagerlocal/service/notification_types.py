"""下载中心通知类型及静态样本；声明过程不读取任何运行态。"""

from . import notification_format as fmt
from .reseed_notification import build_reseed_card


def build_notification_types():
    """模板页随时可调用，旧宿主返回空声明。"""
    if fmt.PluginNotificationType is None or not fmt.supports_rich_plugin_notice():
        return []
    samples = [
        ('transfer', '转移批次结束后汇总实际结果',
         fmt.Card('⚠️ 下载中心 · 转移做种完成（有失败）', (), ('示例剧集 S01E03：目标下载器空间不足',),
                  notice_type='transfer', details_title='失败明细',
                  fields=(('触发方式', '手动', False), ('转移成功', 3, False), ('转移失败', 1, False),
                          ('本轮跳过', 2, False), ('本轮去重', 1, False), ('任务总数', 7, True),
                          ('转移方向', 'qB主下载 → TR做种', True)),
                  variables={'status': 'partial', 'trigger': '手动', 'source_downloader': 'qB主下载',
                                 'target_downloader': 'TR做种', 'success': 3, 'failed': 1, 'skipped': 2, 'deduplicated': 1, 'total': 7})),
        ('reseed', '汇总本轮添加结果、扫描进度与重试安排',
         build_reseed_card(status='completed', added=2, failed=0, skipped=5, source='IYUU', scanned=12, matched=7,
                           details=('示例站点：添加成功 2 条',), cause_counts={'success': 2, 'already_present': 5},
                           scan_pending=True, submission_count=2, addition_limit=2)),
        ('auto_delete', '自动删除实际结算，待复核项保留人工处置',
         fmt.Card('⚠️ 下载中心 · 自动删除待复核', (), ('示例电影：引用关系待确认',),
                  notice_type='auto_delete', details_title='任务明细',
                  fields=(('待复核', 1, False), ('暂停', 2, False), ('移除', 0, False),
                          ('命中规则', '低分享率清理、Tracker失效', True)),
                  blocks=(('待复核提示', '1 个任务需复核，未继续删除其数据。', False),),
                  variables={'status': 'review', 'reviewed': 1, 'paused': 2, 'removed': 0, 'rule_count': 2})),
        ('sync_delete', '同步删除结束后仅统计已确认的实际处置',
         fmt.Card('✅ 下载中心 · 同步删除完成', (), ('路径：/媒体/示例电影/正片.mkv',),
                  notice_type='sync_delete', details_title='涉及路径',
                  fields=(('媒体名称', '示例电影 (2026)', True), ('网盘文件删除', 1, False),
                          ('源文件删除', 1, False), ('种子移除', 1, False), ('保留暂停', 0, False),
                          ('整理记录清理', 1, False), ('下载记录标记', 1, False)),
                  variables={'status': 'completed', 'media_name': '示例电影 (2026)', 'cloud_deleted': 1,
                                 'source_deleted': 1, 'torrents_removed': 1, 'torrents_paused': 0, 'records_cleaned': 1,
                                 'records_marked': 1})),
        ('upload_limit', '连续失败触发告警，恢复后处置原消息',
         fmt.Card('🚨 下载中心 · 上传限速异常', (), ('下载器连接超时，未确认写入结果',),
                  notice_type='upload_limit', details_title='报错详情',
                  fields=(('下载器', 'qB主下载', False), ('连续失败', '3 次', False),
                          ('全局上限', '10240 KiB/s', False)),
                  variables={'status': 'alert', 'downloader': 'qB主下载', 'failure_count': 3, 'retract_status': ''})),
        ('speed_monitor', '速度异常告警与恢复，删除操作需再次确认',
         fmt.Card('🚨 下载中心 · 速度异常告警', (), ('完整任务：示例剧集 S01E03 2160p',),
                  '删除会同时清理该种子的全部数据且不可恢复。', '0123456789abcdef0123456789abcdef01234567',
                  notice_type='speed_monitor', details_title='任务身份',
                  fields=(('下载器', 'qB主下载', False), ('任务', '示例剧集 S01E03', True),
                          ('当前速度', '128 KiB/s', False), ('参考速度', '8 MiB/s', False),
                          ('任务进度', '35.0%', False), ('任务体积', '8 GiB', False),
                          ('有效时长', '20分0秒', False), ('允许时限', '15分0秒', False)),
                  variables={'status': 'alert', 'downloader': 'qB主下载', 'task_name': '示例剧集 S01E03',
                                 'current_speed': '128 KiB/s', 'reference_speed': '8 MiB/s', 'progress': '35.0%',
                                 'duration': '20分0秒', 'allowed_duration': '15分0秒', 'size': '8 GiB', 'retract_status': ''})),
    ]
    result = []
    for notice_type, description, card in samples:
        content = card.content()
        result.append(fmt.PluginNotificationType(
            type=notice_type, name=fmt.NOTICE_NAMES[notice_type], description=description,
            sample=fmt.PluginNotificationSample(title=content.title, text=content.plain_text(), content=content,
                                                 variables=fmt.sanitize_template_vars(card.variables)),
        ))
    return result
