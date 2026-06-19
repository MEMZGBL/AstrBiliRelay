import json
import os
import subprocess
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

PLATFORM_ID = "bilibili_dm"


def candidate_paths():
    user_profile = Path(os.environ.get("USERPROFILE", str(Path.home())))
    local_app_data = Path(os.environ.get("LOCALAPPDATA", user_profile / "AppData/Local"))
    yield user_profile / ".astrbot"
    yield Path.home() / ".astrbot"
    yield local_app_data / "AstrBot" / ".astrbot"


def find_astrbot_root():
    if os.environ.get("ASTRBOT_ROOT"):
        root = Path(os.environ["ASTRBOT_ROOT"])
        if (root / "data" / "cmd_config.json").exists():
            return root
    for root in candidate_paths():
        if (root / "data" / "cmd_config.json").exists():
            return root
    return Path(os.environ.get("ASTRBOT_ROOT", str(Path.home() / ".astrbot")))


def find_install_dir():
    candidates = []
    local_app_data = Path(os.environ.get("LOCALAPPDATA", ""))
    if local_app_data:
        candidates.append(local_app_data / "AstrBot")
    if os.environ.get("USERPROFILE"):
        candidates.append(Path(os.environ["USERPROFILE"]) / "AppData/Local/AstrBot")
    candidates.extend(
        [
            Path(r"D:\Users") / os.environ.get("USERNAME", "") / "AppData/Local/AstrBot",
            Path(r"C:\Users") / os.environ.get("USERNAME", "") / "AppData/Local/AstrBot",
        ]
    )
    for install_dir in candidates:
        if (install_dir / "backend" / "launch_backend.py").exists():
            return install_dir
    return None


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.astrbot_root = find_astrbot_root()
        self.install_dir = find_install_dir()
        self.config_path = self.astrbot_root / "data" / "cmd_config.json"
        self.log_dir = self.astrbot_root / "logs"
        self.out_log = self.log_dir / "bilibili-control-backend.out.log"
        self.err_log = self.log_dir / "bilibili-control-backend.err.log"

        self.title("AstrBot Bilibili Control")
        self.geometry("390x225")
        self.resizable(False, False)
        self.configure(bg="#f4f6f8")

        self.status_var = tk.StringVar(value="Reading...")
        self.detail_var = tk.StringVar(value="")

        tk.Label(
            self,
            text="Bilibili Private Message Auto Reply",
            font=("Microsoft YaHei UI", 13, "bold"),
            bg="#f4f6f8",
            fg="#20242a",
        ).pack(pady=(18, 6))

        self.status_label = tk.Label(
            self,
            textvariable=self.status_var,
            font=("Microsoft YaHei UI", 12),
            bg="#f4f6f8",
            fg="#20242a",
        )
        self.status_label.pack(pady=(0, 4))

        tk.Label(
            self,
            textvariable=self.detail_var,
            font=("Microsoft YaHei UI", 9),
            bg="#f4f6f8",
            fg="#667085",
            wraplength=350,
        ).pack(pady=(0, 14))

        button_frame = tk.Frame(self, bg="#f4f6f8")
        button_frame.pack()

        self.enable_btn = tk.Button(
            button_frame,
            text="Enable",
            width=12,
            command=lambda: self.apply_state(True),
            font=("Microsoft YaHei UI", 10),
        )
        self.enable_btn.grid(row=0, column=0, padx=6)

        self.disable_btn = tk.Button(
            button_frame,
            text="Disable",
            width=12,
            command=lambda: self.apply_state(False),
            font=("Microsoft YaHei UI", 10),
        )
        self.disable_btn.grid(row=0, column=1, padx=6)

        self.restart_btn = tk.Button(
            self,
            text="Restart AstrBot Backend",
            width=29,
            command=self.restart_backend_async,
            font=("Microsoft YaHei UI", 10),
        )
        self.restart_btn.pack(pady=(14, 0))

        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.refresh_status()

    def set_busy(self, busy):
        state = tk.DISABLED if busy else tk.NORMAL
        self.enable_btn.config(state=state)
        self.disable_btn.config(state=state)
        self.restart_btn.config(state=state)

    def load_config(self):
        with self.config_path.open("r", encoding="utf-8-sig") as f:
            return json.load(f)

    def save_config(self, cfg):
        self.config_path.write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8-sig",
        )

    def find_platform(self, cfg):
        for platform in cfg.get("platform", []):
            if platform.get("id") == PLATFORM_ID or platform.get("type") in (
                "bilibili_native",
                "bilibili",
            ):
                return platform
        return None

    def refresh_status(self):
        try:
            if not self.config_path.exists():
                self.status_var.set("AstrBot config not found")
                self.status_label.config(fg="#b42318")
                self.detail_var.set(str(self.config_path))
                return
            cfg = self.load_config()
            platform = self.find_platform(cfg)
            if not platform:
                self.status_var.set("Bilibili platform is not configured")
                self.status_label.config(fg="#b42318")
                self.detail_var.set("Run scripts/install_bilibili_adapter.ps1 first.")
                return
            enabled = bool(platform.get("enable"))
            self.status_var.set("Status: Enabled" if enabled else "Status: Disabled")
            self.status_label.config(fg="#067647" if enabled else "#b42318")
            self.detail_var.set(f"AstrBot root: {self.astrbot_root}")
        except Exception as exc:
            self.status_var.set("Failed to read config")
            self.status_label.config(fg="#b42318")
            self.detail_var.set(str(exc))

    def apply_state(self, enabled):
        self.set_busy(True)
        self.status_var.set("Updating config...")

        def worker():
            try:
                cfg = self.load_config()
                platform = self.find_platform(cfg)
                if not platform:
                    raise RuntimeError("bilibili_dm platform config was not found")
                platform["enable"] = enabled
                self.save_config(cfg)
                self.restart_backend()
                self.after(0, self.refresh_status)
            except Exception as exc:
                self.after(0, lambda: messagebox.showerror("Operation failed", str(exc)))
                self.after(0, self.refresh_status)
            finally:
                self.after(0, lambda: self.set_busy(False))

        threading.Thread(target=worker, daemon=True).start()

    def restart_backend_async(self):
        self.set_busy(True)
        self.status_var.set("Restarting AstrBot backend...")

        def worker():
            try:
                self.restart_backend()
                self.after(0, self.refresh_status)
            except Exception as exc:
                self.after(0, lambda: messagebox.showerror("Restart failed", str(exc)))
                self.after(0, self.refresh_status)
            finally:
                self.after(0, lambda: self.set_busy(False))

        threading.Thread(target=worker, daemon=True).start()

    def restart_backend(self):
        if not self.install_dir:
            raise RuntimeError("AstrBot install directory was not found")
        launch_backend = self.install_dir / "backend" / "launch_backend.py"
        backend_dir = self.install_dir / "backend"
        webui_dir = self.install_dir / "webui"
        pythonw = self.install_dir / "backend" / "python" / "pythonw.exe"
        python = self.install_dir / "backend" / "python" / "python.exe"
        python_exe = pythonw if pythonw.exists() else python

        self.stop_backend_processes()
        self.log_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["ASTRBOT_ROOT"] = str(self.astrbot_root)
        with self.out_log.open("w", encoding="utf-8") as out, self.err_log.open(
            "w", encoding="utf-8"
        ) as err:
            subprocess.Popen(
                [str(python_exe), str(launch_backend), "--webui-dir", str(webui_dir)],
                cwd=str(backend_dir),
                env=env,
                stdout=out,
                stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        time.sleep(3)

    def stop_backend_processes(self):
        ps = (
            "Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe'\" "
            "| Where-Object { $_.CommandLine -like '*launch_backend.py*' -and "
            "$_.CommandLine -like '*AstrBot*' } "
            "| ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        )
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=False,
        )
        time.sleep(1)


if __name__ == "__main__":
    App().mainloop()
