"""Local desktop lifecycle and authenticated backup controls."""
import asyncio
import os
from pathlib import Path
import subprocess
import sys
import webbrowser

from fastapi import Depends, Request
from .automatic import Automatic
from .errors import ServiceError


class Desktop:
    def __init__(self, app, store, sessions, auth, revoke, work_limit):
        self.stop = None
        self.tray = None
        self.sessions = sessions
        self.revoke = revoke
        self.pending = {}
        self.backups = Automatic(store)
        self.guard = asyncio.Lock()
        self.work_limit = work_limit
        self.worker = self.monitor = None
        self.wake = asyncio.Event()
        self.closing = False

        @app.get('/api/backup/automatic')
        async def status(session=Depends(auth)):
            try:
                return self.backups.status(session.key)
            except OSError:
                raise ServiceError('Check the automatic backup directory.',409)

        @app.post('/api/backup/automatic')
        async def configure(req:Request,session=Depends(auth)):
            body = await req.json()
            if self.guard.locked():
                raise ServiceError('A backup is in progress. Try again shortly.',409)
            async with self.guard, work_limit:
                auth(req)
                try:
                    await asyncio.to_thread(self.backups.update,bytes(session.key),body)
                except OSError:
                    self.backups.error = True
                    raise ServiceError('Backup failed. Check free space and folder permissions.',507) from None
                return await status(session)

        @app.get('/api/desktop/event')
        async def event(session=Depends(auth)):
            if not self.stop:
                raise ServiceError('Desktop launcher unavailable.',409)
            if self.monitor is None or self.monitor.done() or self.closing:
                return {'available':False}
            if not self.pending.get(session.usage_id):
                try:
                    await asyncio.wait_for(self.wake.wait(),15)
                except TimeoutError:
                    pass
            return {'command':self.pending.pop(session.usage_id,None)}

        @app.post('/api/desktop/quit')
        async def quit_app(session=Depends(auth)):
            if not self.stop:
                raise ServiceError('Use the desktop launcher to quit.',409)
            if len(sessions)>1:
                raise ServiceError('Lock other open tabs first, then quit.',409)
            if self.guard.locked():
                raise ServiceError('Wait for the running backup to finish.',409)
            self.closing = True
            self.wake.set()
            asyncio.get_running_loop().call_later(.35,self.stop)
            return {'stopping':True}

    async def schedule(self):
        while True:
            await asyncio.sleep(300 if self.backups.error else 30)
            if not self.sessions or self.closing or self.guard.locked():
                continue
            async with self.guard, self.work_limit:
                if not self.sessions:
                    continue
                try:
                    session = next(iter(self.sessions.values()))
                    await asyncio.to_thread(self.backups.due,bytes(session.key))
                except Exception:
                    if not self.backups.error:
                        for session in self.sessions.values():
                            self.pending.setdefault(session.usage_id,'backup-error')
                        self.wake.set()
                        self.wake.clear()
                    self.backups.error = True

    async def action(self, name):
        if self.closing:
            return
        if name=='open' or (name=='backup' and not self.sessions):
            suffix = '#backup' if name=='backup' else ''
            await asyncio.to_thread(webbrowser.open,'http://127.0.0.1:4176/'+suffix)
            return
        if name not in ('backup','lock','quit'):
            return
        if name=='quit' and not self.sessions:
            self.closing = True
            self.wake.set()
            self.stop()
            return
        self.pending = {s.usage_id:name for s in self.sessions.values()}
        self.wake.set()
        self.wake.clear()
        if name=='backup':
            return
        # Each active client commits its editor before locking. Never force a quit.
        for _ in range(100):
            if not self.sessions:
                break
            await asyncio.sleep(.1)
        self.pending.clear()
        if name=='lock':
            for token in list(self.sessions):
                self.revoke(token)
        elif not self.sessions:
            self.wake.set()
            self.closing = True
            self.stop()
        else:
            await self.action('open')

    async def watch_tray(self):
        script = Path(__file__).with_name('tray.py')
        win = os.name=='nt'
        if not win and not (os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY')):
            return
        try:
            self.tray = await asyncio.create_subprocess_exec(
                sys.executable if win else '/usr/bin/python3','-I','-B',str(script),
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if win else 0)
            while line := await self.tray.stdout.readline():
                await self.action(line.decode('ascii').strip())
        except (OSError,ValueError):
            return

    async def close(self):
        self.wake.set()
        if self.monitor:
            self.monitor.cancel()
            await asyncio.gather(self.monitor,return_exceptions=True)
        if self.tray and self.tray.returncode is None:
            self.tray.stdin.close()
            try:
                await asyncio.wait_for(self.tray.wait(),2)
            except TimeoutError:
                self.tray.kill()
                await self.tray.wait()
        async with self.guard:
            self.worker.cancel()
        await asyncio.gather(self.worker,return_exceptions=True)
