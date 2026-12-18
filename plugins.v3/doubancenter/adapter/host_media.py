"""集中适配宿主媒体、订阅与媒体库能力，业务决策由服务层负责。"""


class MediaChain:
    """按需取得宿主媒体链，原样透传识别、跨源转换与季集查询。"""

    def __init__(self):
        """在适配边界初始化宿主媒体链，保留调用时的依赖注入。"""
        from app.chain.media import MediaChain as HostMediaChain

        self._chain = HostMediaChain()

    def __getattr__(self, name):
        """透传宿主可选能力及原始异常，保持旧宿主能力探测语义。"""
        return getattr(self._chain, name)


class SubscribeChain:
    """适配宿主订阅查重和创建，不改变宿主参数与结果合同。"""

    def __init__(self):
        """在调用时取得宿主订阅链。"""
        from app.chain.subscribe import SubscribeChain as HostSubscribeChain

        self._chain = HostSubscribeChain()

    def exists(self, **kwargs):
        """原样查询宿主订阅是否存在，保留未知状态与异常。"""
        return self._chain.exists(**kwargs)

    def add(self, **kwargs):
        """原样提交订阅并返回宿主订阅编号和结果说明。"""
        return self._chain.add(**kwargs)


class MediaServerChain:
    """适配媒体服务器条目查询，保留父级剧集的宿主身份。"""

    def __init__(self):
        """在调用时初始化媒体服务器链。"""
        from app.chain.mediaserver import MediaServerChain as HostMediaServerChain

        self._chain = HostMediaServerChain()

    def iteminfo(self, **kwargs):
        """按服务器和条目编号取得原始媒体信息。"""
        return self._chain.iteminfo(**kwargs)


class MediaServerOper:
    """适配宿主媒体库只读存在性查询，服务层处理查重策略。"""

    def __init__(self):
        """在调用时取得宿主媒体库数据库查询对象。"""
        from app.db.oper.mediaserver import MediaServerOper as HostMediaServerOper

        self._oper = HostMediaServerOper()

    def exists(self, **kwargs):
        """透传媒体身份、标题和季号，不把查询异常改写为未入库。"""
        return self._oper.exists(**kwargs)


class MediaServerHelper:
    """通过公开服务 SDK 适配媒体服务器发现。"""

    def __init__(self):
        """在调用时取得宿主公开媒体服务器服务门面。"""
        from app.sdk.services import MediaServerHelper as HostMediaServerHelper

        self._helper = HostMediaServerHelper()

    def get_services(self, **kwargs):
        """透传服务器筛选条件并保留宿主服务映射。"""
        return self._helper.get_services(**kwargs)


class MediaServerIdentityHelper:
    """通过公开服务 SDK 适配媒体库来源身份解析。"""

    @staticmethod
    def from_provider_ids(provider_ids):
        """按宿主优先级解析原始来源编号，不凭标题推断身份。"""
        from app.sdk.services import MediaServerIdentityHelper as HostIdentityHelper

        return HostIdentityHelper.from_provider_ids(provider_ids)
