# ⚡ EasySetup for StormDNS & MasterDnsVPN ⚡

Automated cross-platform easy setup scripts to install StormDNS and MasterDnsVPN clients with a single command. 

These scripts automatically:
1. Detect your Operating System (Linux, MacOS, Termux, Windows).
2. Detect your Architecture (AMD64, ARM64, ARMV5/6/7, X86, MIPS, RISCV64).
3. Install any missing prerequisites (`curl`, `tar`, `unzip`, `jq`, `python3`).
4. Fetch and download the latest release client directly from GitHub.
5. Register the `stormdns` and `masterdns` commands system-wide.
6. Copy configuration template files to proper paths (`/etc` or Termux `$HOME/.config`).
7. **Install the Premium Web UI Dashboard** as a global command: `dns-dashboard`.

---

## 🚀 Single-Command Installation

### 1. StormDNS Client
Simply run the following command in your terminal:
```bash
bash <(curl -fsSL https://raw.githubusercontent.com/houshangprobot/easysetup/main/stormdns_setup.sh)
```

### 2. MasterDnsVPN Client
Simply run the following command in your terminal:
```bash
bash <(curl -fsSL https://raw.githubusercontent.com/houshangprobot/easysetup/main/masterdns_setup.sh)
```

---

## 🎨 Premium Web UI Dashboard

The setup scripts automatically install a gorgeous, dependency-free glassmorphic web control panel. To launch the Web UI:
```bash
dns-dashboard
```
Then open **[http://localhost:8585](http://localhost:8585)** in your browser!

### ✨ Features:
* **One-Click Controls**: Start, stop, or restart both clients with sleek toggle buttons.
* **Integrated Config Editors**: Edit `client_config.toml` and `client_resolvers.txt` right inside your browser!
* **Live Terminals**: Stream client stdout/stderr logs in real-time.
* **Responsive Dark Theme**: Extremely modern dark interface utilizing modern typography and glassmorphism.

---

## 🛠️ Requirements & Troubleshooting
* **Linux / MacOS**: Run setup with root privileges (or use `sudo` if requested).
* **Termux (Android)**: Run directly without root! The scripts will automatically handle setup inside Termux environments and install to your local path.
* **Windows**: Works inside compatible Bash terminals like Git Bash, MSYS2, or Cygwin.

