# GitHub Pages 维护

**[打开音乐分镜在线示例](https://roamerfly.github.io/music-storyboard-skill/)**

网站是静态的。主分支的 `site/` 保存源码及可直接发布的资源，GitHub Pages 从 `gh-pages` 分支根目录部署。提交 README 或 Skill 源码不会自动替换线上页面。

## 生成与检查

在仓库根目录运行以下命令。第二步需要 Playwright 和 Chrome。

```sh
python demo/build_site.py
python tests/check_site.py
```

构建脚本只读取仓库的 `demo/plan.json` 和 `demo/compose.py`，调用技能的提示词编译器生成 `site/score.js`、波形及 15 秒的 `site/platform.wav`。封面插画位于 `site/station.svg`。首页布局变化时，从实际桌面页面重新截取 `site/preview.png`，同时检查 README 预览。音频与预览图是明确允许提交的公开示例，勿用私人项目替换。

## 部署

网站优先加载 15 秒 AAC 试听文件 `site/preview.m4a`，由同一段原创 WAV 编码。浏览器不支持或解码失败时回退 WAV。下载按钮始终保留原始 WAV。

先检查 `git diff` 与 `git status`，只暂存公开文件。提交到 main 后运行以下命令。需要 Git 的 subtree 子命令和仓库写入权限。

```sh
git push origin main
git subtree push --prefix=site origin gh-pages
```

在 GitHub 的 Pages 部署记录中确认最新提交构建成功。部署后用浏览器打开正式地址，检查三镜切换、波形跳转、完整提示词及七个需求模板。也可运行公网冒烟测试。

```sh
python tests/check_site.py --url https://roamerfly.github.io/music-storyboard-skill/
```

网站链接指向 v1.1 技能包。若发布新版，同步核对下载地址、安装说明、README、Release 和校验文件。
