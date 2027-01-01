"""企业版模块注册器（open-core 架构）

设计原则：
- 核心代码（app/）永远不 import 本包内部实现，只调用 register()
- 商业版功能（白标/License/多租户/报表导出）全部写在本包内
- 将来拆分双仓库时，整个 enterprise/ 目录剥离即为私有仓，核心仓只留本注册器

社区版运行时本包为空壳，register() 静默返回 []。
"""
from typing import List

def register_routers() -> List:
    """返回企业版要挂载的 FastAPI router 列表。

    企业模块在此按需导入并注册，例如：
        from .license.router import router as license_router
        from .whitelabel.router import router as whitelabel_router
        return [license_router, whitelabel_router]
    """
    routers = []
    try:
        from .license.router import router as license_router
        routers.append(license_router)
    except ImportError:
        pass
    return routers

def get_constraints() -> dict:
    """核心代码消费的授权约束。社区版（模块不存在）返回默认值。
    max_hosts: None=不限（企业），整数=上限（社区默认30）"""
    try:
        from .license import core
        return core.get_constraints()
    except ImportError:
        return {'max_hosts': 30, 'edition': 'community'}

def get_brand() -> dict:
    """品牌信息（白标 license 生效时返回自定义品牌）"""
    try:
        from .license import core
        return core.get_brand()
    except ImportError:
        return {'name': 'AibotOps', 'tagline': 'AI 原生运维平台 · 对话即运维', 'icon': '◈', 'edition': 'community', 'license_status': 'none', 'licensee': '', 'expires_at': '', 'expiring_days': None}

def get_features() -> dict:
    """版本功能矩阵（授权模块加载失败时禁止解锁增值能力）"""
    try:
        from .license import core
        return core.get_features()
    except ImportError:
        return {'edition': 'community', 'license_status': 'none', 'unlocked_by_env': False, 'features': {}}

def feature_enabled(name: str) -> bool:
    try:
        from .license import core
        return core.feature_enabled(name)
    except ImportError:
        return False

def feature_limit(name: str):
    try:
        from .license import core
        return core.feature_limit(name)
    except ImportError:
        return None

def register_frontend() -> dict:
    """企业版前端菜单/页面元数据（由 settings API 下发给前端动态渲染）。

    返回形如:
        {"menus": [{"group": "系统", "label": "License", "page": "EnterpriseLicense"}]}
    """
    return {'menus': []}
