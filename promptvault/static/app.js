function promptVault() {
  return {
    // ── State ──────────────────────────────────────────────
    categories: [],
    uncategorisedCount: 0,
    activeFilter: 'all',   // 'all' | 'uncategorised' | <category_id int>

    prompts: [],
    totalPrompts: 0,
    page: 1,
    perPage: 24,
    loading: false,
    allLoaded: false,

    searchQuery: '',
    searchTimer: null,
    sortOrder: 'newest',   // 'newest' | 'oldest' | 'alpha'

    // modal
    showModal: false,
    editingPrompt: null,    // null = add mode
    modalText: '',
    modalCategoryIds: [],   // array of selected category id ints
    modalImageFile: null,
    modalImageLabel: '',
    modalError: '',
    modalLoading: false,
    newCatInModal: '',
    showNewCatInModal: false,

    // sidebar add-cat
    showAddCat: false,
    newCatName: '',
    addCatError: '',

    // sidebar category edit
    editingCatId: null,
    editingCatName: '',
    editingCatColor: '',
    confirmDeleteCatId: null,

    // card state keyed by prompt id
    expandedCards: {},      // id -> bool
    confirmDelete: {},      // id -> bool
    copySuccess: {},        // id -> bool

    // lightbox
    lightboxUrl: null,

    // toast
    toastMsg: '',
    toastVisible: false,

    // ── Init ───────────────────────────────────────────────
    async init() {
      await this.loadCategories();
      await this.loadPrompts(true);
      this.$nextTick(() => this.setupIntersectionObserver());
    },

    // ── Categories ─────────────────────────────────────────
    async loadCategories() {
      const res = await fetch('/api/categories');
      const data = await res.json();
      this.categories = data.categories;
      this.uncategorisedCount = data.uncategorised_count;
    },

    totalCount() {
      return this.categories.reduce((s, c) => s + c.prompt_count, 0) + this.uncategorisedCount;
    },

    setFilter(filter) {
      this.activeFilter = filter;
      this.resetAndLoad();
    },

    async addCategory() {
      this.addCatError = '';
      const name = this.newCatName.trim();
      if (!name) return;
      const res = await fetch('/api/categories', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name }),
      });
      if (!res.ok) {
        const err = await res.json();
        this.addCatError = err.detail || 'Error creating category.';
        return;
      }
      this.newCatName = '';
      this.showAddCat = false;
      await this.loadCategories();
    },

    async deleteCategory(id) {
      await fetch(`/api/categories/${id}`, { method: 'DELETE' });
      if (this.activeFilter === id) this.activeFilter = 'all';
      this.confirmDeleteCatId = null;
      await this.loadCategories();
      await this.loadPrompts(true);
    },

    startEditCat(cat) {
      this.editingCatId = cat.id;
      this.editingCatName = cat.name;
      this.editingCatColor = cat.color;
      this.confirmDeleteCatId = null;
    },

    cancelEditCat() {
      this.editingCatId = null;
    },

    async saveEditCat() {
      const name = this.editingCatName.trim();
      if (!name) return;
      const res = await fetch(`/api/categories/${this.editingCatId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, color: this.editingCatColor }),
      });
      if (!res.ok) {
        const err = await res.json();
        this.addCatError = err.detail || 'Error renaming category.';
        return;
      }
      this.editingCatId = null;
      await this.loadCategories();
      await this.loadPrompts(true);
    },

    // ── Prompts ────────────────────────────────────────────
    buildParams(page) {
      const p = new URLSearchParams({ page, per_page: this.perPage, sort: this.sortOrder });
      if (this.activeFilter === 'uncategorised') {
        p.set('uncategorised', 'true');
      } else if (this.activeFilter !== 'all') {
        p.set('category_id', this.activeFilter);
      }
      if (this.searchQuery.trim()) p.set('search', this.searchQuery.trim());
      return p;
    },

    setSort(val) {
      this.sortOrder = val;
      this.resetAndLoad();
    },

    async loadPrompts(reset = false) {
      if (this.loading) return;
      if (!reset && this.allLoaded) return;
      this.loading = true;
      if (reset) { this.page = 1; this.allLoaded = false; }
      const res = await fetch(`/api/prompts?${this.buildParams(this.page)}`);
      const data = await res.json();
      this.totalPrompts = data.total;
      if (reset) {
        this.prompts = data.prompts;
      } else {
        this.prompts.push(...data.prompts);
      }
      this.allLoaded = this.prompts.length >= data.total;
      this.page++;
      this.loading = false;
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
      const obs = new IntersectionObserver(entries => {
        if (entries[0].isIntersecting) this.loadPrompts(false);
      }, { rootMargin: '200px' });
      obs.observe(sentinel);
    },

    // ── Add / Edit Modal ───────────────────────────────────
    openAddModal() {
      this.editingPrompt = null;
      this.modalText = '';
      this.modalCategoryIds = (this.activeFilter !== 'all' && this.activeFilter !== 'uncategorised')
        ? [this.activeFilter] : [];
      this.modalImageFile = null;
      this.modalImageLabel = '';
      this.modalError = '';
      this.newCatInModal = '';
      this.showNewCatInModal = false;
      this.showModal = true;
    },

    openEditModal(prompt) {
      this.editingPrompt = prompt;
      this.modalText = prompt.text;
      this.modalCategoryIds = (prompt.categories || []).map(c => c.id);
      this.modalImageFile = null;
      this.modalImageLabel = '';
      this.modalError = '';
      this.newCatInModal = '';
      this.showNewCatInModal = false;
      this.showModal = true;
    },

    toggleModalCategory(id) {
      const idx = this.modalCategoryIds.indexOf(id);
      if (idx === -1) this.modalCategoryIds.push(id);
      else this.modalCategoryIds.splice(idx, 1);
    },

    closeModal() {
      this.showModal = false;
    },

    onModalFilePick(e) {
      const file = e.target.files[0];
      if (file) { this.modalImageFile = file; this.modalImageLabel = file.name; }
    },

    onModalDrop(e) {
      const file = e.dataTransfer.files[0];
      if (file) { this.modalImageFile = file; this.modalImageLabel = file.name; }
    },

    async createCatInModal() {
      const name = this.newCatInModal.trim();
      if (!name) return;
      const res = await fetch('/api/categories', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name }),
      });
      if (!res.ok) { this.modalError = 'Category already exists.'; return; }
      const cat = await res.json();
      await this.loadCategories();
      if (!this.modalCategoryIds.includes(cat.id)) this.modalCategoryIds.push(cat.id);
      this.newCatInModal = '';
      this.showNewCatInModal = false;
    },

    async saveModal() {
      this.modalError = '';
      if (!this.modalText.trim()) { this.modalError = 'Prompt text is required.'; return; }
      this.modalLoading = true;

      let res;
      if (this.editingPrompt) {
        res = await fetch(`/api/prompts/${this.editingPrompt.id}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text: this.modalText.trim(), category_ids: this.modalCategoryIds }),
        });
        if (res.ok && this.modalImageFile) {
          const ifd = new FormData();
          ifd.append('image', this.modalImageFile);
          await fetch(`/api/prompts/${this.editingPrompt.id}/image`, { method: 'PUT', body: ifd });
        }
      } else {
        const fd = new FormData();
        fd.append('text', this.modalText.trim());
        for (const id of this.modalCategoryIds) fd.append('category_ids', id);
        if (this.modalImageFile) fd.append('image', this.modalImageFile);
        res = await fetch('/api/prompts', { method: 'POST', body: fd });
      }

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        this.modalError = err.detail || 'Something went wrong.';
        this.modalLoading = false;
        return;
      }

      this.modalLoading = false;
      this.closeModal();
      await this.loadCategories();
      await this.loadPrompts(true);
    },

    // ── Card actions ───────────────────────────────────────
    toggleExpand(id) {
      this.expandedCards[id] = !this.expandedCards[id];
    },

    async copyPrompt(prompt) {
      await navigator.clipboard.writeText(prompt.text);
      this.copySuccess[prompt.id] = true;
      this.showToast('Copied!');
      setTimeout(() => { this.copySuccess[prompt.id] = false; }, 1800);
    },

    askDelete(id) {
      this.confirmDelete[id] = true;
    },

    cancelDelete(id) {
      this.confirmDelete[id] = false;
    },

    async confirmDeletePrompt(id) {
      await fetch(`/api/prompts/${id}`, { method: 'DELETE' });
      this.confirmDelete[id] = false;
      await this.loadCategories();
      this.prompts = this.prompts.filter(p => p.id !== id);
      this.totalPrompts--;
    },

    async uploadImage(promptId, e) {
      const file = e.target.files[0];
      if (!file) return;
      const fd = new FormData();
      fd.append('image', file);
      const res = await fetch(`/api/prompts/${promptId}/image`, { method: 'PUT', body: fd });
      if (res.ok) {
        const data = await res.json();
        const p = this.prompts.find(x => x.id === promptId);
        if (p) { p.image_path = data.image_path; p.image_url = data.image_url; }
        this.showToast('Image updated!');
      }
    },

    // ── Lightbox ───────────────────────────────────────────
    openLightbox(url) { this.lightboxUrl = url; },
    closeLightbox() { this.lightboxUrl = null; },

    // ── Toast ──────────────────────────────────────────────
    showToast(msg) {
      this.toastMsg = msg;
      this.toastVisible = true;
      setTimeout(() => { this.toastVisible = false; }, 2000);
    },

    // ── Helpers ────────────────────────────────────────────
    categoryColor(id) {
      const c = this.categories.find(x => x.id === id);
      return c ? c.color : '#8892b0';
    },

    categoryName(id) {
      const c = this.categories.find(x => x.id === id);
      return c ? c.name : '';
    },
  };
}
