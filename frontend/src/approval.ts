// 审批来源渠道（微信审批通道）：共享常量与取值，JobsPage / ApprovalCard 复用
import type { Job } from './api'

export const APPROVAL_SOURCE_META: Record<string, { label: string; cls: string }> = {
  web: { label: '网页', cls: 'cyan' },
  cli: { label: 'CLI', cls: 'gray' },
  wechat: { label: '微信', cls: 'green' },
  api: { label: 'API', cls: 'purple' },
}

export const approvalSourceLabel = (j: Pick<Job, 'approval_source'>) =>
  APPROVAL_SOURCE_META[j.approval_source || 'web']?.label || (j.approval_source || 'web')

export const approvalSourceTag = (j: Pick<Job, 'approval_source'>) =>
  APPROVAL_SOURCE_META[j.approval_source || 'web']?.cls || 'gray'
