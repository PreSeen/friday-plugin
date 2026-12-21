# Friday plugin

Friday plugin for WorkBuddy, Doubao and Qwen Work (千问办公). It connects your agent to the Friday MCP for China, `https://friday-rsi-cn.stardust-ai.com/mcp`, and adds four skills that tell the agent when to use it: `recall`, `remember`, `document` and `workflow`. Doubao and Qwen Work install skills outside a plugin namespace, so there they are named `friday-recall`, `friday-remember`, `friday-document` and `friday-workflow`.

适用于 WorkBuddy、豆包和千问办公的 Friday 插件：通过国内 Friday MCP 召回和保存长期上下文、上传文档、复用 Recipe。需要 Friday 账号。

## Install / 安装

| Platform | Package | How |
| --- | --- | --- |
| WorkBuddy | `plugins/workbuddy/friday` | `codebuddy plugin marketplace add PreSeen/friday-plugin`, then `codebuddy plugin install friday@friday-plugin` |
| Doubao | `plugins/doubao/friday` | upload with the Doubao Dev CLI or the developer backend |
| Qwen Work | `plugins/qwenwork/friday` | upload `connector/` and each skill as separate zips in the developer backend |

Sign-in uses OAuth. The China gateway must serve OAuth discovery with dynamic client registration, and each platform's callback URL must be on the redirect allow-list, before these packages can be used or submitted.

## Build

The packages are generated; edit `source/brand.json` (brand, URLs, Chinese text) and not the files under `plugins/`. The skills are not stored here: `scripts/build.py` fetches them from [PreSeen/cosens-plugin](https://github.com/PreSeen/cosens-plugin) at the commit in `source/skills.lock` and rebrands them.

```bash
python3 scripts/build.py              # regenerate plugins/ and the marketplace
python3 scripts/build.py --check      # fail if committed files are stale
python3 scripts/build.py --zip        # also write the upload archives to dist/
python3 scripts/build.py --update-skills   # move the pin to the current upstream main
python3 -m unittest discover -s tests
```

## License

Apache-2.0.
