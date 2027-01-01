"""监控报警数据模型：指标、告警规则、告警事件"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Float, Boolean
from .db import Base

class Metric(Base):
    """主机指标时序（SQLite 开发版；生产换 TimescaleDB 超表）"""
    __tablename__ = 'metrics'
    id = Column(Integer, primary_key=True)
    host_id = Column(Integer, index=True)
    ts = Column(DateTime, default=datetime.utcnow, index=True)
    cpu_percent = Column(Float, default=0)
    mem_percent = Column(Float, default=0)
    mem_total_mb = Column(Integer, default=0)
    disk_percent = Column(Float, default=0)
    disk_free_gb = Column(Float, default=0)
    load1 = Column(Float, default=0)
    net_rx_kb = Column(Float, default=0)
    net_tx_kb = Column(Float, default=0)
    gpu_count = Column(Integer, default=0)
    gpu_percent = Column(Float, default=0)
    gpu_mem_percent = Column(Float, default=0)
    gpu_mem_used_mb = Column(Integer, default=0)
    gpu_mem_total_mb = Column(Integer, default=0)
    gpu_temp = Column(Float, default=0)

class AlertRule(Base):
    __tablename__ = 'alert_rules'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    name = Column(String(128), nullable=False)
    metric = Column(String(32), nullable=False)
    op = Column(String(4), default='>')
    threshold = Column(Float, nullable=False)
    duration = Column(Integer, default=2)
    host_ids = Column(String(512), default='')
    channels = Column(String(255), default='')
    silence_minutes = Column(Integer, default=30)
    ai_diagnose = Column(Boolean, default=True)
    escalate_minutes = Column(Integer, default=0)
    escalate_channels = Column(String(255), default='')
    escalate_max = Column(Integer, default=2)
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Alert(Base):
    __tablename__ = 'alerts'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, default=1, index=True)
    rule_id = Column(Integer, index=True)
    host_id = Column(Integer, index=True)
    metric = Column(String(32))
    value = Column(Float)
    threshold = Column(Float)
    message = Column(String(255))
    status = Column(String(16), default='firing')
    ack_by = Column(String(64), default='')
    ai_diagnosis = Column(Text, default='')
    ai_diagnosis_status = Column(String(16), default='')
    notified = Column(String(255), default='')
    escalated_count = Column(Integer, default=0)
    last_escalated_at = Column(DateTime, nullable=True)
    suppressed = Column(Boolean, default=False)
    fire_count = Column(Integer, default=1)
    last_fire_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    resolved_at = Column(DateTime, nullable=True)

class MaintenanceWindow(Base):
    """维护窗口：计划内维护（升级/重启/割接）期间静默告警。

    host_ids 逗号分隔（空=全部主机）；start/end 用 UTC 存储（与其他模型一致），
    前端展示转北京时间。维护期内：告警照常评估记录（status=firing 但标记 suppressed、
    不发通知、不升级、不做AI初诊），窗口结束后自动恢复正常通知。
    """
    __tablename__ = 'maintenance_windows'
    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False)
    host_ids = Column(String(512), default='')
    start_at = Column(DateTime, nullable=False)
    end_at = Column(DateTime, nullable=False)
    reason = Column(String(255), default='')
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(String(64), default='')

class AlertMute(Base):
    """临时静默规则：按 规则/主机/指标 维度静默告警一段时间

    与维护窗口的分工：维护窗口=计划内维护、按主机、可盖服务拨测；
    临时静默=已知噪音（如某台老机器磁盘常年92%）按规则/主机/指标精细压制。
    命中静默的告警仍记录（suppressed=True + fire_count 累计），只是不通知不升级。
    三个条件字段都可空，空=不限该维度；全部空=全局静默（危险，API 层要求至少填一个）。
    """
    __tablename__ = 'alert_mutes'
    id = Column(Integer, primary_key=True)
    name = Column(String(128), nullable=False)
    rule_id = Column(Integer, nullable=True, index=True)
    host_id = Column(Integer, nullable=True, index=True)
    metric = Column(String(32), default='')
    start_at = Column(DateTime, nullable=False)
    end_at = Column(DateTime, nullable=False)
    reason = Column(String(255), default='')
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(String(64), default='')

class NotifyChannel(Base):
    """通知渠道配置（webhook/邮件）"""
    __tablename__ = 'notify_channels'
    id = Column(Integer, primary_key=True)
    kind = Column(String(16), nullable=False)
    name = Column(String(64), nullable=False)
    target = Column(String(512), nullable=False)
    msg_type = Column(String(16), default='wecom')
    secret = Column(String(128), default='')
    extra = Column(Text, default='')
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
