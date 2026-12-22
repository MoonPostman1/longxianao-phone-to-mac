<p align="center">
  <img src="docs/assets/dashboard.png" alt="龙虾脑 Mac 连接看板示例，手机已连接，模型可用，最近一次播放已回传" width="920">
</p>

<h1 align="center">龙虾脑手机操纵电脑小插件</h1>

<p align="center">
  <strong>手机上说想做什么，Mac 做完把结果发回来。</strong><br>
  用手机浏览器播放电影、加入腾讯会议或发起快速会议。每次动手前，都由你点一次确认。
</p>

<p align="center">
  <img src="https://img.shields.io/badge/macOS-14.2%2B-27272A?style=flat-square&amp;logo=apple&amp;logoColor=white" alt="macOS 14.2+">
  <img src="https://img.shields.io/badge/Python-3.12-356F9E?style=flat-square&amp;logo=python&amp;logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Ollama-Qwen2.5-DC452E?style=flat-square&amp;logo=ollama&amp;logoColor=white" alt="Ollama Qwen2.5">
  <img src="https://img.shields.io/badge/local--first-SQLite-15836B?style=flat-square&amp;logo=sqlite&amp;logoColor=white" alt="本机 SQLite">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-3F63D0?style=flat-square" alt="MIT License"></a>
</p>

<p align="center">
  <a href="#手机上怎么用"><strong>看手机界面</strong></a>
  ·
  <a href="#快速安装"><strong>快速安装</strong></a>
  ·
  <a href="#首次配对"><strong>首次配对</strong></a>
  ·
  <a href="https://github.com/MoonPostman1/longxianao-phone-to-mac/issues"><strong>反馈问题</strong></a>
</p>

> [!NOTE]
> **本机运行，手机免装 App。** 在自己的 Mac 上启动服务和连接看板，手机连同一个可信 Wi-Fi，扫码后用邀请码登录。想先试一遍，推荐从播放电影开始，无需授予会议助手权限。

> [!IMPORTANT]
> 这是单人使用的实验版。请勿把控制端口开放到公网。腾讯会议、Chrome 和 Internet Archive 各自需要联网。项目独立开发，与这些产品和服务没有官方合作关系。

## 龙虾脑能做什么

你在沙发上用手机输入「我想看一部热门电影」。龙虾脑会先让你核对播放范围。点「确认播放」后，Mac 打开一个静音的 Chrome 窗口，手机等到画面和播放进度都发生变化，才显示片名。

| 手机上的指令 | Mac 会做什么 | 手机怎样确认成功 |
| --- | --- | --- |
| [我想看一部热门电影](#播放电影) | 在 Internet Archive 查找一部经典喜剧，用独立窗口播放 | 显示「已开始播放」和实际片名 |
| [加入会议 ＋ 会议号](#加入腾讯会议) | 在腾讯会议中填写号码，核对入会选项后加入 | 确认已进入对应会议，显示「已加入」 |
| [帮我开个会](#快速建会) | 检查音视频设置，发起使用随机号码的快速会议 | 显示「已创建」，本次结果页可核对号码 |

本机 Ollama 负责识别意图，程序负责核对指令、权限和执行结果。一次只处理一个任务。你可以在确认前修改或取消。当前不支持预约、发送邀请、指定片名或任意桌面操作。

## 手机上怎么用

<p align="center">
  <img src="docs/assets/phone.png" width="31%" alt="第一步，在手机输入我想看一部热门电影，点核对指令">
  &nbsp;
  <img src="docs/assets/confirm.png" width="31%" alt="第二步，核对片源与播放方式，点确认播放">
  &nbsp;
  <img src="docs/assets/result.png" width="31%" alt="第三步，手机收到播放结果与片名">
</p>

<p align="center"><sub>输入指令 → 核对并确认 → 查看结果。看板和手机截图均来自本项目界面，使用隔离的示例数据。</sub></p>

Mac 看板每 2 秒更新，手机网页在前台时每 5 秒回报一次。看板上的「手机已连接」表示过去 15 秒内收到过响应。「执行中」表示 Mac 已接到任务，最终结果以「已加入」「已创建」或「已开始播放」为准。

## 运行环境

| 准备项 | 说明 |
| --- | --- |
| Mac | 推荐 Apple 芯片，macOS 14.2 或更高版本。需要已安装的 Xcode 命令行工具和可用的 `python3 -m pip` |
| [Node.js](https://nodejs.org/) 和 npm | 用来构建手机网页和连接看板。本项目在 Node.js 26 上验证 |
| [Ollama](https://ollama.com/download/mac) | 在 Mac 本机运行 `qwen2.5:1.5b`，无需云端 API 密钥 |
| 手机 | 使用能与 Mac 互访的可信 Wi-Fi，可以安装并核对本人 Mac 生成的测试证书 |
| 按功能准备 | 播放需要 [Google Chrome](https://www.google.com/chrome/)。会议操作需要已登录的[腾讯会议](https://meeting.tencent.com/)中文 Mac 客户端 |

## 快速安装

先打开 Mac 上的 Ollama。第一次使用 Git 或编译工具时，可在「终端」运行 `xcode-select --install`，按系统提示完成安装。然后在终端执行以下命令。

```bash
git clone https://github.com/MoonPostman1/longxianao-phone-to-mac.git
cd longxianao-phone-to-mac
ollama pull qwen2.5:1.5b
bash scripts/setup.sh
open "启动龙虾脑.app"
```

安装脚本会在项目内准备 Python 3.12 环境、安装依赖、编译本机助手并构建网页。首次运行自动生成私密配置，无需手动填写 `.env`。安装后保留整个项目文件夹，日常双击其中的 **启动龙虾脑.app** 即可。

启动成功后，Mac 菜单栏出现「龙虾脑」，浏览器打开 **连接看板**。如果关掉了网页，点菜单栏「龙虾脑 → 打开连接看板」即可返回。

## 首次配对

1. 在 Mac 看板点 **连接手机**，展开「首次配对与证书核对」。二维码只含手机网页地址，邀请码单独显示。
2. 在菜单栏点「龙虾脑 → 打开项目文件夹」。到 `data/lan-tls/` 中找到 **龙虾脑本机连接.cer**，只把这一个公开证书从自己的 Mac 直接传到自己的手机。
3. 核对发送设备、证书名称 `LongXiaNao Local Demo` 和看板上的 SHA-256 指纹。只在你有权配置的手机上安装并信任已核对的证书。遇到来源不明、指纹不符、设备限制或浏览器警告，请停止配对。
4. 用手机扫看板上的二维码，看到「连接你的 Mac」后，在 Mac 菜单栏点 **龙虾脑 → 查看邀请码**。在手机输入弹窗内的 10 位码，点「连接设备」。
5. Mac 看板变成 **手机已连接**，手机显示 **控制我的 Mac**，就可以发送第一条指令了。

<details>
<summary>在手机上安装与移除证书</summary>

- **iPhone**　按 Apple 的[安装描述文件说明](https://support.apple.com/zh-cn/102400)安装，再到「设置 → 通用 → 关于本机 → 证书信任设置」，仅为本次核对过的根证书[开启信任](https://support.apple.com/zh-cn/102390)。停止使用时，在「设置 → 通用 → VPN 与设备管理」移除对应描述文件。
- **Android**　在设置中搜索「安装证书」，按设备厂商的 CA 证书说明操作。各机型入口可能不同，添加和移除可参考 [Google 的证书管理说明](https://support.google.com/pixelphone/answer/2844832?hl=zh-Hans)。
- **更换网络后**　Mac 地址变化或证书临近到期时，重启可能生成新证书。请从看板重新核对地址和指纹，移除旧证书，再配对。不要转发私钥、邀请码或配对页面截图。

</details>

## 使用指南

### 播放电影

在手机点 **播放电影 → 核对指令 → 确认播放**。让 Mac 的播放窗口保持可见。播放器默认静音，可以在 Mac 上打开声音或暂停。

这里的「热门」按 Internet Archive 下载量排序，范围限定为 1910 至 1959 年间标记为公有领域的经典喜剧。具体片名会随片源变化。关闭专用窗口即可停止播放。关闭手机网页不会停止影片。

### 加入腾讯会议

1. 首次使用时，在项目文件夹双击 **授权入会助手.command**。按引导把「龙虾脑入会助手」添加到 Mac 的「系统设置 → 隐私与安全性 → 辅助功能」并开启。
2. 在 Mac 腾讯会议里点「加入会议」，保留空白的会议号输入框。手机点 **加入会议**，输入你有权参加的 9 或 10 位会议号，保留前导零。请勿输入密码或邀请链接。
3. 点 **核对指令**，逐位核对号码后点一次 **确认入会**。进入等候室时仍需等待。如果 Mac 已进入会议而手机仍在核对，打开这场会议的详情，让会议号和「已入会」同时可见。

### 快速建会

1. 在项目文件夹双击 **授权建会助手.command**。把「龙虾脑建会助手」添加到「辅助功能」和「屏幕与系统音频录制」并开启。两项系统权限范围较广。建会助手在确认后仅用腾讯会议空闲主页画面定位按钮，图像在本机处理，不保存、不上传。
2. 在腾讯会议主页点「快速会议」旁的小三角，核对「使用个人会议号」未勾选，收起菜单。在「腾讯会议 → 偏好设置 → 常规设置」关闭入会麦克风和摄像头，保留该设置窗口。这两项会影响之后的入会，可在演示后自行恢复。
3. 手机点 **创建会议 → 核对指令**。看到「主页就绪，入会音视频已关」后，勾选已核对个人会议号，再点一次 **确认建会**。等待时请保持 Mac 窗口和鼠标不动。
4. 显示「已创建」后，在手机与 Mac 对照新会议号。返回首页后，执行记录里只保留脱敏结果。离开会议请在 Mac 上操作。

> [!TIP]
> **看到「结果待核对」时，先看 Mac，再决定下一步。** 保持手机网页在前台，不要重复提交。「停止跟踪」只会停止查询。明确失败后可以点「重试并核对」，再次确认才会执行。

## 本机数据与权限

| 位置 | 用途 | 处理方式 |
| --- | --- | --- |
| `backend/.env` | 本机加密密钥、邀请码 | 首次生成，妥善保管，不要上传 |
| `data/meeting.sqlite3` | 登录会话、任务、确认状态、脱敏记录 | 仅在本机保存。已结束任务的记录保留 7 天 |
| `data/lan-tls/` | 手机连接使用的 HTTPS 证书和私钥 | 只向自己的手机传送 `.cer` 文件 |
| `data/reports/` | 本机测试输出和界面截图 | 仅运行测试时生成，默认不提交 |

- 识别指令前，程序先将会议号从模型输入中替换掉。入会号码按任务加密保管，日志隐藏号码。新建会议号只向确认时的会话返回，收到页面回执、退出登录、重新登录或满 10 分钟后不再提供。
- 手机会话有效期 12 小时。新设备登录会使旧会话失效。未确认的指令 30 分钟后过期。
- Mac 看板只在本机 `127.0.0.1:8444` 提供。手机使用看板显示的局域网 HTTPS 地址，默认端口 `8443`。请不要做公网端口映射。
- 使用结束时，在手机点「退出登录」，再点 Mac 菜单栏「龙虾脑 → 停止服务并退出」。停用后可以移除手机上的配对证书，关闭会议助手的系统权限。

## 常见问题

<details>
<summary>手机显示已登录，看板却说手机暂时没有响应</summary>

手机锁屏或把网页切到后台，可能暂停状态回报。先回到原网页，确认两台设备仍在同一个可信网络，再刷新页面。若使用访客 Wi-Fi，请检查网络是否允许设备互访。

</details>

<details>
<summary>重装后权限已开启，为什么仍提示待授权</summary>

重新编译的助手签名可能变化。在「隐私与安全性」移除对应助手的旧条目，把当前项目 `data/` 下的同名应用拖入并开启。只用播放功能可以跳过两个会议助手的授权。

</details>

<details>
<summary>模型不可用或视频没有开始播放</summary>

确认 Ollama 正在运行，执行 `ollama list` 核对 `qwen2.5:1.5b` 是否已下载。模型不可用时，仍可尝试「播放热门电影」等固定指令。视频依赖 Chrome 和 Internet Archive，网络不可用、没有符合条件的影片、播放器未起播会分别提示。

</details>

## 开发与验证

[手机端与看板](frontend/app) 使用 Next.js 静态导出。[本机服务](backend/app) 使用 FastAPI 和 SQLite。[Mac 助手](scripts/mac) 使用 Objective-C 编写，在本机编译。安装后可按 [贡献指南](CONTRIBUTING.md) 分别验证自动化测试、重启恢复和本机模型。

## 许可证

本项目的原创代码按 [MIT 许可证](LICENSE) 开源。依赖、模型、腾讯会议客户端及第三方影片的权利归各自权利人所有。

## 参与贡献

欢迎提交 [Issue](https://github.com/MoonPostman1/longxianao-phone-to-mac/issues) 或 Pull Request。请附上系统版本、复现步骤和脱敏后的提示文字。请勿上传会议号、邀请码、证书、数据库或包含个人信息的截图。
