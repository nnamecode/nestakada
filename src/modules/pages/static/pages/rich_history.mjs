/* AP09-FULL history boundary, adapted from the locked prosemirror-history
 * src/history.ts cutOffEvents (MIT). Source SHA-256:
 * 146298d448b0290b6e978ff579a9e159414789d6d37ee9e2bfe7c41e1d45f50c
 * Upstream depth alone has an extra twenty-event trimming window. This wraps
 * the native plugin before EditorState creation; no live plugin is mutated. */
/*!
 * @license MIT — adapted cutOffEvents below.
 * Copyright (C) 2015-2017 by Marijn Haverbeke <marijn@haverbeke.berlin> and others
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in
 * all copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
 * THE SOFTWARE.
 */
import {Plugin} from '@tiptap/pm/state';
import {history, undoDepth, redoDepth} from '@tiptap/pm/history';
import {fail} from './rich_profile.mjs';

const sameKeys = (value, names) => value && Object.keys(value).sort().join('|') === [...names].sort().join('|');

export function boundedHistory(depth = 20) {
  if (depth !== 20) fail('EDITOR_HISTORY_CONFIG');
  const native = history({depth, newGroupDelay:500});
  const nativeState = native.spec.state;
  let statePrototype, branchPrototype, ropeBasePrototype;
  const checkBranch = branch => {
    if (!sameKeys(branch,['items','eventCount']) || Object.getPrototypeOf(branch) !== branchPrototype
        || !Number.isSafeInteger(branch.eventCount) || branch.eventCount < 0
        || !branch.items || !ropeBasePrototype.isPrototypeOf(branch.items)
        || !Number.isSafeInteger(branch.items.length) || branch.items.length < 0
        || typeof branch.items.forEach !== 'function' || typeof branch.items.slice !== 'function') fail('EDITOR_HISTORY_SHAPE');
  };
  const check = state => {
    if (!sameKeys(state,['done','undone','prevRanges','prevTime','prevComposition'])
        || Object.getPrototypeOf(state) !== statePrototype
        || !(state.prevRanges === null || Array.isArray(state.prevRanges))
        || typeof state.prevTime !== 'number' || typeof state.prevComposition !== 'number') fail('EDITOR_HISTORY_SHAPE');
    checkBranch(state.done); checkBranch(state.undone);
  };
  const trim = branch => {
    if (branch.eventCount <= depth) return branch;
    let remaining = branch.eventCount-depth, cutPoint;
    branch.items.forEach((item,index) => {
      if (!item || typeof item !== 'object' || !Object.hasOwn(item,'selection')) fail('EDITOR_HISTORY_ITEM_SHAPE');
      if (item.selection && remaining-- === 0) { cutPoint = index; return false; }
      return true;
    });
    if (!Number.isSafeInteger(cutPoint)) fail('EDITOR_HISTORY_BOUNDARY');
    const items = branch.items.slice(cutPoint);
    if (!ropeBasePrototype.isPrototypeOf(items)) fail('EDITOR_HISTORY_SHAPE');
    const result = new branch.constructor(items,depth);
    checkBranch(result);
    // Keep the exact original RopeSequence items and selection bookmarks.
    let boundaries = 0;
    items.forEach(item => { if (item.selection) boundaries++; });
    if (boundaries !== depth) fail('EDITOR_HISTORY_BOUNDARY');
    return result;
  };
  return new Plugin({...native.spec, state:{...nativeState,
    init(config,state) {
      const initial = nativeState.init(config,state);
      statePrototype = Object.getPrototypeOf(initial);
      branchPrototype = Object.getPrototypeOf(initial.done);
      ropeBasePrototype = Object.getPrototypeOf(Object.getPrototypeOf(initial.done.items));
      check(initial); return initial;
    },
    apply(transaction,previous,oldState,newState) {
      check(previous);
      const next = nativeState.apply(transaction,previous,oldState,newState);
      check(next);
      const done = trim(next.done), undone = trim(next.undone);
      if (done === next.done && undone === next.undone) return next;
      const result = new next.constructor(done,undone,next.prevRanges,next.prevTime,next.prevComposition);
      check(result); return result;
    },
  }});
}

export function resetHistory(state, historyPlugin) {
  const plugins = state.plugins;
  if (plugins.filter(plugin => plugin === historyPlugin).length !== 1) fail('EDITOR_HISTORY_PLUGIN');
  const intermediate = state.reconfigure({plugins:plugins.filter(plugin => plugin !== historyPlugin)});
  const next = intermediate.reconfigure({plugins});
  if (next.doc !== state.doc || next.selection !== state.selection || next.storedMarks !== state.storedMarks
      || next.plugins.length !== plugins.length || next.plugins.some((plugin,index) => plugin !== plugins[index])
      || undoDepth(next) !== 0 || redoDepth(next) !== 0
      || plugins.some(plugin => plugin !== historyPlugin && plugin.getState(next) !== plugin.getState(state))) fail('EDITOR_HISTORY_RESET_PROOF');
  return next;
}
