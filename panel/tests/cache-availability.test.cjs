const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const vm = require('node:vm');

// Exercise the shipped classic script without starting its browser polling loop.
const source = readFileSync(require.resolve('../web/app.js'), 'utf8');
assert.match(source, /\nstart\(\);\s*$/);
function element() {
  const attrs = new Map();
  return { dataset: {}, style: { setProperty() {} }, setAttribute: (k, v) => attrs.set(k, v),
    hasAttribute: k => attrs.has(k), getAttribute: k => attrs.get(k) };
}
function panel(enabled, degraded = false) {
  const caches = ['containers', 'local', 'python', 'hf'].map((key, i) => ({
    key, name: ['Images', 'Local images', 'Python', 'Hugging Face'][i], type: 'cache',
    size: 12, info: { items: 1 }, down: !enabled[i] || degraded, health: { enabled: enabled[i], ok: enabled[i] && !degraded,
      check: degraded ? 'fixture timeout' : 'fixture check', since: 1 }, leaf: false,
  }));
  const calls = [];
  const context = vm.createContext({ window: { matchMedia: () => ({ matches: true }) },
    document: { addEventListener() {}, createElement: element }, caches, calls });
  vm.runInContext(source.replace(/\nstart\(\);\s*$/, ''), context);
  return vm.runInContext(`(() => {
    SUMMARY = { caches, accounts: [], every: 60 };
    api = async url => {
      calls.push(url);
      if (url === '/api/children?') return { children: caches };
      if (url === '/api/children?p=containers') return { children: [{ key: 'mirror', name: 'Mirror', leaf: true }] };
      return { children: [] };
    };
    render = () => {};
    V.root = freshTree();
    return { V, ensure, select, openPath, walk, setupRoot, overviewHtml, onTreeClick,
      row: n => makeRow(n, n.parent, 0, false), calls };
  })()`, context);
}

test('an unresponsive backend has one named cross beside its tree label and no lower dot', async () => {
  const ui = panel([true, true, true, true], true);
  await ui.ensure([]);
  const python = ui.V.root.children.find(n => n.key === 'python');
  const html = ui.row(python).innerHTML;
  const crosses = [...html.matchAll(/<span\b([^>]*)>\s*(?:×|&times;|&#215;|&#xd7;)\s*<\/span>/gi)];
  assert.equal(crosses.length, 1, 'one visible cross in the entire row');
  const [cross] = crosses;
  assert.match(html.slice(0, cross.index), /<span class="t">Python\s*$/);
  assert.match(cross[1], /\stitle="Not answering"/);
  assert.match(cross[1], /\srole="img"/);
  assert.match(cross[1], /\saria-label="Not answering"/);
  assert.doesNotMatch(html, /class="[^"]*\bdotx\b[^"]*"/);
});

const reason = /Disabled in configuration/;
for (const [label, enabled, degraded] of [
  ['all disabled', [false, false, false, false]], ['all enabled', [true, true, true, true]],
  ['local and Python only', [false, true, true, false]], ['mirror and HF only', [true, false, false, true]],
  ['enabled but degraded', [true, true, true, true], true],
]) {
  test(label, async () => {
    const ui = panel(enabled, degraded);
    const [mirror, local, python, hf] = enabled;
    const images = mirror || local;
    const expected = { containers: images, python, hf };
    const cards = [...ui.overviewHtml().matchAll(/<button\b([^>]*\bdata-open="([^"]+)"[^>]*)>([\s\S]*?)<\/button>/g)];
    assert.deepEqual(cards.map(m => m[2]).sort(), Object.keys(expected).sort());
    for (const [, attrs, key, body] of cards) {
      assert.equal(/\sdisabled\b/.test(attrs), !expected[key], key);
      assert.equal(reason.test(body), !expected[key], key);
      if (degraded) assert.match(body, /fixture timeout/);
    }
    await ui.ensure([]);
    const tree = ui.V.root;
    for (const [section, root] of [['tree', tree], ['setup', ui.setupRoot()]]) {
      Object.assign(ui.V, { section, root, path: [] });
      assert.deepEqual(Array.from(root.children, n => n.key).sort(), Object.keys(expected).sort());
      const group = root.children.find(n => n.key === 'containers');
      async function check(n, path, active) {
        const row = ui.row(n);
        assert.equal(row.getAttribute('aria-disabled') === 'true', !active, `${section}:${path}`);
        assert.equal(reason.test(row.innerHTML), !active, `${section}:${path}`);
        for (const navigate of [p => ui.openPath(section, p), p => ui.select(p)]) {
          ui.V.path = [];
          const count = ui.calls.length;
          await navigate(n.path);
          assert.deepEqual(Array.from(ui.V.path), active ? path : []);
          if (!active) assert.equal(ui.calls.length, count);
        }
        if (!active) {
          ui.onTreeClick({ target: { closest: s => s === '.row' ? row : null } });
          assert.deepEqual(Array.from(ui.V.path), []);
        }
      }
      for (const n of root.children) await check(n, [n.key], expected[n.key]);
      if (images || section === 'setup') {
        const branch = group.children.find(n => n.key === 'local');
        assert.ok(branch);
        await check(branch, ['containers', 'local'], local);
        const other = group.children.find(n => n.key !== 'local');
        await check(other, ['containers', other.key], mirror);
      }
    }
  });
}
