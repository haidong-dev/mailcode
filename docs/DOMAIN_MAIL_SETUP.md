# 个人域名邮箱从零开通与 MailCode 对接指南（Agent 协作版）

> **文档定位**：本指南专门补齐 MailCode 部署前的**「个人域名邮箱开通 → DNS 解析配置 → 账号与三方安全密码开启 → 手机与 MailCode 接入」**完整链路。  
> 你可以直接把本文档交给你的 AI 智能体（Claude Code / Codex / OpenCode / Antigravity / Cursor），让它一边引导你在网页里点选操作，一边在终端帮你自动检查 DNS 解析、排查冲突、测通 IMAP/SMTP 并完成 MailCode 对接。

---

## 给执行智能体的前置协作协议（Agent Protocol）

如果你是正在帮用户配置域名邮箱的 AI 智能体，请遵守以下人机分工原则：

1. **先问清 3 件事，再给出对应分支**：
   - 你是否已经拥有一个个人域名（如 `yourdomain.com` / `yourdomain.xyz`）？如果没有，打算现买一个域名，还是先用「零域名免费邮箱平替方案」5 分钟跑通？
   - 你的域名目前托管在哪家 DNS 解析商（阿里云 DNS / 腾讯云 DNSPod / Cloudflare / Namecheap / 其他）？
   - 你准备用哪家免费域名企业邮箱（**推荐：阿里云企业邮箱免费版**，或 **腾讯企业邮 / 企业微信邮箱免费版**）？
2. **明确人机分工（哪些人类点，哪些你来做）**：
   - **由人类在浏览器完成**：购买域名、实名认证、0 元开通免费企业邮、在域管后台点选生成 16 位「三方客户端安全密码」（涉及短信/扫码校验）。
   - **由智能体在终端全自动完成**：
     - 如果用户的域名托管在 Cloudflare / 阿里云 / 腾讯云且本机已有对应 API Token / CLI，可**代为添加或核对 DNS 记录**；
     - 用 `dig` / `nslookup` 实时探测 MX、TXT(SPF)、DKIM、DMARC 是否已全球生效，以及是否存在 `@` 根域名 `CNAME` 冲突或多条 SPF 冲突；
     - 域名邮箱就绪后，引导用户运行 `python3 setup_config.py`（通过 `getpass` 隐藏录入 16 位安全密码，**严禁让用户在聊天框明文发送密码**），并运行 `python3 bridge.py --check` 做端到端验收。

---

## 一、先选路线：个人域名邮箱 vs 零域名免费邮箱

| 对比维度 | 路线 A：个人域名邮箱（强烈推荐） | 路线 B：零域名免费邮箱（快速平替） |
| :--- | :--- | :--- |
| **典型地址** | AI 用 `ai@yourdomain.com`；主人用 `me@yourdomain.com` 或现有常用邮箱 | 新注册 1 个免费 QQ 邮箱 / 163 邮箱给 AI 用 |
| **年成本** | 仅域名费约 **10~80 元/年**，企业邮箱本身 **0 元免费** | 完全免费（0 元） |
| **是否需要备案或服务器** | **完全不需要！**仅用域名收发邮件不需要买服务器，也不需要 ICP 备案 | 不需要 |
| **搭建耗时** | 约 15~30 分钟（含 DNS 生效等待） | 约 5 分钟 |
| **核心优势** | 最多可免费开 50 个子账号（如 `ai@`、`me@`、`news@`）；独立纯净不受日常邮件干扰；IMAP IDLE 推送极其稳定；发信体面专业 | 零门槛先跑起来，随时可再无缝换到域名邮箱 |

> **极简组合技巧**：哪怕你开了域名邮箱，也**不需要强迫自己放弃原有的 QQ 邮箱 / Gmail**！你完全可以只新建一个 `ai@yourdomain.com` 给 MailCode 用，然后把你手机里常用的 QQ/Gmail 加进 `allowed_senders` 白名单——这样既省去手机多登一个邮箱的麻烦，又享受了独立域名 AI 邮箱的高稳定性！

---

## 二、准备个人域名（已有域名请直接跳到第三章）

1. **推荐注册平台**：
   - **国内平台（支持支付宝/微信，中文界面）**：阿里云（万网 `wanwang.aliyun.com`）、腾讯云（`dnspod.cloud.tencent.com`）。如果打算用阿里云免费企业邮，**域名直接买在阿里云最省事，后台支持一键配置邮箱 DNS 解析**。
   - **海外平台（价格透明、续费不涨价）**：Cloudflare Registrar、Spaceship、Namecheap。
2. **选后缀建议**：
   - 稳重首选：`.com`（约 70~85 元/年）、`.me` / `.io`；
   - 高性价比首选：`.xyz` / `.top` / `.cc`（首年常为几元~十几元，购买时请留意**次年续费价格**）。
3. **完成基础实名（国内注册商要求）**：按页面提示上传证件完成域名持有者信息模板实名审核（通常几分钟~数小时通过），**无需做网站 ICP 备案**。

---

## 三、开通免费域名企业邮箱（两条主流免费路线）

### 路线 1：阿里云企业邮箱免费版（最推荐，IMAP IDLE 最稳）

免费版通常提供 **50 个免费账号、单账号 5GB 邮箱空间、0 元/年**，对个人 MailCode 绰绰有余。

1. **开通免费版**：
   - 登录阿里云账号（需完成个人实名认证）。
   - 在阿里云官网搜索或进入**「企业邮箱免费版」**开通入口（注意：主站默认推付费版，请找“免费版 / 免费体验 0 元开通”入口，下单确认 0 元且不要勾选任何付费附加包）。
   - 绑定你的域名（例如 `yourdomain.com`）。
   - **特别注意**：免费版通常要求在开通后 **7 天内完成域名 DNS 解析**，超时未解析可能会被系统自动回收名额。
2. **进入域管后台创建账号**：
   - 打开阿里云企业邮箱控制台（`alimail.console.aliyun.com`），首次进入需为管理员账号 `postmaster@yourdomain.com` 设置初始密码。
   - 登录阿里邮箱域管后台（`qiye.aliyun.com`，用 `postmaster@yourdomain.com` 登录）。
   - 进入 **组织与用户 → 员工账号管理 → 新建账号**：
     - **必填账号（给 MailCode 用）**：`ai@yourdomain.com`（建议设一个高强度网页密码并记好）；
     - **可选账号（给主人日常用）**：`me@yourdomain.com`（或 `hello@yourdomain.com`）。

### 路线 2：腾讯企业邮 / 企业微信邮箱免费版（微信原生提醒极顺手）

1. 访问企业微信官网（`work.weixin.qq.com`）注册一个免费组织（个人工作室/个人学习也可直接注册，无需营业执照）。
2. 登录企业微信管理后台 → **协作 → 邮件 → 域名管理 → 绑定已有域名**，输入 `yourdomain.com`。
3. 通讯录中新建或分配两个成员邮箱：`me@yourdomain.com` 与 `ai@yourdomain.com`。

---

## 四、配置域名 DNS 解析记录（最关键一步）

登录你的**域名 DNS 解析管理后台**（阿里云云解析 DNS / 腾讯云 DNSPod / Cloudflare 等），添加以下记录。

> **铁律提示**：不同时期开通的免费企业邮实例，后台分配的 MX/DKIM 主机名可能略有差异（例如阿里云旧实例可能是 `mxn.mxhichina.com`，新实例是 `mx1.qiye.aliyun.com`）。**请始终以你的邮箱域管后台「域名解析配置」页面展示的实际记录值为最高准绳**，下表为官方标准参考值。

### 4.1 阿里云企业邮箱标准 DNS 记录表

| 必要性 | 主机记录 (Host/Name) | 记录类型 (Type) | 优先级 (Priority) | 记录值 (Value) | 作用 |
| :---: | :--- | :---: | :---: | :--- | :--- |
| **必配** | `@` | `MX` | `5` | `mx1.qiye.aliyun.com` *(或后台指定的 `mxn.mxhichina.com`)* | 接收发往该域名的所有邮件 |
| **必配** | `@` | `MX` | `10` | `mx2.qiye.aliyun.com` *(或后台指定的 `mxw.mxhichina.com`)* | 备用收信服务器 |
| 推荐 | `@` | `MX` | `15` | `mx3.qiye.aliyun.com` *(若后台有列出则配)* | 第三收信服务器 |
| **必配** | `@` | `TXT` | - | `v=spf1 include:spf.qiye.aliyun.com -all` | SPF 防伪造，防止发信进垃圾箱 |
| 推荐 | `default._domainkey` *(以域管后台为准)* | `TXT` | - | `v=DKIM1; k=rsa; p=MIGfMA0G...` *(后台一键复制)* | DKIM 数字签名，大幅提高送达率 |
| 可选 | `_dmarc` | `TXT` | - | `v=DMARC1; p=none;` | 邮件安全策略声明 |
| 可选 | `mail` | `CNAME` | - | `qiye.aliyun.com` *(或 `mail.mxhichina.com`)* | 可直接用 `mail.yourdomain.com` 打开网页邮箱 |

> **快捷捷径**：如果你的域名和企业邮箱都在**同一个阿里云账号**下，阿里云企业邮箱控制台的「域名解析」页通常会提供一个 **【一键配置解析】** 按钮，点一下自动写入全部正确记录，省心 100%！

### 4.2 腾讯企业邮（企业微信邮箱）标准 DNS 记录表

| 必要性 | 主机记录 (Host/Name) | 记录类型 (Type) | 优先级 (Priority) | 记录值 (Value) | 作用 |
| :---: | :--- | :---: | :---: | :--- | :--- |
| **必配** | `@` | `MX` | `5` | `mxbiz1.qq.com` | 主收信服务器 |
| **必配** | `@` | `MX` | `10` | `mxbiz2.qq.com` | 备用收信服务器 |
| **必配** | `@` | `TXT` | - | `v=spf1 include:spf.mail.qq.com ~all` | SPF 发信认证 |
| 可选 | `_dmarc` | `TXT` | - | `v=DMARC1; p=none;` | DMARC 策略 |
| 可选 | `mail` | `CNAME` | - | `exmail.qq.com` | 自定义网页登录域名 |

### 4.3 三大常见 DNS 避坑点（踩中任何一个都会收不到信！）

1. **Cloudflare 橙色云朵陷阱**：如果你用 Cloudflare 托管 DNS，所有邮件相关的 `MX`、`CNAME`（如 `mail`/`imap`/`smtp`）记录，**Proxy 状态必须关掉（显示灰色云朵 `DNS only`）**！开启橙色代理会导致所有邮件协议彻底不通。
2. **根域名 `@` 的 CNAME 冲突**：RFC 标准规定主机记录 `@` 下不能同时存在 `CNAME` 和 `MX` 记录。如果 `@` 下面原来有一条 `CNAME`（比如某些停放页或旧建站记录），必须先删掉才能正常收信。
3. **SPF 记录只能有 1 条 + 旧 MX 必须删净**：同一域名下如果有多条 `v=spf1 ...` 的 TXT 记录会导致 SPF 整体失效（如有多个发信商，必须合并在同一条 TXT 中）；换邮箱服务商时务必删掉旧的 MX 记录。

### 4.4 交给智能体自动验证 DNS 是否生效

添加完记录等待 **5~15 分钟**后，让你的 AI 智能体直接在终端运行以下命令验证（把 `yourdomain.com` 换成你的真实域名）：

```bash
# 1. 验证 MX 记录（应只返回目标邮箱服务商的 MX 主机，且无旧残留）
dig +short MX yourdomain.com

# 2. 验证 SPF TXT 记录（应只包含 1 条 v=spf1 记录）
dig +short TXT yourdomain.com

# 3. 检查根域名是否存在冲突的 CNAME（正常应为空输出）
dig +short CNAME yourdomain.com

# 4. 验证 DKIM 记录（如已配置，把 selector 换成后台给的前缀，常见为 default）
dig +short TXT default._domainkey.yourdomain.com
```

> 看到 `MX` 和 `TXT` 返回结果与后台一致后，再回到邮箱域管后台点击 **「验证解析 / 刷新状态」**，状态变为 **「正常 / 已生效」** 即可进入下一步！

---

## 五、开启 IMAP/SMTP 并生成「三方客户端安全密码」（最关键避坑！）

> **90% 的 MailCode 首次登录报错（`535 Authentication failed`），都是因为直接填了网页登录密码，或者管理员后台未放行三方客户端！**

### 5.1 阿里云企业邮箱两步放行

#### 第 1 步：管理员后台确认放行（用 `postmaster@yourdomain.com` 登录域管后台）
1. 进入 **安全管理 → 账号安全策略 / 三方客户端访问策略**：确认**未勾选**「禁止使用三方客户端」，并允许 IMAP/SMTP 访问。
2. 进入 **组织与用户 → 员工账号管理 → 点开 `ai@yourdomain.com`**：确认该账号的 **IMAP / SMTP 服务开关处于开启状态**。

#### 第 2 步：为 `ai@yourdomain.com` 生成 16 位三方客户端安全密码
1. 打开网页版阿里邮箱（`qiye.aliyun.com`），用 **`ai@yourdomain.com`** 登录（如果首次登录提示改密/绑定手机，按提示完成即可）。
2. 点击右上角 **⚙️ 设置 → 查看更多设置**。
3. 左侧依次点击 **账户与安全 → 账户安全 → 三方客户端登录安全管理**。
4. 打开 **「三方客户端安全密码」** 开关 → 点击 **「生成新密码」**（备注可填 `MailCode`）→ 完成验证。
5. **立刻复制弹出的 16 位安全密码**（它只显示一次；如果不小心关掉了，再重新生成一个即可）。

*(如果主人自己也建了 `me@yourdomain.com` 并想在手机 Apple Mail / Foxmail 上登录，也按同样第 2 步为 `me@yourdomain.com` 单独生成一个 16 位安全密码。)*

### 5.2 腾讯企业邮两步放行
1. 管理员登录企业微信管理后台 → 协作 → 邮件 → 安全设置，确保开启了成员的 **IMAP / SMTP** 权限。
2. 用 `ai@yourdomain.com` 登录企业邮网页端 → **设置 → 邮箱绑定 / 客户端专用密码** → 开启「安全登录」并生成一个 **16 位客户端专用密码**，复制备用。

### 5.3 收发服务器参数终极核对表

| 邮箱服务商 | IMAP 主机 | IMAP 端口 (SSL) | SMTP 主机 | SMTP 端口 (SSL) | 登录用户名 | 登录密码 |
| :--- | :--- | :---: | :--- | :---: | :--- | :--- |
| **阿里云企业邮** | `imap.qiye.aliyun.com` *(旧版 `imap.mxhichina.com`)* | `993` | `smtp.qiye.aliyun.com` *(旧版 `smtp.mxhichina.com`)* | `465` | 完整邮箱 `ai@yourdomain.com` | **16 位三方客户端安全密码** |
| **腾讯企业邮** | `imap.exmail.qq.com` | `993` | `smtp.exmail.qq.com` | `465` | 完整邮箱 `ai@yourdomain.com` | **16 位客户端专用密码** |

---

## 六、接入 MailCode 与手机邮箱（完成最后一步闭环）

### 6.1 接入 MailCode（交给终端向导 2 分钟完成）
```bash
cd mailcode-starter-kit
python3 setup_config.py
```
- 第 1 步选 `1. 阿里云企业邮`（或 `3. 腾讯企业邮`）；
- 第 2 步填 `ai@yourdomain.com`，密码处粘贴刚才生成的 **16 位三方客户端安全密码**（向导会立刻实时测试 IMAP + SMTP 登录，双 ✅ 才会继续）；
- 第 3 步填你的主人邮箱白名单（如 `me@yourdomain.com`，也可以同时填你现有的 QQ/Gmail，逗号分隔）；
- 跑完后执行自检命令确认全部通过：
  ```bash
  python3 bridge.py --check
  ```

### 6.2 在手机上登录主人域名邮箱（可选）
如果你打算用 `me@yourdomain.com` 给 AI 发任务，在手机上只需配置一次：
- **iPhone 自带「邮件」App**：`设置 → App → 邮件 → 邮件账户 → 添加账户 → 其他 → 添加邮件账户` → 选择 **IMAP** → 填入完整邮箱、`imap.qiye.aliyun.com`（端口 993 / SSL）、`smtp.qiye.aliyun.com`（端口 465 / SSL），密码填 `me@yourdomain.com` 的 **16 位三方客户端安全密码**。
- **QQ 邮箱 App / 网易邮箱大师 / Foxmail**：添加账号 → 其他邮箱（IMAP）→ 填入相同参数即可。
- **最省事替代**：直接用你手机里**本来就已经登录好的 QQ 邮箱 / Gmail** 给 `ai@yourdomain.com` 发邮件即可，只要把它加在 `allowed_senders` 白名单里，体验完全一样！

---

## 七、零域名快速平替方案（不想买域名？5 分钟先跑起来）

如果暂时不想花时间买域名和配 DNS，按以下 3 步即可 5 分钟先体验完整 MailCode：

1. **新注册 1 个免费 QQ 邮箱（或 163 邮箱）**，专门作为 AI 机器人邮箱（例如 `my-ai-bot@qq.com`），绝不用于日常私人通信。
2. 登录该邮箱网页版：
   - **QQ 邮箱**：`设置 → 账号 → POP3/IMAP/SMTP/Exchange/CardDAV/CalDAV 服务` → 开启 **IMAP/SMTP 服务** → 短信验证获得 **16 位授权码**。
   - **网易 163 邮箱**：`设置 → POP3/SMTP/IMAP` → 开启 **IMAP/SMTP 服务** → 新增授权密码获得 **16 位授权码**（Starter Kit 的 `bridge.py` 已内置 163 `IMAP ID` 协议握手，防 `Unsafe Login`）。
3. 运行 `python3 setup_config.py`：选 `2. QQ 邮箱`（或 `4. 网易 163`），填新邮箱和 16 位授权码，白名单填你自己平时常用的邮箱即可！以后随时买了域名，重新跑一遍 `setup_config.py` 即可无缝切换，历史代码和玩法零改动。

---

## 八、高频报错速查表（智能体排错手册）

| 报错现象 | 90% 真实原因 | 解决动作 |
| :--- | :--- | :--- |
| `535 Authentication failed` / `LOGIN failed` | 填了网页登录密码而非 **16 位三方客户端安全密码**，或管理员后台未放行三方客户端 | 回到第五章：管理员开启 IMAP/SMTP 放行，并在 `ai@` 网页端重新生成 16 位客户端安全密码 |
| 发信给 `ai@yourdomain.com` 收到系统退信（User unknown / DNS error） | MX 记录还没生效、旧 MX 没删、或 Cloudflare 误开了橙色云朵代理 | 跑 `dig +short MX yourdomain.com` 检查；Cloudflare 关闭 Proxy 改为灰云 `DNS only` |
| `ai@` 能收信，但回复给 QQ/Gmail 时进垃圾箱 | 缺少 SPF 或 DKIM TXT 记录，或域名下存在多条冲突的 SPF 记录 | 跑 `dig +short TXT yourdomain.com` 检查是否仅有 1 条正确的 `v=spf1 ...` 记录，并补配 DKIM |
| 网易 163 报 `SELECT Unsafe Login` | 163 强制校验 `IMAP ID` 扩展命令 | 直接使用本 Starter Kit 的 `bridge.py`（已内置自动发送 `IMAP ID` 握手） |
| `Connection timed out` / 端口连不上 | 服务器防火墙拦截 993/465，或误填了旧主机名 | 测试 `nc -vz imap.qiye.aliyun.com 993` 与 `465`；核对控制台实际主机名 |
| 发邮件后机器人完全没日志动静 | 发件人邮箱未加入 `allowed_senders` 白名单，或邮件被判进垃圾箱/被其他客户端提前标已读 | 检查日志是否有 `Ignored unauthorized sender`；确认没有其他客户端同时登录着 `ai@` 邮箱把未读信抢先标成已读 |
