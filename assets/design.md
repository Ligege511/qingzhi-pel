# 黑金 · Black Gold — 设计规范

> 暖炭画布、单一金色强调、金色发丝线：克制到只剩名字、信息和一条线。

**Theme:** dark

这套视觉只用两种材料：暖炭黑与金。UI 不使用装饰性渐变、没有光晕、没有多色叠加；唯一例外是真实照片上的可读性遮罩。层次由字号、留白、1px 金色发丝线和少量暖白文字承担。首屏把选手名放到最大，物料库回到安静、可长时间阅读的档案排版。

## Colors

| Name | Value | Token | Role |
|---|---|---|---|
| Charcoal | `#141312` | `--bg` | 页面画布 |
| Charcoal Soft | `#171513` | `--bg-soft` | 物料库分区 |
| Panel | `#1b1916` | `--panel` | 卡片 / 面板 |
| Panel Strong | `#221f1a` | `--panel-strong` | hover 面板 |
| Gold | `#c9a96a` | `--gold` | 主强调、链接、焦点、按钮 |
| Gold Bright | `#e2c78c` | `--gold-bright` | 选手名、按钮 hover |
| Gold Deep | `#a8874a` | `--gold-deep` | 深金色点缀 |
| Ink | `#f4f1ea` | `--ink` | 标题与主要文字 |
| Body | `#c7c2b8` | `--body` | 正文 |
| Muted | `#938d82` | `--muted` | 元信息、标签 |
| Faint | `#6b665d` | `--faint` | 装饰性弱信息 |
| Line | `rgba(201,169,106,.18)` | `--line` | 1px 发丝线 |
| Line Strong | `rgba(201,169,106,.36)` | `--line-2` | 卡片 / 激活边框 |

**UI 不使用装饰性渐变。** 所有强调色都是实色；层次只靠明度、字重、留白与 1px 线条。照片上的可读性遮罩允许使用渐变。

## Typography

### Inter + Noto Sans SC

全站单一无衬线家族，字重使用 200 / 300 / 400 / 500。500 只用于金色强调（导航、kicker、链接、激活筛选），正文继续 300 / 400。中文字体自托管，不请求外部域名；新增文案后重跑 `python tools/build_fonts.py`。

| Role | Weight | Size | Line Height | Letter Spacing |
|---|---|---|---|---|
| Hero name | 300 | `clamp(96px, 17vw, 230px)` | 0.9 | -0.03em |
| Section title | 200 | `clamp(34px, 5vw, 64px)` | 1.12 | -0.02em |
| Lead | 300 | `clamp(18px, 2.2vw, 25px)` | 1.7 | 0.01em |
| Body | 300 | 15–16px | 1.9 | 0.01em |
| Meta / label | 400 | 12px | 1.5 | 0.1–0.26em |
| Gold label / link | 500 | 12–13px | 1.5 | 0.1–0.26em |

01 关于 / 02 荣誉 / 03 物料库采用反常规层级：金色 kicker 放大到 `clamp(26px, 2.8vw, 40px)`，白色标题收到 `clamp(20px, 2.1vw, 30px)`，保证金色字号大于白色标题。荣誉行的金色结果 16px，也大于白色赛事名 14px。

## Spacing & Layout

- 页面最大宽度：`1200px`
- 容器左右留白：`clamp(20px, 5vw, 56px)`
- 区块上下间距：`clamp(88px, 12vw, 160px)`
- 卡片间距：`14–24px`
- 圆角：卡片 `18px`、小卡 `12px`、按钮 / 筛选 `999px`

## Components

### 主按钮

实色金 `--gold` 填充，黑字 `#0a0a0a`，胶囊圆角。hover 只把填充换成 `--gold-bright`，不加光晕、不位移。

### 幽灵按钮

透明底、1px `--line-2` 描边、暖白字。hover 时描边转金、底色出现极淡金色。

### 筛选 Chip

胶囊形，1px 发丝描边；`aria-pressed="true"` 时底色 `rgba(201,169,106,.12)`、文字转 Gold。

### 面板

实色 `--panel` + 1px `--line` + 18px 圆角，无阴影。hover 只提升到 `--panel-strong` 与 `--line-2`。

### 档案条目

三列：日期 / 标题与元信息 / 源链接。条目之间 1px 发丝线；hover 只出现一层极淡金色底，不做光效。

### 选手资料

关于区左栏内的 `dl`，行间 1px 发丝线；`dt` 12px muted，`dd` 14px 暖白并右对齐。只渲染有值的字段。

### 关于引言

右侧使用 `blockquote`，左侧 1px 金线，正文 18–22px、行高 1.8、暖白；不再使用大号 lede。

### 重要荣誉

独立区块，年份 / 赛事 / 结果三列；行间 1px 发丝线，结果用金色 500 字重。移动端结果换到第二行。

### 月份筛选

筛选区第三行是“月份”chip，`全部` + 数据中实际出现的 1–12 月；与类型、平台可叠加，状态写入 URL 的 `month` 参数。

## Motion

- 统一缓动：`cubic-bezier(.22,.61,.36,1)`
- 常规过渡：`600ms`
- 首屏入场：900ms，逐项延迟 60–380ms
- 无旋转、无漂移、无脉冲光效
- 所有动画在 `prefers-reduced-motion: reduce` 下关闭

## Imagery

- 首屏主视觉：`assets/hero-qingzhi.webp`，青稚 PEL 夺冠庆祝照，人物靠右，照片做 8px 虚化（移动端 6px），左侧用暖炭灰遮罩保证文字可读。
- 头像：`assets/avatar-qingzhi.webp`，44px 圆形，放在页头品牌位。
- 网页图标：`assets/favicon.png`，暖炭底 + 金边圆形头像，同时用作 Apple Touch Icon。
- 原图保留在 `assets/photos/` 作为源文件；页面只加载 WebP 派生图。
- 真实肖像的使用需取得本人或俱乐部许可，本次素材由站点维护者提供。

## Accessibility

- 正文与画布保持 7:1 以上对比度；次要与画布保持 4.5:1 以上。
- 所有交互热区不小于 44px。
- 键盘焦点使用 2px Gold 轮廓。
- 搜索数量通过 `aria-live="polite"` 播报。

## Do's and Don'ts

### Do

- 只用一个强调色：金
- 用大字号和留白建立层级
- 用 1px 金线分隔信息
- 保持暖炭画布与暖白文字

### Don't

- 不要使用装饰性渐变（照片遮罩除外）
- 不要加发光、霓虹或彩色光晕
- 不要堆叠第二种强调色
- 不要用重阴影模拟玻璃
- 不要使用未授权的真实肖像或赛事素材

## Quick Start

```css
:root {
  --bg: #141312;
  --bg-soft: #171513;
  --panel: #1b1916;
  --panel-strong: #221f1a;
  --line: rgba(201, 169, 106, 0.18);
  --line-2: rgba(201, 169, 106, 0.36);
  --ink: #f4f1ea;
  --body: #c7c2b8;
  --muted: #938d82;
  --faint: #6b665d;
  --gold: #c9a96a;
  --gold-bright: #e2c78c;
  --gold-deep: #a8874a;
  --accent: #c9a96a;
  --fw-medium: 500;
  --radius: 18px;
  --radius-sm: 12px;
  --radius-pill: 999px;
  --ease: cubic-bezier(0.22, 0.61, 0.36, 1);
  --t: 600ms;
}
```
