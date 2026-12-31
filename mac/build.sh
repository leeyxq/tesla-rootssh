#!/bin/sh
# 构建 RootSSH.app（编译 SwiftUI + 打包脚本/依赖 + ad-hoc 签名）
set -e
cd "$(dirname "$0")"
APP="app/RootSSH.app"
BIN="app/RootSSH/main.swift app/RootSSH/DiskWriter.swift"
SCRIPTS="$APP/Contents/Resources/scripts"

echo "[1/5] 编译 SwiftUI ..."
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
# 目标 macOS 13.0：deployment target 不能跟着本机 SDK 走（2026 的 Xcode 26 默认
# 产物 minos 26.0，macOS 15 直接拒绝启动）。同时出 arm64 + x86_64 做 universal。
DEPLOY=13.0
SDK="$(xcrun --show-sdk-path)"
# Xcode 26+ 的命令行 swiftc 不会自动加载 SwiftUI 宏插件（@State 等会报
# "SwiftUIMacros.StateMacro could not be found"），指向平台自带的插件目录。旧 Xcode 没有该目录则跳过。
PLUGIN_FLAG=""
PLUGIN_DIR="$(xcode-select -p)/Platforms/MacOSX.platform/Developer/usr/lib/swift/host/plugins"
[ -d "$PLUGIN_DIR" ] && PLUGIN_FLAG="-plugin-path $PLUGIN_DIR"
BIN_ARM="$(mktemp -u).arm64"
BIN_X86="$(mktemp -u).x86_64"
swiftc -swift-version 5 -parse-as-library -O \
    -target arm64-apple-macosx$DEPLOY -sdk "$SDK" \
    $PLUGIN_FLAG \
    -framework SwiftUI -framework AppKit $BIN -o "$BIN_ARM"
swiftc -swift-version 5 -parse-as-library -O \
    -target x86_64-apple-macosx$DEPLOY -sdk "$SDK" \
    $PLUGIN_FLAG \
    -framework SwiftUI -framework AppKit $BIN -o "$BIN_X86"
lipo -create "$BIN_ARM" "$BIN_X86" -output "$APP/Contents/MacOS/RootSSH"
rm -f "$BIN_ARM" "$BIN_X86"

echo "[2/5] 拷贝后端脚本 ..."
mkdir -p "$SCRIPTS"
cp agent_server.py rev_ssh_server.py fixip.template.sh a.sh \
   usbdisk.py netinfo.py make_fixip.py make_usb.py car_config.py ../shared/config_snapshot.py catalog.tsv \
   mcu_mod.py qtcarserver.py car_patch.py tesla_groups.py \
   sr_enhance.py lane_smooth_data.py eap_mod.py restore.py trs_state.py \
   lvm_usb.py "$SCRIPTS/"
cp -R ssh "$SCRIPTS/"
# 仓库里的私钥是 0644；OpenSSH 要求私钥不可被其他用户读取，否则拒绝加载
# （"UNPROTECTED PRIVATE KEY FILE"），打包时统一收窄权限
chmod 600 "$SCRIPTS"/ssh/id_tesla "$SCRIPTS"/ssh/id_rev "$SCRIPTS"/ssh/host_rev_key
cp -R lvm "$SCRIPTS/"

echo "[3/5] 安装运行依赖到 _vendor ..."
# 应用运行时用的是系统 /usr/bin/python3（见 main.swift Paths.python），_vendor 里的
# 二进制包必须与它同版本。优先使用由系统解释器创建的 .venv39，其次才是 .venv。
PIP=".venv/bin/pip"
[ -x .venv39/bin/pip ] || /usr/bin/python3 -m venv .venv39 2>/dev/null
[ -x .venv39/bin/pip ] && PIP=".venv39/bin/pip"
"$PIP" install -q --target "$SCRIPTS/_vendor" asyncssh
find "$SCRIPTS/_vendor" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true

echo "[4/5] Info.plist + 图标 ..."
# 仓库内的实际位置是 app/RootSSH/Info.plist 与 ../assets/mac-AppIcon.icns；
# 兼容曾经放在 mac/app 与 mac/ 下的本地文件。
PLIST="app/Info.plist"; [ -f "$PLIST" ] || PLIST="app/RootSSH/Info.plist"
ICON="AppIcon.icns";   [ -f "$ICON" ]   || ICON="../assets/mac-AppIcon.icns"
cp "$PLIST" "$APP/Contents/Info.plist"
cp "$ICON" "$APP/Contents/Resources/AppIcon.icns"

echo "[5/5] 签名（持久证书，保证 TCC 授权跨版本有效）..."
# CI 等无钥匙串环境可设置 ROOTSSH_SKIP_SIGN=1 跳过持久证书签名，直接 ad-hoc。
if [ -f ./sign.sh ] && [ -z "${ROOTSSH_SKIP_SIGN:-}" ]; then
    # 签名失败（例如 ~/Library/Application Support/TeslaRootSSH 不可写）不应让整个构建中止
    sh ./sign.sh "$APP" || echo "  ⚠️ sign.sh 失败，退回 ad-hoc 签名"
else
    echo "  ⚠️ 找不到 sign.sh，退回 ad-hoc 签名"
fi
if ! codesign --verify "$APP" >/dev/null 2>&1; then
    echo "  ⚠️ ad-hoc 签名：每次重建都会让「完全磁盘访问」授权失效"
    codesign --force --deep --sign - "$APP"
fi
codesign --verify --verbose=2 "$APP" 2>&1 | tail -2
echo "  · designated requirement:"
codesign -d -r- "$APP" 2>&1 | tail -1

echo "[✓] 构建完成: $APP"
du -sh "$APP"
