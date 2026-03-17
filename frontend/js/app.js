/**
 * Studio Legale AI - Frontend Application
 * Manages the legal experts workflow interface.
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

    // ===== DOM ELEMENTS =====
    const $ = (sel) => document.querySelector(sel);
    const $$ = (sel) => document.querySelectorAll(sel);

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
        for (const file of fileList) {
            formData.append('files', file);
        }

        const list = $('#file-list');
        for (const file of fileList) {
            const item = createFileItem(file.name, formatSize(file.size), 'processing');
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

            // Update file items with success
            list.innerHTML = '';
            data.documents.forEach((doc) => {
                state.uploadedDocuments.push(doc);
                const item = createFileItem(
                    doc.filename,
                    formatSize(doc.size),
                    'success',
                    doc.text_length
                );
                list.appendChild(item);
            });

            // Store raw documents for workflow
            if (data.raw_documents) {
                state.rawDocuments.push(...data.raw_documents);
            }

            updateUploadCount();
        } catch (e) {
            showError('Errore di rete nel caricamento dei file: ' + e.message);
        }
    }

    function createFileItem(name, size, status, textLen) {
        const div = document.createElement('div');
        div.className = 'file-item';

        const ext = name.split('.').pop().toUpperCase();
        const statusLabel = status === 'success'
            ? `Estratti ${textLen || 0} caratteri`
            : 'Elaborazione...';
        const statusClass = status;

        div.innerHTML = `
            <div class="file-icon">${ext.substring(0, 3)}</div>
            <div class="file-info">
                <div class="file-name">${escapeHtml(name)}</div>
                <div class="file-size">${size}</div>
            </div>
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
            count.textContent = n > 0
                ? `${n} document${n > 1 ? 'i' : 'o'} caricat${n > 1 ? 'i' : 'o'}`
                : '';
        }
    }

    // ===== FORM VALIDATION =====
    function initFormValidation() {
        const form = $('#case-form');
        if (!form) return;

        form.addEventListener('input', () => {
            const btn = $('#btn-start-workflow');
            if (btn) {
                btn.disabled = !isFormValid();
            }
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

    // ===== WORKFLOW EXECUTION =====
    window.startWorkflow = async function () {
        if (!isFormValid()) {
            showError('Compila tutti i campi obbligatori');
            return;
        }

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

        // Show processing overlay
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
                setTimeout(nextPhase, 8000 + Math.random() * 5000);
            }
        }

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
            { key: 'analista_documentale', name: 'Avv. Analista Documentale', icon: '\u{1F4CB}', cls: 'analista' },
            { key: 'ricercatore_giuridico', name: 'Avv. Ricercatore Giuridico', icon: '\u{1F50D}', cls: 'ricercatore' },
            { key: 'strategista_legale', name: 'Avv. Strategista Legale', icon: '\u{265F}', cls: 'strategista' },
            { key: 'redattore_atti', name: 'Avv. Redattore Atti', icon: '\u{270D}\u{FE0F}', cls: 'redattore' },
            { key: 'revisore_qualita', name: 'Avv. Revisore Qualit\u00E0', icon: '\u{2705}', cls: 'revisore' },
        ];

        // Build tabs
        let tabsHtml = '<div class="results-tabs">';
        tabsHtml += `<button class="results-tab active" onclick="switchTab('final')">Atto Finale</button>`;
        experts.forEach((exp, i) => {
            if (data.phases && data.phases[i]) {
                tabsHtml += `<button class="results-tab" onclick="switchTab('phase-${i}')">${exp.name.replace('Avv. ', '')}</button>`;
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
                panelsHtml += `
                    <div class="results-panel" id="panel-phase-${i}">
                        <div class="expert-header">
                            <div class="expert-avatar ${exp.cls}">${exp.icon}</div>
                            <div>
                                <div class="expert-name">${exp.name}</div>
                                <div class="expert-role">${phaseLabel(phase.phase)}</div>
                            </div>
                            <span class="confidence-badge ${confClass}">Confidenza: ${(phase.confidence || '').replace('_', ' ')}</span>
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
                // Fallback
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
        // Basic markdown rendering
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
            '<div class="ah-warning"><strong>\u26A0\uFE0F VERIFICA NECESSARIA:</strong>$1</div>'
        );
        html = html.replace(
            /\[DA VERIFICARE SU BANCHE DATI UFFICIALI\]/g,
            '<div class="ah-verification"><strong>\u{1F50D} DA VERIFICARE SU BANCHE DATI UFFICIALI</strong></div>'
        );
        html = html.replace(
            /\[FONTE DA VERIFICARE\]/g,
            '<span class="ah-warning" style="display:inline;padding:2px 8px;margin:0 2px;">\u{1F4CB} FONTE DA VERIFICARE</span>'
        );

        // Warning emoji markers
        html = html.replace(
            /\u26A0\uFE0F ATTENZIONE:([^\n]+)/g,
            '<div class="ah-warning"><strong>\u26A0\uFE0F ATTENZIONE:</strong>$1</div>'
        );

        // Line breaks - convert double newlines to paragraphs
        html = html.replace(/\n\n/g, '</p><p>');
        html = html.replace(/\n/g, '<br>');
        html = '<p>' + html + '</p>';

        // Clean up empty paragraphs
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
            'analisi_documentale': 'Fase 1: Analisi Documentale',
            'ricerca_giuridica': 'Fase 2: Ricerca Giuridica',
            'strategia_legale': 'Fase 3: Strategia Legale',
            'redazione_atto': 'Fase 4: Redazione Atto',
            'revisione_qualita': 'Fase 5: Revisione Qualit\u00E0',
        };
        return labels[phase] || phase;
    }

    function showError(message) {
        // Remove existing errors
        $$('.error-message').forEach(e => e.remove());

        const div = document.createElement('div');
        div.className = 'error-message';
        div.innerHTML = `
            <span class="error-message-icon">\u26A0\uFE0F</span>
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
