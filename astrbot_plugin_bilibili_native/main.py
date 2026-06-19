from astrbot.api.star import Context, Star


class BilibiliNativePlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)
        from . import platform_adapter  # noqa: F401
