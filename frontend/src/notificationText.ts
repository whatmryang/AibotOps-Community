// Older deliveries may contain provider errors with addresses or recipient details.
export function notificationText(s?: string | null) {
  return (s || '').replace(/https?:\/\/[^\s，。；]+/gi, '[地址已隐藏]')
    .replace(/[\w.+%-]+@[\w.-]+/g, '[邮箱已隐藏]')
    .replace(/\+?\d(?:[ -]?\d){6,14}/g, '[号码已隐藏]')
    .replace(/(token|secret|key)\s*[=:]\s*[^\s，。；]+/gi,'$1=***')
}

export function channelType(c: {kind: string, msg_type?: string}) {
  if (c.kind === 'email') return '邮件'
  const type = c.msg_type || ''
  const sms: Record<string, string> = {aliyun: '短信·阿里云', tencent: '短信·腾讯云'}
  const hooks: Record<string, string> = {wecom: '企业微信', dingtalk: '钉钉', feishu: '飞书', raw: '通用 JSON'}
  return c.kind === 'sms' ? sms[type] || '短信' : hooks[type] || '群机器人'
}
