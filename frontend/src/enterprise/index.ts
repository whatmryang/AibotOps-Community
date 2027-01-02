// 企业版前端模块入口（open-core 架构）
// 商业版页面放本目录，通过 GET /api/settings/enterprise 下发的 menus 元数据动态注册菜单。
// 核心 App.vue 不直接 import 本目录实现，只在 menus 非空时按 page 名动态加载。
export const enterprisePages: Record<string, any> = {
  // EnterpriseLicense: () => import('./LicensePage.vue'),
}
