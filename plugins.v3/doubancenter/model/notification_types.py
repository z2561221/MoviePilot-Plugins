"""五类通知的静态模板声明，不访问插件实例、配置或持久化数据。"""

from . import notification as fmt


def build_notification_types():
    """为支持结构化通知的宿主创建五类独立样本，旧宿主返回空列表。"""
    if not fmt.supports_rich_plugin_notice() or fmt.PluginNotificationType is None or fmt.PluginNotificationSample is None:
        return []
    time = '2026-12-19 12:00:00'
    samples = (
        ('观察入队', '新作品进入榜单观察区', fmt.build_observation_entry_card(
            title='示例剧集', season=2, rank_name='全球口碑', days=3, deadline='2026-12-22 12:00',
            link='https://moviepilot.example/#/plugins?tab=installed&id=DoubanCenter')),
        ('观察操作', '观察区订阅或移除操作的处理结果', fmt.build_observation_action_card(
            status='已完成', message='已确认订阅，观察条目已收束', title='示例剧集', season=2,
            rank_name='全球口碑', authorized=True)),
        ('观影同步', '观影档案同步成功或失败', fmt.build_folio_sync_card(
            success=True, message='示例电影已同步为看过', time=time)),
        ('想看同步', '想看同步失败与故障说明', fmt.build_wish_sync_card(
            message='暂时无法读取想看列表，请稍后重试。', time=time)),
        ('账号告警', 'CK 请求失败或登录状态异常', fmt.build_account_alert_card(
            title='豆瓣 CK 请求失败', message='未取得豆瓣校验令牌，请检查登录状态。', time=time)),
    )
    result = []
    for name, description, card in samples:
        content = card.content()
        result.append(fmt.PluginNotificationType(
            type=card.notice_type, name=name, description=description,
            sample=fmt.PluginNotificationSample(title=card.title, text=content.plain_text(), content=content,
                                                variables=fmt.sanitize_template_vars(card.variables)),
        ))
    return result
