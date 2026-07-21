(function () {
  const api = window.promptVaultApi;
  const state = window.PromptVaultState;
  const promptPreloadMargin = 200;

  window.PromptVaultPrompts = {
    buildParams(page) {
      const params = new URLSearchParams({
        page,
        per_page: this.perPage,
        sort: this.sortOrder,
      });
      if (this.activeFilter.kind === state.FilterKind.UNCATEGORISED) {
        params.set('uncategorised', 'true');
      } else if (this.activeFilter.kind === state.FilterKind.CATEGORY) {
        params.set('category_id', this.activeFilter.categoryId);
      }
      if (this.searchQuery.trim()) params.set('search', this.searchQuery.trim());
      return params;
    },

    setSort(sortOrder) {
      this.sortOrder = sortOrder;
      this.resetAndLoad();
    },

    async loadPrompts(reset = false) {
      if (!reset && (this.loading || this.allLoaded)) return;

      const requestVersion = reset
        ? ++this.promptRequestVersion
        : this.promptRequestVersion;
      if (reset) {
        this.page = 1;
        this.allLoaded = false;
      }
      const requestedPage = this.page;
      let loadedPromptCount = 0;
      this.loading = true;

      try {
        const data = await api.listPrompts(this.buildParams(requestedPage));
        if (requestVersion !== this.promptRequestVersion) return;

        loadedPromptCount = data.prompts.length;
        if (reset) this.prompts = data.prompts;
        else this.prompts.push(...data.prompts);
        this.allLoaded = this.prompts.length >= data.total;
        this.page = requestedPage + 1;
      } catch (error) {
        if (requestVersion === this.promptRequestVersion) {
          this.showToast(error.message, true);
        }
      } finally {
        if (requestVersion === this.promptRequestVersion) {
          this.loading = false;
          if (loadedPromptCount > 0 && !this.allLoaded) {
            this.schedulePromptFillCheck(requestVersion);
          }
        }
      }
    },

    schedulePromptFillCheck(requestVersion) {
      this.$nextTick(() => {
        if (
          requestVersion !== this.promptRequestVersion
          || this.loading
          || this.allLoaded
        ) return;

        const sentinel = document.getElementById('sentinel');
        const scrollContainer = sentinel ? sentinel.closest('main') : null;
        if (!sentinel || !scrollContainer) return;

        const sentinelRect = sentinel.getBoundingClientRect();
        const containerRect = scrollContainer.getBoundingClientRect();
        const isNearViewport = sentinelRect.top <= containerRect.bottom + promptPreloadMargin
          && sentinelRect.bottom >= containerRect.top - promptPreloadMargin;
        if (isNearViewport) this.loadPrompts(false);
      });
    },

    resetAndLoad() {
      this.prompts = [];
      this.loadPrompts(true);
    },

    onSearch() {
      clearTimeout(this.searchTimer);
      this.searchTimer = setTimeout(() => this.resetAndLoad(), 300);
    },

    clearSearch() {
      this.searchQuery = '';
      this.resetAndLoad();
    },

    setupIntersectionObserver() {
      const sentinel = document.getElementById('sentinel');
      if (!sentinel) return;
      const scrollContainer = sentinel.closest('main');
      if (!scrollContainer) return;
      const observer = new IntersectionObserver(entries => {
        if (entries[0].isIntersecting) this.loadPrompts(false);
      }, {
        root: scrollContainer,
        rootMargin: `${promptPreloadMargin}px`,
      });
      observer.observe(sentinel);
    },

    toggleExpand(id) {
      this.expandedCards[id] = !this.expandedCards[id];
    },

    async copyPrompt(prompt) {
      try {
        await navigator.clipboard.writeText(prompt.text);
        this.copySuccess[prompt.id] = true;
        this.showToast('Copied!');
        setTimeout(() => { this.copySuccess[prompt.id] = false; }, 1800);
      } catch (error) {
        this.showToast('Could not copy the prompt.', true);
      }
    },

    askDelete(id) {
      this.confirmDelete[id] = true;
    },

    cancelDelete(id) {
      this.confirmDelete[id] = false;
    },

    async confirmDeletePrompt(id) {
      try {
        await api.deletePrompt(id);
        this.confirmDelete[id] = false;
        this.prompts = this.prompts.filter(prompt => prompt.id !== id);
        await this.loadCategories();
      } catch (error) {
        this.showToast(error.message, true);
      }
    },

    async uploadImage(promptId, event) {
      const file = event.target.files[0];
      if (!file) return;
      try {
        const data = await api.updateImage(promptId, file);
        const prompt = this.prompts.find(item => item.id === promptId);
        if (prompt) {
          prompt.image_path = data.image_path;
          prompt.image_url = data.image_url;
        }
        this.showToast('Image updated!');
      } catch (error) {
        this.showToast(error.message, true);
      } finally {
        event.target.value = '';
      }
    },
  };
}());
