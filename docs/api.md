# 统一接口约定

## 业务身份展示约定

统一后端提供业务身份结果，各端据此展示普通用户、商家或运营页面。正式接口路径、字段以及多身份默认入口和切换结果的具体约定待统一确认。现有本地模拟接口与入口保留。见[业务身份规范](identity-guidelines.md)。

本地演示使用 `GET /api/identities` 获取虚构手机号列表，`GET /api/identity?phone=编号&role=身份键` 返回 phone、defaultRole、currentRole 和 roles。roles 包含 key、label、path、businessId。省略参数时返回演示默认身份，未关联的身份返回 400。该接口仅供业务展示模拟。

## 状态

以下为正式服务的接口设计草案，路径和字段需由后端与两端开发者确认后作为联调依据。当前演示程序使用 /api/state 和 /api/action，属于演示接口。

演示名单核销通过 `POST /api/action` 提交 `{"action":"redeem","id":报名编号}`。活动结束后补核销须附带非空 `reason`。重复核销不重复扣次。撤销使用 `undo` 并填写原因。状态恢复为已确认，权益恢复预占。

`GET /api/state` 的报名包含派生字段 `display_status`，结束后尚未处理的待审核或已确认报名显示待运营处理，原始 `status` 保留。

## 接口清单

| 方法 | 路径草案 | 用途 | 使用端 |
| --- | --- | --- | --- |
| GET | /activities | 活动分页及筛选 | 两端 |
| GET | /activities/{id} | 活动详情 | 两端 |
| POST | /activities | 创建活动 | 后台 |
| POST | /activities/{id}/publish | 发布活动 | 后台 |
| POST | /registrations | 商家报名 | 小程序 |
| GET | /registrations | 报名列表 | 两端 |
| POST | /registrations/{id}/approve | 审核通过 | 后台 |
| POST | /registrations/{id}/reject | 拒绝 | 后台 |
| POST | /registrations/{id}/cancel | 取消报名 | 两端 |
| POST | /registrations/{id}/redeem | 现场核销 | 运营端 |
| POST | /registrations/{id}/undo | 撤销核销 | 运营端 |
| GET | /merchants/me/entitlements | 当前商家权益 | 小程序 |

## 字段约定待联调

建议活动标识 id、名称 title、区域 communityId、开始时间 startsAt、结束时间 endsAt、报名截止时间 registrationDeadline、名额 capacity。报名包含 id、activityId、merchantId、status、contractId。权益包含 total、adjustment、held、used、available。

报名状态建议使用 PENDING、APPROVED、REDEEMED、REJECTED、CANCELLED、ABSENT。页面展示中文由前端映射。分页、时间格式、错误码、核销凭证格式及详细请求响应示例在正式接口实现前补齐。

## 变更

本地后台通过 `GET /api/previews` 获取模拟端快捷入口。响应包含 `runningVersion`、`diskVersion`、`backendCurrent` 和 `links`。每个入口包含 `label`、`path`、`assets`、`ready`、`missing`。版本取自 Python 服务代码，服务端代码变更后需重启。

管理后台的报名和核销入口位于活动详情，继续使用现有接口及字段。活动名单导出沿用 `/api/export` 的 event 参数。

运营后台与独立商家模拟端共用本地服务的 `/api/state`、`/api/action` 和 `/api/export`。原内嵌商家预览及其静态路由已移除，业务接口保持不变。正式接口仍按本文件的待联调约定推进。

接口调整先记录影响端及兼容方案，更新本文件与功能矩阵，再通知相关开发对话。权益计算和最终状态以服务端结果为准。

运营移动模拟端复用 `GET /api/state` 和 `POST /api/action`，操作包括 approve、reject、redeem、undo、absent，传入 id 和 reason。补核销及撤销须填写原因。凭证编号按报名 id 本地查询，角色切换不改变服务端身份。正式扫码及登录待联调。

居民模拟端只读复用 `GET /api/state` 的 events、areas、merchants、bookings。活动使用 status、phase、event_start、event_end、location、community 等字段，参与商家通过已确认或已核销报名关联商家。正式居民接口待后端确认公益分类、商家公开字段与展示范围。现有演示接口不作为正式居民端数据契约。

### 本地商家商品及普通用户

`GET /api/state` 的 `merchants[].products` 为商品标签数组，商家维护操作接受数组或逗号分隔文本。`users` 为本地模拟普通用户，包含 id、nickname、source、status、created、last_seen。`POST /api/action` 的 `user_status` 接受 id 和 status，状态为正常或停用。此状态维护仅用于本地演示，正式登录及用户接口待确认。

### R002 地图资源

本地 `GET /map-locations.json` 提供按小区名称及已核验地址匹配的坐标记录，包含来源说明。后台通过静态路由加载 Leaflet。R003 起仅读取坐标文件，忽略浏览器旧位置。活动状态沿用 `GET /api/state` 的 phase。无需 JS Key 配置。

### 2026-12-30 R005 社区清单换表

本地 GET /api/state 增加 community_columns 表头及 community_rows 的 venue_id 和 formula 标记。POST /api/action 的 community_row 使用 number 指定源行，新增时省略，values 提交全部列的字符串。原公式行按户数乘倍数计算总人数。缺失的 area_id 或 venue_id 允许为空，未匹配的历史活动保留地点文本。
