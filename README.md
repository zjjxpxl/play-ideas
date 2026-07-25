# 💰 每日赚钱/创业点子 · 自动化推送

每天早上 7:30 (北京时间) 自动从 Product Hunt / Hacker News / Indie Hackers / Reddit 抓取一手信息,
AI 总结排序后生成 HTML 报告,推送到飞书群。

## 🚀 5 分钟部署指南

### 1️⃣ 创建 GitHub 仓库(2 分钟)

1. 打开 https://github.com/new
2. 仓库名:`daily-money-ideas`(随便起)
3. 选 **Public**(免费的 GitHub Pages 推送报告)
4. **不要**勾选 Add a README(我们有自己的)
5. 点 Create repository

### 2️⃣ 上传代码(1 分钟)

方法 A(推荐 · 用网页):
1. 在新仓库页面,点 **uploading an existing file**
2. 把这个目录里的所有文件拖进去:
   - `main.py`
   - `requirements.txt`
   - `.github/workflows/daily.yml`(注意 .github 是个隐藏目录)
   - `README.md`
3. 点 Commit changes

方法 B(用 git):
```bash
cd 你的项目目录
git init
git add .
git commit -m "init"
git branch -M main
git remote add origin https://github.com/你的用户名/daily-money-ideas.git
git push -u origin main
```

### 3️⃣ 拿飞书 webhook URL(1 分钟)

1. 打开飞书,进入你想接收推送的群
2. 右上角 `···` → **设置** → **群机器人** → **添加机器人** → **自定义机器人**
3. 名字随便起(比如"每日点子")
4. 复制 **webhook 地址**(形如 `https://open.feishu.cn/open-apis/bot/v2/hook/xxxxxxxx`)
5. ⚠️ **安全设置建议**:勾选"签名校验",把签名密钥也记下来(可选)

### 4️⃣ 配置 GitHub Secrets(1 分钟)

1. 打开你的 GitHub 仓库
2. **Settings** → **Secrets and variables** → **Actions**
3. 点 **New repository secret**,添加:

| Name | Value |
|------|-------|
| `FEISHU_WEBHOOK_URL` | 刚才复制的飞书 webhook 地址 |

4. (可选)再加一个 **Variable**(`Settings` → `Secrets and variables` → **Variables** 标签):

| Name | Value | 说明 |
|------|-------|------|
| `REPORT_URL` | `https://你的用户名.github.io/daily-money-ideas/report/latest.html` | 完整 HTML 报告链接(如果你开了 GitHub Pages) |

> 不用配 API key!GitHub Actions 自带的 `GITHUB_TOKEN` 就能调 GitHub Models API(免费的 GPT-4o-mini)。

### 5️⃣ 启用 GitHub Actions(30 秒)

1. 仓库页面点 **Actions** 标签
2. 第一次会提示"I understand my workflows, go ahead and enable them"
3. 选 `Daily Money Ideas` workflow
4. 点 **Run workflow** 按钮,先手动跑一次测试
5. 看看飞书群有没有收到推送 ✅

## 🎯 怎么开启 GitHub Pages(可选,让报告可点开)

1. 仓库 **Settings** → **Pages**
2. Source 选 **Deploy from a branch**
3. Branch 选 `main`,文件夹 `/ (root)`
4. 保存后等 1-2 分钟,会生成:
   `https://你的用户名.github.io/daily-money-ideas/report/latest.html`
5. 把这个 URL 填到上面的 `REPORT_URL` Variable 里
6. 飞书推送里就会带可点击的"完整报告"链接

## ⏰ 定时说明

- GitHub Actions cron 用 UTC 时间
- 我们设的是 `30 23 * * *` = 每天 UTC 23:30 = **北京时间早上 7:30**
- 想改时间?编辑 `.github/workflows/daily.yml` 的 cron 那一行

## 🛠 怎么调整

### 改推送时间
编辑 `.github/workflows/daily.yml`:
```yaml
- cron: "30 23 * * *"  # 改这里
```

### 改数据源
编辑 `main.py` 的 `SOURCES` 部分,可加 Reddit 其他子版、Hacker News 的 Show HN 过滤等。

### 改 AI 模型
默认用 `gpt-4o-mini`(快、免费、质量够),想换更强的改 `main.py` 里:
```python
"model": "gpt-4o-mini"  # 改成 gpt-4o / claude-3-5-sonnet 等
```

### 想加更多飞书群
复制同一个 webhook,或者再建一个机器人,加多个 Secret。

## 💰 成本

- GitHub Actions 免费额度:2000 分钟/月
- GitHub Pages 完全免费
- GitHub Models API(GPT-4o-mini)有免费额度,每天跑一次完全够

**完全 0 成本,无限期免费。**

## ❓ 常见问题

**Q: 飞书没收到推送?**
- 检查 Secret 里 `FEISHU_WEBHOOK_URL` 是不是填对了
- 飞书群机器人需要"启用",确认机器人在群里
- 看 Actions 日志,看有没有报错

**Q: AI 没选出来东西?**
- 看 `main.py` 输出的日志
- 可能是 GitHub Models 临时限流,过几分钟重试

**Q: 报告链接打不开?**
- 确认 GitHub Pages 已启用
- 第一次部署要等 1-2 分钟
- 链接要包含 `report/latest.html`

**Q: 想加国内信息源?**
- 可以加 36 氪、虎嗅的 RSS
- 或者加 V2EX、知乎热榜
- 编辑 `main.py` 加新函数即可

---

🤖 Made with Mavis · 一次配置,天天自动推送
