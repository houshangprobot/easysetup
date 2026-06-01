#!/usr/bin/env python3
import os
import sys
import json
import subprocess
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

# --- Configuration & Paths ---
PORT = 8585
CONFIG_PATHS = {
    "stormdns": {
        "binary": "stormdns",
        "config": "/etc/stormdns/client_config.toml",
        "resolvers": "/etc/stormdns/client_resolvers.txt",
        "termux_config": os.path.expanduser("~/.config/stormdns/client_config.toml"),
        "termux_resolvers": os.path.expanduser("~/.config/stormdns/client_resolvers.txt")
    },
    "masterdns": {
        "binary": "masterdns",
        "config": "/etc/masterdns/client_config.toml",
        "resolvers": "/etc/masterdns/client_resolvers.txt",
        "termux_config": os.path.expanduser("~/.config/masterdns/client_config.toml"),
        "termux_resolvers": os.path.expanduser("~/.config/masterdns/client_resolvers.txt")
    }
}

# In-memory process storage
processes = {
    "stormdns": None,
    "masterdns": None
}

log_buffers = {
    "stormdns": [],
    "masterdns": []
}

def get_actual_paths(tool):
    paths = CONFIG_PATHS[tool]
    # Check if Termux
    if os.path.exists("/data/data/com.termux"):
        return paths["binary"], paths["termux_config"], paths["termux_resolvers"]
    return paths["binary"], paths["config"], paths["resolvers"]

def read_file(path):
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"Error reading file: {str(e)}"

def write_file(path, content):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return True, "Saved successfully."
    except Exception as e:
        return False, str(e)

def check_status(tool):
    # 1. Check in-memory process
    proc = processes[tool]
    if proc and proc.poll() is None:
        return "running"
    
    # 2. Check if running system-wide via pgrep
    binary, _, _ = get_actual_paths(tool)
    try:
        result = subprocess.run(["pgrep", "-f", binary], capture_output=True, text=True)
        if result.returncode == 0:
            return "running"
    except Exception:
        pass
    
    return "stopped"

def log_reader(tool, proc):
    global log_buffers
    while proc.poll() is None:
        line = proc.stdout.readline()
        if line:
            log_buffers[tool].append(line.strip())
            if len(log_buffers[tool]) > 200:
                log_buffers[tool].pop(0)
        else:
            time.sleep(0.1)

def start_process(tool):
    if check_status(tool) == "running":
        return False, "Already running."
    
    binary, config_path, _ = get_actual_paths(tool)
    
    # Verify binary exists in path
    try:
        subprocess.run(["which", binary], check=True, capture_output=True)
    except subprocess.CalledProcessError:
        return False, f"Binary '{binary}' not installed or not in PATH."

    cmd = [binary]
    if os.path.exists(config_path):
        cmd += ["--config", config_path]
    
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        processes[tool] = proc
        log_buffers[tool] = [f"--- Starting {tool} ---"]
        
        # Start log reader thread
        t = threading.Thread(target=log_reader, args=(tool, proc), daemon=True)
        t.start()
        
        return True, "Started successfully."
    except Exception as e:
        return False, str(e)

def stop_process(tool):
    binary, _, _ = get_actual_paths(tool)
    
    # Stop internal process if exists
    proc = processes[tool]
    if proc:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        processes[tool] = None
    
    # Kill any dangling processes system-wide
    try:
        subprocess.run(["pkill", "-f", binary], capture_output=True)
    except Exception:
        pass
        
    log_buffers[tool].append(f"--- Stopped {tool} ---")
    return True, "Stopped successfully."

# --- HTTP Request Handler ---
class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Silence server logs to keep console clean
        pass

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML_TEMPLATE.encode("utf-8"))
        elif url.path == "/api/status":
            self.send_json({
                "stormdns": {
                    "status": check_status("stormdns"),
                    "logs": log_buffers["stormdns"][-40:]
                },
                "masterdns": {
                    "status": check_status("masterdns"),
                    "logs": log_buffers["masterdns"][-40:]
                }
            })
        elif url.path == "/api/config":
            query = parse_qs(url.query)
            tool = query.get("tool", [""])[0]
            if tool not in CONFIG_PATHS:
                self.send_error(400, "Invalid tool name")
                return
            
            _, config_path, resolvers_path = get_actual_paths(tool)
            self.send_json({
                "config": read_file(config_path),
                "resolvers": read_file(resolvers_path)
            })
        else:
            self.send_error(404, "Not Found")

    def do_POST(self):
        url = urlparse(self.path)
        content_length = int(self.headers.get("Content-Length", 0))
        post_data = self.rfile.read(content_length).decode("utf-8")
        
        try:
            data = json.loads(post_data)
        except Exception:
            self.send_error(400, "Invalid JSON")
            return

        if url.path == "/api/control":
            tool = data.get("tool")
            action = data.get("action")
            
            if tool not in CONFIG_PATHS or action not in ["start", "stop", "restart"]:
                self.send_json({"success": False, "message": "Invalid arguments"}, 400)
                return
                
            if action == "start":
                success, msg = start_process(tool)
            elif action == "stop":
                success, msg = stop_process(tool)
            elif action == "restart":
                stop_process(tool)
                time.sleep(1)
                success, msg = start_process(tool)
                
            self.send_json({"success": success, "message": msg})
            
        elif url.path == "/api/save":
            tool = data.get("tool")
            config_content = data.get("config")
            resolvers_content = data.get("resolvers")
            
            if tool not in CONFIG_PATHS:
                self.send_json({"success": False, "message": "Invalid tool name"}, 400)
                return
                
            _, config_path, resolvers_path = get_actual_paths(tool)
            
            ok1, msg1 = write_file(config_path, config_content)
            ok2, msg2 = write_file(resolvers_path, resolvers_content)
            
            if ok1 and ok2:
                self.send_json({"success": True, "message": "Configuration saved successfully."})
            else:
                self.send_json({"success": False, "message": f"Config: {msg1} | Resolvers: {msg2}"})
        else:
            self.send_error(404, "Not Found")

    def send_json(self, data, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode("utf-8"))

# --- Beautiful Glassmorphic UI HTML/CSS/JS Template ---
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>EasySetup DNS Dashboard</title>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;800&family=Fira+Code:wght@400;500&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-color: #0b0f19;
            --panel-bg: rgba(17, 24, 39, 0.7);
            --border-color: rgba(255, 255, 255, 0.08);
            --accent-green: #10b981;
            --accent-red: #ef4444;
            --accent-blue: #3b82f6;
            --accent-cyan: #06b6d4;
            --text-main: #f3f4f6;
            --text-muted: #9ca3af;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
            font-family: 'Outfit', sans-serif;
            transition: all 0.2s ease;
        }

        body {
            background-color: var(--bg-color);
            color: var(--text-main);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            background-image: 
                radial-gradient(at 0% 0%, rgba(59, 130, 246, 0.15) 0px, transparent 50%),
                radial-gradient(at 100% 100%, rgba(16, 185, 129, 0.1) 0px, transparent 50%);
            overflow-x: hidden;
        }

        header {
            padding: 1.5rem 2rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid var(--border-color);
            background: rgba(11, 15, 25, 0.8);
            backdrop-filter: blur(12px);
            z-index: 10;
        }

        header h1 {
            font-size: 1.8rem;
            font-weight: 800;
            background: linear-gradient(135deg, #06b6d4, #10b981);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }

        header .badge {
            background: rgba(255, 255, 255, 0.05);
            padding: 0.4rem 0.8rem;
            border-radius: 9999px;
            font-size: 0.85rem;
            border: 1px solid var(--border-color);
            color: var(--accent-cyan);
        }

        main {
            flex: 1;
            max-width: 1400px;
            width: 100%;
            margin: 0 auto;
            padding: 2rem;
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(600px, 1fr));
            gap: 2rem;
        }

        @media (max-width: 768px) {
            main {
                grid-template-columns: 1fr;
                padding: 1rem;
            }
        }

        .card {
            background: var(--panel-bg);
            border-radius: 20px;
            border: 1px solid var(--border-color);
            backdrop-filter: blur(16px);
            padding: 2rem;
            display: flex;
            flex-direction: column;
            gap: 1.5rem;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.3);
            position: relative;
            overflow: hidden;
        }

        .card::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 4px;
            background: linear-gradient(90deg, transparent, var(--accent-blue), transparent);
        }

        .storm-card::before {
            background: linear-gradient(90deg, transparent, var(--accent-cyan), transparent);
        }

        .master-card::before {
            background: linear-gradient(90deg, transparent, var(--accent-green), transparent);
        }

        .card-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .card-title {
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }

        .card-title h2 {
            font-size: 1.6rem;
            font-weight: 800;
        }

        .status-indicator {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            font-size: 0.9rem;
            font-weight: 600;
            padding: 0.3rem 0.8rem;
            border-radius: 9999px;
            border: 1px solid transparent;
        }

        .status-indicator.running {
            background: rgba(16, 185, 129, 0.1);
            color: var(--accent-green);
            border-color: rgba(16, 185, 129, 0.2);
        }

        .status-indicator.stopped {
            background: rgba(239, 68, 68, 0.1);
            color: var(--accent-red);
            border-color: rgba(239, 68, 68, 0.2);
        }

        .dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            display: inline-block;
        }

        .status-indicator.running .dot {
            background-color: var(--accent-green);
            box-shadow: 0 0 10px var(--accent-green);
            animation: pulse 1.5s infinite;
        }

        .status-indicator.stopped .dot {
            background-color: var(--accent-red);
        }

        @keyframes pulse {
            0% { transform: scale(1); opacity: 1; }
            50% { transform: scale(1.3); opacity: 0.5; }
            100% { transform: scale(1); opacity: 1; }
        }

        .control-panel {
            display: flex;
            gap: 1rem;
        }

        .btn {
            flex: 1;
            padding: 0.75rem 1rem;
            border-radius: 12px;
            border: none;
            font-weight: 600;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 0.5rem;
            font-size: 0.95rem;
        }

        .btn-start {
            background: linear-gradient(135deg, #10b981, #059669);
            color: white;
            box-shadow: 0 4px 14px rgba(16, 185, 129, 0.3);
        }

        .btn-start:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(16, 185, 129, 0.4);
        }

        .btn-stop {
            background: linear-gradient(135deg, #ef4444, #dc2626);
            color: white;
            box-shadow: 0 4px 14px rgba(239, 68, 68, 0.3);
        }

        .btn-stop:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(239, 68, 68, 0.4);
        }

        .btn-restart {
            background: rgba(255, 255, 255, 0.05);
            color: var(--text-main);
            border: 1px solid var(--border-color);
        }

        .btn-restart:hover {
            background: rgba(255, 255, 255, 0.1);
            transform: translateY(-2px);
        }

        .editor-section {
            display: flex;
            flex-direction: column;
            gap: 0.75rem;
        }

        .editor-tabs {
            display: flex;
            border-bottom: 1px solid var(--border-color);
            gap: 1rem;
        }

        .tab {
            padding: 0.5rem 1rem;
            cursor: pointer;
            color: var(--text-muted);
            border-bottom: 2px solid transparent;
            font-weight: 600;
            font-size: 0.95rem;
        }

        .tab.active {
            color: var(--text-main);
            border-bottom-color: var(--accent-cyan);
        }

        .editor-container {
            position: relative;
        }

        textarea {
            width: 100%;
            height: 180px;
            background: rgba(0, 0, 0, 0.3);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 1rem;
            color: #38bdf8;
            font-family: 'Fira Code', monospace;
            font-size: 0.85rem;
            resize: vertical;
            outline: none;
        }

        textarea:focus {
            border-color: var(--accent-cyan);
            box-shadow: 0 0 10px rgba(6, 182, 212, 0.2);
        }

        .btn-save {
            align-self: flex-end;
            padding: 0.5rem 1.5rem;
            background: rgba(6, 182, 212, 0.1);
            color: var(--accent-cyan);
            border: 1px solid rgba(6, 182, 212, 0.3);
            border-radius: 8px;
            font-weight: 600;
            cursor: pointer;
        }

        .btn-save:hover {
            background: rgba(6, 182, 212, 0.2);
        }

        .logs-section {
            display: flex;
            flex-direction: column;
            gap: 0.5rem;
        }

        .logs-title {
            font-size: 0.95rem;
            color: var(--text-muted);
            font-weight: 600;
        }

        .logs-terminal {
            height: 200px;
            background: #05070c;
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 1rem;
            overflow-y: auto;
            font-family: 'Fira Code', monospace;
            font-size: 0.8rem;
            color: #a7f3d0;
            display: flex;
            flex-direction: column;
            gap: 0.25rem;
        }

        .log-line {
            white-space: pre-wrap;
            word-break: break-all;
        }

        .log-error {
            color: #fca5a5;
        }

        .log-info {
            color: #38bdf8;
        }

        footer {
            text-align: center;
            padding: 2rem;
            color: var(--text-muted);
            font-size: 0.9rem;
            border-top: 1px solid var(--border-color);
            background: rgba(11, 15, 25, 0.5);
        }
    </style>
</head>
<body>

    <header>
        <h1>⚡ EasySetup DNS Dashboard</h1>
        <div class="badge">Running on port 8585</div>
    </header>

    <main>
        <!-- StormDNS Client -->
        <div class="card storm-card">
            <div class="card-header">
                <div class="card-title">
                    <h2>StormDNS</h2>
                </div>
                <div id="storm-status" class="status-indicator stopped">
                    <span class="dot"></span> <span class="status-text">Stopped</span>
                </div>
            </div>

            <div class="control-panel">
                <button class="btn btn-start" onclick="control('stormdns', 'start')">▶ Start</button>
                <button class="btn btn-stop" onclick="control('stormdns', 'stop')">■ Stop</button>
                <button class="btn btn-restart" onclick="control('stormdns', 'restart')">🔄 Restart</button>
            </div>

            <div class="editor-section">
                <div class="editor-tabs">
                    <div id="storm-tab-config" class="tab active" onclick="switchTab('stormdns', 'config')">client_config.toml</div>
                    <div id="storm-tab-resolvers" class="tab" onclick="switchTab('stormdns', 'resolvers')">client_resolvers.txt</div>
                </div>
                <div class="editor-container">
                    <textarea id="storm-editor" spellcheck="false"></textarea>
                </div>
                <button class="btn-save" onclick="saveConfig('stormdns')">💾 Save Config</button>
            </div>

            <div class="logs-section">
                <div class="logs-title">System Output / Logs</div>
                <div id="storm-logs" class="logs-terminal"></div>
            </div>
        </div>

        <!-- MasterDnsVPN Client -->
        <div class="card master-card">
            <div class="card-header">
                <div class="card-title">
                    <h2>MasterDnsVPN</h2>
                </div>
                <div id="master-status" class="status-indicator stopped">
                    <span class="dot"></span> <span class="status-text">Stopped</span>
                </div>
            </div>

            <div class="control-panel">
                <button class="btn btn-start" onclick="control('masterdns', 'start')">▶ Start</button>
                <button class="btn btn-stop" onclick="control('masterdns', 'stop')">■ Stop</button>
                <button class="btn btn-restart" onclick="control('masterdns', 'restart')">🔄 Restart</button>
            </div>

            <div class="editor-section">
                <div class="editor-tabs">
                    <div id="master-tab-config" class="tab active" onclick="switchTab('masterdns', 'config')">client_config.toml</div>
                    <div id="master-tab-resolvers" class="tab" onclick="switchTab('masterdns', 'resolvers')">client_resolvers.txt</div>
                </div>
                <div class="editor-container">
                    <textarea id="master-editor" spellcheck="false"></textarea>
                </div>
                <button class="btn-save" onclick="saveConfig('masterdns')">💾 Save Config</button>
            </div>

            <div class="logs-section">
                <div class="logs-title">System Output / Logs</div>
                <div id="master-logs" class="logs-terminal"></div>
            </div>
        </div>
    </main>

    <footer>
        EasySetup DNS Client Dashboard — Premium Web Control Panel.
    </footer>

    <script>
        const configData = {
            stormdns: { activeTab: 'config', config: '', resolvers: '' },
            masterdns: { activeTab: 'config', config: '', resolvers: '' }
        };

        // Switch Tabs
        function switchTab(tool, tab) {
            configData[tool].activeTab = tab;
            document.getElementById(`${tool}-tab-config`).classList.toggle('active', tab === 'config');
            document.getElementById(`${tool}-tab-resolvers`).classList.toggle('active', tab === 'resolvers');
            
            const editor = document.getElementById(`${tool}-editor`);
            editor.value = configData[tool][tab];
        }

        // Fetch Status and Logs
        async function fetchStatus() {
            try {
                const res = await fetch('/api/status');
                const data = await res.json();
                
                ['stormdns', 'masterdns'].forEach(tool => {
                    const statusDiv = document.getElementById(`${tool}-status`);
                    const statusText = statusDiv.querySelector('.status-text');
                    const isRunning = data[tool].status === 'running';
                    
                    statusDiv.className = `status-indicator ${isRunning ? 'running' : 'stopped'}`;
                    statusText.textContent = isRunning ? 'Running' : 'Stopped';

                    // Update Logs
                    const logsDiv = document.getElementById(`${tool}-logs`);
                    const isScrolledToBottom = logsDiv.scrollHeight - logsDiv.clientHeight <= logsDiv.scrollTop + 10;
                    
                    logsDiv.innerHTML = data[tool].logs.map(line => {
                        let className = 'log-line';
                        if (line.toLowerCase().includes('err') || line.toLowerCase().includes('fail')) {
                            className += ' log-error';
                        } else if (line.startsWith('---')) {
                            className += ' log-info';
                        }
                        return `<div class="${className}">${escapeHtml(line)}</div>`;
                    }).join('');

                    if (isScrolledToBottom) {
                        logsDiv.scrollTop = logsDiv.scrollHeight;
                    }
                });
            } catch (err) {
                console.error("Error fetching status:", err);
            }
        }

        // Fetch configs
        async function fetchConfigs() {
            for (const tool of ['stormdns', 'masterdns']) {
                try {
                    const res = await fetch(`/api/config?tool=${tool}`);
                    const data = await res.json();
                    configData[tool].config = data.config;
                    configData[tool].resolvers = data.resolvers;
                    
                    // Populate active tab
                    document.getElementById(`${tool}-editor`).value = configData[tool][configData[tool].activeTab];
                } catch (err) {
                    console.error(`Error fetching config for ${tool}:`, err);
                }
            }
        }

        // Control process
        async function control(tool, action) {
            try {
                const res = await fetch('/api/control', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ tool, action })
                });
                const data = await res.json();
                if (!data.success) {
                    alert(`Action failed: ${data.message}`);
                }
            } catch (err) {
                alert(`Error connecting to server: ${err}`);
            }
        }

        // Save Config
        async function saveConfig(tool) {
            const activeTab = configData[tool].activeTab;
            const editorVal = document.getElementById(`${tool}-editor`).value;
            configData[tool][activeTab] = editorVal;

            try {
                const res = await fetch('/api/save', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        tool,
                        config: configData[tool].config,
                        resolvers: configData[tool].resolvers
                    })
                });
                const data = await res.json();
                alert(data.message);
            } catch (err) {
                alert(`Error saving configuration: ${err}`);
            }
        }

        function escapeHtml(text) {
            return text
                .replace(/&/g, "&amp;")
                .replace(/</g, "&lt;")
                .replace(/>/g, "&gt;")
                .replace(/"/g, "&quot;")
                .replace(/'/g, "&#039;");
        }

        // Auto Refresh Loop
        fetchConfigs();
        setInterval(fetchStatus, 1500);
    </script>
</body>
</html>
"""

def main():
    # Make sure we run in the background if requested, or just listen normally
    print("==================================================")
    print("⚡ EasySetup DNS Client Web UI Dashboard ⚡")
    print(f"Listening on: http://localhost:{PORT}")
    print("==================================================")
    
    server = HTTPServer(("0.0.0.0", PORT), DashboardHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Web UI Dashboard server...")
        # Stop any running processes
        stop_process("stormdns")
        stop_process("masterdns")
        server.server_close()

if __name__ == "__main__":
    main()
