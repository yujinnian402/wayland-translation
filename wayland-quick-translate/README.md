# Wayland Quick Translate (Ubuntu GNOME)

一个面向 **Ubuntu 桌面版 + Wayland + GNOME Shell** 的系统级翻译工具：

- 在任意应用中鼠标选中英文
- 按全局快捷键（默认 `<Super>z`）
- 弹出可拖动悬浮窗，显示中英翻译结果

## 技术栈规划

1. `GNOME Shell Extension (GJS)`
- 原因：Wayland 下全局热键、系统级 UI 必须走桌面环境能力，避免 X11 方案兼容问题。

2. `St.Clipboard PRIMARY/CLIPBOARD`
- 原因：Wayland 安全模型禁止任意读其他应用内容，最可行的是读“选区剪贴板”（Primary Selection）并回退到普通剪贴板。

3. `libsoup3 HTTP`
- 原因：扩展内原生网络请求能力，减少外部依赖。

4. `DeepSeek(OpenAI兼容) + MyMemory fallback`
- 原因：默认支持大模型高质量翻译；失败时自动回退公共接口保证可用性。

## 已实现能力

- 全局快捷键触发
- 读取当前选中文本（Primary 优先）
- `en -> zh-CN` 翻译请求
- 可拖动悬浮窗展示结果（支持置顶、复制译文）
- 可通过 `gsettings` 配置快捷键、语言、API 地址、超时

## 安装

```bash
cd wayland-quick-translate
./install.sh
gnome-extensions enable quicktranslate@codex.local
```

如果快捷键未立即生效，退出并重新登录桌面会话。

## 紧急可用方案（推荐）

如果扩展热键在你的桌面环境里不稳定，使用 GNOME 自定义快捷键调用脚本（Wayland 下更稳）：

```bash
cd wayland-quick-translate
./setup-gnome-shortcut.sh '<Alt>z'
./setup-gnome-shortcut-ocr.sh '<Alt>q'
./setup-gnome-shortcut-manual.sh '<Alt>a'
```

触发命令脚本是：

`wayland-quick-translate/bin/quicktranslate-run.sh`
`wayland-quick-translate/bin/quicktranslate-ocr.sh`
`wayland-quick-translate/bin/quicktranslate-manual.sh`

默认会弹出可拖动窗口（支持置顶开关与复制译文），如果 GUI 启动失败才回退到系统通知。

## 手动输入翻译

- 快捷键：例如 `<Alt>a`
- 交互：按快捷键 -> 弹出输入框 -> 输入英文并按 `Enter` -> 弹出翻译窗口
- 运行依赖：`python3-gi` + `gir1.2-gtk-3.0`
- 输入行为：
  - `Enter`：提交翻译
  - `Shift+Enter`：换行
- 输入框右下角显示字数计数（默认上限 `4000` 字符）
- 可在 `.env` 中设置 `MANUAL_INPUT_MAX_CHARS=4000` 调整上限

配置命令：

```bash
cd wayland-quick-translate
./setup-gnome-shortcut-manual.sh '<Alt>a'
```

该脚本会自动安装 `~/.local/share/applications/quicktranslate-manual-input.desktop`，
并通过 `gtk-launch quicktranslate-manual-input` 触发输入窗口，以改善 Wayland 下前台激活稳定性。

## 截图翻译（OCR）

- 快捷键：例如 `<Alt>q`
- 交互：按快捷键 -> 选择截图区域 -> OCR 检测英文框 -> 逐行翻译 -> 在原图对应位置覆盖中文 -> 弹窗左右展示原图与译图

依赖：

```bash
sudo apt install gnome-screenshot tesseract-ocr tesseract-ocr-eng python3-pil
# 可选（推荐质量）：PaddleOCR + OpenCV inpaint
python3 -m pip install --upgrade paddleocr paddlepaddle opencv-python
```

可在 `.env` 调整：

```bash
OCR_LANG=eng
OCR_BACKEND=auto
OCR_PADDLE_LANG=en
OCR_PADDLE_OCR_VERSION=PP-OCRv4
OCR_PADDLE_MODEL_SOURCE=bos
OCR_PSM=6
OCR_SCALE=2
OCR_CAPTURE_MODE=area
OCR_OVERLAY_CONF_THRESHOLD=35
OCR_OVERLAY_MIN_CHARS=2
OCR_OVERLAY_PADDING=2
OCR_IMAGE_CACHE_DIR=/tmp/quicktranslate-ocr-cache
OCR_IMAGE_TTL_SECONDS=3600
OCR_OVERLAY_MIN_BOX_WIDTH=24
OCR_OVERLAY_MIN_BOX_HEIGHT=12
OCR_OVERLAY_MIN_SEGMENT_CHARS=3
OCR_OVERLAY_MAX_WORDS_PER_SEGMENT=6
OCR_OVERLAY_DEDUPE_OVERLAP=0.72
OCR_INPAINT_RADIUS=3
OCR_PYTHON=/home/coco/codex-try/wayland-quick-translate/venv/bin/python
OCR_MODEL_CACHE_DIR=/home/coco/codex-try/wayland-quick-translate/.ocr-model-cache
OCR_PADDLE_DISABLE_SOURCE_CHECK=True
OCR_PADDLE_CACHE_HOME=/home/coco/codex-try/wayland-quick-translate/.ocr-model-cache/paddlex
OCR_RENDER_TIMEOUT_SECONDS=35
OCR_LOG_FILE=/tmp/quicktranslate-ocr.log
OCR_PADDLE_WARMUP_TIMEOUT_SECONDS=600
OCR_DAEMON_ENABLED=true
OCR_DAEMON_SOCKET=/tmp/quicktranslate-ocr-daemon.sock
OCR_DAEMON_IDLE_SECONDS=900
OCR_DAEMON_START_TIMEOUT_SECONDS=8
```

- `OCR_CAPTURE_MODE=area`：传统框选截图（默认）
- `OCR_CAPTURE_MODE=interactive`：GNOME 官方交互截图界面（通常背景变暗、选区高亮）
- `OCR_BACKEND=auto|paddle|tesseract`：`auto` 优先 PaddleOCR，失败回退 tesseract
- `OCR_PADDLE_LANG`：PaddleOCR 语言（如 `en`、`ch`）
- `OCR_PADDLE_OCR_VERSION`：PaddleOCR 模型代际（建议 `PP-OCRv4`）
- `OCR_PADDLE_MODEL_SOURCE`：模型源（国内建议 `bos`）
- `OCR_PYTHON`：OCR 渲染器使用的 Python 解释器（建议指向项目 venv）
- `OCR_MODEL_CACHE_DIR`：Paddle 模型缓存目录（建议项目内可写路径）
- `OCR_PADDLE_DISABLE_SOURCE_CHECK=True`：跳过模型源连通性探测，加快启动
- `OCR_PADDLE_CACHE_HOME`：PaddleX 官方模型缓存目录
- `OCR_RENDER_TIMEOUT_SECONDS`：OCR 渲染超时秒数；超时会自动回退 tesseract，避免卡死无窗口
- `OCR_LOG_FILE`：OCR 后端日志文件，排查问题时优先看这个文件
- `OCR_PADDLE_WARMUP_TIMEOUT_SECONDS`：Paddle 预热下载超时（秒）
- `OCR_DAEMON_ENABLED=true`：启用 OCR 常驻服务（推荐）
- `OCR_DAEMON_SOCKET`：daemon unix socket 路径
- `OCR_DAEMON_IDLE_SECONDS`：daemon 空闲多久自动退出（秒）
- `OCR_DAEMON_START_TIMEOUT_SECONDS`：热键触发时等待 daemon 就绪的超时（秒）
- `OCR_SCALE`：OCR 前放大倍数，通常 `2` 对小字更稳
- `OCR_IMAGE_CACHE_DIR`：OCR 图像缓存目录（用于窗口加载）
- `OCR_IMAGE_TTL_SECONDS`：缓存图片保留秒数，超时自动清理
- `OCR_OVERLAY_MIN_BOX_WIDTH/HEIGHT`：过滤过小文字框，减少乱码与重叠
- `OCR_OVERLAY_MAX_WORDS_PER_SEGMENT`：控制分段粒度，值越小越不容易跨区域串行
- `OCR_OVERLAY_DEDUPE_OVERLAP`：重叠框去重阈值
- `OCR_INPAINT_RADIUS`：OpenCV inpaint 半径，越大越能抹掉原文但也更容易糊

首次使用 PaddleOCR 时可能会自动下载模型（体积较大），会导致第一次截图翻译明显变慢。如果网络不稳，建议先使用：

```bash
OCR_BACKEND=auto
```

这样会在 Paddle 超时/失败时自动回退到 tesseract，至少保证窗口能弹出。

为了避免你遇到的“每次都慢/卡住”，建议先执行一次预热（下载并初始化 Paddle 模型）：

```bash
cd wayland-quick-translate
./bin/quicktranslate-paddle-warmup.sh
```

预热成功后再测试 `Alt+q`，首次耗时会明显下降，且能真正验收 Paddle 效果。

另外，OCR 默认会优先走常驻 daemon：模型只加载一次，后续截图响应会快很多。daemon 异常时会自动回退到旧的一次性进程，不会影响可用性。

## 配置 DeepSeek（推荐）

```bash
cd wayland-quick-translate
cp .env.example .env
```

然后编辑 `.env`，至少填写：

```bash
TRANSLATION_PROVIDER=deepseek
DEEPSEEK_API_KEY=你的真实Key
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1/chat/completions
DEEPSEEK_MODEL=deepseek-chat
```

说明：
- `TRANSLATION_PROVIDER=auto`：有 Key 就走 DeepSeek，没有就走 MyMemory
- `TRANSLATION_PROVIDER=deepseek`：强制走 DeepSeek
- `TRANSLATION_PROVIDER=mymemory`：强制走公共接口（质量较低）

## 配置

### 设置快捷键

```bash
cd wayland-quick-translate
./set-shortcut.sh '<Super>z'
```

### 设置翻译语言

```bash
cd wayland-quick-translate
./set-languages.sh en zh-CN
```

### 直接用 gsettings 配置

```bash
export GSETTINGS_SCHEMA_DIR="$HOME/.local/share/gnome-shell/extensions/quicktranslate@codex.local/schemas"
gsettings set org.gnome.shell.extensions.quicktranslate translate-shortcut "['<Super>z']"
gsettings set org.gnome.shell.extensions.quicktranslate source-lang 'en'
gsettings set org.gnome.shell.extensions.quicktranslate target-lang 'zh-CN'
```

## Wayland 兼容说明（关键）

- 这是按 **GNOME Wayland 官方扩展机制** 实现，不依赖 X11 的全局键盘 hook。
- Wayland 天然限制“跨应用读内容”，所以本工具依赖选区剪贴板协议：
  - 大多数 GTK/Firefox/终端可用
  - 少数应用（如部分微信/Linux 客户端场景）不稳定，可能读到上一次选区；此时请先 `Ctrl+C` 再按快捷键

## 快捷键冲突建议

默认 `<Ctrl>z` 可能与“撤销”冲突。若冲突明显，建议改为：

- `<Super>z`
- `<Ctrl><Alt>z`
