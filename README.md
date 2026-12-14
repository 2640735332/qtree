# qtree

**qtree（问题树）** 是一套用于系统性拆解问题的树形格式，以及配套的 Claude Code Skill、量化检查脚本和离线交互查看器。

它把一个大问题逐层拆成可回答的小问题，直到每个叶子父问题都能用三句话回答清楚：**是什么、什么时候遇到、怎么处理**。

![qtree 示例：周末露营准备](examples/sample-qtree.png)

> 示例：周末露营准备。顶部同时展示统计与查看操作；截图按 5 层显示，叶子答案折叠。

## 特性

- 严格的层级规则 R1–R16，减少歧义和重复
- 叶子固定为三元组：`是什么 / 什么时候遇到 / 怎么处理`
- 每层节点数不超过 `2^n`，引导逐层渐进查看
- 禁止连续单子节点、连续无兄弟节点
- 量化检查脚本，输出每层节点数、余量、违规项
- 单文件离线 HTML 查看器：搜索、按层折叠、缩放、适应屏幕
- HTML 内联全部依赖，可直接分享，断网也能打开
- 可直接作为 Claude Code 项目 Skill 使用

## 快速开始

环境要求：Python 3.10+。

```bash
# 1. 检查大纲是否符合硬性规则
python .claude/skills/qtree/scripts/check_qtree.py examples/sample-qtree.md --max-depth 12

# 2. 生成离线交互式 HTML
python .claude/skills/qtree/scripts/make_qtree.py examples/sample-qtree.md \
  -t "周末露营准备" -o examples/sample-qtree.html --template qtree --max-depth 12
```

仓库自带一个示例：[`examples/sample-qtree.md`](examples/sample-qtree.md) 与 [`examples/sample-qtree.html`](examples/sample-qtree.html)。

## 大纲格式

使用嵌套列表，每层缩进 2 个空格：

```markdown
- 根问题？
  - 子问题？
    - 叶子父问题？
      - ◆ 是什么：xx 是什么
      - ◆ 什么时候遇到：在什么场景出现
      - ◆ 怎么处理：具体怎么做
```

- 非叶节点必须是问题，以 `？` 结尾
- 叶子必须是答案，以 `◆ ` 开头
- 每个叶子父问题有且只有 3 个叶子，顺序固定

## 硬性规则

| 规则 | 内容 |
| --- | --- |
| R1 | 全树只有一个根，根能容纳所有子问题 |
| R2 | 非叶节点是问句；叶子是答案 |
| R3 | 一个问题只含一个主体，禁止用「、/和/与/或」并列 |
| R4 | 每个非叶问题独立、明确、无歧义 |
| R5 | 子节点数量不设上限 |
| R6 | 同父兄弟互不隶属 |
| R7 | 层级不越级，每个节点只有一个正确父节点 |
| R8 | 叶子父问题外行能看懂 |
| R9 | 问题必须可回答 |
| R10 | 生成的 HTML 默认全展开 |
| R11 | 每个叶子父节点恰好 3 个叶子：是什么 / 什么时候遇到 / 怎么处理 |
| R12 | 第 n 层节点数（含叶子）不超过 2^n |
| R13 | 单子承接层最小化，能合并就合并 |
| R14 | 禁止连续 3 代单子节点 |
| R15 | 禁止连续 3 代无兄弟非叶节点 |
| R16 | 禁止连续 2 代无兄弟非叶节点 |

完整说明见 [`.claude/skills/qtree/SKILL.md`](.claude/skills/qtree/SKILL.md)。

## 检查脚本

```bash
python .claude/skills/qtree/scripts/check_qtree.py <outline.md> [options]
```

| 选项 | 说明 |
| --- | --- |
| `--max-depth N` | 最大层级，默认 12 |
| `--html FILE` | 同时检查 HTML 是否默认全展开（R10） |
| `--json` | 输出机器可读 JSON 报告 |

退出码：`0` 表示硬性规则全部通过，`1` 表示有违规。

## 生成脚本

```bash
python .claude/skills/qtree/scripts/make_qtree.py <outline.md> [options]
```

| 选项 | 说明 |
| --- | --- |
| `-t, --title` | 页面标题 |
| `-o, --output` | 输出 HTML 路径，默认 `qtrees/qtree-<slug>.html` |
| `--template qtree\|simple` | 默认 `qtree` 交互查看器；`simple` 为简化页面 |
| `--expand N` | 初始展开层级，默认 `-1`（全展开） |
| `--max-depth N` | 最大层级，默认 12 |
| `--force` | 覆盖已存在的输出文件 |

生成的 HTML 会内联 `d3`、`markmap-lib`、`markmap-view`，不依赖网络，可直接分享和离线打开。

## 查看器

`qtree` 模板顶部同时展示信息与操作：

- 信息：标题、节点数、问题数、叶子数、深度、层数
- 操作：搜索、上一个/下一个匹配、按层折叠、适应屏幕、放大、缩小

URL 参数：

- `?level=3`：初始显示 3 层
- `?q=关键词`：打开后自动搜索并定位

## 作为 Claude Code Skill 使用

仓库中的 `.claude/skills/qtree/` 可直接作为项目级 Skill 使用。

在 Claude Code 中提出类似请求即可触发：

- “用 qtree 画出……”
- “按 qtree 规则检查这个大纲”
- “把这个导出成可分享的 qtree HTML”

Skill 会自动调用同一套脚本完成结构检查与 HTML 生成。

## 目录结构

```text
.
├── .claude/skills/qtree/
│   ├── SKILL.md
│   ├── assets/
│   │   ├── qtree-template.html
│   │   ├── qtree-simple-template.html
│   │   └── vendor/
│   │       ├── d3.min.js
│   │       ├── markmap-lib.iife.js
│   │       └── markmap-view.min.js
│   └── scripts/
│       ├── qtree_rules.py
│       ├── check_qtree.py
│       └── make_qtree.py
├── examples/
│   ├── sample-qtree.md
│   └── sample-qtree.html
├── LICENSE
├── THIRD_PARTY_NOTICES.md
└── README.md
```

## 许可证

本项目使用 [MIT License](LICENSE)。

HTML 查看器内联的第三方库（d3、markmap-lib、markmap-view）遵循各自许可证，详见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
