const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  constructor() {
    this.textContent = '';
    this.value = '';
    this.dataset = {};
    this.children = [];
    this.hidden = false;
  }

  append(child) {
    this.children.push(child);
  }

  replaceChildren(...children) {
    this.children = children;
  }

  addEventListener(name, callback) {
    this[name] = callback;
  }
}

const elements = new Map();
const classes = new Set();
const document = {
  body: {classList: classes},
  getElementById(id) {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  },
  createElement() {
    return new Element();
  }
};
classes.remove = classes.delete;
classes.contains = classes.has;
elements.set('window', new Element());
elements.get('window').value = '1';

const snapshot = {
  running: true,
  uptime: 10,
  tasks: {
    sample: {
      active: 0, success: 5, failure: 1, duration: 3, oldest_active: 0,
      windows: {
        '1': {success: 1, failure: 0, duration: 1, max_duration: 1},
        '60': {success: 5, failure: 1, duration: 3, max_duration: 2}
      }
    }
  }
};
let failure = false;
async function fetchSnapshot() {
  if (failure) throw new Error('offline');
  return {ok: true, async json() { return snapshot; }};
}

async function main() {
  const html = fs.readFileSync(path.join(__dirname, '..', 'src', 'Extensions', 'Status.html'), 'utf8');
  const script = html.match(/<script>([\s\S]*?)<\/script>/)[1].replace(/refresh\(\);\s*$/, '');
  const context = vm.createContext({
    document, window: {location: {pathname: '/status'}}, fetch: fetchSnapshot,
    AbortController, setTimeout() {}, clearTimeout() {}, Intl, Date
  });
  vm.runInContext(script, context);

  failure = true;
  await context.refresh();
  elements.get('window').value = '60';
  elements.get('window').change();
  assert.equal(elements.get('running').textContent, '확인 불가');
  assert.equal(elements.get('notice').dataset.state, 'error');

  failure = false;
  elements.get('window').value = '1';
  await context.refresh();
  assert.equal(elements.get('window-count').textContent, '1');
  failure = true;
  await context.refresh();
  elements.get('window').value = '60';
  elements.get('window').change();
  assert.equal(elements.get('window-count').textContent, '6');
  assert.equal(elements.get('tasks').children[0].children[6].textContent, '5');
  assert.equal(elements.get('running').textContent, '확인 불가');
  assert.equal(elements.get('notice').dataset.state, 'error');
  assert.equal(classes.has('stale'), true);

  failure = false;
  await context.refresh();
  assert.equal(elements.get('running').textContent, '실행 중');
  assert.equal(elements.get('notice').dataset.state, 'ready');
  assert.equal(classes.has('stale'), false);
  console.log('Status dashboard refresh and window selection: OK');
}

main().catch(function (error) {
  console.error(error);
  process.exitCode = 1;
});
