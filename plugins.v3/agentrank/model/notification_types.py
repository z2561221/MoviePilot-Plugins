"""六类通知的纯静态声明，不读取插件实例、配置、仓储或外部数据。"""

from . import notification as fmt


def build_notification_types():
    """为支持结构化通知的宿主生成六份独立脱敏样本，旧宿主返回空列表。"""
    if not fmt.supports_rich_plugin_notice() or fmt.PluginNotificationType is None or fmt.PluginNotificationSample is None:
        return []
    films = [
        {"candidate_id": "film-1", "title": "流浪地球2", "year": 2023,
         "media_source": "themoviedb", "media_id": "842675", "media_type": "movie",
         "reason": "太空电梯那场戏，正合你喜欢的硬科幻口味。", "summary": "太阳危机迫近，人类着手建造行星发动机。"},
        {"candidate_id": "film-2", "title": "星际穿越", "year": 2014,
         "media_source": "themoviedb", "media_id": "157336", "media_type": "movie",
         "reason": "你喜欢有情感分量的科幻，父女间隔着的可是几十年。", "summary": "一支探险队穿越虫洞，寻找新的家园。"},
        {"candidate_id": "film-3", "title": "火星救援", "year": 2015,
         "media_source": "themoviedb", "media_id": "286217", "media_type": "movie",
         "reason": "把绝境拆成一道道能解的题，连种土豆都能看得紧张。", "summary": "一名宇航员独自在火星等待救援。"},
        {"candidate_id": "film-4", "title": "降临", "year": 2016,
         "media_source": "themoviedb", "media_id": "329865", "media_type": "movie",
         "reason": "喜欢靠线索拼出真相的话，留意开头的每个镜头。", "summary": "语言学家尝试理解来访者的文字。"},
        {"candidate_id": "film-5", "title": "月球", "year": 2009,
         "media_source": "themoviedb", "media_id": "17431", "media_type": "movie",
         "reason": "一个人、一座基地，正好是你偏爱的密室悬疑。", "summary": "驻月员工临近交班时遇见了另一个自己。"},
    ]
    samples = (
        ("编号选片与确认订阅", fmt.build_board_selection_card(
            title=fmt.BOARD_SELECTION_TITLE, selected_ids=("film-1", "film-4"), items=films,
        )),
        ("推荐榜单与手动订阅入口", fmt.build_board_summary_card(
            agent_name="示例推荐助手", count=len(films), run_id="sample-run", items=films,
        )),
        ("生成失败的阶段、原因与处理方式", fmt.build_run_failure_card(
            agent_name="示例推荐助手", status="candidate_failed", status_label="候选采集失败", run_id="sample-run",
            message="TMDB 连接超时，本轮未能完成候选采集。", old_board_preserved=True, can_retry=True,
        )),
        ("原通知中的重试进度和最终结果", fmt.build_run_retry_card(
            agent_name="示例推荐助手", stage_status="retrying", status_label="进行中", stage="候选筛选",
            run_id="sample-run", stage_message="正在筛选符合观看偏好的候选作品。",
        )),
        ("偏好建议、补充问询与操作确认", fmt.build_pending_notice_card(
            agent_name="示例推荐助手", item_type="question", type_label="补充问询",
            summary="你喜欢《流浪地球2》，主要是因为工程细节，还是人物之间的羁绊？", allow_custom_answer=True,
        )),
        ("确认选片后的逐部订阅结果", fmt.build_subscription_receipt_card([
            ("流浪地球2", "created", ""), ("星际穿越", "existing", ""), ("降临", "failed", "暂时无法识别媒体信息。"),
        ])),
    )
    result = []
    for description, card in samples:
        content = card.content()
        result.append(fmt.PluginNotificationType(
            type=card.notice_type, name=fmt.NOTICE_NAMES[card.notice_type], description=description,
            sample=fmt.PluginNotificationSample(
                title=card.title, text=content.plain_text(), content=content,
                variables=fmt.sanitize_template_vars(card.variables),
            ),
        ))
    return result
