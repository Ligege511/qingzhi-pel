# PEL 选手档案 · 时间线

一个纯静态的时间线页面：把选手在社交媒体、直播、赛事、采访上的内容按时间倒序归档，每条都带源链接。

无需服务器、无需框架，双击 `index.html` 就能看；也能直接传到 GitHub Pages / Vercel / Cloudflare Pages 变成公开网站。

## 目录结构

```
数据库/
├─ index.html              页面骨架
├─ publish.cmd             ★ 双击即可发布（内部调用 publish.ps1）
├─ publish.ps1             发布逻辑：生成 + 提交 + 推送
├─ assets/
│  ├─ style.css            设计令牌 + 布局（浅色、发丝线、单一强调色）
│  ├─ app.js               渲染、筛选、搜索、URL 状态
│  ├─ fonts.css            由脚本生成的 @font-face（勿手改）
│  └─ fonts/               自托管 woff2 子集（共约 115 KB）
├─ data/
│  ├─ player.json          选手信息（页头显示）
│  ├─ records.csv          ★ 你平时只需要改这个文件
│  └─ records.js           由脚本生成，页面实际读取它（勿手改）
├─ tools/
│  ├─ csv_to_records.py    CSV → records.js 转换 + 校验 + 顺带重建字体
│  └─ build_fonts.py       把字体子集化到页面用到的字符
└─ .github/
   └─ workflows/deploy.yml 推送 main 后自动构建并发布到 GitHub Pages
```

## 界面规范

改样式时请沿用 `assets/style.css` 顶部的令牌，不要在组件里写死数值。

| 项目 | 取值                                                                                                                      |
| ---- | ------------------------------------------------------------------------------------------------------------------------- |
| 颜色 | `#111` 正文、`#666` 次要、`#F5F5F5` 面、`#FFF` 底、`#E5E5E5` 发丝线，强调色仅 `#334E68`（深灰蓝，对白 8.6:1） |
| 栅格 | 375 → 4 栏，768 → 8 栏，1024+ → 12 栏宽（`--shell` 1120px）；1024+ 内容区为「左侧 128px 年份粘性导航 + 右侧正文」    |
| 间距 | 8 / 16 / 24 / 32 / 48 / 64（`--s-1` … `--s-6`）                                                                      |
| 字号 | 40 / 28 / 20 / 16 / 14；字重仅 400 与 700                                                                                 |
| 字体 | Inter（西文）+ Noto Sans SC（中文），单一无衬线家族；**自托管**，不请求任何外部域名                                 |
| 圆角 | 统一 10px（`--r`）                                                                                                      |
| 动效 | 150ms `cubic-bezier(0, 0, .2, 1)`，无缩放与弹跳                                                                         |
| 阴影 | 仅浮层使用（`--shadow`），当前只有「回到顶部」按钮                                                                      |

修改 `--accent` 一处即可换掉全站强调色。

### 字体自托管

`tools/build_fonts.py` 会把 Inter 与 Noto Sans SC 子集化到「页面实际出现的字符」，产出 4 个 woff2（约 115 KB）与 `assets/fonts.css`。

- `python tools/csv_to_records.py` 末尾会自动调用它，**新增记录后不需要单独操作**
- 若新增了生僻字而字体尚未重建，浏览器会回退到系统 CJK 字体（`PingFang SC` / `Microsoft YaHei`），不会显示方块
- 单独重建：`python tools/build_fonts.py`（依赖 `pip install fonttools brotli`）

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
