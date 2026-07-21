function promptVault() {
  const state = window.PromptVaultState;

  return {
    categories: [],
    uncategorisedCount: 0,
    totalPromptCount: 0,
    activeFilter: state.allFilter(),

    prompts: [],
    page: 1,
    perPage: 24,
    loading: false,
    allLoaded: false,
    promptRequestVersion: 0,

    searchQuery: '',
    searchTimer: null,
    sortOrder: 'newest',
    modal: state.createModalState(),

    showAddCat: false,
    newCatName: '',
    addCatError: '',
    editingCatId: null,
    editingCatName: '',
    editingCatColor: '',
    editingCatError: '',
    confirmDeleteCatId: null,

    expandedCards: {},
    confirmDelete: {},
    copySuccess: {},
    lightboxUrl: null,
    toastMsg: '',
    toastVisible: false,
    toastError: false,

    acceptedImageTypes: [],
    maxImageBytes: 0,
    libraryImporting: false,

    ...window.PromptVaultCategories,
    ...window.PromptVaultPrompts,
    ...window.PromptVaultModal,
    ...window.PromptVaultLibrary,

    async init() {
      try {
        const config = await window.promptVaultApi.getConfig();
        this.acceptedImageTypes = config.accepted_image_types;
        this.maxImageBytes = config.max_image_bytes;
        await Promise.all([this.loadCategories(), this.loadPrompts(true)]);
        this.$nextTick(() => this.setupIntersectionObserver());
      } catch (error) {
        this.showToast(error.message, true);
      }
    },

    imageAccept() {
      return this.acceptedImageTypes.join(',');
    },

    openLightbox(url) {
      this.lightboxUrl = url;
    },

    closeLightbox() {
      this.lightboxUrl = null;
    },

    showToast(message, isError = false) {
      this.toastMsg = message;
      this.toastVisible = true;
      this.toastError = isError;
      setTimeout(() => { this.toastVisible = false; }, 2000);
    },
  };
}
