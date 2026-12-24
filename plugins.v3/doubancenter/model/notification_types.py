"""五类通知的静态模板声明，不访问插件实例、配置或持久化数据。"""

from . import notification as fmt


def build_notification_types():
    """为支持结构化通知的宿主创建五类独立样本，旧宿主返回空列表。"""
    if not fmt.supports_rich_plugin_notice() or fmt.PluginNotificationType is None or fmt.PluginNotificationSample is None:
        return []
    time = '2026-12-19 12:00:00'
    samples = (
        ('新作品进入订阅待定区', fmt.build_observation_entry_card(
            title='流浪地球3', year='2027', media_type='movie', category='电影/华语电影',
            vote_average=8.4, genres=('科幻', '冒险', '灾难'), actors=('吴京', '刘德华', '李雪健'),
            overview='太阳即将毁灭，人类在地球表面建造出巨大的推进器，踏上寻找新家园的漫长旅程。',
            douban_id='35295960', tmdb_id='1079091',
            rank_name='即将上映', days=2, deadline='2026-12-21 12:00',
            link='https://moviepilot.example/#/plugins?tab=installed&id=DoubanCenter')),
        ('待定条目的订阅或移出结果', fmt.build_observation_action_card(
            status='已订阅', message='已确认订阅，已移出待定列表', title='流浪地球3', media_type='movie',
            rank_name='即将上映', authorized=True, completed=True)),
        ('观影档案同步成功或失败', fmt.build_folio_sync_card(
            success=True, title='流浪地球2', media_type='movie', watch_status='collect', time=time)),
        ('想看同步未完成时的原因', fmt.build_wish_sync_card(
            message='暂时无法读取想看列表，请稍后重试。', time=time)),
        ('豆瓣账号登录与校验异常', fmt.build_account_alert_card(
            title='登录校验失败', message='请检查豆瓣登录状态，必要时更新 Cookie。', time=time)),
    )
    result = []
    for description, card in samples:
        content = card.content()
        sample_kwargs = {
            'title': card.title, 'text': content.plain_text(), 'content': content,
            'variables': fmt.sanitize_template_vars(card.variables),
        }
        if card.image:
            sample_kwargs['image'] = card.image
        result.append(fmt.PluginNotificationType(
            type=card.notice_type, name=fmt.NOTICE_NAMES[card.notice_type], description=description,
            sample=fmt.PluginNotificationSample(**sample_kwargs),
        ))
    return result
