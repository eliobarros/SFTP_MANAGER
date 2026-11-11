import tkinter as tk
from gui.app import App
from db import init_db

if __name__ == "__main__":
    # Inicializa o banco de dados (schema e migrações) uma única vez
    init_db()
    
    root = tk.Tk()
    App(root)
    root.mainloop() 
