"""Exercise the local note importer against a disposable vault in Chromium."""
import json
from pathlib import Path


def check(page, origin, password):
    from playwright.sync_api import expect

    page.context.grant_permissions(['clipboard-write'], origin=origin)
    page.once('dialog', lambda d: d.accept('Import check'))
    page.locator('[data-action=new-note]:visible').first.click()
    editor = page.locator('#note-editor')
    editor.fill('Keep this.')
    expect(page.locator('.folder-count').first).to_be_visible()
    page.locator('.bbb-shortcuts button').last.click()
    expect(page.locator('#sidebar-view .note-row')).to_have_count(0)
    page.locator('.bbb-shortcuts button').last.click()
    expect(page.locator('#sidebar-view .note-row').first).to_be_visible()
    page.keyboard.press('Control+k')
    page.locator('#palette-query').fill('Security & Storage')
    page.locator('#palette-query').press('Enter')
    expect(page.locator('#vault-overview')).to_contain_text('Workspace JSON')
    page.keyboard.press('Escape')
    editor.focus()
    editor.evaluate('''ed=>{
        const text=document.createTreeWalker(ed,NodeFilter.SHOW_TEXT).nextNode();
        const range=document.createRange();range.setStart(text,0);range.setEnd(text,4);
        const sel=getSelection();sel.removeAllRanges();sel.addRange(range);
    }''')
    page.locator('#selection-tools select').select_option(label='Explain')
    expect(page.locator('#ai-prompt')).to_have_value('Explain this context in plain English, with an example.')
    page.locator('.ai-context summary').click()
    expect(page.locator('.ai-context-body pre')).to_have_text('Keep')
    page.locator('[data-ai-action=close]').click()
    editor.focus()
    editor.press('End')
    page.locator('[data-note-panel=document] summary').click()
    start = page.locator('#note-import-button')
    dialog = page.locator('#note-import')
    preview = dialog.locator('article')
    append = dialog.get_by_role('button', name='Append to note')

    def paste(text, html=None):
        page.evaluate("""async ([text,html])=>{
          const types={'text/plain':new Blob([text],{type:'text/plain'})};
          if(html)types['text/html']=new Blob([html],{type:'text/html'});
          await navigator.clipboard.write([new ClipboardItem(types)]);
        }""", [text, html])
        page.keyboard.press('Control+v')

    def upload(name, data):
        dialog.locator('input').set_input_files(dict(name=name,mimeType='application/octet-stream',buffer=data))

    start.click()
    upload('invalid.json', b'{"note":{"html":"wrong schema"}}')
    expect(dialog.get_by_role('status')).to_contain_text('Expected a BlackBoxBrain')
    expect(append).to_be_disabled()
    upload('large.md', b'a' * (1024*1024+1))
    expect(dialog.get_by_role('status')).to_contain_text('1 MiB')
    expect(append).to_be_disabled()
    upload('mixed.MD', b'## Start\r\n**A** and `B`\r\n```py\r\nprint(1)\r\n```\r\nMiddle\r\n~~~js\r\nconst x = 2;\r\n~~~\r\nEnd')
    expect(preview.locator('pre')).to_have_count(2)
    expect(preview.locator('pre').first).to_have_attribute('data-language','python')
    expect(preview.locator('pre').last).to_have_attribute('data-language','javascript')
    expect(preview.locator('strong')).to_have_text('A')
    expect(preview).to_contain_text('End')
    dialog.locator('select').select_option('txt')
    expect(preview.locator('pre')).to_have_count(0)
    expect(preview).to_contain_text('```py')
    dialog.locator('select').select_option('md')
    append.click()
    expect(editor.locator('pre')).to_have_count(2)
    page.locator('[data-format=undo]').click()
    expect(editor).to_have_text('Keep this.')
    page.locator('[data-format=redo]').click()
    expect(editor.locator('pre')).to_have_count(2)
    page.locator('[data-format=undo]').click()

    start.click()
    rich = ('<article><section><p style="color:#ff5500">Știință &amp; 世界</p>'
            '<pre><button>Copy</button><code class="language-python"><span style="color:#3399ff">print</span>(1)<br>  # ok</code></pre>'
            '<table><tr><td>Cell</td></tr></table></section></article>')
    upload('selection.html', (rich+'<script>bad()</script><img src="https://invalid.example/file">'
                              '<a href="javascript:void(0)" onclick="bad()">Link</a>').encode())
    expect(preview.locator('td')).to_have_text('Cell')
    expect(preview.locator('script,img,button,[onclick],a[href]')).to_have_count(0)
    dialog.get_by_role('button', name='Cancel').click()
    expect(editor).to_have_text('Keep this.')

    start.click()
    paste('Plain fallback',rich)
    expect(preview.locator('p').first).to_have_css('color','rgb(255, 85, 0)')
    assert preview.locator('pre').text_content() == 'print(1)\n  # ok'
    append.click()
    expect(editor.locator('pre span').first).to_have_css('color','rgb(51, 153, 255)')
    page.click('#note-export-button')
    with page.expect_download() as exported:
        page.click('[data-note-export=json]')
    data = Path(exported.value.path()).read_bytes()
    assert json.loads(data)['note']['title']=='Import check'
    start.click()
    upload('note.json',data)
    expect(preview.locator('td')).to_have_text('Cell')
    expect(preview.locator('pre span').first).to_have_css('color','rgb(51, 153, 255)')
    page.keyboard.press('Escape')

    editor.focus()
    page.keyboard.press('Control+End')
    paste('Before\n```js\nlet k = 1;\n```\nAfter')
    expect(editor.locator('pre')).to_have_count(2)
    expect(editor).to_contain_text('After')
    page.keyboard.press('Control+End')
    paste('Direct', '<article><p style="color:#987654">Direct</p></article>')
    expect(editor.get_by_text('Direct',exact=True)).to_have_css('color','rgb(152, 118, 84)')
    page.click('[data-ui=lock]')
    page.wait_for_selector('#login-message:not(:empty)')
    page.fill('#login-password',password)
    page.click('#login-form button[type=submit]')
    page.locator('#sidebar-view').get_by_text('Import check',exact=True).first.click()
    expect(editor).to_contain_text('Știință & 世界')
    expect(editor.locator('pre')).to_have_count(2)
    expect(editor.locator('pre span').first).to_have_css('color','rgb(51, 153, 255)')
    expect(editor).to_contain_text('After')
    page.locator('.note-meta').get_by_role('button',name='Read',exact=True).click()
    expect(editor).to_have_attribute('contenteditable','false')
    page.locator('.note-meta').get_by_role('button',name='Edit',exact=True).click()
    expect(editor).to_have_attribute('contenteditable','true')
    page.locator('[data-note-panel=document] summary').click()
    start.click()
    upload('links.md',b'3. [Documentation](https://example.com/a_(b_(c)))\n\n4. *Next*\n   - child\n\n| A | B |\n| --- | --- |\n| C | D |')
    expect(preview.locator('ol')).to_have_attribute('start','3')
    expect(preview.locator('li ul')).to_have_count(1)
    expect(preview.locator('td')).to_have_count(2)
    expect(preview.locator('a')).to_have_attribute('href','https://example.com/a_(b_(c))')
    dialog.get_by_role('button',name='Cancel').click()
    print('Chromium paste, preview, Markdown, reading, export, undo and vault reload OK')

