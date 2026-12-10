import ctypes
import sys
import tkinter as tk
from tkinter import messagebox


def main():
    root = tk.Tk()
    root.withdraw()
    if sys.platform != "win32":
        messagebox.showinfo("Cuepad", "โปรแกรมนี้ใช้ระบบเสียงของ Windows 10 หรือ 11", parent=root)
        root.destroy()
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    mutex = kernel.CreateMutexW(None, False, "Local\\Cuepad.Soundboard.Library.v1")
    if not mutex or ctypes.get_last_error() == 183:
        messagebox.showinfo("Cuepad", "มีหน้าต่าง Cuepad เปิดอยู่แล้ว", parent=root)
        if mutex:
            kernel.CloseHandle(mutex)
        root.destroy()
        return
    try:
        from board import Board
        Board(root)
        root.deiconify()
        root.mainloop()
    except Exception as exc:
        messagebox.showerror("เปิด Cuepad ไม่สำเร็จ", str(exc), parent=root)
    finally:
        kernel.CloseHandle(mutex)


if __name__ == "__main__":
    main()
