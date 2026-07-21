(function () {
  const api = window.promptVaultApi;
  const state = window.PromptVaultState;

  window.PromptVaultCategories = {
    async loadCategories() {
      const data = await api.listCategories();
      this.categories = data.categories;
      this.uncategorisedCount = data.uncategorised_count;
      this.totalPromptCount = data.total_prompt_count;
    },

    totalCount() {
      return this.totalPromptCount;
    },

    isFilter(kind, categoryId = null) {
      return this.activeFilter.kind === kind
        && (kind !== state.FilterKind.CATEGORY || this.activeFilter.categoryId === categoryId);
    },

    setFilter(kind, categoryId = null) {
      if (kind === state.FilterKind.CATEGORY) {
        this.activeFilter = state.categoryFilter(categoryId);
      } else if (kind === state.FilterKind.UNCATEGORISED) {
        this.activeFilter = state.uncategorisedFilter();
      } else {
        this.activeFilter = state.allFilter();
      }
      this.resetAndLoad();
    },

    async addCategory() {
      this.addCatError = '';
      const name = this.newCatName.trim();
      if (!name) return;
      try {
        await api.createCategory(name);
        this.newCatName = '';
        this.showAddCat = false;
        await this.loadCategories();
      } catch (error) {
        this.addCatError = error.message;
      }
    },

    async deleteCategory(id) {
      try {
        await api.deleteCategory(id);
        if (this.isFilter(state.FilterKind.CATEGORY, id)) {
          this.activeFilter = state.allFilter();
        }
        this.confirmDeleteCatId = null;
        await Promise.all([this.loadCategories(), this.loadPrompts(true)]);
      } catch (error) {
        this.showToast(error.message, true);
      }
    },

    startEditCat(category) {
      this.editingCatId = category.id;
      this.editingCatName = category.name;
      this.editingCatColor = category.color;
      this.editingCatError = '';
      this.confirmDeleteCatId = null;
    },

    cancelEditCat() {
      this.editingCatId = null;
      this.editingCatError = '';
    },

    async saveEditCat() {
      const name = this.editingCatName.trim();
      if (!name) return;
      try {
        await api.updateCategory(this.editingCatId, {
          name,
          color: this.editingCatColor,
        });
        this.editingCatId = null;
        await Promise.all([this.loadCategories(), this.loadPrompts(true)]);
      } catch (error) {
        this.editingCatError = error.message;
      }
    },

    async moveCategory(category, direction) {
      const currentIndex = this.categories.findIndex(item => item.id === category.id);
      const targetIndex = currentIndex + direction;
      if (currentIndex < 0 || targetIndex < 0 || targetIndex >= this.categories.length) return;

      const reordered = [...this.categories];
      [reordered[currentIndex], reordered[targetIndex]] = [
        reordered[targetIndex],
        reordered[currentIndex],
      ];
      this.categories = reordered;
      try {
        await api.reorderCategories(reordered.map(item => item.id));
        await this.loadCategories();
      } catch (error) {
        await this.loadCategories();
        this.showToast(error.message, true);
      }
    },

    categoryName(id) {
      const category = this.categories.find(item => item.id === id);
      return category ? category.name : '';
    },
  };
}());
