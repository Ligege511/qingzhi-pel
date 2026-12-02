# PEL 选手档案 · 时间线

一个纯静态的时间线页面：把选手在社交媒体、直播、赛事、采访上的内容按时间倒序归档，每条都带源链接。

无需服务器、无需框架，双击 `index.html` 就能看；也能直接传到 GitHub Pages / Vercel / Cloudflare Pages 变成公开网站。

## 目录结构

```
数据库/
├─ index.html              页面骨架
├─ publish.cmd             ★ 双击即可发布（内部调用 publish.ps1）
├─ publish.ps1             发布逻辑：生成 + 提交 + 推送
├─ README.md               本文件
│
├─ assets/
│  ├─ style.css            设计令牌 + 布局（北欧极简 · 纯中性单色）
│  ├─ design.md            风格规格来源
│  ├─ app.js               渲染、筛选、搜索、URL 状态
│  ├─ og.png               社交分享图（1200×630，勿手改）
│  ├─ fonts.css            由脚本生成的 @font-face（勿手改）
│  └─ fonts/               自托管 woff2 子集（6 个，随记录字数增长）
│
├─ data/
│  ├─ player.json          选手信息（页头显示）
│  ├─ records.csv          ★ 平时只需要改这个文件
│  └─ records.js           由脚本生成，页面实际读取它（勿手改）
│
├─ tools/
│  ├─ 【数据管线】
│  ├─ csv_to_records.py    CSV → records.js，校验 + 顺带重建字体
│  ├─ weibo_import.py      按微博 UID 批量抓取，追加进 records.csv
│  ├─ build_fonts.py       字体子集化到页面实际用到的字符（3 字重 × 2 家族）
│  ├─ make_og.py           生成社交分享图
│  ├─ stamp_assets.py      部署前给资源引用加内容指纹（CI 调用）
│  ├─ 【验证】             以下 5 个都不会改动业务代码
│  ├─ check_ui.py          三档宽度的视觉与结构回归
│  ├─ check_interactions.py 交互回归（筛选/搜索/URL/键盘/空状态）
│  ├─ check_hotareas.py    触控热区是否 >= 44px
│  ├─ check_mobile.py      5 种真机视口打线上地址
│  └─ audit_design.py      设计规范审计（字重/字号/圆角/色板/阴影）
│
├─ .github/workflows/
│  └─ deploy.yml           推送 main 后自动构建并发布到 GitHub Pages
├─ .gitattributes          换行规范（源码 LF，*.cmd CRLF，CSV 二进制）
├─ .gitignore              忽略字体缓存、截图、崩溃日志
└─ 数据库.code-workspace   VS Code 工作区
```

运行时产生的目录（已在 `.gitignore` 中，不纳入版本管理）：

| 路径 | 作用 | 可删？ |
| --- | --- | --- |
| `.fontcache/` | 字体源文件缓存（约 18 MB） | 可删，但下次重建字体需联网 |
| `assets/fonts/.charset` | 字体子集指纹 | 可删，会导致下次重建 |
| `tools/_shots/` | 验证脚本的截图产物 | 随便删 |

## 界面规范

风格：**北欧极简（Hygge Minimal）· 纯中性单色** —— 浅灰画布、中性灰阶、发丝线、极慢过渡。
规格来源见 `assets/design.md`。改样式时沿用 `assets/style.css` 顶部的令牌，不要在组件里写死数值。

| 项目 | 取值 |
| --- | --- |
| 画布 | `--color-canvas` `#f5f5f7`（中性浅灰，通道极差仅 2） |
| 深一级 | `--color-ink` `#1d1d1f` —— 标题、激活态、链接、焦点环 |
| 正文 | `--color-body` `#3d3d3d` —— 正文与条目标题 |
| 次级 | `--color-muted` `#6e6e73` —— 标签、元信息、日期（对画布 4.66:1 ✓AA） |
| 装饰 | `--color-faint` `#86868b` —— 仅用于非成句的装饰元素 |
| 卡片 | `--color-card` `#ffffff` |
| 描边 | `--line-30/40/80` = `rgba(0,0,0, .06/.09/.16)`，仅 1px |
| 栅格 | 375 → 4 栏，768 → 8 栏，1024+ → 12 栏；`--page-max-width` 1040px |
| 间距 | 8 / 16 / 24 / 40 / 56 / 80 / 120 / 160（`--spacing-*`） |
| 字号 | 12 / 14 / 16 / 20 / 26 / 34 / 48；**字重仅 200 / 300 / 400** |
| 字体 | Inter + Noto Sans SC，单一无衬线家族；**自托管**，不请求任何外部域名 |
| 圆角 | 统一 2px（`--radius`），近乎直角 |
| 动效 | 700ms `ease-in-out`（`--t` + `--ease`），hover 只改描边与明度，不位移不弹跳 |
| 阴影 | 全站无阴影，靠 1px 描边与留白分区 |

**全站无彩色。** 层次只由明度、字重与留白承担 —— 状态变化靠「同色系变深」表达，不用色相切换。
`tools/audit_design.py` 会断言所有文字色的 RGB 通道极差 ≤ 8，出现任何色相偏移即报错。

### 与 design.md 的三处偏离（有意为之）

1. **h1 用 48px**，而 design.md 的 `--text-display` 是 34px。名字是本站唯一的主视觉焦点，34px 与统计数字的 20px 拉不开层级。移动端仍回落 34px。
2. **弃用 design.md 的彩色（木色 / 苔绿 / 沙 / 灰蓝）**。这四个色对画布分别只有 2.7 / 4.2 / 2.0 / 2.5 : 1，除苔绿外都达不到 WCAG AA。改为纯中性灰阶后，全部文字都在 4.66:1 以上。
3. **画布取 `#f5f5f7`**，描线用中性黑透明度而非 design.md 的暖调沙色。暖色线在冷灰底上会发浑；取值复刻了原设计的淡度（对比 1.14 / 1.22 / 1.45）。

### 触控热区

筛选 chip 视觉高度只有 29px、条目链接 27px，直接点击偏小。用透明 `::before` 把热区撑到 **44×44**（WCAG 2.5.5 AAA），**视觉与布局零影响**：

```css
.chip::before {
  content: "";
  position: absolute;
  left: 50%; top: 50%;
  width: 100%; min-width: 44px; height: 44px;
  transform: translate(-50%, -50%);
}
```

两点需要注意：

- 移动端 `.chips` 是 `overflow-x: auto` 的滚动容器，CSS 会把它算成 `overflow-y: auto`，热区的溢出**会被裁掉**。因此配了 `padding: 8px` + `margin: -8px`：盒子变大供热区伸展，占位与内容位置不变。
- 热区不能互相抢点击。chip 间距 24px、热区左右各溢出 ≤8px；`filter-line` 行距 16px、热区上下各溢出 7.5px，均不会重叠。

验证用 `python tools/check_hotareas.py` —— `getBoundingClientRect()` **不包含伪元素**，必须靠 `elementFromPoint` 逐像素向外探测才是真实热区。

### 字体自托管

`tools/build_fonts.py` 会把 Inter 与 Noto Sans SC 子集化到「页面实际出现的字符」，产出 6 个 woff2（3 字重 × 2 家族）与 `assets/fonts.css`。记录越多、用到的汉字越多，体积越大（652 条记录时约 580 KB）。

- `python tools/csv_to_records.py` 末尾会自动调用它，**新增记录后不需要单独操作**
- 若新增了生僻字而字体尚未重建，浏览器会回退到系统 CJK 字体（`PingFang SC` / `Microsoft YaHei`），不会显示方块
- 单独重建：`python tools/build_fonts.py`（依赖 `pip install fonttools brotli`）

### 自检脚本

```powershell
python tools/check_ui.py            # 三档宽度：横向溢出、首屏位置、计算样式、控制台报错
python tools/check_interactions.py  # 筛选叠加、搜索高亮、URL 深链、键盘、回到顶部、空状态
python tools/audit_design.py        # 字重/字号/圆角/过渡/阴影/色板 是否符合规范
python tools/check_hotareas.py      # chip / link-out 真实触控热区是否 >= 44px
python tools/check_mobile.py        # 5 种真机视口打线上地址（需先部署）
```

前三个依赖 `pip install playwright` + `python -m playwright install chromium`，产物截图在 `tools/_shots/`（已 gitignore）。

### 缓存与资源指纹

GitHub Pages 给 assets 返回 `Cache-Control: max-age=600`。若 CSS 文件名固定不变，手机会在最多 10 分钟内继续用旧样式。

因此部署时 `tools/stamp_assets.py` 会给 `index.html` 的引用与 `fonts.css` 内的字体 URL 追加 `?v=<内容哈希>`：

```
assets/style.css?v=d3a8682c
fonts/inter-200.woff2?v=5418946f
```

文件内容一变 URL 就变，缓存自动失效，**不需要手动改版本号**。该脚本只在 CI 对 `_site` 执行，本地 `index.html` 保持干净（`file://` 下带 `?v=` 反而会 404）。

## 日常使用（3 步）

1. 用 Excel / WPS / 飞书表格打开 `data/records.csv`，加一行记录。
2. 保存为 CSV（推荐「CSV UTF-8」；GBK 也能读，但脚本会提示建议转成 UTF-8）。
3. 在项目目录运行：

   ```powershell
   .\publish.ps1 "本次改了什么"
   ```

   想先看效果不发布，用 `.\publish.ps1 -Preview`，然后双击 `index.html`。
   只重建数据不顺带发布：`python tools/csv_to_records.py`（脚本会打印条数、时间范围、`type` 填错之类的警告，并顺带重建字体子集）。

## 交互

- **搜索**：匹配标题、赛事、平台、类型；命中处会高亮（`<mark>`）。按 `/` 可聚焦搜索框
- **筛选**：类型 × 平台可叠加，例如「抖音 + 直播」= 全部开播场次
- **可分享链接**：筛选与视图会写进地址栏，例如
  `index.html#?type=直播&platform=抖音&q=春季`，复制即可还原同一视图
- **年份导航**：1024+ 为左侧粘性栏（随滚动高亮当前年份并显示条数），小屏为顶部横排
- **键盘**：Tab 到「时间线 / 赛事」后可用 ← → Home End 切换视图
- **回到顶部**：滚动超过 480px 后右下角出现

## 两个视图

- **时间线**：全部记录按年 → 月倒序排列，左侧时间轴，可按**类型**（赛事/直播/社媒发布/采访/活动/其他）和**平台**（抖音/小红书/微博/PEL 官方…）筛选，支持关键词搜索。
- **赛事**：只列 `type=赛事` 的记录，按 `event`（赛事名称）分组。顶部是赛事索引（点一下跳到对应赛事），每个赛事卡片显示起止日期、记录场次，卡片内按时间倒序列出各阶段及链接。**不做任何数据统计**。

缺 `event` 的赛事记录会归到「未归类赛事」，转换脚本会给出提示。

## 字段说明

当前表格只保留 8 列（2026-12-02 精简版）：

| 列           | 必填         | 说明                                                                                              |
| ------------ | ------------ | ------------------------------------------------------------------------------------------------- |
| `id`       | 否           | 记录编号，留空则自动生成。用于页面内 `#锚点` 直达                                               |
| `date`     | **是** | 日期，`YYYY-MM-DD`；只知道月份可写 `YYYY-MM`                                                  |
| `type`     | **是** | `赛事` / `直播` / `社媒发布` / `采访` / `活动` / `其他`（写错会按「其他」处理并提示） |
| `platform` | 否           | 平台或来源。**抖音 / 小红书 / 微博** 为社媒平台，`PEL 官方` 为赛事情报来源                |
| `event`    | 否           | 赛事名称，如 `PEL 2024 春季赛`；**赛事视图按这一列分组**，赛事记录建议都填                |
| `title`    | **是** | 标题，一句话说清这条是什么（赛事记录里通常就是阶段名）                                            |
| `url`      | 否           | 主链接 → 卡片上的「查看源内容」按钮                                                              |
| `links`    | 否           | 附加链接，格式 `名称::URL;名称::URL`，例如 `直播回放::https://...;精彩剪辑::https://...`      |

> 含逗号、分号的内容，在 Excel 里正常写在单元格内即可，导出 CSV 时会被自动加引号。

**关于抖音**：短视频记 `type=社媒发布`、直播记 `type=直播`，`platform` 一律写 `抖音`，靠类型区分即可（筛「抖音 + 直播」就是全部直播场次）。
`抖音直播`、`抖音短视频`、`新浪微博`、`bilibili`、`哔哩哔哩`、`红薯` 等写法会被脚本自动归并成标准值并打印提示。

**已移除的可选列**（需要时可随时加回，脚本会自动识别）：
`summary` 摘要、`result` 成绩文字、`event_rank` 赛事名次（冠军徽章）、`tags` 标签、`importance` 重要度（里程碑高亮）、`thumbnail` 缩略图。

`data/player.json` 里改选手名、战队、位置、简介和头像（`avatar` 填图片 URL，留空则用名字首字）。

## 批量导入微博（按 UID）

微博对裸 HTTP 请求返回 432，且**第 2 页起只对登录用户开放**。所以脚本用 Playwright 驱动真实 Chromium，并需要一次登录。

### 推荐：扫码登录（一次即可）

```powershell
$env:PYTHONIOENCODING = "utf-8"

# 1. 弹出浏览器 → 扫码登录 → 自动继续抓取
python tools/weibo_import.py --uid 7476539366 --login

# 2. 之后就是增量更新，登录态已保存在 .weibo_profile/
python tools/weibo_import.py --uid 7476539366 --dry-run   # 先看会写什么
python tools/weibo_import.py --uid 7476539366             # 写入 data/records.csv

# 3. 照常发布
.\publish.ps1 "补充微博历史"
```

登录态存在 `.weibo_profile/`（浏览器配置目录，已 gitignore），登录成功后同时把 Cookie 备份到 `.weibo_cookie`。
登录过期时脚本会提示，重新跑一次 `--login` 即可。

### 备选：手动提供 Cookie

```powershell
$env:WEIBO_COOKIE = "SUB=...; _T_WM=...; XSRF-TOKEN=..."
#   或写进项目根目录 .weibo_cookie（已 gitignore）
#   或 --cookie "..."
```

Cookie 必须是**登录后**的（`https://m.weibo.cn/api/config` 里 `login` 为 `true`），访客 Cookie 只能拿到第 1 页。

| 参数 | 作用 |
| --- | --- |
| `--uid` | 必填，纯数字 UID |
| `--login [秒]` | 弹出浏览器扫码登录，默认最多等 300 秒 |
| `--since` / `--until` | 按日期截取 |
| `--limit` / `--max-pages` | 限制新增条数 / 翻页数 |
| `--default-type` | 强制 `type`，默认按正文自动判断（含「直播回放」「直播间」→ 直播） |
| `--refresh` | 忽略缓存全量重抓 |
| `--headed` | 抓取时也显示浏览器窗口 |
| `--csv` | 写入其他 CSV（默认 `data/records.csv`） |

行为说明：

- 以 `wb-<mid>` 作为 `id`、微博 URL 作为去重键，**重复运行不会产生重复行**；
- 占位用的 `SAMPLE-xxx` 行若与抓到的微博是同一篇，会被真实数据就地覆盖；
- 抓取结果缓存在 `.weibo_cache/<uid>.jsonl`，之后的运行只补新微博；
- 正文压成一行、截断到 60 字作为 `title`，纯图片/视频微博记为 `[图片微博] / [视频微博] + 日期`；
- 转发微博把原微博写进 `links`（`原微博::…`），视频微博附 `原视频::…`；
- 只能拿到公开微博；约 10 条/页，页间随机停 1.2–3 秒。

依赖：`pip install playwright` + `python -m playwright install chromium`（项目自检脚本也用）。

## 本地预览

- 直接双击 `index.html`（`records.js` 是普通 `<script>`，`file://` 下可用）；
- 或起个本地服务：`python -m http.server 8000`，然后访问 [http://localhost:8000](http://localhost:8000)。

## 部署成公开网站

仓库已配好 GitHub Actions：**推送到 `main` 就自动构建并发布**，不需要手动上传文件。

### 首次发布（只做一次）

1. 在 GitHub 上新建空仓库 `qingzhi-pel`（**不要**勾选 README / .gitignore / license）；
2. 本地仓库和远程地址已经配好了，直接发布：

   ```powershell
   .\publish.ps1 "首次发布"
   ```
3. 首次推送会弹出浏览器，登录 GitHub 授权即可（凭据由 Git Credential Manager 保存）；
4. 等约 40 秒，访问 `https://ligege511.github.io/qingzhi-pel/`。

> Pages 由工作流里的 `configure-pages` + `enablement: true` **自动启用**，不需要去 Settings 里手动开。

> 提交身份目前设为 `Ligege511 <Ligege511@users.noreply.github.com>`。想让它和你的 GitHub 账号关联，去 Settings → Emails 复制你专属的 noreply 地址，然后
> `git config --global user.email "那个地址"`。

### 日常发布

```powershell
.\publish.ps1                        # 提交信息自动生成
.\publish.ps1 "补充 12 月微博动态"    # 自定义提交信息
.\publish.ps1 -Preview               # 只本地重建，不提交
```

也可以直接**双击 `publish.cmd`**（等价于不带参数运行，失败时会停住让你看报错）。

脚本会依次：检查环境 → 跑 `csv_to_records.py` → `git add/commit` → `git push` → 打印线上地址。
**转换失败时会直接中止，不会提交坏数据。**

### 其他托管

| 方式                                | 做法                                                             |
| ----------------------------------- | ---------------------------------------------------------------- |
| Vercel / Netlify / Cloudflare Pages | 把 `index.html` + `assets/` + `data/` 拖进去，无需构建命令 |
| 国内访问                            | GitHub Pages 较慢时可换 Gitee Pages 或自有服务器                 |

`index.html` 是纯静态的，任何静态托管都能直接用。构建时只发布 `index.html`、`assets/`、`data/records.js`、`data/player.json`，`tools/` 和 CSV 不会暴露到线上。

## 配合在线表格录入（推荐工作流）

先在飞书多维表格 / Notion / Airtable / 腾讯文档里建一张表，字段与上面一致（列名保持一致最省事），平时手机随手录；整理时导出为 CSV：

1. 表格里「导出 → CSV」；
2. 把导出文件覆盖 `data/records.csv`（先在 Excel 里确认列名与上表一致，`date` 格式为 `YYYY-MM-DD`）；
3. 运行 `.\publish.ps1 "更新记录"` —— 生成、提交、推送、发布一次完成。

这样：**录入在云端表格，展示在静态站，数据在 Git 里留版本**。

## 分享给别人

站点是公开的，**直接把链接发出去就行**，对方点开即可浏览，无需登录、无需安装任何东西：

```
https://ligege511.github.io/qingzhi-pel/
```

还可以分享**带筛选状态的链接**（复制浏览器地址栏即可，改动筛选和搜索时地址会自动更新）：

| 想要的视图 | 链接 |
| --- | --- |
| 只看赛事 | `…/qingzhi-pel/#?type=赛事` |
| 只看抖音直播 | `…/qingzhi-pel/#?type=直播&platform=抖音` |
| 「赛事」视图 | `…/qingzhi-pel/#?view=results` |
| 搜索关键词 | `…/qingzhi-pel/#?q=总决赛` |

分享到微信 / QQ / 微博时会自动带出标题、简介和缩略图（`assets/og.png`）。
**注意**：微信有缓存，改动分享信息后旧链接可能仍显示旧卡片，加个 `?v=2` 之类的参数即可刷新。

## 小技巧

- 按 `/` 聚焦搜索框；搜索会匹配标题、平台、赛事名。
- 年份按钮可直接跳到对应年份区块。
- 想新增类型：在 `assets/app.js` 的 `TYPE_ORDER` 里加词、在 `style.css` 里加配色类，并在 `tools/csv_to_records.py` 的 `TYPES` 里同步。
- 改了选手名或简介后，运行 `python tools/make_og.py` 重新生成分享图（需要 `pip install fonttools brotli Pillow`）。
