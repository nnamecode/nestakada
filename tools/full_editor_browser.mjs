/* Synthetic native-browser acceptance against the disposable Django fixture.
 * No production credentials, media restore, external network or host browser. */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {chromium} from '/tests/node_modules/playwright/index.mjs';

const origin = 'http://full-rich-app:8000';
assert.equal(JSON.parse(fs.readFileSync('/tests/node_modules/playwright/package.json','utf8')).version,'1.64.1');
const browser = await chromium.launch({headless:true,args:['--no-sandbox']});
let current = 'bootstrap', completed = 0;
const errors = [];
let externalAttempts = 0, guardedContexts = 0;
async function guard(ctx) {
  guardedContexts++;
  await ctx.route('**/*',route => {
    if (new URL(route.request().url()).origin === origin) return route.continue();
    externalAttempts++; return route.abort('blockedbyclient');
  });
}
const context = await browser.newContext({viewport:{width:1440,height:1000}});
await guard(context);
const page = await context.newPage();
page.on('pageerror',() => errors.push(current));
let meta;
async function loadMeta() {
  const response = await context.request.get(origin+'/__full-rich-fixture/');
  assert.equal(response.status(),200);
  meta = await response.json();
  assert.match(meta.editor,/^\/manage\/pages\/[0-9a-f-]{36}\/$/);
  assert.match(meta.actionsEditor,/^\/manage\/pages\/[0-9a-f-]{36}\/$/);
  assert.equal(meta.public,'/articles/full-rich-fixture/');
}
const waitReady = async () => page.locator('[data-editor-form][data-editor-ready="1"]').waitFor();
const body = () => page.locator('[data-rich-control]').filter({has:page.locator('[name="rich.body.changed"]')});
const canonical = async control => await control.locator('[data-rich-changed]').inputValue() === '1'
  ? control.locator('[data-rich-value]').inputValue() : control.locator('[data-rich-initial]').inputValue();
const run = async (name, action) => { current = name; await action(); completed++; process.stdout.write('FULL_EDITOR_BROWSER_CASE '+name+' PASS\n'); };

async function login(username) {
  await page.goto(origin+'/manage/login/');
  await page.locator('[name="username"]').fill(username);
  await page.locator('[name="password"]').fill('full-rich-synthetic-only');
  await Promise.all([page.waitForURL('**/manage/pages/'),page.locator('button[type="submit"]').click()]);
}
async function editor() { await page.goto(origin+meta.editor); await waitReady(); }
async function select(control,selector='p',collapsed=false) {
  await control.locator('[data-rich-editor]').evaluate((host,{selector,collapsed}) => {
    const node = host.querySelector('[contenteditable="true"]') || host;
    node.focus();
    const element = node.querySelector(selector);
    if (!element) throw new Error('BROWSER_SELECTION_TARGET');
    const range = document.createRange(); range.selectNodeContents(element);
    if (collapsed) range.collapse(false);
    const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range);
    document.dispatchEvent(new Event('selectionchange'));
  },{selector,collapsed});
  await page.waitForTimeout(20);
}
async function details(control) {
  const disclosure = control.locator('.rich-toolbar-more');
  if (!await disclosure.evaluate(node => node.open)) await disclosure.locator('summary').click();
}
async function setSource(source,control=body()) {
  await control.locator('[data-rich-mode="html"]').click();
  await control.locator('.rich-html-source').fill(source);
  const responsePromise = page.waitForResponse(response => response.url().endsWith('/rich-check/'));
  await control.getByRole('button',{name:'Проверить HTML',exact:true}).click();
  const response = await responsePromise;
  assert.equal(response.status(),200,'SOURCE_CHECK_STATUS');
  const result = await response.json();
  if (result.normalized) await control.getByRole('button',{name:'Применить проверенный HTML',exact:true}).click();
  await waitReady();
}
async function save(expected,control=body()) {
  const saved = await canonical(control);
  if (expected) assert.ok(saved.includes(expected),'CANONICAL_EXPECTATION');
  await Promise.all([page.waitForNavigation({waitUntil:'domcontentloaded'}),page.locator('[data-editor-save]').click()]);
  assert.equal(page.url(),origin+meta.editor,'ADMIN_SAVE_REDIRECT');
  await waitReady();
  const initial = await body().locator('[data-rich-initial]').inputValue();
  assert.equal(initial,saved,'ADMIN_RELOAD_EXACT');
  const response = await context.request.get(origin+meta.public);
  assert.equal(response.status(),200,'PUBLIC_STATUS');
  assert.ok((await response.text()).includes(saved),'PUBLIC_SAVED_FRAGMENT_EXACT');
}

try {
  await loadMeta();
  await run('LOGIN_AND_FULL_TOOLBAR',async () => {
    await login(meta.owner); await editor();
    assert.equal(await body().locator('[data-rich-block] option[value="h1"]').count(),1);
    for (const action of ['bold','italic','underline','strike','subscript','superscript','bulletList','orderedList','clearFormatting','undo','redo','link','removeLink','tableInsert','tableAddRow','tableDeleteRow','tableAddColumn','tableDeleteColumn','tableDelete','tablePadding','tableText']) {
      assert.equal(await body().locator('[data-rich-action="'+action+'"]').count(),1);
    }
  });
  await run('PINNED_HISTORY_AND_PROFILE_BOUNDARIES',async () => {
    const observations = await page.evaluate(async () => {
      const checks = await import('/__full-rich-checks.mjs');
      return {history:checks.runRichHistoryChecks(),profile:checks.runRichProfileChecks(),metadata:checks.runRichMetadataChecks()};
    });
    assert.ok(observations.history > 100 && observations.profile > 5 && observations.metadata > 0,'CHECKS_MUST_EXECUTE');
  });
  await run('NOJS_PRIVATE_AND_PUBLIC_SAVED_FORMAT',async () => {
    const nojs = await browser.newContext({javaScriptEnabled:false,storageState:await context.storageState()});
    await guard(nojs);
    const target = await nojs.newPage();
    for (const path of [meta.editor,meta.public]) {
      const response = await target.goto(origin+path);
      assert.equal(response.status(),200);
      assert.ok(response.headers()['cache-control'].includes('no-store'));
      const style = await target.locator('.es-rich [data-es-fg="#123456"]').first().evaluate(node => ({color:getComputedStyle(node).color,size:getComputedStyle(node).fontSize}));
      assert.deepEqual(style,{color:'rgb(18, 52, 86)',size:'24px'});
    }
    await nojs.close();
  });
  await run('RESPONSIVE_TOOLBAR',async () => {
    for (const width of [320,736,1024,1440]) {
      await page.setViewportSize({width,height:1000}); await details(body());
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth+1);
      assert.equal(overflow,false,'ROOT_OVERFLOW_'+width);
    }
    await page.setViewportSize({width:1440,height:1000});
  });
  await run('FOREIGN_FOCUS_CANNOT_REARM_OLD_RICH_SELECTION',async () => {
    await select(body());
    const before = await canonical(body());
    await page.locator('[name="seo.title"]').focus();
    await body().locator('[data-rich-action="bold"]').click();
    assert.equal(await canonical(body()),before,'FOREIGN_SELECTION_MUST_NOT_FORMAT');
  });
  await run('OVERSIZED_PASTE_REFUSES_BEFORE_NODE_ALLOCATION',async () => {
    await select(body());
    const before = await canonical(body());
    await body().locator('[data-rich-editor] [contenteditable="true"]').evaluate(node => {
      const clipboardData = new DataTransfer(); clipboardData.setData('text/plain','\n'.repeat(1048576));
      node.dispatchEvent(new ClipboardEvent('paste',{clipboardData,bubbles:true,cancelable:true}));
    });
    assert.equal(await canonical(body()),before,'REJECTED_PASTE_PRESERVES_SOURCE');
    assert.equal(await page.locator('[data-editor-save]').isEnabled(),true,'REJECTED_PASTE_KEEPS_VALID_SAVE');
  });
  await run('REPEATED_KEYBOARD_BLOCK_CHOICE_KEEPS_CONTROL_FOCUS',async () => {
    await setSource('<p>CANARY selected text.</p>'); await select(body());
    const dropdown = body().locator('[data-rich-block]');
    await dropdown.focus(); await dropdown.press('ArrowDown');
    assert.equal(await dropdown.evaluate(node => document.activeElement === node),true);
    await dropdown.press('ArrowDown');
    assert.equal(await dropdown.evaluate(node => document.activeElement === node),true);
    assert.equal(await dropdown.inputValue(),'h2'); await save('<h2>');
  });
  for (const [action,tag] of [['bold','strong'],['italic','em'],['underline','u'],['strike','s'],['subscript','sub'],['superscript','sup'],['bulletList','ul'],['orderedList','ol']]) {
    await run('SAVE_'+action,async () => {
      await setSource('<p>CANARY selected text.</p>'); await select(body());
      await body().locator('[data-rich-action="'+action+'"]').click();
      await save('<'+tag+'>');
    });
  }
  for (const tag of ['h1','h2','h3','blockquote','p']) {
    await run('SAVE_BLOCK_'+tag,async () => {
      await setSource(tag === 'p' ? '<h2>CANARY selected text.</h2>' : '<p>CANARY selected text.</p>');
      await select(body(),tag === 'p' ? 'h2' : 'p');
      await body().locator('[data-rich-block]').selectOption(tag); await save('<'+tag+'>');
    });
  }
  await run('LIST_ENTER_SWITCH_TOGGLE_AND_UNDO',async () => {
    await setSource('<p>CANARY selected text.</p>'); await select(body());
    await body().locator('[data-rich-action="bulletList"]').click();
    await select(body(),'li p',true); await page.keyboard.press('Enter');
    await page.keyboard.insertText('NEXT item');
    assert.equal(((await canonical(body())).match(/<li>/g)||[]).length,2);
    await body().locator('[data-rich-action="orderedList"]').click();
    assert.ok((await canonical(body())).includes('<ol>'));
    await body().locator('[data-rich-action="orderedList"]').click();
    assert.ok(!(await canonical(body())).includes('<ol>'));
    await body().locator('[data-rich-action="undo"]').click(); await save('<ol>');
  });
  await run('SAVE_LINK_AND_REMOVE_LINK',async () => {
    await setSource('<p>CANARY selected text.</p>'); await select(body());
    await body().locator('[data-rich-link]').fill('/articles/');
    await body().locator('[data-rich-action="link"]').click(); await save('href="/articles/"');
    await select(body()); await body().locator('[data-rich-action="removeLink"]').click();
    assert.ok(!(await canonical(body())).includes('<a ')); await save('<p>CANARY');
  });
  await run('SERVER_CANONICAL_LINK_TITLE_AND_ENTITIES_ROUND_TRIP',async () => {
    assert.equal(typeof meta.attributeProbe,'string');
    await setSource(meta.attributeProbe); assert.equal(await canonical(body()),meta.attributeProbe);
    await save('title=');
    await select(body()); await body().locator('[data-rich-action="bold"]').click();
    await save('title=');
  });
  await run('SAVE_ALL_TYPOGRAPHY_AND_MARGINS',async () => {
    await setSource('<p>CANARY selected text.</p>'); await select(body());
    await body().locator('[data-rich-format="font"]').selectOption('oswald');
    await body().locator('[data-rich-format="size"]').fill('24.5');
    await body().locator('[data-rich-format="size"]').press('Tab');
    for (const [name,value] of [['fg','#123456'],['bg','#ddeeff']]) {
      await body().locator('[data-rich-format="'+name+'"]').evaluate((node,value) => { node.value=value; node.dispatchEvent(new Event('change',{bubbles:true})); },value);
    }
    await body().locator('[data-rich-format="align"]').selectOption('center');
    await details(body());
    for (const [name,value] of [['mt','24'],['mr','8'],['mb','12'],['ml','4']]) {
      await body().locator('[data-rich-format="'+name+'"]').fill(value);
      await body().locator('[data-rich-format="'+name+'"]').press('Tab');
    }
    const result = await canonical(body());
    for (const token of ['data-es-font="oswald"','data-es-size="24.5"','data-es-fg="#123456"','data-es-bg="#ddeeff"','data-es-align="center"','data-es-mt="24"','data-es-mr="8"','data-es-mb="12"','data-es-ml="4"']) assert.ok(result.includes(token),token);
    await save('data-es-font="oswald"');
    const nojs = await browser.newContext({javaScriptEnabled:false,storageState:await context.storageState()}); await guard(nojs); const target = await nojs.newPage();
    for (const path of [meta.editor,meta.public]) {
      await target.goto(origin+path);
      const actual = await target.locator('[data-es-size="24.5"]').evaluate(node => {
        const style=getComputedStyle(node),block=getComputedStyle(node.closest('p'));
        return {size:style.fontSize,color:style.color,bg:style.backgroundColor,font:style.fontFamily,align:block.textAlign,mt:block.marginTop,mr:block.marginRight,mb:block.marginBottom,ml:block.marginLeft};
      });
      assert.equal(actual.size,'24.5px'); assert.equal(actual.color,'rgb(18, 52, 86)');
      assert.equal(actual.bg,'rgb(221, 238, 255)'); assert.ok(actual.font.includes('Oswald'));
      assert.deepEqual([actual.align,actual.mt,actual.mr,actual.mb,actual.ml],['center','24px','8px','12px','4px']);
    }
    await nojs.close();
  });
  await run('TRANSPARENT_AND_CLEAR_FORMATTING',async () => {
    await select(body()); await body().locator('[data-rich-action="transparent"]').click(); await save('data-es-bg="transparent"');
    const nojs = await browser.newContext({javaScriptEnabled:false}); await guard(nojs); const target = await nojs.newPage();
    await target.goto(origin+meta.public);
    assert.equal(await target.locator('[data-es-bg="transparent"]').evaluate(node => getComputedStyle(node).backgroundColor),'rgba(0, 0, 0, 0)');
    await nojs.close();
    await select(body()); await body().locator('[data-rich-action="clearFormatting"]').click();
    assert.ok(!(await canonical(body())).includes('<span')); await save('<p');
  });
  await run('REAL_HISTORY_20_UNDO_REDO',async () => {
    await setSource('<p>CANARY selected text.</p>'); await save('<p>CANARY');
    await select(body());
    for (let index=0;index<21;index++) await body().locator('[data-rich-action="bold"]').click();
    for (let index=0;index<20;index++) {
      const before = await canonical(body());
      await body().locator('[data-rich-action="undo"]').click();
      assert.notEqual(await canonical(body()),before,'UNDO_MUST_CHANGE_EACH_EVENT_'+index);
    }
    const last = await canonical(body()); assert.ok(last.includes('<strong>'));
    await body().locator('[data-rich-action="undo"]').click(); assert.equal(await canonical(body()),last);
    for (let index=0;index<20;index++) {
      const before = await canonical(body());
      await body().locator('[data-rich-action="redo"]').click();
      assert.notEqual(await canonical(body()),before,'REDO_MUST_CHANGE_EACH_EVENT_'+index);
    }
    const redo = await canonical(body()); await body().locator('[data-rich-action="redo"]').click();
    assert.equal(await canonical(body()),redo); await save('<strong>');
  });
  await run('TABLE_GUI_SAVE_RELOAD',async () => {
    await setSource('<p>CANARY selected text.</p>'); await select(body(),'p',true); await details(body());
    await body().locator('[data-rich-action="tableInsert"]').click(); await save('<table');
    for (const [action,rows,columns] of [['tableAddRow',4,2],['tableAddColumn',4,3],['tableDeleteRow',3,3],['tableDeleteColumn',3,2]]) {
      await select(body(),'tbody td p',true); await details(body()); await body().locator('[data-rich-action="'+action+'"]').click();
      const html = await canonical(body()); assert.equal((html.match(/<tr>/g)||[]).length,rows);
      assert.equal((html.match(/<(?:td|th)(?:>| )/g)||[]).length,rows*columns); await save('<table');
    }
    await select(body(),'tbody td p',true); await details(body());
    await body().locator('[data-rich-table-padding]').fill('8');
    await body().locator('[data-rich-action="tablePadding"]').click(); await save('data-es-cellpad="8"');
    const nojs = await browser.newContext({javaScriptEnabled:false}); await guard(nojs); const target = await nojs.newPage();
    await target.goto(origin+meta.public);
    assert.equal(await target.locator('table[data-es-cellpad="8"] > tbody > tr > td').first().evaluate(node => getComputedStyle(node).padding),'8px');
    await nojs.close();
    await select(body(),'tbody td p',true);
    await body().locator('[data-rich-format="align"]').selectOption('right'); await save('data-es-align="right"');
    assert.equal(await body().locator('.rich-opaque table').count(),0,'OWN_TABLE_STAYS_EDITABLE');
    await select(body(),'tbody td p',true); await details(body());
    await body().locator('[data-rich-action="tableDelete"]').click(); assert.ok(!(await canonical(body())).includes('<table')); await save('<p');
  });
  await run('COMPLEX_TABLE_TEXT_BRIDGE',async () => {
    await setSource('<table><caption>Original caption</caption><tbody><tr><th scope="row" rowspan="2">Merged</th><td>A &amp; B</td></tr><tr><td>Other cell</td></tr></tbody></table>');
    await body().locator('.rich-opaque table').click(); await details(body());
    await body().locator('[data-rich-action="tableText"]').click();
    await body().locator('.rich-bridge-source').fill('Edited caption & <script>');
    await body().getByRole('button',{name:'Применить текст',exact:true}).click();
    await save('<caption>Edited caption &amp; &lt;script&gt;</caption>');
    const html = await body().locator('[data-rich-initial]').inputValue();
    assert.ok(html.includes('<th scope="row" rowspan="2">Merged</th>'));
    assert.ok(html.includes('<td>A &amp; B</td>'));
  });
  await run('HTML_NORMALIZATION_AND_REJECTION',async () => {
    await setSource('<p style="text-align: right"><b>CANARY</b></p>'); await save('data-es-align="right"');
    await body().locator('[data-rich-mode="html"]').click();
    const unsafe = '<script>globalThis.__esAttack=1</script><p>Unsafe</p>';
    await body().locator('.rich-html-source').fill(unsafe);
    const response = page.waitForResponse(response => response.url().endsWith('/rich-check/'));
    await body().getByRole('button',{name:'Проверить HTML',exact:true}).click(); assert.equal((await response).status(),400);
    assert.equal(await body().locator('.rich-html-source').inputValue(),unsafe);
    assert.equal(await page.locator('[data-editor-save]').isDisabled(),true);
    assert.equal(await page.evaluate(() => globalThis.__esAttack),undefined);
    await body().getByRole('button',{name:'Отменить изменения HTML',exact:true}).click(); await waitReady();
  });
  await run('IDENTICAL_HTML_APPLY_ENFORCES_METADATA_HISTORY_BUDGET',async () => {
    const url = 'https://example.test/'+'a'.repeat(1400);
    const source = '<p><a href="'+url+'">'+Array.from({length:4000},(_,index) => index%2 ? '<em>x</em>' : '<strong>x</strong>').join('')+'</a></p>';
    await body().locator('.rich-editor-status').evaluate(node => {
      globalThis.__fullHistoryWarnings = 0;
      const observer = new MutationObserver(() => {
        if (node.textContent.includes('общий лимит локальной истории')) globalThis.__fullHistoryWarnings++;
      });
      observer.observe(node,{childList:true,subtree:true,characterData:true});
      globalThis.__fullHistoryWarningObserver = observer;
    });
    await setSource(source);
    const dirty = await body().locator('[data-rich-changed]').inputValue();
    for (let index=0;index<9;index++) {
      await setSource(source);
      assert.equal(await canonical(body()),source,'IDENTICAL_SOURCE_BYTES');
      assert.equal(await body().locator('[data-rich-changed]').inputValue(),dirty,'IDENTICAL_SOURCE_DIRTY');
    }
    assert.ok(await page.evaluate(() => globalThis.__fullHistoryWarnings > 0),'METADATA_BUDGET_MUST_RUN_WITH_EQUAL_DOC');
    await page.evaluate(() => { globalThis.__fullHistoryWarningObserver.disconnect(); delete globalThis.__fullHistoryWarningObserver; delete globalThis.__fullHistoryWarnings; });
    await setSource('<p>After budget verification</p>');
  });
  await run('HTML_DELAYED_RESPONSE_DOES_NOT_OVERWRITE_NEW_INPUT',async () => {
    await body().locator('[data-rich-mode="html"]').click();
    await body().locator('.rich-html-source').fill('<p style="text-align: center">Old source</p>');
    let seen,release; const arrived = new Promise(resolve => {seen=resolve;}), released = new Promise(resolve => {release=resolve;});
    await page.route('**/rich-check/',async route => {
      const response = await route.fetch(); seen(); await released;
      try { await route.fulfill({response}); } catch { /* The editor may abort its superseded request. */ }
    });
    await body().getByRole('button',{name:'Проверить HTML',exact:true}).click(); await arrived;
    await body().locator('.rich-html-source').fill('<p>Newer source must survive</p>'); release();
    await page.waitForTimeout(100);
    assert.equal(await body().locator('.rich-html-source').inputValue(),'<p>Newer source must survive</p>');
    assert.equal(await body().getByRole('button',{name:'Применить проверенный HTML',exact:true}).isEnabled(),false);
    assert.equal(await page.locator('[data-editor-save]').isDisabled(),true);
    await page.unroute('**/rich-check/');
    await body().getByRole('button',{name:'Отменить изменения HTML',exact:true}).click(); await waitReady();
  });
  await run('ACTION_EDITOR_INITIAL_CARRIER_AND_SAVE',async () => {
    await page.goto(origin+meta.actionsEditor); await waitReady();
    const action = page.locator('[data-action-body]');
    await select(action); await action.locator('[data-rich-action="bold"]').click();
    await page.locator('[data-action-title]').fill('Updated action title');
    await Promise.all([page.waitForNavigation({waitUntil:'domcontentloaded'}),page.locator('[data-editor-save]').click()]);
    assert.equal(page.url(),origin+meta.actionsEditor,'ACTION_SAVE_REDIRECT');
    await waitReady(); assert.equal(await page.locator('[data-action-title]').inputValue(),'Updated action title');
    assert.ok((await page.locator('[data-action-body] [data-rich-initial]').inputValue()).includes('<strong>'));
  });
  await run('STAFF_PROTECTED_H1_AND_ORDINARY_SAVE',async () => {
    await editor(); await setSource('<h1>Protected heading</h1><p>CANARY staff text</p>'); await save('<h1>Protected heading</h1>');
    await context.clearCookies(); await login(meta.employee); await editor();
    assert.equal(await body().locator('[data-rich-block] option[value="h1"]').count(),0);
    await select(body(),'p'); await body().locator('[data-rich-action="bold"]').click(); await save('<h1>Protected heading</h1>');
    await body().locator('[data-rich-mode="html"]').click(); await body().locator('.rich-html-source').fill('<h1>Forged staff heading</h1>');
    const response = page.waitForResponse(response => response.url().endsWith('/rich-check/'));
    await body().getByRole('button',{name:'Проверить HTML',exact:true}).click(); assert.equal((await response).status(),403);
    assert.equal(await page.locator('[data-editor-save]').isDisabled(),true);
  });
  assert.deepEqual(errors,[],'UNHANDLED_BROWSER_ERRORS');
  assert.equal(externalAttempts,0,'EXTERNAL_REQUEST_ATTEMPTS');
  process.stdout.write('FULL_EDITOR_BROWSER_PASS cases='+completed+' external_attempts=0 guarded_contexts='+guardedContexts+'\n');
} catch {
  process.stderr.write('FULL_EDITOR_BROWSER_FAILED case='+current+'\n'); process.exitCode=1;
} finally {
  await context.close(); await browser.close();
}
