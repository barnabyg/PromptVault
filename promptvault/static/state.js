(function () {
  const FilterKind = Object.freeze({
    ALL: 'all',
    UNCATEGORISED: 'uncategorised',
    CATEGORY: 'category',
  });

  function filter(kind, categoryId = null) {
    return { kind, categoryId };
  }

  function createModalState() {
    return {
      visible: false,
      prompt: null,
      text: '',
      categoryIds: [],
      imageFile: null,
      imageLabel: '',
      error: '',
      loading: false,
      newCategoryName: '',
      showNewCategory: false,
    };
  }

  function resetModal(modal, prompt = null, defaultCategoryIds = []) {
    const categoryIds = prompt
      ? (prompt.categories || []).map(category => category.id)
      : defaultCategoryIds;
    if (prompt && categoryIds.length === 0 && prompt.category_id != null) {
      categoryIds.push(prompt.category_id);
    }
    Object.assign(modal, createModalState(), {
      visible: true,
      prompt,
      text: prompt ? prompt.text : '',
      categoryIds: [...categoryIds],
    });
  }

  window.PromptVaultState = {
    FilterKind,
    allFilter: () => filter(FilterKind.ALL),
    uncategorisedFilter: () => filter(FilterKind.UNCATEGORISED),
    categoryFilter: categoryId => filter(FilterKind.CATEGORY, categoryId),
    createModalState,
    resetModal,
  };
}());
