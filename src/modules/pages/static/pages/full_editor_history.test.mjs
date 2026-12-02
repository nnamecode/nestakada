/* Synthetic source entry for the separately authorised offline JS test build.
 * It is never imported by the product entry. No browser, DB or network needed. */
import {Schema} from '@tiptap/pm/model';
import {EditorState,Plugin,TextSelection} from '@tiptap/pm/state';
import {closeHistory,undo,redo,undoDepth,redoDepth} from '@tiptap/pm/history';
import {boundedHistory,resetHistory} from './rich_history.mjs';
import {readCanonical,compileRules,validHref,escapeText,escapeAttr,preparePlainPaste} from './rich_profile.mjs';
import {MAX_STAMP_BYTES,sourceMetadataBytes,boundedContentStamp} from './rich_source_metadata.mjs';

const assert = (condition,code) => { if (!condition) throw new Error(code); };
const schema = new Schema({nodes:{doc:{content:'paragraph+'},paragraph:{content:'text*'},text:{}},marks:{bold:{}}});

export function runRichHistoryChecks() {
  let observations = 0;
  for (const events of [20,21,39,40,41]) {
    const plugin = boundedHistory(), sentinelValue = Object.freeze({value:'unchanged'});
    const sentinel = new Plugin({state:{init:() => sentinelValue,apply:(tr,value) => value}});
    let state = EditorState.create({schema,plugins:[plugin,sentinel]});
    const tokens = [];
    for (let index = 0;index < events;index++) {
      const token = String(index).padStart(2,'0')+';'; tokens.push(token);
      state = state.apply(closeHistory(state.tr.insertText(token,state.doc.content.size-1)));
      assert(undoDepth(state) <= 20 && redoDepth(state) <= 20,'history-real-depth'); observations++;
    }
    const currentText = state.doc.textContent;
    for (let count = 0;count < 20;count++) {
      assert(undo(state,tr => { state = state.apply(tr); }),'history-undo-event');
      assert(undoDepth(state) <= 20 && redoDepth(state) <= 20,'history-undo-depth'); observations++;
    }
    assert(!undo(state,tr => { state = state.apply(tr); }),'history-old-events-retained');
    assert(state.doc.textContent === tokens.slice(0,Math.max(0,events-20)).join(''),'history-oldest-boundary'); observations++;
    for (let count = 0;count < 20;count++) { assert(redo(state,tr => { state = state.apply(tr); }),'history-redo-event'); observations++; }
    assert(state.doc.textContent === currentText,'history-redo-doc');
    assert(!redo(state,tr => { state = state.apply(tr); }),'history-extra-redo'); observations++;
    assert(undo(state,tr => { state = state.apply(tr); }),'history-branch-undo');
    state = state.apply(closeHistory(state.tr.insertText('NEW',state.doc.content.size-1)));
    assert(redoDepth(state) === 0 && !redo(state,tr => { state = state.apply(tr); }),'history-branch-redo-survived'); observations++;
    state = state.apply(state.tr.setSelection(TextSelection.create(state.doc,state.doc.content.size-1)).addStoredMark(schema.marks.bold.create()));
    const before = state, oldPluginValue = plugin.getState(state);
    state = state.apply(state.tr.setMeta('addToHistory',false));
    assert(plugin.getState(state) === oldPluginValue,'history-no-overflow-identity'); observations++;
    const reset = resetHistory(state,plugin);
    assert(reset.doc === state.doc && reset.selection === state.selection && reset.storedMarks === state.storedMarks,'history-reset-base-fields');
    assert(sentinel.getState(reset) === sentinelValue && reset.plugins.every((value,index) => value === state.plugins[index]),'history-reset-other-plugins');
    assert(undoDepth(reset) === 0 && redoDepth(reset) === 0,'history-reset-depth'); observations++;
    state = reset.apply(reset.tr.insertText('BOLD',reset.selection.from));
    assert(state.doc.nodeAt(reset.selection.from)?.marks.some(mark => mark.type === schema.marks.bold),'history-reset-next-input-marks'); observations++;
    assert(before.doc.textContent.endsWith('NEW'),'history-test-fixture');
  }
  // Composition-tagged typing and metadata-only/appended fences retain the
  // actual twenty-event limit; real IME DOM scenarios remain browser cases.
  const plugin = boundedHistory(); let state = EditorState.create({schema,plugins:[plugin]});
  for (let index = 0;index < 41;index++) {
    state = state.apply(closeHistory(state.tr.insertText('字',state.doc.content.size-1)).setMeta('composition',index));
    state = state.apply(closeHistory(state.tr).setMeta('addToHistory',false));
    assert(undoDepth(state) <= 20 && redoDepth(state) <= 20,'history-composition-limit'); observations++;
  }
  const same = state;
  try { plugin.spec.state.apply({},Object.create(null),state,state); throw new Error('history-fault-not-refused'); }
  catch (error) { assert(error.code === 'EDITOR_HISTORY_SHAPE','history-fault-code'); }
  assert(state === same,'history-fault-state-replaced'); observations++;
  return observations;
}

export function runRichProfileChecks() {
  let observations = 0;
  assert(preparePlainPaste('A\r\nБ\re\u0301') === 'A\nБ\né','paste-normalization'); observations++;
  assert(preparePlainPaste('\n'.repeat(20000)).length === 20000,'paste-node-cap'); observations++;
  for (const bad of ['\n'.repeat(1048576),'x'.repeat(200001),'x\tbad','\ud800']) {
    let failed = false; try { preparePlainPaste(bad); } catch { failed = true; }
    assert(failed,'paste-preallocation-refusal'); observations++;
  }
  const html = '<h1 data-es-align="center">Заголовок</h1><p><span data-es-bg="transparent" data-es-fg="#123456" data-es-font="oswald" data-es-size="16.5">A&nbsp;&#160;Б</span></p>';
  const facts = readCanonical(html);
  assert(facts.h1.length === 1 && facts.atoms.size === 5 && facts.visible === 13,'profile-valid-facts'); observations++;
  const rules = compileRules(facts.atoms);
  assert(rules.length === 5 && rules.every(rule => rule.startsWith('.es-rich [data-es-') && rule.endsWith('!important}')),'profile-closed-css'); observations++;
  for (const bad of [
    '<p style="color:red">x</p>','<p data-es-align="left" data-es-align="right">x</p>',
    '<span data-es-size="08">x</span>','<span data-es-size="8.0">x</span>',
    '<span data-es-size="8e1">x</span>','<span data-es-fg="#ABCDEF">x</span>',
    '<span data-es-bg="url(x)">x</span>','<span data-es-font="Arial">x</span>',
    '<span data-es-font="inter"></span>',
    '<span data-es-fg="#123456"><p>x</p></span>','<a href="javascript:alert(1)">x</a>',
    '<table data-es-cellpad="33"><tbody><tr><td>x</td></tr></tbody></table>',
    '<p onclick="x()">x</p>','<script>x()</script>','<p>'+String.fromCharCode(10)+'</p>',
  ]) {
    let failed = false; try { readCanonical(bad); } catch { failed = true; }
    assert(failed,'profile-forbidden-admitted'); observations++;
  }
  assert(validHref('/services/remont?Page=1') === false && validHref('/services/remont?page=1'), 'profile-internal-query'); observations++;
  assert(!validHref('https://%65xample.com/') && !validHref('https://example.com:443/') && !validHref('/%2e%2e/x'),'profile-link-normalization'); observations++;
  assert(escapeText('A\u00a0Б') === 'A&nbsp;Б' && escapeAttr('A\u00a0Б') === 'A&nbsp;Б','profile-nbsp-canonical'); observations++;
  const manyColors = count => '<p>'+Array.from({length:count},(_,index) => '<span data-es-fg="#'+index.toString(16).padStart(6,'0')+'">x</span>').join('')+'</p>';
  assert(readCanonical(manyColors(2048)).atoms.size === 2048,'profile-atom-boundary'); observations++;
  for (const bad of [manyColors(2049),'<p>'+'x'.repeat(200001)+'</p>','<p></p>'.repeat(20001),'<blockquote>'.repeat(32)+'<p>x</p>'+'</blockquote>'.repeat(32)]) {
    let failed = false; try { readCanonical(bad); } catch { failed = true; }
    assert(failed,'profile-budget-not-refused'); observations++;
  }
  return observations;
}

export function runRichMetadataChecks() {
  let observations = 0;
  assert(sourceMetadataBytes(null,null) === 0,'metadata-empty'); observations++;
  assert(sourceMetadataBytes('x'.repeat(1048576),'x'.repeat(MAX_STAMP_BYTES)) === 17*1048576,'metadata-exact-caps'); observations++;
  for (const [source,stamp] of [['x'.repeat(1048577),'x'],['x','x'.repeat(MAX_STAMP_BYTES+1)]]) {
    let failed = false; try { sourceMetadataBytes(source,stamp); } catch (error) { failed = error.code === 'EDITOR_SOURCE_METADATA_LIMIT'; }
    assert(failed,'metadata-cap-plus-one'); observations++;
  }
  assert(boundedContentStamp({toJSON:() => 'x'.repeat(MAX_STAMP_BYTES-2)}).length === MAX_STAMP_BYTES,'stamp-exact-cap'); observations++;
  let failed = false;
  try { boundedContentStamp({toJSON:() => 'x'.repeat(MAX_STAMP_BYTES-1)}); } catch (error) { failed = error.code === 'EDITOR_SOURCE_METADATA_LIMIT'; }
  assert(failed,'stamp-cap-plus-one'); observations++;
  return observations;
}
