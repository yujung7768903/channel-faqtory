**Language:** [한국어](../../README.md) | English | [日本語](../ja-JP/README.md) | [简体中文](../zh-CN/README.md) | [ภาษาไทย](../th-TH/README.md)

# channel-faqtory

A Claude Code / Codex plugin that turns a single FAQ URL into an Excel file ready for Channel Talk's bulk FAQ upload.

## Features at a Glance

| Skill | What it produces |
|---|---|
| `faqtory` | FAQ page URL → Channel Talk bulk FAQ upload Excel |
| `faqtory-audio` | Zip of customer call recordings → Channel Talk bulk FAQ upload Excel |
| `faqtory-docs` | Support-manual images/PDFs (folder or zip) → Channel Talk bulk FAQ upload Excel |
| `channel-campaign` | Natural-language request → Channel Talk marketing campaign plan (Markdown) |
| `channel-workflow` | Natural-language scenario → Channel Talk support-automation workflow plan (Markdown) |
| `channel-develop` | Automates Channel Talk widget install/integration + writes Open API integration code |

## Installation

### Requirements

```bash
python3 -m pip install -r src/requirements.txt
python3 -m playwright install chromium
```

For `channel-develop` only:

```bash
node -v
```

If missing, install it for your OS:

| OS | Install command |
|---|---|
| macOS (Homebrew) | `brew install node` |
| Windows (winget) | `winget install OpenJS.NodeJS.LTS` |
| Linux (Debian/Ubuntu, apt) | `sudo apt install nodejs npm` |
| Other | Download an installer from [nodejs.org](https://nodejs.org) |

### Install from the public GitHub marketplace (recommended)

**Claude Code**

```shell
/plugin marketplace add yujung7768903/channel-faqtory
/plugin install channel-faqtory@channel-faqtory
```

Update:
```shell
claude plugin marketplace update
```

Uninstall:
```shell
/plugin uninstall channel-faqtory@channel-faqtory
```

**Codex**

```shell
codex plugin marketplace add https://github.com/yujung7768903/channel-faqtory --ref main
codex plugin add channel-faqtory@channel-faqtory
```

This method does not use a Mac-local path such as `/Users/...`. Register it once in the terminal and the Codex app will use the same marketplace and installation state. Start a new thread in the Codex app after installation.

Update:
```shell
codex plugin marketplace upgrade channel-faqtory
```

Remove:
```shell
codex plugin remove channel-faqtory@channel-faqtory
```

> New commits on GitHub main don't refresh your local install automatically — marketplaces are pull-based, so run the update command above to get the latest version.

### Download the code and run it locally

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

Once installed, no extra path configuration is needed — just ask as shown below.

## Usage

### Generate a FAQ Excel (`faqtory`)

After installing the plugin, turn a single FAQ page URL into a Channel Talk bulk FAQ upload Excel. Codex uses the same `src/skills/faqtory` skill.

| Case | Example request |
|---|---|
| Claude Code slash command | `/faqtory <url>` |
| Natural-language request (Claude Code / Codex) | "Create a Channel Talk FAQ Excel from this URL: `<url>`" |

### Extract FAQs from call recordings (`faqtory-audio`)

You can also build a FAQ Excel from a zip of customer support call recordings. Transcription runs locally, so there's no API cost or rate limit.

| Case | Example request |
|---|---|
| Default (no target time — asked once before processing, defaults to 30 min) | "Create a Channel Talk FAQ Excel from this zip file: `<zip path>`" |
| Target processing time given upfront (10 / 20 / 30 min) | "Create a FAQ Excel from this zip, finish within 10 minutes: `<zip path>`" |

Calls that would exceed the target time are skipped rather than processed; ask again with a longer budget to cover the rest. Processing time scales with call length and CPU performance — override with `--model-size medium` etc. for a more accurate model.

### Extract FAQs from support-manual images/PDFs (`faqtory-docs`)

You can also build a FAQ Excel from photographed or scanned support-manual images or PDFs (a folder or a zip path). No OCR is used — images/PDFs are read directly and visually via the Read tool.

| Case | Example request |
|---|---|
| Default request | "Create a Channel Talk FAQ Excel from this folder: `<folder or zip path>`" |

Before extraction starts, you'll be asked once whether to keep the read text as files and record which document each FAQ came from (default: no, just proceed).

### Generate a campaign plan (`channel-campaign`)

Turns a single natural-language request into a Channel Talk marketing campaign plan. It does not create or send an actual campaign — it only produces a Markdown plan document (`output/campaign-plan/`) you can copy directly into the Channel Talk editor.

| Case | Example request |
|---|---|
| Re-engagement campaign | "Create a re-engagement campaign for customers who visited 3+ times in the last 30 days but haven't purchased" |

Channel Talk campaigns have no official bulk-import format like FAQ Excel, so this skill stops at document generation; a human still creates/sends the actual campaign in the Channel Talk editor.

### Generate a workflow plan (`channel-workflow`)

Turns a single natural-language scenario into a Channel Talk workflow plan (support automation: triggers, filtering, step-by-step actions, branching). Unlike `channel-campaign`, which is for outbound marketing campaigns, this skill is for inbound support-bot/automation scenarios only. It does not create an actual workflow — it only produces a Markdown plan document (`output/workflow-plan/`).

| Case | Example request |
|---|---|
| Basic scenario request | "Manage hospital appointment booking and consultations" |
| With a reference website URL | "Automate consultations for XYZ Animal Clinic, referencing https://xyz-vet.com" |

Phone (IVR) triggers and modular workflows are out of scope.

### Channel Talk install automation & Open API development support (`channel-develop`)

Using Channel Talk's official install MCP server (`channel-talk-integration`), this skill either handles widget install/event integration/member-info integration for you (A), or writes integration code using the Channel Talk Open API (`https://api.channel.io`, docs: [api-doc.channel.works](https://api-doc.channel.works)) (B). Unlike FAQ Excel generation, this directly modifies your project code.

| Case | Example request |
|---|---|
| A. Install the widget | "Install Channel Talk" |
| A. Event integration | "Set up event integration" |
| A. Member-info integration | "Set up member-info integration" |
| B. Write Open API integration code | "Write code to fetch the user chat list" |
| B. Write Open API integration code | "Write a script to register a webhook" |

The MCP server is bundled in repository `src/.mcp.json` (as `.mcp.json` inside the plugin root), so it starts automatically once the plugin is installed/enabled — a one-time MCP connection approval is required. Case B code follows the OpenAPI spec, including authentication (`x-access-key`/`x-access-secret`), the version header (`Channel-Version`), and rate limits.

## Learn More

Internal implementation details (crawling, parallel sub-agent processing, question-generation rules), marketplace publishing steps, and known limitations are documented in [`docs/DEVELOPMENT.md`](../DEVELOPMENT.md) (Korean only).
