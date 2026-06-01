# ⚡ EasySetup for StormDNS & MasterDnsVPN ⚡

Automated cross-platform easy setup scripts to install StormDNS and MasterDnsVPN clients with a single command. 

These scripts automatically:
1. Detect your Operating System (Linux, MacOS, Termux, Windows).
2. Detect your Architecture (AMD64, ARM64, ARMV5/6/7, X86, MIPS, RISCV64).
3. Install any missing prerequisites (`curl`, `tar`, `unzip`, `jq`).
4. Fetch and download the latest release client directly from GitHub.
5. Register the `stormdns` and `masterdns` commands system-wide.
6. Copy configuration template files to proper paths (`/etc` or Termux `$HOME/.config`).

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

## 🛠️ Requirements & Troubleshooting
* **Linux / MacOS**: Run with root privileges (or use `sudo` if requested).
* **Termux (Android)**: Run directly without root! The scripts will automatically handle setup inside Termux environments and install to your local path.
* **Windows**: Works inside compatible Bash terminals like Git Bash, MSYS2, or Cygwin.
