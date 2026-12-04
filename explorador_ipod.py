#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Explorador de solo lectura para un iPod touch con jailbreak (SFTP)."""
import os
import posixpath
import queue
import re
import socket
import stat
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    import paramiko
except ImportError:
    paramiko = None

HOSTS = os.path.join(os.path.expanduser("~"), ".explorador_ipod_hosts")
RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM\d|LPT\d)(\..*)?$", re.I)


def safe_name(name):
    """Convierte un nombre del iPod en uno válido para Windows."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).rstrip(" .") or "_"
    return "_" + name if RESERVED.match(name) else name


def free_path(path):
    """No sobrescribe: agrega (2), (3)... si el destino ya existe."""
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(path):
        path = f"{base} ({n}){ext}"
        n += 1
    return path


def start_usb():
    """Abre un túnel por cable: un puerto local libre -> puerto 22 del iPod."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    tunnel = subprocess.Popen(
        [sys.executable, "-m", "pymobiledevice3", "usbmux", "forward", str(port), "22"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    if tunnel.poll() is not None:
        raise RuntimeError("No se pudo abrir el túnel USB. ¿Instalaste pymobiledevice3?")
    return tunnel, port


def download(sftp, remote, folder, errors):
    """Copia un archivo o carpeta. Omite enlaces y archivos especiales."""
    try:
        mode = sftp.lstat(remote).st_mode
        local = free_path(os.path.join(folder, safe_name(posixpath.basename(remote))))
        if stat.S_ISDIR(mode):
            os.makedirs(local)
            for name in sftp.listdir(remote):
                download(sftp, posixpath.join(remote, name), local, errors)
        elif stat.S_ISREG(mode):
            sftp.get(remote, local)
        else:
            errors.append(f"{remote}: omitido (enlace o archivo especial)")
    except Exception as e:
        errors.append(f"{remote}: {e}")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Explorador de iPod")
        self.geometry("760x500")
        self.client = self.sftp = self.tunnel = None
        self.path = "/"
        self.busy = False
        self.results = queue.Queue()

        top = ttk.Frame(self, padding=6)
        top.pack(fill="x")
        self.usb = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="USB", variable=self.usb).pack(side="left")
        self.fields = {}
        for label, default, width in (("IP", "", 16), ("Usuario", "root", 10), ("Contraseña", "", 14)):
            ttk.Label(top, text=label).pack(side="left", padx=(6, 2))
            entry = ttk.Entry(top, width=width, show="*" if label == "Contraseña" else "")
            entry.insert(0, default)
            entry.pack(side="left")
            self.fields[label] = entry
        ttk.Button(top, text="Conectar", command=self.connect).pack(side="left", padx=8)

        nav = ttk.Frame(self, padding=(6, 0))
        nav.pack(fill="x")
        ttk.Button(nav, text="Subir nivel", command=lambda: self.open(posixpath.dirname(self.path))).pack(side="left")
        ttk.Button(nav, text="Notas de voz", command=lambda: self.open("/var/mobile/Media/Recordings")).pack(side="left", padx=4)
        ttk.Button(nav, text="Fotos", command=lambda: self.open("/var/mobile/Media/DCIM")).pack(side="left")
        ttk.Button(nav, text="Copiar a la PC", command=self.copy).pack(side="right")

        self.tree = ttk.Treeview(self, columns=("size",), selectmode="extended")
        self.tree.heading("#0", text="Nombre")
        self.tree.heading("size", text="Tamaño (bytes)")
        self.tree.column("size", width=140, stretch=False, anchor="e")
        self.tree.pack(fill="both", expand=True, padx=6, pady=6)
        self.tree.bind("<Double-1>", self.enter)

        self.status = ttk.Label(self, text="Sin conexión", padding=6)
        self.status.pack(fill="x")
        self.after(100, self.poll)

    def run(self, message, work, done):
        """Ejecuta una tarea de red sin congelar la ventana."""
        if self.busy:
            return
        self.busy = True
        self.status["text"] = message

        def task():
            try:
                self.results.put((done, work(), None))
            except Exception as e:
                self.results.put((done, None, e))

        threading.Thread(target=task, daemon=True).start()

    def poll(self):
        try:
            done, value, error = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            if error:
                self.status["text"] = "Error"
                messagebox.showerror("Error", str(error) or type(error).__name__)
            else:
                done(value)
        self.after(100, self.poll)

    def connect(self):
        host, user, password = (f.get() for f in self.fields.values())

        usb = self.usb.get()

        def work():
            if self.tunnel:
                self.tunnel.terminate()
                self.tunnel = None
            address, port = host.strip(), 22
            if usb:
                self.tunnel, port = start_usb()
                address = "127.0.0.1"
            client = paramiko.SSHClient()
            if not os.path.exists(HOSTS):
                open(HOSTS, "a").close()
            # Guarda la clave la primera vez y rechaza la conexión si cambia.
            client.load_host_keys(HOSTS)
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            # Por USB el puerto local cambia: la clave se guarda con un nombre fijo.
            sock = socket.create_connection((address, port), timeout=10)
            name = "ipod-usb" if usb else address
            client.connect(name, sock=sock, username=user.strip(), password=password,
                           timeout=10, look_for_keys=False, allow_agent=False)
            return client, client.open_sftp()

        def done(value):
            if self.client:
                self.client.close()
            self.client, self.sftp = value
            self.open("/")

        self.run("Conectando...", work, done)

    def open(self, path):
        if not self.sftp:
            return

        def work():
            items = []
            for a in self.sftp.listdir_attr(path):
                mode = a.st_mode
                if stat.S_ISLNK(mode):
                    try:
                        mode = self.sftp.stat(posixpath.join(path, a.filename)).st_mode
                    except OSError:
                        pass
                items.append((not stat.S_ISDIR(mode), a.filename.lower(), a.filename, a.st_size))
            return sorted(items)

        def done(items):
            self.path = path
            self.tree.delete(*self.tree.get_children())
            self.names = {}
            for is_file, _, name, size in items:
                row = self.tree.insert("", "end", text=name if is_file else name + "/",
                                       values=(size if is_file else "",))
                self.names[row] = (name, not is_file)
            self.status["text"] = path

        self.run("Leyendo...", work, done)

    def enter(self, event):
        row = self.tree.identify_row(event.y)
        if row and self.names[row][1]:
            self.open(posixpath.join(self.path, self.names[row][0]))

    def copy(self):
        rows = self.tree.selection()
        if not self.sftp or not rows or self.busy:
            return
        folder = filedialog.askdirectory(title="Carpeta de destino")
        if not folder:
            return
        remotes = [posixpath.join(self.path, self.names[r][0]) for r in rows]

        def work():
            errors = []
            for remote in remotes:
                download(self.sftp, remote, folder, errors)
            return errors

        def done(errors):
            self.status["text"] = self.path
            if errors:
                messagebox.showwarning("Copia incompleta", f"{len(errors)} elementos sin copiar:\n" + "\n".join(errors[:10]))
            else:
                messagebox.showinfo("Listo", "Archivos copiados.")

        self.run("Copiando...", work, done)


if __name__ == "__main__":
    # En el .exe, sys.executable es el propio programa: atiende acá el túnel USB.
    if sys.argv[1:3] == ["-m", "pymobiledevice3"]:
        import runpy
        sys.argv = ["pymobiledevice3"] + sys.argv[3:]
        # Sin consola no hay salida estándar; la librería la necesita.
        sys.stdout = sys.stdout or open(os.devnull, "w")
        sys.stderr = sys.stderr or open(os.devnull, "w")
        runpy.run_module("pymobiledevice3", run_name="__main__")
        raise SystemExit
    if paramiko is None:
        raise SystemExit("Falta paramiko. Ejecutá: py -m pip install paramiko")
    app = App()
    app.mainloop()
    if app.tunnel:
        app.tunnel.terminate()
