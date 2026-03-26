/**
 * Studio Legale AI - Multi-Model Frontend
 * Manages the 4-node legal workflow with Claude/OpenAI model selection.
 */

(function () {
    'use strict';

    // ===== STATE =====
    const state = {
        currentStep: 1,
        uploadedDocuments: [],
        rawDocuments: [],
        workflowResult: null,
    };

    const IMAGE_EXTS = new Set(['jpg', 'jpeg', 'png', 'tiff', 'bmp', 'gif', 'webp']);

    // ===== DOM HELPERS =====
    const $ = (sel) => document.querySelector(sel);
    const $$ = (sel) => document.querySelectorAll(sel);

    // ===== MODEL LABELS =====
    const MODEL_LABELS = {
        'claude-opus-4-20250514': 'Claude Opus 4',
        'claude-sonnet-4-20250514': 'Claude Sonnet 4',
        'gpt-4o': 'GPT-4o',
        'o3': 'o3',
        'gpt-4.1': 'GPT-4.1',
    };

    function modelLabel(id) {
        return MODEL_LABELS[id] || id;
    }

    function modelProvider(id) {
        if (id && id.startsWith('claude')) return 'claude';
        return 'openai';
    }

    // ===== INITIALIZATION =====
    document.addEventListener('DOMContentLoaded', () => {
        initUploadArea();
        initFormValidation();
        showStep(1);
    });

    // ===== STEP NAVIGATION =====
    function showStep(step) {
        state.currentStep = step;

        $$('.section').forEach(s => s.classList.remove('active'));
        const target = $(`#step-${step}`);
        if (target) target.classList.add('active');

        $$('.step').forEach((s, i) => {
            s.classList.remove('active', 'completed');
            if (i + 1 < step) s.classList.add('completed');
            if (i + 1 === step) s.classList.add('active');
        });

        $$('.step-connector').forEach((c, i) => {
            c.classList.toggle('completed', i + 1 < step);
        });
    }
    window.showStep = showStep;

    // ===== FILE UPLOAD =====
    function initUploadArea() {
        const area = $('#upload-area');
        const input = $('#file-input');
        if (!area || !input) return;

        area.addEventListener('click', () => input.click());

        area.addEventListener('dragover', (e) => {
            e.preventDefault();
            area.classList.add('dragover');
        });

        area.addEventListener('dragleave', () => {
            area.classList.remove('dragover');
        });

        area.addEventListener('drop', (e) => {
            e.preventDefault();
            area.classList.remove('dragover');
            if (e.dataTransfer.files.length) {
                handleFiles(e.dataTransfer.files);
            }
        });

        input.addEventListener('change', () => {
            if (input.files.length) {
                handleFiles(input.files);
                input.value = '';
            }
        });
    }

    async function handleFiles(fileList) {
        const formData = new FormData();
        const fileArray = Array.from(fileList);

        for (const file of fileArray) {
            formData.append('files', file);
        }

        const list = $('#file-list');

        // Show processing items
        for (const file of fileArray) {
            const ext = file.name.split('.').pop().toLowerCase();
            const isImage = IMAGE_EXTS.has(ext);
            const item = createFileItem(file.name, formatSize(file.size), 'processing', 0, isImage, file);
            list.appendChild(item);
        }

        try {
            const resp = await fetch('/api/upload', {
                method: 'POST',
                body: formData,
            });

            if (!resp.ok) {
                const err = await resp.json();
                showError(err.detail || 'Errore nel caricamento');
                return;
            }

            const data = await resp.json();

            // Rebuild file list with success status
            list.innerHTML = '';
            data.documents.forEach((doc) => {
                state.uploadedDocuments.push(doc);
                const item = createFileItem(
                    doc.filename,
                    formatSize(doc.size),
                    'success',
                    doc.text_length,
                    doc.is_image,
                    null
                );
                list.appendChild(item);
            });

            if (data.raw_documents) {
                state.rawDocuments.push(...data.raw_documents);
            }

            updateUploadCount();
        } catch (e) {
            showError('Errore di rete nel caricamento dei file: ' + e.message);
        }
    }

    function createFileItem(name, size, status, textLen, isImage, fileObj) {
        const div = document.createElement('div');
        div.className = 'file-item';

        const ext = name.split('.').pop().toUpperCase();
        const statusLabel = status === 'success'
            ? `Estratti ${textLen || 0} caratteri`
            : 'Elaborazione...';
        const statusClass = status;
        const iconClass = isImage ? 'file-icon image-file' : 'file-icon';

        let previewHtml = '';
        if (isImage && fileObj) {
            // Create thumbnail preview for images
            const url = URL.createObjectURL(fileObj);
            previewHtml = `<img src="${url}" class="file-preview" alt="${escapeHtml(name)}">`;
        }

        const imageTag = isImage ? '<span class="file-status image-tag">Immagine</span>' : '';

        div.innerHTML = `
            ${previewHtml || `<div class="${iconClass}">${ext.substring(0, 3)}</div>`}
            <div class="file-info">
                <div class="file-name">${escapeHtml(name)}</div>
                <div class="file-size">${size}</div>
            </div>
            ${imageTag}
            <span class="file-status ${statusClass}">${statusLabel}</span>
            <button class="file-remove" onclick="removeFile(this, '${escapeHtml(name)}')" title="Rimuovi">&times;</button>
        `;
        return div;
    }

    window.removeFile = function (btn, filename) {
        state.uploadedDocuments = state.uploadedDocuments.filter(d => d.filename !== filename);
        state.rawDocuments = state.rawDocuments.filter(d => d.filename !== filename);
        btn.closest('.file-item').remove();
        updateUploadCount();
    };

    function updateUploadCount() {
        const count = $('#upload-count');
        if (count) {
            const n = state.uploadedDocuments.length;
            const nImages = state.uploadedDocuments.filter(d => d.is_image).length;
            if (n > 0) {
                let text = `${n} document${n > 1 ? 'i' : 'o'} caricat${n > 1 ? 'i' : 'o'}`;
                if (nImages > 0) {
                    text += ` (${nImages} immagin${nImages > 1 ? 'i' : 'e'} per analisi visiva)`;
                }
                count.textContent = text;
            } else {
                count.textContent = '';
            }
        }
    }

    // ===== FORM VALIDATION =====
    function initFormValidation() {
        const form = $('#case-form');
        if (!form) return;

        form.addEventListener('input', () => {
            const btn = $('#btn-start-workflow');
            if (btn) btn.disabled = !isFormValid();
        });
    }

    function isFormValid() {
        const title = $('#case-title');
        const desc = $('#case-description');
        const caseType = $('#case-type');
        const actType = $('#act-type');
        return (
            title && title.value.trim().length >= 3 &&
            desc && desc.value.trim().length >= 10 &&
            caseType && caseType.value &&
            actType && actType.value
        );
    }

    // ===== GET NODE MODEL CONFIGS =====
    function getNodeModels() {
        const selects = $$('.model-select');
        const configs = [];
        selects.forEach(sel => {
            configs.push({
                node: sel.dataset.node,
                model_id: sel.value,
            });
        });
        return configs;
    }

    // ===== WORKFLOW EXECUTION =====
    window.startWorkflow = async function () {
        if (!isFormValid()) {
            showError('Compila tutti i campi obbligatori');
            return;
        }

        const nodeModels = getNodeModels();

        const formData = new FormData();
        formData.append('title', $('#case-title').value.trim());
        formData.append('case_type', $('#case-type').value);
        formData.append('description', $('#case-description').value.trim());
        formData.append('act_type', $('#act-type').value);
        formData.append('court', ($('#case-court') || {}).value || '');
        formData.append('opposing_party', ($('#case-opposing') || {}).value || '');
        formData.append('client_position', ($('#case-position') || {}).value || '');
        formData.append('deadline', ($('#case-deadline') || {}).value || '');
        formData.append('additional_notes', ($('#case-notes') || {}).value || '');
        formData.append('documents_json', JSON.stringify(state.rawDocuments));
        formData.append('node_models_json', JSON.stringify(nodeModels));

        // Update processing overlay with selected models
        const nodeNames = ['analista_documentale', 'ricercatore_giuridico', 'redattore_atti', 'revisore_qualita'];
        nodeNames.forEach((name, i) => {
            const cfg = nodeModels.find(c => c.node === name);
            const modelEl = $(`#proc-model-${i}`);
            if (modelEl && cfg) {
                modelEl.textContent = modelLabel(cfg.model_id);
            }
        });

        showProcessing(true);
        animatePhases();

        try {
            const resp = await fetch('/api/workflow/start', {
                method: 'POST',
                body: formData,
            });

            const data = await resp.json();
            showProcessing(false);

            if (data.status === 'error') {
                showError(data.message);
                return;
            }

            state.workflowResult = data;
            displayResults(data);
            showStep(3);
        } catch (e) {
            showProcessing(false);
            showError('Errore durante l\'elaborazione: ' + e.message);
        }
    };

    function animatePhases() {
        const phases = $$('.processing-phase');
        let current = 0;

        function nextPhase() {
            if (current >= phases.length) return;
            phases.forEach(p => p.classList.remove('active'));
            if (current > 0) phases[current - 1].classList.add('completed');
            phases[current].classList.add('active');
            current++;
            if (current < phases.length) {
                setTimeout(nextPhase, 10000 + Math.random() * 8000);
            }
        }

        // Reset all phases
        phases.forEach(p => p.classList.remove('active', 'completed'));
        nextPhase();
    }

    function showProcessing(show) {
        const overlay = $('#processing-overlay');
        if (overlay) {
            overlay.classList.toggle('active', show);
        }
    }

    // ===== RESULTS DISPLAY =====
    function displayResults(data) {
        const container = $('#results-container');
        if (!container) return;

        const experts = [
            { key: 'analista_documentale', name: 'Analista Documentale', icon: '\u{1F4CB}', cls: 'analista' },
            { key: 'ricercatore_giuridico', name: 'Ricercatore Giuridico', icon: '\u{1F50D}', cls: 'ricercatore' },
            { key: 'redattore_atti', name: 'Redattore Atti', icon: '\u{270D}\u{FE0F}', cls: 'redattore' },
            { key: 'revisore_qualita', name: 'Revisore Qualita', icon: '\u{2705}', cls: 'revisore' },
        ];

        // Build tabs
        let tabsHtml = '<div class="results-tabs">';
        tabsHtml += `<button class="results-tab active" onclick="switchTab('final')">Atto Finale</button>`;
        experts.forEach((exp, i) => {
            if (data.phases && data.phases[i]) {
                tabsHtml += `<button class="results-tab" onclick="switchTab('phase-${i}')">${exp.name}</button>`;
            }
        });
        tabsHtml += '</div>';

        // Build panels
        let panelsHtml = '';

        // Final act panel
        panelsHtml += `
            <div class="results-panel active" id="panel-final">
                <div class="expert-header">
                    <div class="expert-avatar redattore">\u{1F4DC}</div>
                    <div>
                        <div class="expert-name">Atto Giudiziario Finale</div>
                        <div class="expert-role">Pronto per la revisione e il deposito</div>
                    </div>
                </div>
                <div class="result-content">${renderMarkdown(data.final_act || 'Nessun atto prodotto.')}</div>
                <div class="btn-group" style="margin-top:20px;">
                    <button class="btn btn-secondary" onclick="copyToClipboard()">Copia testo</button>
                    <button class="btn btn-accent" onclick="downloadAct()">Scarica atto</button>
                </div>
            </div>
        `;

        // Expert panels
        experts.forEach((exp, i) => {
            if (data.phases && data.phases[i]) {
                const phase = data.phases[i];
                const confClass = (phase.confidence || '').replace('_', '-');
                const provider = modelProvider(phase.model_used);
                const badgeClass = provider === 'claude' ? 'model-badge claude' : 'model-badge openai';
                const tokenInfo = (phase.input_tokens || phase.output_tokens)
                    ? `<span class="token-usage">${phase.input_tokens} in / ${phase.output_tokens} out tokens</span>`
                    : '';

                panelsHtml += `
                    <div class="results-panel" id="panel-phase-${i}">
                        <div class="expert-header">
                            <div class="expert-avatar ${exp.cls}">${exp.icon}</div>
                            <div>
                                <div class="expert-name">Nodo ${i + 1}: ${exp.name}</div>
                                <div class="expert-role">${phaseLabel(phase.phase)}</div>
                            </div>
                            <div class="expert-meta">
                                <span class="${badgeClass}">${modelLabel(phase.model_used)}</span>
                                ${tokenInfo}
                                <span class="confidence-badge ${confClass}">Confidenza: ${(phase.confidence || '').replace('_', ' ')}</span>
                            </div>
                        </div>
                        <div class="result-content">${renderMarkdown(phase.content)}</div>
                    </div>
                `;
            }
        });

        container.innerHTML = tabsHtml + panelsHtml;
    }

    window.switchTab = function (tabId) {
        $$('.results-tab').forEach(t => t.classList.remove('active'));
        $$('.results-panel').forEach(p => p.classList.remove('active'));
        event.target.classList.add('active');
        const panel = $(`#panel-${tabId}`);
        if (panel) panel.classList.add('active');
    };

    window.copyToClipboard = function () {
        if (!state.workflowResult || !state.workflowResult.final_act) return;
        navigator.clipboard.writeText(state.workflowResult.final_act)
            .then(() => alert('Testo copiato negli appunti!'))
            .catch(() => {
                const ta = document.createElement('textarea');
                ta.value = state.workflowResult.final_act;
                document.body.appendChild(ta);
                ta.select();
                document.execCommand('copy');
                document.body.removeChild(ta);
                alert('Testo copiato negli appunti!');
            });
    };

    window.downloadAct = function () {
        if (!state.workflowResult || !state.workflowResult.final_act) return;
        const blob = new Blob([state.workflowResult.final_act], { type: 'text/markdown;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        const title = ($('#case-title') || {}).value || 'atto';
        a.download = `${title.replace(/[^a-zA-Z0-9]/g, '_')}.md`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    };

    // ===== UTILITIES =====
    function renderMarkdown(text) {
        if (!text) return '';
        let html = escapeHtml(text);

        // Headers
        html = html.replace(/^#### (.+)$/gm, '<h4>$1</h4>');
        html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>');
        html = html.replace(/^## (.+)$/gm, '<h2>$1</h2>');
        html = html.replace(/^# (.+)$/gm, '<h1>$1</h1>');

        // Bold and italic
        html = html.replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>');
        html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
        html = html.replace(/\*(.+?)\*/g, '<em>$1</em>');

        // Blockquotes
        html = html.replace(/^&gt; (.+)$/gm, '<blockquote>$1</blockquote>');

        // Lists
        html = html.replace(/^- (.+)$/gm, '<li>$1</li>');
        html = html.replace(/^(\d+)\. (.+)$/gm, '<li>$2</li>');

        // Anti-hallucination markers
        html = html.replace(
            /\[VERIFICA NECESSARIA:([^\]]+)\]/g,
            '<div class="ah-warning"><strong>VERIFICA NECESSARIA:</strong>$1</div>'
        );
        html = html.replace(
            /\[DA VERIFICARE SU BANCHE DATI UFFICIALI\]/g,
            '<div class="ah-verification"><strong>DA VERIFICARE SU BANCHE DATI UFFICIALI</strong></div>'
        );
        html = html.replace(
            /\[FONTE DA VERIFICARE\]/g,
            '<span class="ah-warning" style="display:inline;padding:2px 8px;margin:0 2px;">FONTE DA VERIFICARE</span>'
        );
        html = html.replace(
            /ATTENZIONE:([^\n]+)/g,
            '<div class="ah-warning"><strong>ATTENZIONE:</strong>$1</div>'
        );

        // Paragraphs
        html = html.replace(/\n\n/g, '</p><p>');
        html = html.replace(/\n/g, '<br>');
        html = '<p>' + html + '</p>';

        // Clean up
        html = html.replace(/<p><\/p>/g, '');
        html = html.replace(/<p>(<h[1-4]>)/g, '$1');
        html = html.replace(/(<\/h[1-4]>)<\/p>/g, '$1');
        html = html.replace(/<p>(<div)/g, '$1');
        html = html.replace(/<\/div>)<\/p>/g, '</div>');

        return html;
    }

    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    function formatSize(bytes) {
        if (bytes < 1024) return bytes + ' B';
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
        return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    }

    function phaseLabel(phase) {
        const labels = {
            'analisi_documentale': 'Nodo 1: Analisi Documentale',
            'ricerca_giuridica': 'Nodo 2: Ricerca Giuridica',
            'redazione_atto': 'Nodo 3: Redazione Atto',
            'revisione_qualita': 'Nodo 4: Revisione Qualita',
        };
        return labels[phase] || phase;
    }

    function showError(message) {
        $$('.error-message').forEach(e => e.remove());

        const div = document.createElement('div');
        div.className = 'error-message';
        div.innerHTML = `
            <span class="error-message-icon">&#9888;</span>
            <div>
                <strong>Errore</strong>
                <p>${escapeHtml(message)}</p>
            </div>
        `;

        const container = $('.main-container');
        if (container) {
            container.insertBefore(div, container.firstChild);
            setTimeout(() => div.remove(), 10000);
        }
    }

    window.newCase = function () {
        state.uploadedDocuments = [];
        state.rawDocuments = [];
        state.workflowResult = null;

        const form = $('#case-form');
        if (form) form.reset();

        const list = $('#file-list');
        if (list) list.innerHTML = '';

        updateUploadCount();
        showStep(1);
    };
})();
