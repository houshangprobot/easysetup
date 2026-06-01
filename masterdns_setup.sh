#!/usr/bin/env bash
set -euo pipefail

REPO="masterking32/MasterDnsVPN"
PREFIX="MasterDnsVPN_Client"
CMD="masterdns"
INSTALL="/usr/local/bin"
TEMP=""
API="https://api.github.com/repos/${REPO}/releases/latest"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'

info()  { echo -e "${GREEN}[✔]${NC} $*"; }
warn()  { echo -e "${YELLOW}[⚠]${NC} $*"; }
error() { echo -e "${RED}[✘]${NC} $*"; }
step()  { echo -e "${CYAN}[→]${NC} $*"; }

cleanup() { [[ -n "$TEMP" && -d "$TEMP" ]] && rm -rf "$TEMP"; }
trap cleanup EXIT

echo -e "${CYAN}${BOLD}"
echo "╔══════════════════════════════════════════════╗"
echo "║      🔒 MasterDnsVPN Easy Setup 🔒          ║"
echo "╚══════════════════════════════════════════════╝"
echo -e "${NC}"

# Root / Termux check
if [[ $EUID -ne 0 ]]; then
    if [[ -d "/data/data/com.termux" ]]; then
        INSTALL="$HOME/.local/bin"; mkdir -p "$INSTALL"
        warn "Termux detected — installing to ${INSTALL}"
    else
        error "Run as root: sudo bash $0"; exit 1
    fi
fi

# Detect OS
detect_os() {
    local os; os="$(uname -s | tr '[:upper:]' '[:lower:]')"
    case "$os" in
        linux)  [[ -d "/data/data/com.termux" ]] && echo "Termux" || echo "Linux" ;;
        darwin) echo "MacOS" ;;
        mingw*|msys*|cygwin*) echo "Windows" ;;
        *) error "Unsupported OS: $os"; exit 1 ;;
    esac
}

# Detect Arch
detect_arch() {
    local a; a="$(uname -m)"
    case "$a" in
        x86_64|amd64)     echo "AMD64" ;;
        aarch64|arm64)    echo "ARM64" ;;
        armv7*|armv7l)    echo "ARMV7" ;;
        armv6*|armv6l)    echo "ARMV6" ;;
        armv5*|armv5l)    echo "ARMV5" ;;
        i386|i686|x86)    echo "X86" ;;
        mips64)           echo "MIPS64" ;;
        mips)             echo "MIPS" ;;
        riscv64)          echo "RISCV64" ;;
        *) error "Unsupported arch: $a"; exit 1 ;;
    esac
}

# Install prerequisites
install_prereqs() {
    step "Checking prerequisites..."
    local m=()
    command -v curl &>/dev/null || command -v wget &>/dev/null || m+=("curl")
    command -v tar &>/dev/null || m+=("tar")
    command -v unzip &>/dev/null || m+=("unzip")
    command -v jq &>/dev/null || m+=("jq")
    command -v python3 &>/dev/null || m+=("python3")
    [[ ${#m[@]} -eq 0 ]] && { info "All prerequisites OK."; return; }
    warn "Installing: ${m[*]}"
    if command -v apt-get &>/dev/null; then apt-get update -qq && apt-get install -y -qq "${m[@]}"
    elif command -v yum &>/dev/null; then yum install -y -q "${m[@]}"
    elif command -v dnf &>/dev/null; then dnf install -y -q "${m[@]}"
    elif command -v pacman &>/dev/null; then pacman -Sy --noconfirm "${m[@]}"
    elif command -v apk &>/dev/null; then apk add --no-cache "${m[@]}"
    elif command -v pkg &>/dev/null; then pkg install -y "${m[@]}"
    elif command -v brew &>/dev/null; then brew install "${m[@]}"
    else error "Install manually: ${m[*]}"; exit 1; fi
    info "Prerequisites installed."
}

dl() {
    if command -v curl &>/dev/null; then curl -fsSL -o "$2" "$1"
    else wget -q -O "$2" "$1"; fi
}
fetch() {
    if command -v curl &>/dev/null; then curl -fsSL "$1"
    else wget -q -O- "$1"; fi
}

OS="$(detect_os)"; ARCH="$(detect_arch)"
info "Detected: OS=${BOLD}${OS}${NC}, Arch=${BOLD}${ARCH}${NC}"
install_prereqs

EXT="tar.gz"; [[ "$OS" == "Windows" ]] && EXT="zip"
ASSET="${PREFIX}_${OS}_${ARCH}.${EXT}"

step "Fetching latest release..."
JSON="$(fetch "$API")"
URL="$(echo "$JSON" | jq -r --arg n "$ASSET" '.assets[]|select(.name==$n)|.browser_download_url')"

if [[ -z "$URL" || "$URL" == "null" ]] && [[ "$OS" == "Linux" ]]; then
    ASSET="${PREFIX}_Linux-Legacy_${ARCH}.${EXT}"
    URL="$(echo "$JSON" | jq -r --arg n "$ASSET" '.assets[]|select(.name==$n)|.browser_download_url')"
fi
[[ -z "$URL" || "$URL" == "null" ]] && { error "Asset not found: $ASSET"; exit 1; }

VER="$(echo "$JSON" | jq -r '.tag_name')"
info "Version: ${BOLD}${VER}${NC} — Asset: ${ASSET}"

TEMP="$(mktemp -d)"
step "Downloading..."
dl "$URL" "${TEMP}/${ASSET}"
info "Download complete."

step "Extracting..."
EDIR="${TEMP}/ex"; mkdir -p "$EDIR"
if [[ "$ASSET" == *.tar.gz ]]; then tar -xzf "${TEMP}/${ASSET}" -C "$EDIR"
else unzip -qo "${TEMP}/${ASSET}" -d "$EDIR"; fi
info "Extracted."

BIN="$(find "$EDIR" -type f \( -name "MasterDns*" -o -name "masterdns*" \) \
    ! -name "*.yaml" ! -name "*.yml" ! -name "*.json" ! -name "*.conf" \
    ! -name "*.txt" ! -name "*.md" | head -n1)"
[[ -z "$BIN" ]] && BIN="$(find "$EDIR" -type f -executable | head -n1)"
[[ -z "$BIN" ]] && { error "No executable found."; exit 1; }
info "Binary: $(basename "$BIN")"

# Copy configs
CFGS="$(find "$EDIR" -type f \( -name "*.yaml" -o -name "*.yml" -o -name "*.json" -o -name "*.conf" \) 2>/dev/null || true)"
if [[ -n "$CFGS" ]]; then
    CDIR="/etc/masterdns"; [[ -d "/data/data/com.termux" ]] && CDIR="$HOME/.config/masterdns"
    mkdir -p "$CDIR"
    echo "$CFGS" | while IFS= read -r f; do cp "$f" "$CDIR/"; done
    info "Configs → ${CDIR}/"
fi

step "Installing to ${INSTALL}/${CMD}..."
chmod +x "$BIN"
cp "$BIN" "${INSTALL}/${CMD}"
chmod 755 "${INSTALL}/${CMD}"

step "Installing Premium Web UI Dashboard..."
dl "https://raw.githubusercontent.com/houshangprobot/easysetup/main/webui.py" "${INSTALL}/dns-dashboard"
chmod +x "${INSTALL}/dns-dashboard"
info "Web UI installed as command: dns-dashboard"

# PATH check
if ! echo "$PATH" | tr ':' '\n' | grep -qx "$INSTALL"; then
    for rc in "$HOME/.bashrc" "$HOME/.zshrc" "$HOME/.profile"; do
        if [[ -f "$rc" ]] && ! grep -q "${INSTALL}" "$rc" 2>/dev/null; then
            echo "export PATH=\"${INSTALL}:\$PATH\"" >> "$rc"
            warn "Added ${INSTALL} to PATH in ${rc}"
            break
        fi
    done
fi

echo ""
echo -e "${GREEN}${BOLD}  ✅ MasterDnsVPN & Web UI installed successfully!${NC}"
echo -e "  Version: ${VER}"
echo -e "  Command: ${CYAN}${BOLD}${CMD}${NC}"
echo -e "  Path:    ${INSTALL}/${CMD}"
echo -e "  Web UI:  Start with ${CYAN}${BOLD}dns-dashboard${NC} (runs on http://localhost:8585)"
echo -e "  Run '${CYAN}${BOLD}${CMD}${NC}' to start directly."
echo ""

