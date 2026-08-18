/**
 * Universal Async Engine: High-performance data loader with DocumentFragment rendering
 * to prevent DOM thrashing, reflow bottlenecks, and UI freezing.
 * 
 * @param {string} apiEndpoint - The URL returning JSON payload.
 * @param {string|HTMLElement} container - The container element or its ID.
 * @param {Function} renderCallback - Callback(data, fragment) that constructs DOM nodes.
 * @returns {Promise<any>} The parsed JSON data.
 */
async function fetchAndRender(apiEndpoint, container, renderCallback) {
    const containerEl = typeof container === 'string' ? document.getElementById(container) : container;
    if (!containerEl) {
        console.error(`[Universal Async Engine] Container not found: ${container}`);
        return null;
    }

    try {
        const response = await fetch(apiEndpoint, {
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'Accept': 'application/json',
            }
        });

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }

        const data = await response.json();

        // Clear skeletons
        containerEl.innerHTML = '';

        // Create DocumentFragment for batch paint
        const fragment = document.createDocumentFragment();

        // Build DOM tree in memory
        if (typeof renderCallback === 'function') {
            renderCallback(data, fragment);
        }

        // Single atomic paint into the live DOM
        containerEl.appendChild(fragment);

        // Dispatch completion event
        containerEl.dispatchEvent(new CustomEvent('async-rendered', { bubbles: true, detail: { data } }));
        return data;

    } catch (err) {
        console.error(`[Universal Async Engine] Fetch error for ${apiEndpoint}:`, err);
        const containerId = typeof container === 'string' ? container : (containerEl.id || 'container');
        containerEl.innerHTML = `
            <div class="card" style="padding: 30px; text-align: center; background: rgba(239, 68, 68, 0.08); border: 1px solid rgba(239, 68, 68, 0.3); border-radius: 12px; grid-column: 1 / -1; width: 100%;">
                <div style="font-size: 2rem; margin-bottom: 8px;">⚠️</div>
                <h4 style="color: var(--danger, #ef4444); margin: 0 0 6px 0; font-family: var(--font-display, inherit);">Failed to load data</h4>
                <p style="color: var(--text-muted, #94a3b8); font-size: 0.85rem; margin: 0 0 14px 0;">${err.message || 'An error occurred while loading content.'}</p>
                <button type="button" class="btn-action" onclick="fetchAndRender('${apiEndpoint}', '${containerId}', ${renderCallback ? renderCallback.name : 'null'})" style="padding: 7px 16px; font-size: 0.84rem; border-radius: 8px; cursor: pointer;">
                    🔄 Retry Loading
                </button>
            </div>
        `;
        return null;
    }
}
