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
./setup-gnome-shortcut-ocr.sh '<Alt><Shift>z'
```

触发命令脚本是：

`wayland-quick-translate/bin/quicktranslate-run.sh`
`wayland-quick-translate/bin/quicktranslate-ocr.sh`

默认会弹出可拖动窗口（支持置顶开关与复制译文），如果 GUI 启动失败才回退到系统通知。

## 截图翻译（OCR）

- 快捷键：建议 `<Alt><Shift>z`
- 交互：按快捷键 -> 框选截图区域 -> OCR 提取英文 -> 复用同一翻译链路 -> 弹同款悬浮窗

依赖：

```bash
sudo apt install gnome-screenshot tesseract-ocr tesseract-ocr-eng
```

可在 `.env` 调整：

```bash
OCR_LANG=eng
OCR_PSM=6
```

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
