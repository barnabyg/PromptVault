(function () {
  async function request(url, options = {}) {
    const response = await fetch(url, options);
    if (response.status === 204) return null;

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || `Request failed (${response.status}).`);
    }
    return data;
  }

  function jsonOptions(method, body) {
    return {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    };
  }

  window.promptVaultApi = {
    getConfig: () => request('/api/config'),
    listCategories: () => request('/api/categories'),
    createCategory: name => request(
      '/api/categories',
      jsonOptions('POST', { name }),
    ),
    updateCategory: (id, changes) => request(
      `/api/categories/${id}`,
      jsonOptions('PUT', changes),
    ),
    reorderCategories: categoryIds => request(
      '/api/categories/order',
      jsonOptions('PUT', { category_ids: categoryIds }),
    ),
    deleteCategory: id => request(`/api/categories/${id}`, { method: 'DELETE' }),
    listPrompts: params => request(`/api/prompts?${params}`),
    createPrompt: formData => request('/api/prompts', { method: 'POST', body: formData }),
    updatePrompt: (id, changes) => request(
      `/api/prompts/${id}`,
      jsonOptions('PUT', changes),
    ),
    updateImage: (id, image) => {
      const imageFormData = new FormData();
      imageFormData.append('image', image);
      return request(`/api/prompts/${id}/image`, {
        method: 'PUT',
        body: imageFormData,
      });
    },
    deletePrompt: id => request(`/api/prompts/${id}`, { method: 'DELETE' }),
    importLibrary: library => {
      const libraryFormData = new FormData();
      libraryFormData.append('library', library);
      return request('/api/library/import', {
        method: 'POST',
        body: libraryFormData,
      });
    },
  };
}());
