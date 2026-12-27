import argparse
from pathlib import Path
import tkinter as tk

from .config import ROOT, load_config
from .ui import LabWindow


def main():
    parser = argparse.ArgumentParser(description='Laboratorio cinemático de mano derecha')
    parser.add_argument('--config', type=Path, default=ROOT/'config'/'tracking_config.json')
    parser.add_argument('--video', type=Path, help='Prueba reproducible con un archivo local')
    parser.add_argument('--data', type=Path, default=ROOT/'data')
    args = parser.parse_args()
    root = tk.Tk()
    LabWindow(root, load_config(args.config), args.video, args.data)
    root.mainloop()


if __name__ == '__main__':
    main()
