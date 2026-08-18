/**
 * Universal Import Wizard JavaScript Engine
 * Reusable 3-step AJAX modal engine for bulk CSV / Excel data imports.
 */

window.ImportWizard = (function () {
    let currentType = 'participants';
    let currentFile = null;
    let previewDataCache = null;

    const TYPE_TITLES = {
        'participants': 'Participants / Students',
        'students': 'Participants / Students',
        'student': 'Participants / Students',
        'programs': 'Festival Programs',
        'program': 'Festival Programs',
        'judges': 'Judge Directory & Assignments',
        'judge': 'Judge Directory & Assignments',
        'judge_matrix': 'Judge Directory & Assignments',
        'users': 'System Users & Leaders'
    };

    function getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }

    function initEvents() {
        const dropZone = document.getElementById('import-drop-zone');
        const fileInput = document.getElementById('import-file-input');

        if (dropZone && fileInput) {
            // Drag and drop handlers
            ['dragenter', 'dragover'].forEach(eventName => {
                dropZone.addEventListener(eventName, (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    dropZone.style.borderColor = 'var(--accent-primary)';
                    dropZone.style.background = 'rgba(99, 102, 241, 0.12)';
                }, false);
            });

            ['dragleave', 'drop'].forEach(eventName => {
                dropZone.addEventListener(eventName, (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    dropZone.style.borderColor = 'rgba(99, 102, 241, 0.4)';
                    dropZone.style.background = 'rgba(99, 102, 241, 0.03)';
                }, false);
            });

            dropZone.addEventListener('drop', (e) => {
                const dt = e.dataTransfer;
                const files = dt.files;
                if (files && files.length > 0) {
                    handleFileSelect(files[0]);
                }
            });

            fileInput.addEventListener('change', (e) => {
                if (fileInput.files && fileInput.files.length > 0) {
                    handleFileSelect(fileInput.files[0]);
                }
            });
        }

        // Close on backdrop click
        const modal = document.getElementById('universal-import-modal');
        if (modal) {
            modal.addEventListener('click', function (e) {
                if (e.target === modal) {
                    ImportWizard.close();
                }
            });
        }

        // Close on ESC key
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') {
                const modal = document.getElementById('universal-import-modal');
                if (modal && modal.style.display === 'flex') {
                    ImportWizard.close();
                }
            }
        });
    }

    function handleFileSelect(file) {
        const validExts = ['.csv', '.xlsx', '.xls'];
        const fileName = file.name.toLowerCase();
        const isValid = validExts.some(ext => fileName.endsWith(ext));

        if (!isValid) {
            showStep1Alert('Invalid file format. Please select a .csv or .xlsx file.');
            return;
        }

        currentFile = file;
        hideStep1Alert();

        // Update UI
        const nameEl = document.getElementById('import-file-name');
        const sizeEl = document.getElementById('import-file-size');
        const cardEl = document.getElementById('import-file-selected-card');
        const dropZone = document.getElementById('import-drop-zone');

        if (nameEl) nameEl.textContent = file.name;
        if (sizeEl) sizeEl.textContent = formatBytes(file.size);
        if (cardEl) cardEl.style.display = 'flex';
        if (dropZone) dropZone.style.display = 'none';
    }

    function formatBytes(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }

    function showStep1Alert(msg) {
        const alertEl = document.getElementById('import-step1-alert');
        if (alertEl) {
            alertEl.textContent = msg;
            alertEl.style.display = 'block';
        }
    }

    function hideStep1Alert() {
        const alertEl = document.getElementById('import-step1-alert');
        if (alertEl) alertEl.style.display = 'none';
    }

    function showStep2Alert(type, msg) {
        const alertEl = document.getElementById('import-step2-alert');
        if (alertEl) {
            alertEl.style.display = 'block';
            if (type === 'error') {
                alertEl.style.background = 'rgba(239, 68, 68, 0.15)';
                alertEl.style.border = '1px solid rgba(239, 68, 68, 0.4)';
                alertEl.style.color = '#fca5a5';
            } else {
                alertEl.style.background = 'rgba(16, 185, 129, 0.15)';
                alertEl.style.border = '1px solid rgba(16, 185, 129, 0.4)';
                alertEl.style.color = '#6ee7b7';
            }
            alertEl.innerHTML = `<span>⚠️</span> ${msg}`;
        }
    }

    function hideStep2Alert() {
        const alertEl = document.getElementById('import-step2-alert');
        if (alertEl) alertEl.style.display = 'none';
    }

    function goToStep(step) {
        // Update Step Panes
        document.getElementById('import-step-1').style.display = step === 1 ? 'block' : 'none';
        document.getElementById('import-step-2').style.display = step === 2 ? 'block' : 'none';
        document.getElementById('import-step-3').style.display = step === 3 ? 'block' : 'none';

        // Update Tabs
        [1, 2, 3].forEach(i => {
            const tab = document.getElementById(`wizard-tab-${i}`);
            if (tab) {
                if (i === step) {
                    tab.style.color = 'var(--accent-primary-hover)';
                    tab.style.borderBottom = '2px solid var(--accent-primary)';
                } else if (i < step) {
                    tab.style.color = '#10b981';
                    tab.style.borderBottom = '2px solid #10b981';
                } else {
                    tab.style.color = 'var(--text-muted)';
                    tab.style.borderBottom = '2px solid transparent';
                }
            }
        });

        // Update Footers
        const cancelBtn = document.getElementById('btn-wizard-cancel');
        const backBtn = document.getElementById('btn-wizard-back');
        const previewBtn = document.getElementById('btn-preview-data');
        const confirmBtn = document.getElementById('btn-confirm-import');
        const finishBtn = document.getElementById('btn-finish-import');

        if (step === 1) {
            if (cancelBtn) cancelBtn.style.display = 'inline-flex';
            if (backBtn) backBtn.style.display = 'none';
            if (previewBtn) previewBtn.style.display = 'inline-flex';
            if (confirmBtn) confirmBtn.style.display = 'none';
            if (finishBtn) finishBtn.style.display = 'none';
        } else if (step === 2) {
            if (cancelBtn) cancelBtn.style.display = 'none';
            if (backBtn) backBtn.style.display = 'inline-flex';
            if (previewBtn) previewBtn.style.display = 'none';
            if (confirmBtn) confirmBtn.style.display = 'inline-flex';
            if (finishBtn) finishBtn.style.display = 'none';
        } else if (step === 3) {
            if (cancelBtn) cancelBtn.style.display = 'none';
            if (backBtn) backBtn.style.display = 'none';
            if (previewBtn) previewBtn.style.display = 'none';
            if (confirmBtn) confirmBtn.style.display = 'none';
            if (finishBtn) finishBtn.style.display = 'inline-flex';
        }
    }

    return {
        init: function () {
            initEvents();
        },

        open: function (importType) {
            currentType = (importType || 'participants').toLowerCase();
            currentFile = null;
            previewDataCache = null;

            // Update modal title
            const titleEl = document.getElementById('import-wizard-type-title');
            if (titleEl) {
                titleEl.textContent = TYPE_TITLES[currentType] || (currentType.charAt(0).toUpperCase() + currentType.slice(1));
            }

            // Update sample download link
            const sampleLink = document.getElementById('sample-csv-link');
            if (sampleLink) {
                sampleLink.href = `/api/import/sample/${currentType}/`;
            }

            // Reset File state
            this.clearFile();
            hideStep1Alert();
            hideStep2Alert();

            goToStep(1);

            // Show Modal
            const modal = document.getElementById('universal-import-modal');
            if (modal) {
                modal.style.display = 'flex';
            }
        },

        close: function () {
            const modal = document.getElementById('universal-import-modal');
            if (modal) {
                modal.style.display = 'none';
            }
            this.clearFile();
        },

        closeAndRefresh: function () {
            this.close();
            window.location.reload();
        },

        clearFile: function () {
            currentFile = null;
            const fileInput = document.getElementById('import-file-input');
            const cardEl = document.getElementById('import-file-selected-card');
            const dropZone = document.getElementById('import-drop-zone');

            if (fileInput) fileInput.value = '';
            if (cardEl) cardEl.style.display = 'none';
            if (dropZone) dropZone.style.display = 'block';
            hideStep1Alert();
        },

        goToStep: goToStep,

        previewData: function () {
            if (!currentFile) {
                showStep1Alert('Please select or drop a CSV / Excel file first.');
                return;
            }

            const btn = document.getElementById('btn-preview-data');
            const originalText = btn ? btn.innerHTML : '';
            if (btn) {
                btn.disabled = true;
                btn.innerHTML = '<span>⏳</span> Parsing File...';
            }

            const formData = new FormData();
            formData.append('file', currentFile);
            formData.append('import_type', currentType);

            fetch('/api/import/preview/', {
                method: 'POST',
                headers: {
                    'X-CSRFToken': getCookie('csrftoken') || '',
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: formData
            })
            .then(async (res) => {
                const data = await res.json();
                if (btn) {
                    btn.disabled = false;
                    btn.innerHTML = originalText;
                }

                if (res.ok && data.status === 'success') {
                    previewDataCache = data;
                    
                    // Render preview table
                    const theadTr = document.getElementById('import-preview-thead-tr');
                    const tbody = document.getElementById('import-preview-tbody');
                    const rowCountEl = document.getElementById('preview-row-count');

                    if (theadTr) {
                        theadTr.innerHTML = data.headers.map(h => `<th style="padding: 10px 14px; text-transform: uppercase; font-weight: 700; color: var(--accent-primary-hover);">${h}</th>`).join('');
                    }

                    if (tbody) {
                        if (data.preview_rows && data.preview_rows.length > 0) {
                            tbody.innerHTML = data.preview_rows.map(row => {
                                return `<tr>${row.map(cell => `<td style="padding: 8px 14px; color: var(--text-light); max-width: 200px; overflow: hidden; text-overflow: ellipsis;">${cell || '<span style="color: var(--text-muted); font-style: italic;">null</span>'}</td>`).join('')}</tr>`;
                            }).join('');
                        } else {
                            tbody.innerHTML = `<tr><td colspan="${data.headers.length}" style="text-align: center; padding: 20px; color: var(--text-muted);">No data rows found in this file.</td></tr>`;
                        }
                    }

                    if (rowCountEl) {
                        rowCountEl.textContent = `Total: ${data.total_rows} record(s) found across ${data.columns_count} columns.`;
                    }

                    hideStep2Alert();
                    goToStep(2);
                } else {
                    showStep1Alert(data.message || 'Failed to parse file preview.');
                }
            })
            .catch(err => {
                if (btn) {
                    btn.disabled = false;
                    btn.innerHTML = originalText;
                }
                showStep1Alert('A network error occurred while parsing the file.');
            });
        },

        executeImport: function () {
            if (!currentFile) {
                showStep2Alert('error', 'No file found to import. Please return to Step 1.');
                return;
            }

            const btn = document.getElementById('btn-confirm-import');
            const btnText = document.getElementById('confirm-btn-text');
            if (btn) {
                btn.disabled = true;
                if (btnText) btnText.textContent = 'Importing Data... Please wait';
            }

            const formData = new FormData();
            formData.append('file', currentFile);
            formData.append('import_type', currentType);

            fetch('/api/import/execute/', {
                method: 'POST',
                headers: {
                    'X-CSRFToken': getCookie('csrftoken') || '',
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: formData
            })
            .then(async (res) => {
                const data = await res.json();
                if (btn) {
                    btn.disabled = false;
                    if (btnText) btnText.textContent = 'Confirm & Import';
                }

                if (res.ok && data.status === 'success') {
                    // Update Step 3
                    const msgEl = document.getElementById('import-result-msg');
                    const totalEl = document.getElementById('import-stat-total');
                    const createdEl = document.getElementById('import-stat-created');
                    const updatedEl = document.getElementById('import-stat-updated');

                    if (msgEl) msgEl.textContent = data.message || 'Records imported successfully.';
                    if (totalEl) totalEl.textContent = data.total_imported || data.total || 0;
                    if (createdEl) createdEl.textContent = data.created || 0;
                    if (updatedEl) updatedEl.textContent = data.updated || 0;

                    goToStep(3);
                } else {
                    showStep2Alert('error', data.message || 'Import execution failed.');
                }
            })
            .catch(err => {
                if (btn) {
                    btn.disabled = false;
                    if (btnText) btnText.textContent = 'Confirm & Import';
                }
                showStep2Alert('error', 'A network error occurred while executing the import.');
            });
        }
    };
})();

// Global convenience trigger function
window.openImportWizard = function (importType) {
    if (window.ImportWizard) {
        window.ImportWizard.open(importType);
    }
};

// Initialize listeners on DOMContentLoaded
document.addEventListener('DOMContentLoaded', function () {
    if (window.ImportWizard) {
        window.ImportWizard.init();
    }
});
