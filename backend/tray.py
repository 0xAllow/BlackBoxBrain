"""Optional desktop companion. Commands travel only over a private process pipe."""
import os
from pathlib import Path
import sys
import threading

icons = Path(__file__).resolve().parents[1]/'.venv'
actions = {'Open BlackBoxBrain':'open','Lock Vault':'lock','Backup & Restore':'backup','Quit BlackBoxBrain':'quit'}


def send(command):
    print(command,flush=True)


def watch(close):
    def eof():
        sys.stdin.buffer.read(1)
        close()
    threading.Thread(target=eof,daemon=True).start()


def linux():
    import gi
    gi.require_version('Gtk','3.0')
    from gi.repository import Gtk,GLib
    if not Gtk.init_check()[0]:
        return
    menu = Gtk.Menu()
    for title,command in actions.items():
        item = Gtk.MenuItem.new_with_label(title)
        item.connect('activate',lambda obj,key=command:send(key))
        menu.append(item)
    menu.show_all()
    path = str(icons/'blackboxbrain.png')
    try:
        gi.require_version('AyatanaAppIndicator3','0.1')
        from gi.repository import AyatanaAppIndicator3 as Indicator
    except (ImportError,ValueError):
        try:
            gi.require_version('AppIndicator3','0.1')
            from gi.repository import AppIndicator3 as Indicator
        except (ImportError,ValueError):
            Indicator = None
    if Indicator:
        icon = Indicator.Indicator.new('blackboxbrain',path,Indicator.IndicatorCategory.APPLICATION_STATUS)
        icon.set_menu(menu)
        icon.set_status(Indicator.IndicatorStatus.ACTIVE)
    else:
        icon = Gtk.StatusIcon.new_from_file(path)
        icon.set_tooltip_text('BlackBoxBrain')
        icon.connect('activate',lambda obj:send('open'))
        icon.connect('popup-menu',lambda obj,b,t:menu.popup_at_pointer(Gtk.get_current_event()))
        icon.set_visible(True)
        def check_panel():
            if not icon.is_embedded():
                Gtk.main_quit()
            return False
        GLib.timeout_add_seconds(8,check_panel)
    watch(lambda:GLib.idle_add(Gtk.main_quit))
    Gtk.main()


def windows(probe=False):
    import ctypes as c
    from ctypes import wintypes as w
    user,shell,kernel = c.windll.user32,c.windll.shell32,c.windll.kernel32
    ptr = c.c_void_p
    def fn(lib,name,result,*args):
        f = getattr(lib,name)
        f.restype,f.argtypes = result,args
        return f
    proc = c.WINFUNCTYPE(c.c_ssize_t,ptr,w.UINT,w.WPARAM,w.LPARAM)
    class Window(c.Structure):
        _fields_ = [('style',w.UINT),('proc',proc),('extra',c.c_int),('more',c.c_int),
                    ('instance',ptr),('icon',ptr),('cursor',ptr),('brush',ptr),('menu',ptr),('name',w.LPCWSTR)]
    class Notice(c.Structure):
        # Shell accepts the version 1 structure with a 64-character tooltip.
        _fields_ = [('size',w.DWORD),('window',ptr),('id',w.UINT),('flags',w.UINT),
                    ('event',w.UINT),('icon',ptr),('tip',c.c_wchar*64)]
    notify = fn(shell,'Shell_NotifyIconW',w.BOOL,w.DWORD,c.POINTER(Notice))
    default = fn(user,'DefWindowProcW',c.c_ssize_t,ptr,w.UINT,w.WPARAM,w.LPARAM)
    menu = fn(user,'CreatePopupMenu',ptr)()
    for num,name in enumerate(actions,1):
        fn(user,'AppendMenuW',w.BOOL,ptr,w.UINT,c.c_size_t,w.LPCWSTR)(menu,0,num,name.replace('&','&&'))
    restart = fn(user,'RegisterWindowMessageW',w.UINT,w.LPCWSTR)('TaskbarCreated')
    data = Notice()
    @proc
    def callback(hwnd,msg,wp,lp):
        if msg==0x8001:
            if lp==0x202:
                send('open')
            elif lp==0x205:
                pos = w.POINT()
                user.GetCursorPos(c.byref(pos))
                fn(user,'SetForegroundWindow',w.BOOL,ptr)(hwnd)
                n = fn(user,'TrackPopupMenu',w.UINT,ptr,w.UINT,c.c_int,c.c_int,c.c_int,ptr,ptr)(menu,0x102,pos.x,pos.y,0,hwnd,None)
                if n:
                    send(list(actions.values())[n-1])
            return 0
        if msg==restart and data.window:
            notify(0,c.byref(data))
            return 0
        if msg==0x10:
            notify(2,c.byref(data))
            user.PostQuitMessage(0)
            return 0
        return default(hwnd,msg,wp,lp)
    instance = fn(kernel,'GetModuleHandleW',ptr,w.LPCWSTR)(None)
    wc = Window(proc=callback,instance=instance,name='BlackBoxBrainTray')
    if not user.RegisterClassW(c.byref(wc)):
        return
    create = fn(user,'CreateWindowExW',ptr,w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,c.c_int,c.c_int,c.c_int,c.c_int,ptr,ptr,ptr,ptr)
    hwnd = create(0,wc.name,'BlackBoxBrain',0,0,0,0,0,None,None,instance,None)
    icon = fn(user,'LoadImageW',ptr,ptr,w.LPCWSTR,w.UINT,c.c_int,c.c_int,w.UINT)(None,str(icons/'blackboxbrain.ico'),1,0,0,0x50)
    data = Notice(c.sizeof(Notice),hwnd,1,7,0x8001,icon,'BlackBoxBrain')
    if not hwnd or not icon or not notify(0,c.byref(data)):
        return
    if probe:
        return bool(notify(2,c.byref(data)))
    post = fn(user,'PostMessageW',w.BOOL,ptr,w.UINT,w.WPARAM,w.LPARAM)
    watch(lambda:post(hwnd,0x10,0,0))
    msg = w.MSG()
    while user.GetMessageW(c.byref(msg),None,0,0)>0:
        user.TranslateMessage(c.byref(msg))
        user.DispatchMessageW(c.byref(msg))


if __name__=='__main__':
    windows() if os.name=='nt' else linux()
