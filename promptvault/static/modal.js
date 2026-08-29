(function () {
  const api = window.promptVaultApi;
  const state = window.PromptVaultState;

  window.PromptVaultModal = {
    defaultModalCategoryIds() {
      return this.activeFilter.kind === state.FilterKind.CATEGORY
        ? [this.activeFilter.categoryId]
        : [];
    },

    openAddModal() {
      state.resetModal(this.modal, null, this.defaultModalCategoryIds());
    },

    openEditModal(prompt) {
      state.resetModal(this.modal, prompt);
    },

    closeModal() {
      this.modal.visible = false;
    },

    toggleModalCategory(categoryId) {
      const index = this.modal.categoryIds.indexOf(categoryId);
      if (index === -1) {
        this.modal.categoryIds.push(categoryId);
      } else {
        this.modal.categoryIds.splice(index, 1);
      }
    },

    setModalImage(file) {
      if (!file) return;
      if (!this.acceptedImageTypes.includes(file.type)) {
        this.modal.error = 'Unsupported image type. Use JPEG, PNG, or WebP.';
        return;
      }
      if (file.size > this.maxImageBytes) {
        this.modal.error = 'Image exceeds 20 MB limit.';
        return;
      }
      this.modal.error = '';
      this.modal.imageFile = file;
      this.modal.imageLabel = file.name;
    },

    onModalFilePick(event) {
      this.setModalImage(event.target.files[0]);
    },

    onModalDrop(event) {
      this.setModalImage(event.dataTransfer.files[0]);
    },

    async createCatInModal() {
      const name = this.modal.newCategoryName.trim();
      if (!name) return;
      try {
        const category = await api.createCategory(name);
        await this.loadCategories();
        if (!this.modal.categoryIds.includes(category.id)) {
          this.modal.categoryIds.push(category.id);
        }
        this.modal.newCategoryName = '';
        this.modal.showNewCategory = false;
      } catch (error) {
        this.modal.error = error.message;
      }
    },

    async saveModal() {
      this.modal.error = '';
      if (!this.modal.text.trim()) {
        this.modal.error = 'Prompt text is required.';
        return;
      }
      this.modal.loading = true;

      try {
        if (this.modal.prompt) {
          let updatedPrompt = await api.updatePrompt(this.modal.prompt.id, {
            text: this.modal.text.trim(),
            category_ids: this.modal.categoryIds,
          });
          if (this.modal.imageFile) {
            const updatedImage = await api.updateImage(
              this.modal.prompt.id,
              this.modal.imageFile,
            );
            updatedPrompt = { ...updatedPrompt, ...updatedImage };
          }

          const promptIndex = this.prompts.findIndex(
            prompt => prompt.id === updatedPrompt.id,
          );
          if (promptIndex !== -1) {
            this.prompts.splice(promptIndex, 1, updatedPrompt);
          }
        } else {
          const promptFormData = new FormData();
          promptFormData.append('text', this.modal.text.trim());
          this.modal.categoryIds.forEach(categoryId => {
            promptFormData.append('category_ids', categoryId);
          });
          if (this.modal.imageFile) {
            promptFormData.append('image', this.modal.imageFile);
          }
          await api.createPrompt(promptFormData);
        }

        this.closeModal();
        if (this.modal.prompt) {
          await this.loadCategories();
        } else {
          await Promise.all([this.loadCategories(), this.loadPrompts(true)]);
        }
      } catch (error) {
        this.modal.error = error.message;
      } finally {
        this.modal.loading = false;
      }
    },
  };
}());
