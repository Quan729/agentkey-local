# AgentKey Local

[English](README.md) · [安全边界](SECURITY.md) · [来源与依赖](PROVENANCE.md) · [MIT 开源许可证](LICENSE)

为每个 Windows 项目单独保存 API 密钥。桌面窗口管理服务、别名与默认项，命令行从已授权目录启动一个可信程序。加密库保存在当前 Windows 用户的本机资料目录。程序独立运行，无需 IDE、后台服务或外部模型 SDK。

**安全提示**　目录识别用于降低误用风险。同一 Windows 用户下的恶意程序仍可能读取密钥。只运行已审查的脚本、解释器及依赖。

## 安装

在 Windows 上准备带 Tk 和 SQLite 的 Python 3.11 或更高版本。在源码根目录用 PowerShell 创建专用环境。请使用未占用的目录，放在各项目之外。构建阶段可能下载 setuptools，日常运行仅需 Python 标准库与系统组件。

~~~powershell
$source = (Get-Location).Path
$envDir = Join-Path $env:LOCALAPPDATA 'AgentKeyEnv'
python -I -m venv $envDir
$python = Join-Path $envDir 'Scripts\python.exe'
$ak = Join-Path $envDir 'Scripts\agentkey.exe'
& $python -I -m pip install --no-deps .
& $ak gui
~~~

也可直接双击同一 Scripts 目录里的 `agentkey-desktop.exe` 打开无控制台窗口。界面标签根据 Windows 显示语言选择中文或英文，诊断信息为英文。

## 保存与点测

1. 点 **授权目录**，选择本机项目目录或 Git 主工作区。授权覆盖子目录及双向记录相符的 Git 工作树。未授权的嵌套仓库、目录不匹配或匹配多个项目时会拒绝启动。请勿授权包含无关项目的大目录。
2. 选择服务与协议，核对基址和可用模型。通用兼容网关需自行填写基址和模型。使用私有 CA 时选本机可信的 PEM 格式公开 CA 文件，不要选私钥。文件变动后须重新核实。
3. 在 **别名** 中输入简短名称，将 Key 粘贴到遮罩栏，点 **保存** 并核对目标。保存不联网。第一把自动成为默认项。点 **添加密钥** 可新增别名。选择已有记录可改名、换 Key、调整模型、设为默认或删除。删除默认项后不会自动换用另一把。切换服务、改址、换协议或换 CA 会清空尚未保存的 Key，改变请求目标或信任设置须重新输入密钥。
4. 点 **测试请求** 会显示已保存的目标、模型和提示词，确认后才在后台发送一次，**可能计费**。固定输入为 `Answer only OK.`，请求输出上限 64 个 token。成功时显示请求模型，失败时显示脱敏错误。切换条目或关闭窗口不能撤回已发请求，超时请先核对用量。

| 服务参数 | 默认基址 | 协议与自动追加的路径 | 子进程专用变量 |
|---|---|---|---|
| `openai` | `https://api.openai.com/v1` | `responses` → `/responses` 或 `chat` → `/chat/completions` | `OPENAI_API_KEY`、`OPENAI_BASE_URL` |
| `gemini` | `https://generativelanguage.googleapis.com` | `generate` → `/v1beta/models/{model}:generateContent` | `GEMINI_API_KEY`、`GOOGLE_GEMINI_BASE_URL` |
| `deepseek` | `https://api.deepseek.com` | `chat` → `/chat/completions` | `DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL` |
| `gateway` | 自行填写，包含网关要求的版本前缀 | `responses` 或 `chat`，路径与 OpenAI 相同 | `GATEWAY_API_KEY`、`GATEWAY_BASE_URL` |

内置客户端对 Gemini 使用 `x-goog-api-key`，其他服务使用 Bearer。Responses 支持流式事件和完整 JSON，聊天与 Gemini 使用非流式调用。客户端校验证书链和主机名，不跟随重定向、不自动重试、不跨服务回退。仅允许回环 IP 使用明文 HTTP 进行本机测试。

## 项目启动器

保留上面设置的 PowerShell 变量，进入已授权项目目录。下面假设已保存网关别名 `main`，请按实际情况替换。省略 `--alias main` 就使用当前项目和服务的默认项。双横线后必须提供可信本机可执行文件的完整路径及其参数。

~~~powershell
& $ak where
& $ak list gateway
& $ak run gateway --alias main -- $python -I (Join-Path $source 'examples\selection.py')
~~~

最后一行只检查选中项，不打印密钥或发起网络请求。核实发送目标、权限、预算后，可单独运行下面的示例。它会发送一次可能计费的短请求。

~~~powershell
& $ak run gateway --alias main -- $python -I (Join-Path $source 'examples\request.py') --send
~~~

在通过 `agentkey run` 启动的 Python 程序中，使用 `from agentkey.client import complete` 和 `answer = complete(prompt, max_tokens=256)` 处理已授权的文本。除表中的变量外，子进程还会收到 `AGENTKEY_SERVICE`、`AGENTKEY_PROTOCOL` 和 `AGENTKEY_MODEL`。选择 CA 时另有 `AGENTKEY_CA_FILE` 和 `AGENTKEY_CA_SHA256`。其他客户端需明确配置对应地址、凭据、证书校验和重定向策略。

## Codex、Claude Code 与 Orca

[可选技能](skills/agentkey-local/SKILL.md) 只提供操作指引。在要使用技能的项目根目录，按需执行对应的一行。脚本拒绝覆盖已存在的技能。若要把技能提交到项目，请先审查新增文件。

~~~powershell
& (Join-Path $source 'tools\Install-Skill.ps1') -Client Codex -Project (Get-Location).Path
& (Join-Path $source 'tools\Install-Skill.ps1') -Client Claude -Project (Get-Location).Path
~~~

重启对应会话后，在 Codex 中用 `$agentkey-local`，在 Claude Code 中用 `/agentkey-local`。只提供可信启动器绝对路径、服务名和别名。客户端不支持项目技能时可直接用 CLI。在 Orca 里打开已授权工作树的 Windows 终端，把 `$ak`、`$python` 设为可信安装路径，先用 `& $ak where` 检查项目，再按上面示例启动。无需改变 IDE 登录或网络配置。

已做本地应用行为测试、技能文件格式检查和临时目录安装测试。尚未验证 IDE 实际加载、模型授权、在线返回及费用。

## 安全边界、复测和卸载

目录、别名与配置存放在 Windows 用户 DPAPI 加密的索引中，Key 另外绑定项目、服务、协议、基址和 CA。启动器仅向指定的程序提供选中项，但该程序及后代仍能读取、保存或转发密钥。标准输出和错误只过滤原样 ASCII 密钥，无法保证变形、调试日志或剪贴板历史的安全。详见[安全说明](SECURITY.md)。

安装后回到源码根目录执行离线测试。需要 Windows 桌面，Git 工作树测试还需 Git。测试仅使用临时库、合成数据和本机回环服务。

~~~powershell
& $python -I -m unittest discover -s tests -v
~~~

关闭窗口，执行 `& $python -I -m pip uninstall agentkey-local`。专用环境不再使用时可单独移除。可选技能安装在项目的 `.agents/skills/agentkey-local` 或 `.claude/skills/agentkey-local` 下。卸载程序会保留 `%LOCALAPPDATA%\AgentKey Local` 中的资料。**移除项目** 将删除该项目的本机条目。若确定丢弃全部数据，可在关闭程序后移除上述专用数据目录。撤销令牌仍需到服务提供方操作。
