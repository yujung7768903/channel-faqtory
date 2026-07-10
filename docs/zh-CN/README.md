**语言:** [한국어](../../README.md) | [English](../en-US/README.md) | [日本語](../ja-JP/README.md) | 简体中文 | [ภาษาไทย](../th-TH/README.md)

# channel-faqtory

一个 Claude Code / Codex 通用插件,只需一个 FAQ 相关的 URL,即可自动生成用于 Channel Talk(频道说)FAQ 批量注册的 Excel 文件。

## 功能一览

| 技能 | 生成内容 |
|---|---|
| `faqtory` | FAQ 页面 URL → Channel Talk FAQ 批量注册 Excel |
| `faqtory-audio` | 客服通话录音 zip → Channel Talk FAQ 批量注册 Excel |
| `faqtory-docs` | 客服手册图片/PDF(文件夹或 zip) → Channel Talk FAQ 批量注册 Excel |
| `channel-campaign` | 自然语言请求 → Channel Talk 营销活动方案(Markdown) |
| `channel-workflow` | 自然语言场景描述 → Channel Talk 客服自动化工作流方案(Markdown) |
| `channel-develop` | 自动化 Channel Talk 组件安装/接入 + 编写 Open API 接入代码 |

## 安装

### 环境要求

```bash
python3 -m pip install -r src/requirements.txt
python3 -m playwright install chromium
```

仅 `channel-develop` 需要:

```bash
node -v
```

没有的话请按系统安装:

| 系统 | 安装命令 |
|---|---|
| macOS (Homebrew) | `brew install node` |
| Windows (winget) | `winget install OpenJS.NodeJS.LTS` |
| Linux (Debian/Ubuntu, apt) | `sudo apt install nodejs npm` |
| 其他 | 从 [nodejs.org](https://nodejs.org) 下载安装包 |

### 从市场安装

**Claude Code**

```shell
/plugin marketplace add yujung7768903/channel-faqtory
/plugin install channel-faqtory@channel-faqtory
```

更新:
```shell
claude plugin marketplace update
```

卸载:
```shell
/plugin uninstall channel-faqtory@channel-faqtory
```

**Codex**

```shell
codex plugin marketplace add https://github.com/yujung7768903/channel-faqtory --ref main
codex plugin add channel-faqtory@channel-faqtory
```

更新:
```shell
codex plugin marketplace upgrade channel-faqtory
```

移除:
```shell
codex plugin remove channel-faqtory@channel-faqtory
```

> GitHub main 上有新提交也不会自动更新本地版本 —— 市场机制是拉取式(pull)的,需要手动执行上面的更新命令才能获取最新版本。

### 直接下载代码在本地运行

```shell
git clone https://github.com/yujung7768903/channel-faqtory.git
cd channel-faqtory
python3 -m pip install -r src/requirements.txt
python3 -m playwright install chromium
```

```shell
# Claude Code
/plugin marketplace add /path/to/channel-faqtory
/plugin install channel-faqtory@channel-faqtory

# Codex
codex plugin marketplace add /path/to/channel-faqtory
codex plugin add channel-faqtory@channel-faqtory
```

安装完成后无需额外配置路径,直接按下面的方式提出请求即可。

## 使用方法

### 生成 FAQ Excel (`faqtory`)

安装插件后,只需一个 FAQ 页面 URL 即可生成 Channel Talk FAQ 批量注册 Excel。Codex 使用相同的 `src/skills/faqtory` 技能。

| 场景 | 请求示例 |
|---|---|
| Claude Code 斜杠命令 | `/faqtory <url>` |
| 自然语言请求(Claude Code / Codex 通用) | "用这个 URL 生成 Channel Talk FAQ Excel: `<url>`" |

### 从通话录音提取 FAQ (`faqtory-audio`)

也可以用客服通话录音打包的 zip 文件生成 FAQ Excel。转录在本地完成,没有 API 调用费用或次数限制。

| 场景 | 请求示例 |
|---|---|
| 默认(未指定目标时间 —— 处理前会询问一次,默认 30 分钟) | "用这个 zip 文件生成 Channel Talk FAQ Excel: `<zip 路径>`" |
| 提前指定目标处理时间(10/20/30 分钟) | "用这个 zip 生成 FAQ Excel,10 分钟内处理完: `<zip 路径>`" |

超出目标时间的通话将被跳过而不处理,如需全部处理,请用更长的时间重新请求。处理时间与通话时长和 CPU 性能成正比,如需更高精度的模型,可用 `--model-size medium` 等参数覆盖。

### 从手册文档提取 FAQ (`faqtory-docs`)

也可以用拍摄或扫描的客服手册图片或 PDF(文件夹或 zip 路径)生成 FAQ Excel。不使用 OCR,而是通过 Read 工具直接以视觉方式读取图片/PDF 来提取内容。

| 场景 | 请求示例 |
|---|---|
| 默认请求 | "用这个文件夹生成 Channel Talk FAQ Excel: `<文件夹或 zip 路径>`" |

开始提取前,会询问一次"是否要将读取内容保存为文本文件,并记录每条 FAQ 参考的文档来源"(默认:否,直接继续)。

### 生成营销活动方案 (`channel-campaign`)

只需一句自然语言请求,即可生成 Channel Talk 营销活动方案。该技能不会实际创建或发送活动,只生成可直接粘贴到 Channel Talk 编辑器中的 Markdown 方案文档(`output/campaign-plan/`)。

| 场景 | 请求示例 |
|---|---|
| 复访活动 | "给最近 30 天访问 3 次以上但未购买的客户做一个复访活动" |

由于 Channel Talk 的营销活动没有像 FAQ Excel 那样的官方批量导入格式,该技能仅完成到文档生成为止,实际的活动创建/发送需要由人工在 Channel Talk 编辑器中进行。

### 生成工作流设计方案 (`channel-workflow`)

只需一句自然语言场景描述,即可生成 Channel Talk 工作流(客服自动化:触发条件·过滤·分步操作·分支)方案。与专注于出站营销活动的 `channel-campaign` 不同,该技能专用于入站客服机器人/自动化场景。不会实际创建工作流,只生成 Markdown 方案文档(`output/workflow-plan/`)。

| 场景 | 请求示例 |
|---|---|
| 基本场景请求 | "管理医院的诊疗预约和咨询" |
| 同时提供参考网站 URL | "为某某宠物医院做咨询自动化,参考 https://oo-vet.com" |

电话(IVR)触发和模块化工作流不在支持范围内。

### Channel Talk 安装自动化 & Open API 开发支持 (`channel-develop`)

借助 Channel Talk 官方提供的安装用 MCP 服务器(`channel-talk-integration`),该技能可以代为完成组件安装、事件接入、会员信息接入(A),也可以编写使用 Channel Talk Open API(`https://api.channel.io`,文档:[api-doc.channel.works](https://api-doc.channel.works))的接入代码(B)。与生成 FAQ Excel 不同,该技能会直接修改项目代码。

| 场景 | 请求示例 |
|---|---|
| A. 安装组件 | "帮我安装 Channel Talk" |
| A. 事件接入 | "帮我接入事件" |
| A. 会员信息接入 | "帮我接入会员信息" |
| B. 编写 Open API 接入代码 | "写一段获取用户对话列表的代码" |
| B. 编写 Open API 接入代码 | "写一个注册 webhook 的脚本" |

MCP 服务器已捆绑在仓库的 `src/.mcp.json`(插件根目录中为 `.mcp.json`) 中,安装/启用插件后会自动启动,首次使用需要批准一次 MCP 服务器连接。场景 B 的代码会参考对应的 OpenAPI 规范,包含认证(`x-access-key`/`x-access-secret`)、版本请求头(`Channel-Version`)、速率限制处理。

## 了解更多

内部实现细节(爬取流程、子代理并行处理、问题生成规则)、市场发布流程以及已知限制,记录在 [`docs/DEVELOPMENT.md`](../DEVELOPMENT.md)(仅提供韩文版)中。
