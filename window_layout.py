"""Keep window geometry within the current monitor's work area."""
import ctypes
import sys
from ctypes import wintypes


def enable_windows_dpi():
    if sys.platform!="win32":
        return
    try:
        api=ctypes.windll.user32.SetProcessDpiAwarenessContext
        api.argtypes=(ctypes.c_void_p,)
        api(ctypes.c_void_p(-4))
    except (AttributeError,OSError):
        pass


def window_dpi(window):
    if window.tk.call("tk","windowingsystem")=="win32":
        try:
            api=ctypes.windll.user32.GetDpiForWindow
            api.argtypes=(wintypes.HWND,)
            return api(window.winfo_id()) or None
        except (AttributeError,OSError):
            pass
    return None


def clamp_window(rect, area):
    width,height,x,y=rect
    left,top,right,bottom=area
    width=max(1,min(width,right-left))
    height=max(1,min(height,bottom-top))
    return width,height,max(left,min(x,right-width)),max(top,min(y,bottom-height))


def work_area(window, position=None):
    if window.tk.call("tk","windowingsystem")=="win32":
        class MonitorInfo(ctypes.Structure):
            _fields_=[("size",wintypes.DWORD),("monitor",wintypes.RECT),
                      ("work",wintypes.RECT),("flags",wintypes.DWORD)]
        api=ctypes.windll.user32
        monitor_from_window=api.MonitorFromWindow
        monitor_from_window.argtypes=(wintypes.HWND,wintypes.DWORD)
        monitor_from_window.restype=wintypes.HANDLE
        get_monitor_info=api.GetMonitorInfoW
        get_monitor_info.argtypes=(wintypes.HANDLE,ctypes.POINTER(MonitorInfo))
        if position is None:
            monitor=monitor_from_window(window.winfo_id(),2)
        else:
            monitor_from_point=api.MonitorFromPoint
            monitor_from_point.argtypes=(wintypes.POINT,wintypes.DWORD)
            monitor_from_point.restype=wintypes.HANDLE
            monitor=monitor_from_point(wintypes.POINT(*position),2)
        info=MonitorInfo()
        info.size=ctypes.sizeof(info)
        if monitor and get_monitor_info(monitor,ctypes.byref(info)):
            return info.work.left,info.work.top,info.work.right,info.work.bottom
    return 0,0,window.winfo_screenwidth(),max(1,window.winfo_screenheight()-48)


def fit_window(window, saved=None):
    area=work_area(window,(saved[2]+saved[0]//2,saved[3]+saved[1]//2) if saved else None)
    left,top,right,bottom=area
    desired=saved or (min(1536,right-left-24),min(900,bottom-top-48),left+12,top+8)
    w,h,x,y=clamp_window(desired,area)
    if x<0 or y<0:
        window.geometry(f"{w}x{h}+0+0")
        if window.tk.call("tk","windowingsystem")=="win32":
            def move():
                api=ctypes.windll.user32
                api.GetAncestor.argtypes=(wintypes.HWND,wintypes.UINT)
                api.GetAncestor.restype=wintypes.HWND
                outer=api.GetAncestor(window.winfo_id(),2)
                api.SetWindowPos.argtypes=(wintypes.HWND,wintypes.HWND,ctypes.c_int,ctypes.c_int,
                                           ctypes.c_int,ctypes.c_int,wintypes.UINT)
                if outer:
                    api.SetWindowPos(outer,None,x,y,0,0,0x15)
            window.after_idle(move)
        return
    window.geometry(f"{w}x{h}+{x}+{y}")


def fit_dialog(window,parent):
    """Bound a newly constructed tool to the monitor containing its parent."""
    window.update_idletasks()
    left,top,right,bottom=work_area(parent)
    width=min(window.winfo_reqwidth(),max(1,right-left-24))
    height=min(window.winfo_reqheight(),max(1,bottom-top-64))
    x=left+(right-left-width)//2
    y=top+(bottom-top-height)//2
    window.geometry(f"{width}x{height}+{max(0,x)}+{max(0,y)}")
