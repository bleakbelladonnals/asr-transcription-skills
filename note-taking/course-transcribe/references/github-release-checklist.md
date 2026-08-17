# 发布 skill 到 GitHub 的安全清单（2026-08 实测）

把本 skill（或任何含 API key 引用脚本的 repo）发布为公开 GitHub 仓库的操作清单。
用户就业导向：公开 repo 可当作品集，带实测数据 + 踩坑清单的完整工具比空泛项目有说服力。

## 红线

1. **只传 skill 目录本体**（SKILL.md + scripts/），绝不把 `~/Documents/luyinwenjian/` 传上去——
   里面有 `gemini_key.txt` / `bailian_key.txt` / `volc_key.txt` 真实 key + 录音文件（隐私）
2. **key 泄露自检**（commit 前必跑）：
   ```bash
   find . -name "*key*" -o -name "*.txt" | grep -v "\.git/"   # 应无输出
   git grep -iE "AIza|sk-[a-zA-Z0-9]{20}"                      # 应无输出
   ```
3. **.gitignore 排除**：`*_key.txt`、`*.key`、`keys/`、`__pycache__/`、`.DS_Store`、`*.cache/`
   ——防未来 `git add .` 误传
4. **git 身份**：本机 git 未配置时用 GitHub 隐私保护惯例
   `git config user.email "bleak@users.noreply.github.com"`（repo 内 local config，别动全局）

## 操作流程

```bash
# 1. 复制到独立目录（不动 Hermes 原 skill）
mkdir -p ~/Documents/<repo名> && cp -R <skill目录>/* ~/Documents/<repo名>/

# 2. 写 README.md（快速开始 / 技术栈 / key 自备说明 / 实测结论）+ LICENSE(MIT) + .gitignore

# 3. 自检（见红线 2）

# 4. git init -b main && git config（local）+ commit

# 5. push 二选一：
#    A) brew install gh && gh auth login → gh repo create <name> --public/--private --source . --push
#    B) 网页 github.com/new 建空仓（不勾 README）→ git remote add origin <url> && git push -u origin main
```

## 状态（2026-08-09）

- 本地仓库：`~/Documents/course-transcribe/`（已 commit `a22373c`，main 分支）
- push 待用户授权（gh auth login 或网页建仓）
