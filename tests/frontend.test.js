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
  importLibrary: async () => null,
};
for (const script of ['categories.js', 'prompts.js', 'modal.js', 'library.js', 'app.js']) {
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
    'importLibrary',
    'reportExportStats',
  ]) {
    assert.equal(typeof component[method], 'function', method);
  }
});

test('library export reports loaded totals for the native image-inclusive download', () => {
  const component = promptVault();
  component.totalPromptCount = 12;
  component.categories = [{}, {}, {}];

  component.reportExportStats();

  assert.equal(
    component.toastMsg,
    'Exporting 12 prompts and 3 categories, including associated images.',
  );
  assert.equal(component.toastError, false);
});

test('library import refreshes the vault and reports the merge result', async () => {
  const component = promptVault();
  const selectedFile = { name: 'promptvault-export.zip' };
  const input = { files: [selectedFile], value: 'selected' };
  let receivedFile = null;
  let categoryRefreshes = 0;
  let promptRefreshes = 0;
  window.promptVaultApi.importLibrary = async file => {
    receivedFile = file;
    return {
      categories: { imported: 2, matched: 1 },
      prompts: { imported: 3, matched: 4 },
      images: { imported: 2, skipped: 1 },
      assignments: { imported: 5, matched: 6 },
    };
  };
  component.loadCategories = async () => { categoryRefreshes += 1; };
  component.loadPrompts = async reset => {
    assert.equal(reset, true);
    promptRefreshes += 1;
  };

  await component.importLibrary({ target: input });

  assert.equal(receivedFile, selectedFile);
  assert.equal(categoryRefreshes, 1);
  assert.equal(promptRefreshes, 1);
  assert.equal(
    component.toastMsg,
    'Imported 3 prompts, 2 categories, and 2 images; added 5 category assignments; matched 4 prompts, 1 category, and 6 assignments; skipped 1 image.',
  );
  assert.equal(component.toastError, false);
  assert.equal(component.libraryImporting, false);
  assert.equal(input.value, '');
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

test('prompt request parameters combine the active filters', () => {
  const component = promptVault();
  component.perPage = 12;
  component.sortOrder = 'alpha';
  component.searchQuery = '  portrait lighting  ';
  component.activeFilter = window.PromptVaultState.categoryFilter(7);

  const categoryParams = Object.fromEntries(component.buildParams(3));

  assert.deepEqual(categoryParams, {
    page: '3',
    per_page: '12',
    sort: 'alpha',
    category_id: '7',
    search: 'portrait lighting',
  });

  component.activeFilter = window.PromptVaultState.uncategorisedFilter();
  component.searchQuery = '   ';
  const uncategorisedParams = Object.fromEntries(component.buildParams(1));

  assert.deepEqual(uncategorisedParams, {
    page: '1',
    per_page: '12',
    sort: 'alpha',
    uncategorised: 'true',
  });
});

test('modal image selection enforces the server constraints', () => {
  const component = promptVault();
  component.acceptedImageTypes = ['image/png'];
  component.maxImageBytes = 10;

  component.setModalImage({ name: 'notes.txt', type: 'text/plain', size: 2 });
  assert.equal(component.modal.error, 'Unsupported image type. Use JPEG, PNG, or WebP.');
  assert.equal(component.modal.imageFile, null);

  component.setModalImage({ name: 'large.png', type: 'image/png', size: 11 });
  assert.equal(component.modal.error, 'Image exceeds 20 MB limit.');
  assert.equal(component.modal.imageFile, null);

  const accepted = { name: 'sample.png', type: 'image/png', size: 10 };
  component.setModalImage(accepted);
  assert.equal(component.modal.error, '');
  assert.equal(component.modal.imageFile, accepted);
  assert.equal(component.modal.imageLabel, 'sample.png');
});

test('new prompt save submits trimmed text and every selected category', async () => {
  let submittedEntries = null;
  window.promptVaultApi.createPrompt = async formData => {
    submittedEntries = Array.from(formData.entries());
  };
  listPromptsHandler = async () => ({ total: 0, prompts: [] });

  const component = promptVault();
  component.modal.visible = true;
  component.modal.text = '  cinematic landscape  ';
  component.modal.categoryIds = [2, 4];

  await component.saveModal();

  assert.deepEqual(submittedEntries, [
    ['text', 'cinematic landscape'],
    ['category_ids', '2'],
    ['category_ids', '4'],
  ]);
  assert.equal(component.modal.visible, false);
  assert.equal(component.modal.loading, false);
  assert.equal(component.modal.error, '');
});

test('editing a prompt updates its loaded card without resetting the list', async () => {
  const originalPrompt = {
    id: 9,
    text: 'original text',
    image_path: null,
    image_url: null,
    categories: [],
  };
  const updatedPrompt = {
    ...originalPrompt,
    text: 'edited text',
    categories: [{ id: 4, name: 'Reference', color: '#123456' }],
  };
  let submittedChanges = null;
  window.promptVaultApi.updatePrompt = async (id, changes) => {
    assert.equal(id, originalPrompt.id);
    submittedChanges = changes;
    return updatedPrompt;
  };

  const component = promptVault();
  component.prompts = [
    { id: 10, text: 'another prompt' },
    originalPrompt,
  ];
  component.modal.visible = true;
  component.modal.prompt = originalPrompt;
  component.modal.text = '  edited text  ';
  component.modal.categoryIds = [4];
  let categoryRefreshes = 0;
  let promptRefreshes = 0;
  component.loadCategories = async () => { categoryRefreshes += 1; };
  component.loadPrompts = async () => { promptRefreshes += 1; };

  await component.saveModal();

  assert.deepEqual(submittedChanges, {
    text: 'edited text',
    category_ids: [4],
  });
  assert.deepEqual(component.prompts, [
    { id: 10, text: 'another prompt' },
    updatedPrompt,
  ]);
  assert.equal(categoryRefreshes, 1);
  assert.equal(promptRefreshes, 0);
  assert.equal(component.modal.visible, false);
  assert.equal(component.modal.loading, false);
  assert.equal(component.modal.error, '');
});
