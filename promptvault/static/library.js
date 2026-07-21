(function () {
  const api = window.promptVaultApi;

  function countLabel(count, singular, plural = `${singular}s`) {
    return `${count} ${count === 1 ? singular : plural}`;
  }

  function importSummary(result) {
    return [
      `Imported ${countLabel(result.prompts.imported, 'prompt')}, ${countLabel(result.categories.imported, 'category', 'categories')}, and ${countLabel(result.images.imported, 'image')}`,
      `added ${countLabel(result.assignments.imported, 'category assignment')}`,
      `matched ${countLabel(result.prompts.matched, 'prompt')}, ${countLabel(result.categories.matched, 'category', 'categories')}, and ${countLabel(result.assignments.matched, 'assignment')}`,
      `skipped ${countLabel(result.images.skipped, 'image')}.`,
    ].join('; ');
  }

  window.PromptVaultLibrary = {
    reportExportStats() {
      this.showToast(
        `Exporting ${countLabel(this.totalPromptCount, 'prompt')} and ${countLabel(this.categories.length, 'category', 'categories')}, including associated images.`,
      );
    },

    async importLibrary(event) {
      const input = event.target;
      const file = input.files[0];
      if (!file) return;

      this.libraryImporting = true;
      try {
        const result = await api.importLibrary(file);
        await Promise.all([this.loadCategories(), this.loadPrompts(true)]);
        this.showToast(importSummary(result));
      } catch (error) {
        this.showToast(error.message, true);
      } finally {
        this.libraryImporting = false;
        input.value = '';
      }
    },
  };
}());
