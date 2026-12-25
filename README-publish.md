# 本地技能与评分规则：手动发布指南

本指南用于把本机修改的技能源码，以及本地已经接受的评分进化结果，发布到 GitHub：`yinxiandong/wechat-article-reader`。

先确认助手实际使用的技能目录。如果安装目录通过链接指向源码仓库，本地改动会直接影响后续调用；如果是复制安装，发布后还需要更新安装副本。

## 先分清需要发布的内容

| 内容 | 本地位置 | 发布方式 |
| --- | --- | --- |
| 技能说明、脚本和参考文档 | 仓库中的 `SKILL.md`、`scripts/`、`references/` 等 | 检查、测试后，按具体文件提交 Git |
| 固定评分体系 | `assets/scoring-rubric.json` | 普通代码评审；修改五维、锚点或权重需另做版本迁移和重标定 |
| 本地进化后的补充规则 | 仓库外点评工作区的 `review-state.json` | 提取已接受 profile，生成公共规则及验证报告，再提交 Git |
| 原文、逐篇评价、私人反馈、复盘提案 | 点评工作区及私有文件 | 保留在本地，不提交 Git |

**目前没有 `publish-local` 一键发布命令。** `apply` 只更新本地点评状态；`git push` 不会读取仓库外的状态文件。本指南提供“手动发起，由助手整理并发布”的流程，以及公共文件准备好后的 Git 命令。独立脚本的一键导出、推送和创建 PR 仍待实现。

现有 `scheduled_evolution.py export-feedback` 导出的是人工脱敏教训。GitHub 工作流会据此重新生成、评测候选，并不保证复用本地已经接受的规则；需要原样发布本地成果时，应走下面的本地流程。

## 最方便的入口：复制这段给助手

把占位符替换为自己的实际目录。点评工作区应含 `review-state.json`，且位于技能仓库之外。仅发文档或代码时，只需指定源码仓库、文件范围和目标仓库，可以跳过评分进化的步骤。

```text
请按 <技能源码仓库绝对路径>/README-publish.md，
将这个仓库的本地技能修改，以及点评工作区 <点评工作区绝对路径>
中已经应用的评分进化结果，整理并发布到 GitHub。

先检查本地 Git 改动和远程 main，再核对已接受 profile、复盘提案、
原始评测、规则和种子哈希。复用本地已接受的补充规则及真实评测，
不要调用云端工作流重新生成另一套规则。

在发布分支中生成公共 profile 和 schema_version=2 的数值报告，
保留本地评分历史；只提交本次明确选定的源码、文档和公共规则文件。
禁止提交 review-state.json、原文、私人反馈、私有提案或任何凭据。

运行必要测试、公共报告复算和差异检查，通过后提交、推送分支，
创建面向 main 的 PR，不自动合并。
缺少可信评测、基线分叉或已有相同 PR 时，说明具体情况，
不要编造评测、覆盖远程规则或重复发布。
最后给出提交号、分支、PR 地址、验证结果和未完成事项。
```

这段是给助手的任务指令，不是 PowerShell 命令。首次执行时仍可能需要补齐本地导出衔接；助手应如实说明完成到哪一步，不能将“写了指南”视为“发布功能已经实现”。

## 发布前：确认源码和点评工作区

在 PowerShell 中替换下面的路径。若只发文档或代码，跳过 `$ReviewWorkspace` 和 `status`：

```powershell
$SkillRepo = '<技能源码仓库绝对路径>'
$ReviewWorkspace = '<点评工作区绝对路径>'
Set-Location -LiteralPath $SkillRepo -ErrorAction Stop

git status --short --branch
git remote -v
python scripts/review_workspace.py --workspace "$ReviewWorkspace" status
```

`status` 反映本地当前 profile，不能单独证明它已经公开发布。应比较实际 profile 内容及哈希，不只比较版本号。

检查当前改动后再获取远程基线：

```powershell
git fetch origin
if ($LASTEXITCODE -ne 0) { throw '获取远程基线失败' }
git log --oneline --left-right HEAD...origin/main
```

确认 `origin` 指向目标仓库。若使用个人 fork，需额外核对目标仓库的 `main`。保留当前未提交修改。若两端提交不同或工作区有其他任务的改动，在基于目标 `main` 的独立工作目录中按文件整理差异，跳过远端已有内容。远程已有新规则时，先核对与本地进化的父版本关系；不能直接拉取后覆盖本地状态，也不能强推。

## 把本地进化整理成公共文件

这是目前需要助手协助的步骤，不能用复制整个 `review-state.json` 代替。

1. 找到状态中 `status=applied` 的复盘及其保存的 `proposal`、`gate`，定位对应的前后 profile。只有用户反馈或未应用的提案，不算已接受进化。
2. 检查本地 rubric、冻结种子和公开基线一致；公开 profile 链必须是本地链的完整前缀。相同版本内容不同，属于分叉，需要先处理。
3. 在私有内存副本中重建该次进化的基线和 open 复盘上下文，再调用 `review_workspace.gate` 复核原提案。不要修改真实状态或再次执行 `apply`；直接对已应用状态运行 CLI `gate` 会因复盘已关闭或基线变化而拒绝。
4. 将实际通过的 profile 追加到 `assets/published-profiles.json`。只带公共版本、父哈希、rubric 哈希和通用 guidance，保留既有版本。
5. 使用 `evolution_core.build_report` 整理 schema_version=2 的 `assets/evolution-report.json`。传入追加候选之前的 profile 链、冻结种子和对应的脱敏反馈。输入必须对应真实保存的提案、评测和哈希；模型标识及时间按真实来源填写。若缺少相应证据或报告的评测方式说明不符合实际，停止发布规则。公开评测只保留合成案例 ID、五维整数分数、观察点键及复算数值。
6. 人工检查 guidance 本身，确保没有夹带文章引用、个人身份、私人反馈或密钥。摘要和哈希不能替代脱敏检查。

本地连续进化了多个版本时，应逐个验证从公开基线开始的每次转换，再按顺序追加；当前公共报告对应最后一次转换。不能只复制最后一个 profile 而跳过父版本。来源不完整时保留本地成果，停止规则发布并说明缺项。

现有门槛保持不变：改善案例数占全部七例的比例 **>50%**、零退步，且候选七例全部通过。基线已经全部通过时，不应制造差评以满足改善率。

相关代码入口：

- `scripts/review_workspace.py`：本地状态、profile、提案及 Gate。
- `scripts/evolution_core.py`：公共报告构建与独立复算。
- `scripts/check_publication.py`：公共文件验证入口。

## 公共文件准备好后：检查并推送分支

以下命令只负责发布已整理好的文件，不负责从本地点评状态导出规则。在已与远程基线核对的发布工作目录执行。首次运行测试前，如缺依赖，使用自己的 Python 环境安装 `requirements-dev.txt`。已有发布分支时复用该分支，跳过新建步骤。

```powershell
$PublishBranch = 'publish/local-evolution-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
git switch -c $PublishBranch
if ($LASTEXITCODE -ne 0) { throw '创建发布分支失败' }

python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw '测试失败，停止发布' }
python scripts/check_publication.py
if ($LASTEXITCODE -ne 0) { throw '公共规则或报告验证失败，停止发布' }
git diff --check
if ($LASTEXITCODE -ne 0) { throw '差异检查失败，停止发布' }

# 按本次范围选择路径。下面以文档发布为例；仅发布规则时改用下一行。
git add -- README.md README-publish.md references/implementation.md
# git add -- assets/published-profiles.json assets/evolution-report.json
if ($LASTEXITCODE -ne 0) { throw '暂存失败；检查所选文件' }
git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw '暂存差异检查失败，停止发布' }
git diff --cached --stat
git diff --cached
```

只发布源码或文档时，无需创建空报告。请将示例提交说明、PR 标题和正文改为本次实际内容。复用已有分支时，确认 `$PublishBranch` 是当前发布分支名。

**读完暂存差异，确认只有本次计划公开的内容后，再执行：**

```powershell
git commit -m "docs: explain reader troubleshooting and manual publication"
if ($LASTEXITCODE -ne 0) { throw '提交未成功，停止推送' }
git push -u origin $PublishBranch
if ($LASTEXITCODE -ne 0) { throw '推送失败，保留本地提交供排查' }
```

避免 `git add .` 和 `git push --force`。推送成功仅表示远程分支已更新，main 仍需合并 PR。

## 创建 PR、合并和同步

在 GitHub 仓库的 Pull requests 页面，从刚推送的发布分支向 main 创建 PR。说明改动和验证结果。若发布规则，说明新增了哪些规则、来源于哪次本地进化以及合成评测的局限；不要附私人提案。

如果本机已经安装并登录 GitHub CLI，也可执行：

```powershell
gh pr create --repo yinxiandong/wechat-article-reader --base main --head "$PublishBranch" --title 'Document reader troubleshooting and manual publication' --body-file '<仓库外的 PR 说明文件>'
```

本指南不要求安装 GitHub CLI；可以直接通过网页创建。推送成功、创建 PR 失败时，复用已有分支，不重复进化或重做评测。

PR 审核合并后，在工作区干净、当前发布分支的工作已处理完毕时执行。以下假设 `origin` 是目标仓库；只发布文档时无需运行最后两条评分同步命令：

```powershell
git switch main
if ($LASTEXITCODE -ne 0) { throw '切换 main 失败' }
git pull --ff-only origin main
if ($LASTEXITCODE -ne 0) { throw '快进同步失败，请检查分叉' }
python scripts/review_workspace.py --workspace "$ReviewWorkspace" sync-profile
if ($LASTEXITCODE -ne 0) { throw '点评规则同步失败，请检查未结束复盘或本地分叉' }
python scripts/review_workspace.py --workspace "$ReviewWorkspace" status
```

本地已经使用相同 profile 时，同步应保持一致；如果本地继续进化而公开版尚未跟上，sync-profile 可能拒绝，应核对链条，不能删除本地状态重建。Junction 安装无需额外复制源码，但已有点评工作区仍需核对 active profile。

## 如何判断发布完成

- 本地提交只包含明确选择的文件，没有私人状态。
- 测试、公共规则复算及差异检查通过。
- 提交已推送，PR 指向正确的 main。
- PR 合并后，远程 main 包含该提交或对应的合并成果。
- 本机 main 同步完成，点评工作区规则与预期版本一致，历史评分保留。

更多背景见 [本地进化说明](references/evolution.md) 与 [GitHub 云端进化与同步](references/github-evolution.md)。
