"""Temporary HTTP service for the JavaScript client and optional Chromium flow."""
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import pymupdf
import uvicorn

from backend.app import create_app
from backend.config import Config


def browser(origin,pdf):
    from playwright.sync_api import sync_playwright, expect
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        page=browser.new_page()
        errors=[]
        page.on('pageerror',lambda e: errors.append(str(e)))
        page.goto(origin)
        password='Disposable browser test 123'
        page.fill('#login-password',password)
        page.fill('#setup-password-confirm',password)
        page.click('#login-form button[type=submit]')
        page.wait_for_selector('#recovery-code-display')
        recovery=page.input_value('#recovery-code-display')
        if not recovery:raise RuntimeError('No recovery code displayed')
        page.keyboard.press('Escape')
        from tests.note_import import check
        check(page,origin,password)
        page.click('[data-rail-module=pdf]')
        page.set_input_files('#pdf-files',dict(name='paper.pdf',mimeType='application/pdf',buffer=pdf))
        page.click('[data-module-action=extract]')
        page.locator('#module-note').get_by_text('Local PDF check').first.wait_for()
        expect(page.locator('.document-preview img')).to_have_js_property('complete', True)
        with page.expect_response('**/api/pdfs/save') as saved:
            page.click('[data-module-action=save-pdf]')
        if not saved.value.ok:raise RuntimeError('PDF save failed')
        page.click('[data-module-action=save]')
        expect(page.locator('#module-toast')).to_contain_text('Saved to encrypted workspace')
        page.click('[data-ui=lock]')
        page.wait_for_selector('#login-message:not(:empty)')
        page.fill('#login-password',password)
        page.click('#login-form button[type=submit]')
        page.click('[data-ui=settings]')
        page.click('[data-settings-tab=backup]')
        key='Synthetic backup passphrase 456'
        for field in ('password','confirm'):
            page.fill(f'#backup-create input[name={field}]',key)
        with page.expect_download() as downloaded:
            page.click('#backup-create button')
        page.set_input_files('#backup-inspect input[type=file]',dict(
            name='synthetic.backup',mimeType='application/octet-stream',
            buffer=Path(downloaded.value.path()).read_bytes()))
        for mode,notice in [('verify','Backup verified'),('prepare','Restore preview ready')]:
            page.fill('#backup-inspect input[type=password]',key)
            page.click(f'#backup-inspect button[value={mode}]')
            page.locator('#backup-message').filter(has_text=notice).wait_for()
        page.check('#backup-consent')
        page.click('#backup-restore')
        page.wait_for_selector('#forgot-password')
        page.click('#forgot-password')
        page.fill('#recovery-code-entry',recovery)
        for field in ('password','confirm'):
            page.fill('#recovery-new-'+field,'Replacement phrase for testing 789')
        page.click('#password-recovery-dialog form button[type=submit]')
        page.wait_for_selector('#recovery-code-display')
        if page.input_value('#recovery-code-display') in ('',recovery):
            raise RuntimeError('Recovery code was not rotated')
        page.keyboard.press('Escape')
        page.locator('#sidebar-view').get_by_text('PDF · paper.pdf').first.wait_for()
        if errors:raise RuntimeError(errors)
        browser.close()
        print('Chromium setup, PDF, lock, backup, restore and recovery OK')


def main():
    with tempfile.TemporaryDirectory() as temp,socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        url='http://127.0.0.1:'+str(sock.getsockname()[1])
        app=create_app(Config(data_dir=Path(temp)/'data'))
        server=uvicorn.Server(uvicorn.Config(app,access_log=False,log_level='error',proxy_headers=False))
        thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:break
                time.sleep(.05)
            else:raise RuntimeError('Test server did not start.')
            with pymupdf.open() as doc:
                doc.new_page().insert_text((60,60),'Local PDF check')
                pdf=doc.tobytes()
            if '--browser' in sys.argv:browser(url,pdf)
            else:subprocess.run(['node',str(Path(__file__).with_name('client.mjs')),url],input=pdf,timeout=60,check=True)
        finally:
            server.should_exit=True
            thread.join(10)


if __name__=='__main__':main()
