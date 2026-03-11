# GitHub 上传与发布说明

## 1. 前置条件

- 已安装 git
- 已安装 GitHub CLI（`gh`）
- 已完成 GitHub 登录（`gh auth login`）

可用以下命令检查：

```bash
git --version
gh --version
gh auth status
```

## 2. 初始化本地仓库

```bash
cd /home/paperminer/KLineDB
git init
git add .
git commit -m "feat: initial kline data infra project"
```

## 3. 创建远程仓库并推送（推荐）

使用 `gh` 一步创建并推送：

```bash
gh repo create KLineDB --private --source=. --remote=origin --push
```

如果你希望公开仓库：

```bash
gh repo create KLineDB --public --source=. --remote=origin --push
```

## 4. 手动方式（备用）

如果你已在网页创建仓库（例如 `https://github.com/<your_name>/KLineDB.git`）：

```bash
git remote add origin https://github.com/<your_name>/KLineDB.git
git branch -M main
git push -u origin main
```

## 5. 后续更新流程

```bash
git add .
git commit -m "docs: update project docs"
git push
```

## 6. 常见问题

### 6.1 推送失败：身份认证问题

处理：

```bash
gh auth login
gh auth status
```

### 6.2 推送失败：远程已有提交

处理：

```bash
git pull --rebase origin main
git push
```

### 6.3 误提交敏感信息

本项目已通过 `.gitignore` 忽略 `.env`。如已误提交，请立即：

1. 旋转密钥（例如 JVQ_TOKEN、数据库密码）
2. 清理 git 历史（建议使用 `git filter-repo`）

## 7. 建议

- 生产密钥只放 `.env`，不要放入代码仓库
- 发布前检查：

```bash
git status
rg -n "TOKEN|PASSWORD|SECRET" .
```
