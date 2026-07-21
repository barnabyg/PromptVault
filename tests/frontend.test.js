const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

global.window = {};
vm.runInThisContext(fs.readFileSync('promptvault/static/state.js', 'utf8'));

let listPromptsHandler = async () => ({ total: 0, prompts: [] });
window.promptVaultApi = {
  getConfig: async () => ({ accepted_image_types: [], max_image_bytes: 0 }),
  listCategories: async () => ({
    categories: [], uncategorised_count: 0, total_prompt_count: 0,
  }),
  createCategory: async name => ({ id: 1, name }),
  updateCategory: async () => null,
  reorderCategories: async () => null,
  deleteCategory: async () => null,
  listPrompts: params => listPromptsHandler(params),
  createPrompt: async () => null,
  updatePrompt: async () => null,
  updateImage: async () => null,
  deletePrompt: async () => null,
};
for (const script of ['categories.js', 'prompts.js', 'modal.js', 'app.js']) {
  vm.runInThisContext(fs.readFileSync(`promptvault/static/${script}`, 'utf8'));
}

function deferred() {
  let resolve;
  const promise = new Promise(resolver => { resolve = resolver; });
  return { promise, resolve };
}

test('the latest reset request wins', async () => {
  const first = deferred();
  const second = deferred();
  let requestCount = 0;
  listPromptsHandler = () => (++requestCount === 1 ? first.promise : second.promise);

  const component = promptVault();
  const oldRequest = component.loadPrompts(true);
  component.activeFilter = window.PromptVaultState.categoryFilter(42);
  const latestRequest = component.loadPrompts(true);

  first.resolve({ total: 1, prompts: [{ id: 1, text: 'stale' }] });
  await oldRequest;
  assert.deepEqual(component.prompts, []);

  second.resolve({ total: 1, prompts: [{ id: 2, text: 'latest' }] });
  await latestRequest;
  assert.deepEqual(component.prompts, [{ id: 2, text: 'latest' }]);
  assert.equal(component.loading, false);
});

test('focused UI modules compose into the Alpine component', () => {
  const component = promptVault();
  for (const method of [
    'loadCategories',
    'moveCategory',
    'loadPrompts',
    'openEditModal',
    'saveModal',
  ]) {
    assert.equal(typeof component[method], 'function', method);
  }
});

test('modal state resets between add and edit flows', () => {
  const modal = window.PromptVaultState.createModalState();
  modal.error = 'old error';
  modal.imageLabel = 'old.png';

  window.PromptVaultState.resetModal(modal, null, [7]);

  assert.equal(modal.error, '');
  assert.equal(modal.imageLabel, '');
  assert.deepEqual(modal.categoryIds, [7]);
  assert.equal(modal.visible, true);
});

test('edit modal preserves the prompt category selection', () => {
  const modal = window.PromptVaultState.createModalState();
  window.PromptVaultState.resetModal(modal, {
    id: 9,
    text: 'categorized',
    category_id: 3,
    categories: [
      { id: 3, name: 'One' },
      { id: 4, name: 'Two' },
    ],
  });

  assert.deepEqual(modal.categoryIds, [3, 4]);
});
