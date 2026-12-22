# 建瓯招投标监控 · GitHub Actions 免费云端版

> 抓取：GitHub Actions 每天北京时间 08:10 自动执行（免费额度每天够用）
> 查看：GitHub Pages 静态链接，手机/外网/同事直接点开
> 成本：0 元；你只需要一个 GitHub 账号

## 部署五步（全程网页操作，不用装任何软件）

### 第 1 步：注册 GitHub
打开 https://github.com → Sign up → 填邮箱、密码、用户名（如 `zhangsan-jo`），邮箱验证即可。
个人免费账号完全够用，公开仓库不限次 Actions。

### 第 2 步：创建仓库并上传文件
1. 登录后点右上角 **+** → New repository
2. Repository name 填 `jianou-bid-monitor`，选 **Public**（免费额度足够，数据本身是公开招标信息；若坚持 Private，Pages 需付费版才有），点 **Create repository**
3. 在空仓库页点 **uploading an existing file** 链接
4. 把 `jianou-bid-monitor-github` 文件夹里的内容**全部拖进去**（注意：`.github` 文件夹也要传，网页上传时默认不显示隐藏文件夹——拖拽整个文件夹进去会自动带上）
   - 如果 `.github` 没传上去：在仓库页点 Add file → Create new file，文件名输入 `.github/workflows/crawl.yml`，把我给你的 workflow 文件内容粘贴进去提交；同理 `.github/scripts/merge_backfill.py`、`.gitignore`
5. 点 **Commit changes** 提交

### 第 3 步：开启 Pages
1. 仓库页 → **Settings** → 左侧 **Pages**
2. Build and deployment 下 Source 选 **GitHub Actions**（2026 年新版选项，不在 Legacy）
3. 保存。此时仓库还没有部署产物，等第 4 步跑完自动出现

### 第 4 步：手动触发第一次抓取
上传 `.github/workflows/crawl.yml` 后，如果没自动跑（push 触发只对 main 分支生效）：
1. 仓库页 → **Actions** 标签 → 左侧选「抓取建瓯招投标数据并发布静态站」
2. 右侧 **Run workflow** 按钮 → 分支选 main → 绿色按钮 Run
3. 等约 5 分钟，跑到全绿（两个 job：crawl、deploy）
4. 常见红叉：403（仓库是 Private 但用了免费 Pages）、pip 安装失败（重跑一次一般就好）

### 第 5 步：拿链接发同事
1. **Settings → Pages** 顶部，或 **Actions** 里 deploy 任务 logs 里的 URL：
   `https://<你的用户名>.github.io/jianou-bid-monitor/`
2. 手机、家里、办公室打开都一样；发送前自己先点开确认能出数据
3. 点开 Actions 里每次运行记录，能看到每天抓了多少条的日志

## 每天自动更新的原理
- `crawl.yml` 里 `cron: '10 0 * * *'` = UTC 00:10 = 北京时间 08:10，GitHub 的时间是 UTC，别改错
- 抓完先备份仓库里旧 `data.json` → 跑 `crawler.py` → 结转合并（防丢历史上限）→ 校验 → 发布
- data.json 会随部署更新，所以数据库就是"仓库里的 data.json"，不依赖任何外部存储
- GitHub 定时任务有 ±10 分钟左右的漂移，08:10 实际可能 08:05~08:25 之间，正常现象

## 要注意的三个坑
1. **仓库必须 Public**：免费账号 Private 仓库每月 Actions 有 2000 分钟额度（够用），但 Private 仓库的 Pages 只在付费 Team 版才有。公开的是公开招标数据，可以放心 Public。
2. **免费额度**：Public 仓库 Actions 不限量，本项目每天一次约 5 分钟，毫无压力。
3. **想改抓取时间**：只改 cron 那一行，第一个数字是分钟，第二个是小时（UTC）。比如改到 07:30 北京时间 = `30 23 * * *`（前一天 UTC 23:30）。

## 数据更新不及时怎么办
- Actions 页面该次运行红了 → 点进去看日志哪个步骤失败，把报错发我
- 页面打开是旧数据 → 强制刷新（Ctrl+F5 / 手机清后台重开）；data.js 设置了 no-cache 一般不需要
- 想立刻出新数据 → Actions → Run workflow 手动跑一次，5 分钟后刷新页面

## 以后怎么维护
- 改抓取规则：仓库页点开 `crawler.py` → 铅笔图标编辑 → Commit，自动触发重跑
- 换链接风格：只改 `index.html`
- 想暂时停用：Settings → Actions → General → Disable actions
