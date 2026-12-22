"""四类通知的纯静态声明，不读取插件实例、配置、仓储或外部数据。"""

from . import notification as fmt


def build_notification_types():
    """为支持结构化通知的宿主生成四份独立脱敏样本，旧宿主返回空列表。"""
    if not fmt.supports_rich_plugin_notice() or fmt.PluginNotificationType is None or fmt.PluginNotificationSample is None:
        return []
    samples = (
        ("榜单摘要", "推荐榜单生成后的手动订阅摘要", fmt.build_board_summary_card(
            agent_name="示例推荐助手", count=1, run_id="sample-run",
            items=[{"rank": 1, "title": "示例作品", "reason": "叙事节奏紧凑", "summary": "一段关于探索的故事"}],
        )),
        ("榜单交互选择", "可交互 Top 榜单的选择状态与推荐内容", fmt.build_board_selection_card(
            title=fmt.BOARD_SELECTION_TITLE, selected_ids=("sample-candidate",),
            items=[{"candidate_id": "sample-candidate", "rank": 1, "title": "示例作品",
                    "reason": "叙事节奏紧凑", "summary": "一段关于探索的故事"}],
        )),
        ("运行异常", "榜单运行异常与旧榜单保留状态", fmt.build_run_failure_card(
            agent_name="示例推荐助手", status="failed", status_label="运行失败", run_id="sample-run",
            message="暂未取得有效推荐结果，请稍后重试。", old_board_preserved=True,
        )),
        ("运行重试", "原通知中的重试进度和最终结果", fmt.build_run_retry_card(
            agent_name="示例推荐助手", stage_status="retrying", status_label="重试中",
            run_id="sample-run", stage_message="正在筛选候选作品",
        )),
        ("待处理事项", "偏好理解、补充问询与操作确认", fmt.build_pending_notice_card(
            agent_name="示例推荐助手", item_type="question", type_label="需要补充",
            summary="更喜欢紧凑的节奏，还是细腻的人物描写？", allow_custom_answer=True,
        )),
    )
    result = []
    for name, description, card in samples:
        content = card.content()
        result.append(fmt.PluginNotificationType(
            type=card.notice_type, name=name, description=description,
            sample=fmt.PluginNotificationSample(
                title=card.title, text=content.plain_text(), content=content,
                variables=fmt.sanitize_template_vars(card.variables),
            ),
        ))
    return result
