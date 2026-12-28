#!/usr/bin/env node
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const R = path.join(__dirname, '..');

let n = 0, f = 0;
function chk(name, ok, info) {
  n++;
  if (!ok) { f++; console.log('FAIL', name, info === undefined ? '' : JSON.stringify(info)); }
  else console.log('PASS', name);
}

// 1. Desk closeModal hides .ps-share-sheet and resets aria-expanded
{
  const sheet = { hidden: false };
  const chip = { attrs: { 'aria-expanded': 'true' }, setAttribute(k, v) { this.attrs[k] = String(v); } };
  const classes = new Set(['open']);
  const modal = {
    attrs: { 'aria-hidden': 'false' },
    classList: {
      remove(c) { classes.delete(c); },
      add(c) { classes.add(c); },
      contains(c) { return classes.has(c); }
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    querySelector(sel) {
      if (sel === '.ps-share-sheet') return sheet;
      if (sel === '.ps-share-chip') return chip;
      return null;
    }
  };
  const listeners = {};
  const doc = {
    addEventListener(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); },
    documentElement: { getAttribute: () => 'dark' },
    getElementById: (id) => (id === 'ind-modal' ? modal : null),
    querySelectorAll: () => [],
    querySelector: () => null,
    createElement: () => ({ appendChild() {}, setAttribute() {}, style: {} }),
    createTextNode: () => ({}),
    body: { appendChild() {}, style: {} }
  };
  const win = { addEventListener() {}, psC: (d) => d, document: doc, scrollTo() {} };
  const sb = { window: win, document: doc, fetch: () => Promise.reject(new Error('no net')), console, setTimeout, clearTimeout, setInterval, clearInterval };
  vm.createContext(sb);
  vm.runInContext(fs.readFileSync(path.join(R, 'assets/js/screener-indicator-chart.js'), 'utf8'), sb);
  for (const fn of (listeners.keydown || [])) fn({ key: 'Escape' });
  chk('Desk closeModal closes modal and hides .ps-share-sheet',
    !classes.has('open') && modal.attrs['aria-hidden'] === 'true' && sheet.hidden === true,
    { open: classes.has('open'), ariaHidden: modal.attrs['aria-hidden'], sheetHidden: sheet.hidden });
  chk('Desk closeModal resets .ps-share-chip aria-expanded to false',
    chip.attrs['aria-expanded'] === 'false', chip.attrs);
}

// 2. Clock Escape closes .ps-share-sheet first before exiting fullscreen (class-based AND native)
function testClockEscape(nativeFs) {
  const rootClasses = new Set();
  const sheet = { hidden: false };
  const chip = { attrs: { 'aria-expanded': 'true' }, setAttribute(k, v) { this.attrs[k] = String(v); } };
  let exitFsCalls = 0;
  let fsElement = null;
  const chartBtn = {
    attrs: { 'data-fs': 'chart' },
    listeners: {},
    getAttribute(k) { return this.attrs[k]; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    addEventListener(ev, fn) { (this.listeners[ev] = this.listeners[ev] || []).push(fn); },
    focus() {}
  };
  const stage = {
    requestFullscreen: nativeFs ? () => { fsElement = stage; return Promise.resolve(); } : undefined,
    querySelector(sel) {
      if (sel === '.ps-share-sheet:not([hidden])') return sheet.hidden ? null : sheet;
      if (sel === '.ps-share-chip') return chip;
      return null;
    },
    querySelectorAll(sel) { return sel === '.v4-fs-btn' ? [chartBtn] : []; },
    addEventListener() {},
    getBoundingClientRect: () => ({ width: 800, height: 600, top: 0, left: 0 })
  };
  const docListeners = {};
  const doc = {
    get fullscreenElement() { return fsElement; },
    fullscreenEnabled: nativeFs,
    exitFullscreen() { exitFsCalls++; fsElement = null; return Promise.resolve(); },
    documentElement: {
      classList: {
        toggle(c, on) { if (on) rootClasses.add(c); else rootClasses.delete(c); },
        contains(c) { return rootClasses.has(c); }
      }
    },
    getElementById: (id) => (id === 'hero' ? stage : null),
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener(ev, fn) { (docListeners[ev] = docListeners[ev] || []).push(fn); }
  };
  const win = {
    document: doc,
    navigator: { userAgent: 'Mozilla/5.0', maxTouchPoints: 0 },
    addEventListener() {},
    dispatchEvent() {},
    getSelection: () => null,
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    innerWidth: 1200,
    innerHeight: 800
  };
  const sb = { window: win, document: doc, navigator: win.navigator, Event: function () {}, setTimeout: () => 0, clearTimeout() {}, console, Date };
  vm.createContext(sb);
  vm.runInContext(fs.readFileSync(path.join(R, 'clock/clock-v4.js'), 'utf8'), sb);

  // Enter chart fullscreen
  chartBtn.listeners.click[0].call(chartBtn, { stopPropagation() {} });
  const modeLabel = nativeFs ? 'native' : 'class-based';
  chk(`Clock (${modeLabel}): entered fullscreen`,
    rootClasses.has('v4-fs-on') && (!nativeFs || fsElement === stage),
    { fsOn: rootClasses.has('v4-fs-on'), native: !!fsElement });

  // First Escape: closes share sheet, keeps fullscreen
  let prevented = false, stopped = false;
  for (const fn of (docListeners.keydown || [])) {
    fn({ key: 'Escape', preventDefault() { prevented = true; }, stopImmediatePropagation() { stopped = true; } });
  }
  chk(`Clock (${modeLabel}): first Escape closes .ps-share-sheet and resets aria-expanded`,
    sheet.hidden === true && chip.attrs['aria-expanded'] === 'false' && prevented && stopped,
    { sheetHidden: sheet.hidden, ariaExpanded: chip.attrs['aria-expanded'], prevented, stopped });
  chk(`Clock (${modeLabel}): first Escape keeps fullscreen active`,
    rootClasses.has('v4-fs-on') && exitFsCalls === 0 && (!nativeFs || fsElement === stage),
    { fsOn: rootClasses.has('v4-fs-on'), exitFsCalls, native: !!fsElement });

  // Second Escape: exits fullscreen
  for (const fn of (docListeners.keydown || [])) {
    fn({ key: 'Escape', preventDefault() {}, stopImmediatePropagation() {} });
  }
  chk(`Clock (${modeLabel}): second Escape exits fullscreen`,
    !rootClasses.has('v4-fs-on') && (!nativeFs || exitFsCalls === 1),
    { fsOn: rootClasses.has('v4-fs-on'), exitFsCalls });
}

testClockEscape(false);
testClockEscape(true);

console.log(`SHARE_ESCAPE TESTS ${n} FAIL ${f}`);
process.exit(f ? 1 : 0);
