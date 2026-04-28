from pathlib import Path

from ui.app_tk import launch


if __name__ == "__main__":
    # Default: look for tabla_mortalidad.xlsx next to this main.py
    default_excel = Path(__file__).resolve().parent / "tabla_mortalidad.xlsx"
    launch(default_excel=default_excel if default_excel.exists() else None)
